"""Audio layering: dialogue bus (cut with micro-fades, cleaned, level-normalised), music beds with
dialogue-driven ducking, timeline-placed SFX, final loudness normalisation and true-peak limiting.

Mixing happens in NumPy (48 kHz stereo float32) for sample-accurate placement and deterministic ducking;
FFmpeg handles decoding, loudness measurement and limiting."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ..analysis.audio import loudness
from ..timeline.schema import Timeline
from ..util import P1MError, ffmpeg_base, require_tool, run

SR = 48000


def decode(path: str | Path, start: float = 0.0, duration: float | None = None, highpass: float | None = None,
           tempo: float | None = None) -> np.ndarray:
    """Decode to (n, 2) float32 at 48 kHz. Missing audio stream -> P1MError."""
    cmd = [require_tool("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error"]
    if start > 0:
        cmd += ["-ss", f"{start:.6f}"]
    cmd += ["-i", str(path)]
    if duration is not None:
        cmd += ["-t", f"{duration:.6f}"]
    af = [f"aresample={SR}"]
    if highpass:
        af.insert(0, f"highpass=f={highpass}")
    if tempo and abs(tempo - 1.0) > 1e-9:  # atempo accepts 0.5..2 per stage: chain stages for larger factors
        stages, r = [], tempo
        while r > 2.0:
            stages.append(2.0); r /= 2.0
        while r < 0.5:
            stages.append(0.5); r /= 0.5
        stages.append(r)
        af = [f"atempo={x:.6f}" for x in stages] + af
    cmd += ["-vn", "-map", "0:a:0", "-af", ",".join(af), "-ac", "2", "-f", "f32le", "-"]
    proc = run(cmd, check=False)
    if proc.returncode != 0:
        raise P1MError(f"Could not decode audio from {path}: {proc.stderr.decode(errors='replace')[-300:]}")
    return np.frombuffer(proc.stdout, dtype=np.float32).reshape(-1, 2).copy()


def _fit(x: np.ndarray, n: int) -> np.ndarray:
    if len(x) >= n:
        return x[:n]
    return np.vstack([x, np.zeros((n - len(x), 2), dtype=np.float32)])


def _fade(x: np.ndarray, fin: float, fout: float) -> np.ndarray:
    n = len(x)
    a, b = min(int(fin * SR), n), min(int(fout * SR), n)
    if a > 0:
        x[:a] *= np.linspace(0, 1, a, dtype=np.float32)[:, None] ** 2
    if b > 0:
        x[n - b:] *= np.linspace(1, 0, b, dtype=np.float32)[:, None] ** 2
    return x


def smooth_end(x: np.ndarray, cut: bool = False) -> np.ndarray:
    """A sound never stops hard (owner, 2026-12-27): one that is still audible where it ends, or that the end of the video
    cuts short, fades out. A sound that already dies away is left exactly as it is."""
    level = np.abs(x).max(axis=1) if len(x) else np.zeros(0)
    peak = float(level.max()) if len(level) else 0.0
    if peak <= 1e-5:
        return x
    n = int(np.flatnonzero(level > peak * 1e-4)[-1]) + 1       # silence after the sound doesn't count
    end = float(level[max(0, n - int(0.010 * SR)):n].max()) / peak
    if end < 10 ** (-45 / 20):
        return x
    if cut:
        fade = min(0.25, 0.5 * n / SR)
    else:                                                      # a riser ends at its loudest: keep its build
        fade = min(0.06 if end > 10 ** (-15 / 20) else 0.15, 0.3 * n / SR)
    x = x.copy()
    _fade(x[:n], 0.0, fade)
    return x


def db(g: float) -> float:
    return 10 ** (g / 20)


def write_wav(path: Path, x: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    run(ffmpeg_base() + ["-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-c:a", "pcm_f32le", str(path)],
        input=np.ascontiguousarray(x, dtype=np.float32).tobytes())
    return path


def frame_bounds(tl: Timeline) -> list[tuple[int, int]]:
    """Clip boundaries snapped to the video frame grid, in samples (keeps A/V cut points identical)."""
    fps = tl.output.fps
    out, t = [], 0.0
    for c in tl.clips:
        f0, f1 = round(t * fps), round((t + c.duration) * fps)
        out.append((round(f0 / fps * SR), round(f1 / fps * SR)))
        t += c.duration
    return out


def dialogue_bus(tl: Timeline, resolve, use_proxies: bool = False) -> np.ndarray:
    bounds = frame_bounds(tl)
    total = bounds[-1][1]
    bus = np.zeros((total, 2), dtype=np.float32)
    ds = tl.audio.dialogue
    for clip, (s0, s1) in zip(tl.clips, bounds):
        src = tl.sources[clip.source]
        n = s1 - s0
        if not src.has_audio or n <= 0 or clip.muted:
            continue
        if clip.speed_ramp:
            continue  # ramped clips (b-roll speed ramps) carry no dialogue: their sound would warble
        if abs(clip.speed - 1.0) > 1e-9:  # constant speed: pitch-preserving tempo change (atempo 0.5-2 per stage)
            x = _fit(decode(resolve(src, use_proxies), clip.src_in, clip.src_duration + 0.05, ds.highpass_hz,
                            tempo=clip.speed), n)
        else:
            x = _fit(decode(resolve(src, use_proxies), clip.src_in, n / SR + 0.05, ds.highpass_hz), n)
        bus[s0:s1] = _fade(x, ds.cut_fade_ms / 1000, ds.cut_fade_ms / 1000) * db(clip.gain_db)
    return bus


def duck_envelope(dialogue: np.ndarray, depth_db: float, attack_ms: float, release_ms: float,
                  hold_ms: float = 180.0, win: float = 0.01) -> np.ndarray:
    """Per-sample gain (linear) for music: -depth_db while dialogue is active, smoothed."""
    hop = int(SR * win)
    n = len(dialogue)
    m = max(1, n // hop + 1)
    mono = np.abs(dialogue).mean(axis=1)
    pad = np.zeros(m * hop, dtype=np.float32)
    pad[:n] = mono
    rms = np.sqrt((pad.reshape(m, hop) ** 2).mean(axis=1) + 1e-12)
    lvl = 20 * np.log10(rms)
    voiced = lvl[lvl > -60]
    thr = max(float(np.percentile(voiced, 50)) - 15.0, -50.0) if len(voiced) else 0.0
    active = lvl > thr
    hold = int(hold_ms / 1000 / win)
    if hold > 0 and active.any():
        idx = np.where(active)[0]
        act2 = np.zeros_like(active)
        for i in idx:
            act2[i:i + hold + 1] = True
        active = act2
    target = np.where(active, -depth_db, 0.0)
    a = np.exp(-win / max(attack_ms / 1000, 1e-4))
    r = np.exp(-win / max(release_ms / 1000, 1e-4))
    g = np.zeros(m)
    cur = 0.0
    for i in range(m):
        coef = a if target[i] < cur else r
        cur = coef * cur + (1 - coef) * target[i]
        g[i] = cur
    env = np.interp(np.arange(n) / hop, np.arange(m), g)
    return (10 ** (env / 20)).astype(np.float32)


def render_audio(tl: Timeline, resolve, workdir: Path, use_proxies: bool = False, extra_sfx=None) -> dict:
    """Returns {"path": final wav, "stats": {...}}. `resolve(source_ref, use_proxies) -> Path`.
    extra_sfx: additional SfxEvents (e.g. expanded from graphics sound cues) mixed like audio.sfx."""
    workdir.mkdir(parents=True, exist_ok=True)
    dlg = dialogue_bus(tl, resolve, use_proxies)
    total = len(dlg)
    stats: dict = {}
    ds = tl.audio.dialogue
    gain = ds.gain_db
    if ds.normalize_lufs is not None and np.abs(dlg).max() > 1e-4:
        tmp = write_wav(workdir / "dialogue_raw.wav", dlg)
        meas = loudness(tmp)["integrated_lufs"]
        if meas is not None and np.isfinite(meas):
            gain += ds.normalize_lufs - meas
            stats["dialogue_measured_lufs"] = meas
    gain = float(np.clip(gain, -30, 30))
    dlg *= db(gain)
    stats["dialogue_gain_db"] = round(gain, 2)
    mix = dlg.copy()

    music_bus = np.zeros_like(mix)
    for mc in tl.audio.music:
        if mc.muted:
            continue
        start = int(round(mc.start * SR))
        if start >= total:
            continue
        n = (total - start) if mc.duration is None else min(int(mc.duration * SR), total - start)
        x = decode(mc.path, mc.src_in, n / SR + 0.05)[:n]
        end = (start + len(x)) / SR
        goes_on = any(o is not mc and not o.muted and abs(o.start - end) < 0.05 for o in tl.audio.music)
        fade_out = mc.fade_out if mc.fade_out >= 0.05 or goes_on else 0.4      # never a hard stop, unless it carries on
        x = _fit(_fade(x, mc.fade_in, fade_out), n) * db(mc.gain_db)
        if mc.duck.enabled and np.abs(dlg).max() > 1e-4:
            env = duck_envelope(dlg[start:start + n], mc.duck.depth_db, mc.duck.attack_ms, mc.duck.release_ms)
            x *= env[:, None]
        music_bus[start:start + n] += x
    mix += music_bus

    for ev in list(tl.audio.sfx) + list(extra_sfx or []):
        if getattr(ev, "muted", False):
            continue
        start = int(round(ev.at * SR))
        if start >= total:
            continue
        x = decode(ev.path)
        if ev.pitch:  # varispeed: pitch and length change together (like tape), clean for short SFX
            r = 2 ** (ev.pitch / 12)
            pos = np.arange(0, len(x) - 1, r)
            x = np.stack([np.interp(pos, np.arange(len(x)), x[:, c]) for c in range(x.shape[1])],
                         axis=1).astype(np.float32)
        if ev.fade_in or ev.fade_out:
            x = _fade(x, ev.fade_in, ev.fade_out)
        x = smooth_end(x[: total - start], cut=len(x) > total - start) * db(ev.gain_db)
        mix[start:start + len(x)] += x

    _fade(mix, 0.0, 0.05)                      # the video itself doesn't end on a hard stop either
    pre = write_wav(workdir / "mix_pre.wav", mix)
    exp = tl.export
    meas = loudness(pre)
    final = workdir / "mix_final.wav"
    if meas["integrated_lufs"] is not None and np.isfinite(meas["integrated_lufs"]):
        g = float(np.clip(exp.loudness_lufs - meas["integrated_lufs"], -30, 30))
    else:
        g = 0.0
    limit = db(exp.true_peak_db - 0.7)  # sample-peak ceiling with margin for inter-sample (true) peaks
    run(ffmpeg_base() + ["-i", str(pre), "-af",
                         f"volume={g:.3f}dB,alimiter=limit={limit:.4f}:attack=3:release=60:level=disabled,"
                         f"atrim=end_sample={total}",
                         "-ar", str(SR), "-c:a", "pcm_f32le", str(final)])
    stats.update(mix_measured=meas, final_gain_db=round(g, 2), samples=total)
    return {"path": final, "stats": stats}
