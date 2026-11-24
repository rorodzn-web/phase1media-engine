"""Audio analysis: loudness (EBU R128), levels, silences, onsets/transients, tempo and beat grid."""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
from scipy import signal

from ..util import P1MError, require_tool, run


def load_audio(path: str | Path, sr: int = 22050, start: float | None = None,
               duration: float | None = None) -> np.ndarray:
    cmd = [require_tool("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error"]
    if start is not None:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(path)]
    if duration is not None:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    out = run(cmd).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


def loudness(path: str | Path) -> dict:
    """Integrated loudness (LUFS), loudness range (LU) and true peak (dBTP) via ffmpeg ebur128."""
    proc = run([require_tool("ffmpeg"), "-hide_banner", "-nostdin", "-i", str(path), "-vn",
                "-af", "ebur128=peak=true", "-f", "null", "-"])
    txt = proc.stderr.decode(errors="replace")
    summary = txt[txt.rfind("Summary:"):] if "Summary:" in txt else txt

    def grab(pattern: str) -> float | None:
        m = re.search(pattern, summary)
        if not m:
            return None
        return float("-inf") if m.group(1) == "-inf" else float(m.group(1))

    res = {"integrated_lufs": grab(r"I:\s+(-?[\d.]+|-inf) LUFS"), "lra_lu": grab(r"LRA:\s+(-?[\d.]+) LU"),
           "true_peak_dbtp": grab(r"Peak:\s+(-?[\d.]+|-inf) dBFS")}
    if res["integrated_lufs"] is None:
        raise P1MError(f"Could not measure loudness for {path}")
    return res


def rms_db(x: np.ndarray, sr: int, hop_s: float = 0.02) -> tuple[np.ndarray, np.ndarray]:
    hop = max(1, int(sr * hop_s))
    n = len(x) // hop
    if n == 0:
        return np.zeros(0), np.zeros(0)
    frames = x[: n * hop].reshape(n, hop)
    rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
    return np.arange(n) * hop_s, 20 * np.log10(rms + 1e-12)


def silences(x: np.ndarray, sr: int, threshold_db: float | None = None, min_dur: float = 0.3) -> list[dict]:
    """Silent intervals. Default threshold adapts to the clip: 18 dB below the speech level (p90),
    but never above -35 dBFS."""
    t, db = rms_db(x, sr)
    if len(db) == 0:
        return []
    if threshold_db is None:
        threshold_db = min(float(np.percentile(db, 90)) - 18.0, -35.0)
    quiet = db < threshold_db
    out, start = [], None
    for i, q in enumerate(np.append(quiet, False)):
        if q and start is None:
            start = i
        elif not q and start is not None:
            s, e = t[start], (t[i - 1] + 0.02)
            if e - s >= min_dur:
                out.append({"start": round(float(s), 3), "end": round(float(e), 3)})
            start = None
    return out


def onset_envelope(x: np.ndarray, sr: int, hop: int = 256, nperseg: int = 1024) -> tuple[np.ndarray, float]:
    """Spectral-flux onset strength. Index i corresponds to time i*hop/sr (frames are padded so the
    window for index i is centred on that time)."""
    x = np.concatenate([np.zeros(nperseg // 2, dtype=x.dtype), x])
    f, t, Z = signal.stft(x, fs=sr, nperseg=nperseg, noverlap=nperseg - hop, boundary=None, padded=True)
    mag = np.log1p(np.abs(Z) * 100)
    flux = np.maximum(0, np.diff(mag, axis=1)).sum(axis=0)
    flux = np.concatenate([[0.0], flux])
    if flux.max() > 0:
        flux = flux / flux.max()
    return flux, sr / hop


def onsets(x: np.ndarray, sr: int, delta: float = 0.12, min_gap: float = 0.07) -> list[float]:
    env, fr = onset_envelope(x, sr)
    if len(env) < 3:
        return []
    # adaptive threshold: local median + delta
    med = signal.medfilt(env, kernel_size=max(3, int(fr * 0.25) | 1))
    peaks, _ = signal.find_peaks(env, height=med + delta, distance=max(1, int(min_gap * fr)))
    # STFT frame time = centre of window
    return [round(float(p / fr), 3) for p in peaks]


def tempo_and_beats(x: np.ndarray, sr: int, bpm_range: tuple[float, float] = (60, 180)) -> dict:
    env, fr = onset_envelope(x, sr)
    if len(env) < fr * 4:
        return {"bpm": None, "beats": [], "confidence": 0.0}
    e = env - env.mean()
    ac = np.correlate(e, e, mode="full")[len(e) - 1:]
    # smooth so periods falling between two frames are not under-scored (prevents octave errors)
    ac = np.convolve(ac, [0.5, 1.0, 0.5], mode="same")
    lags = np.arange(len(ac)) / fr
    lo, hi = 60.0 / bpm_range[1], 60.0 / bpm_range[0]
    mask = (lags >= lo) & (lags <= hi)
    if not mask.any() or ac[0] <= 0:
        return {"bpm": None, "beats": [], "confidence": 0.0}
    cand = np.where(mask)[0]
    # mild perceptual prior centred on 120 BPM (log-Gaussian, 1.5 octaves wide)
    prior = np.exp(-0.5 * (np.log2((60.0 / lags[cand]) / 120.0) / 1.5) ** 2)
    best = cand[np.argmax(ac[cand] * prior)]
    # parabolic interpolation for sub-frame period precision
    if 0 < best < len(ac) - 1:
        a, b, c = ac[best - 1], ac[best], ac[best + 1]
        off = 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) != 0 else 0.0
    else:
        off = 0.0
    period = (best + off) / fr
    bpm = 60.0 / period
    # beat phase: offset maximising envelope energy on the grid
    step = period * fr
    phases = np.linspace(0, step, int(step) + 1, endpoint=False)
    scores = [env[np.round(np.arange(ph, len(env), step)).astype(int).clip(0, len(env) - 1)].sum() for ph in phases]
    phase = phases[int(np.argmax(scores))]
    beats = [round(float(b / fr), 3) for b in np.arange(phase, len(env), step)]
    return {"bpm": round(float(bpm), 2), "beats": beats, "confidence": round(min(1.0, float(ac[best] / ac[0])), 3)}


def analyze_audio(path: str | Path, music: bool = False) -> dict:
    sr = 22050
    x = load_audio(path, sr)
    t, db = rms_db(x, sr, 0.1)
    res = {
        "loudness": loudness(path),
        "peak_dbfs": round(float(20 * np.log10(np.abs(x).max() + 1e-12)), 2) if len(x) else None,
        "levels_100ms_db": [round(float(v), 1) for v in db],
        "silences": silences(x, sr),
        "onsets": onsets(x, sr),
    }
    if music:
        res["tempo"] = tempo_and_beats(x, sr)
    return res
