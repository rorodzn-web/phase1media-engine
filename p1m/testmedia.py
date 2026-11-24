"""Deterministic synthetic media for tests, demos and effect previews (no external assets needed).

- talking_head(): 16:9 10-bit H.264 clip with a moving "presenter" silhouette and voice-like audio whose
  word timings match a scripted transcript (including a filler, a pause and a retake).
- music_bed(): 120 BPM kick + chord loop with known beat positions.
- sfx_whoosh(), sfx_pop(), sfx_impact(): self-generated (public-domain/CC0) starter sound effects.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from .util import BT709_FRAME_TAGS, ffmpeg_base, run

SCRIPT = [  # (word, start, end) in source seconds
    ("So", 0.50, 0.70), ("this", 0.75, 0.95), ("home", 1.00, 1.30), ("is", 1.35, 1.45), ("um", 1.60, 1.95),
    ("This", 3.00, 3.20), ("home", 3.25, 3.55), ("is", 3.60, 3.70), ("listed", 3.75, 4.10), ("at", 4.15, 4.25),
    ("$1.2", 4.30, 4.80), ("million.", 4.85, 5.35),
    ("It", 6.40, 6.50), ("has", 6.55, 6.75), ("a", 6.80, 6.85), ("private", 6.90, 7.30), ("pool", 7.35, 7.70),
    ("and", 7.75, 7.90), ("ocean", 7.95, 8.35), ("views.", 8.40, 8.90),
    ("Call", 9.60, 9.85), ("me", 9.90, 10.05), ("today.", 10.10, 10.60),
]


def script_transcript() -> dict:
    words = [{"text": w, "start": s, "end": e, "prob": 0.95} for w, s, e in SCRIPT]
    # segment boundaries as Whisper would produce them
    groups = [(0, 5), (5, 12), (12, 20), (20, 23)]
    segs = [{"start": words[a]["start"], "end": words[b - 1]["end"], "text": " ".join(w["text"] for w in words[a:b]),
             "words": words[a:b]} for a, b in groups]
    return {"language": "en", "duration": 12.0, "segments": segs}


def _voice(duration: float, sr: int = 48000, script=SCRIPT, seed: int = 1) -> np.ndarray:
    rng = np.random.default_rng(seed)
    t = np.arange(int(duration * sr)) / sr
    y = np.zeros_like(t)
    for i, (_, s, e) in enumerate(script):
        m = (t >= s) & (t < e)
        tt = t[m] - s
        f0 = 120 + 25 * np.sin(2 * np.pi * 3 * tt + i)
        phase = 2 * np.pi * np.cumsum(f0) / sr
        buzz = sum(np.sin(k * phase) / k for k in range(1, 12))
        env = np.sin(np.pi * np.clip(tt / (e - s), 0, 1)) ** 0.6
        y[m] = 0.25 * buzz * env
    y += rng.normal(0, 0.002, len(y))  # room tone
    return y.astype(np.float32)


def _write_audio(path: Path, y: np.ndarray, sr: int = 48000, channels: int = 1) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    run(ffmpeg_base() + ["-f", "f32le", "-ar", str(sr), "-ac", str(channels), "-i", "-", "-c:a", "pcm_s16le",
                         str(path)], input=np.ascontiguousarray(y, dtype=np.float32).tobytes())
    return path


def talking_head(path: Path, duration: float = 12.0, size=(1920, 1080), fps: int = 30, ten_bit: bool = True,
                 cut_at: list[float] | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    w, h = size
    wav = path.with_suffix(".voice.wav")
    _write_audio(wav, _voice(duration))
    cmd = ffmpeg_base() + ["-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
                           "-i", str(wav), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                           "-pix_fmt", "yuv420p10le" if ten_bit else "yuv420p",
                           "-vf", f"scale=out_color_matrix=bt709:out_range=tv,{BT709_FRAME_TAGS}",
                           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                           "-c:a", "aac", "-b:a", "160k", "-shortest", str(path)]
    import subprocess
    proc = subprocess.Popen(list(map(str, cmd)), stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    ys, xs = np.mgrid[0:h, 0:w]
    base = np.zeros((h, w, 3), np.uint8)
    base[..., 0] = (60 + 40 * ys / h).astype(np.uint8)
    base[..., 1] = (70 + 50 * xs / w).astype(np.uint8)
    base[..., 2] = (90 + 60 * ys / h).astype(np.uint8)
    cut_at = cut_at or []
    for i in range(int(duration * fps)):
        t = i / fps
        shot = sum(t >= c for c in cut_at)
        fr = base.copy() if shot % 2 == 0 else (255 - base)
        # window + couch to give the frame some structure
        cv2.rectangle(fr, (int(w * 0.07), int(h * 0.12)), (int(w * 0.32), int(h * 0.62)), (200, 220, 230), -1)
        cv2.rectangle(fr, (int(w * 0.62), int(h * 0.70)), (int(w * 0.95), int(h * 0.92)), (40, 60, 120), -1)
        cx = int(w * (0.5 + 0.04 * np.sin(2 * np.pi * t / 6)))
        cy = int(h * 0.36 + 6 * np.sin(2 * np.pi * t * 0.7))
        cv2.ellipse(fr, (cx, int(h * 0.85)), (int(w * 0.13), int(h * 0.32)), 0, 180, 360, (50, 50, 60), -1)
        cv2.circle(fr, (cx, cy), int(h * 0.11), (150, 175, 210), -1)        # face
        cv2.circle(fr, (cx - int(h * 0.04), cy - 10), 9, (30, 30, 30), -1)
        cv2.circle(fr, (cx + int(h * 0.04), cy - 10), 9, (30, 30, 30), -1)
        cv2.putText(fr, f"{t:05.2f}s", (30, h - 40), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (255, 255, 255), 3)
        # centre crosshair helps verify zoom anchors visually
        cv2.drawMarker(fr, (w // 2, h // 2), (0, 255, 255), cv2.MARKER_CROSS, 40, 2)
        proc.stdin.write(fr.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(proc.stderr.read().decode()[-500:])
    wav.unlink(missing_ok=True)
    return path


def presenter_mask(t: float, w: int, h: int) -> np.ndarray:
    """Ground-truth subject mask of talking_head()'s presenter (head + body) at time t: bool HxW. Used to measure
    segmentation accuracy (SAM 2) against known geometry."""
    m = np.zeros((h, w), np.uint8)
    cx = int(w * (0.5 + 0.04 * np.sin(2 * np.pi * t / 6)))
    cy = int(h * 0.36 + 6 * np.sin(2 * np.pi * t * 0.7))
    cv2.ellipse(m, (cx, int(h * 0.85)), (int(w * 0.13), int(h * 0.32)), 0, 180, 360, 1, -1)
    cv2.circle(m, (cx, cy), int(h * 0.11), 1, -1)
    return m.astype(bool)


def music_bed(path: Path, duration: float = 20.0, bpm: float = 120.0, sr: int = 48000) -> Path:
    t = np.arange(int(duration * sr)) / sr
    beat = 60.0 / bpm
    y = np.zeros_like(t)
    for b in np.arange(0, duration, beat):
        m = (t >= b) & (t < b + 0.25)
        tt = t[m] - b
        y[m] += 0.6 * np.sin(2 * np.pi * (55 + 90 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 14)
    for f in (220.0, 277.18, 329.63):  # A major pad
        y += 0.05 * np.sin(2 * np.pi * f * t) * (0.6 + 0.4 * np.sin(2 * np.pi * t / (beat * 8)))
    st = np.stack([y, y], axis=1).reshape(-1)
    _write_audio(path, st * 0.8, sr, 2)
    return path


def sfx_whoosh(path: Path, dur: float = 0.6, sr: int = 48000, seed: int = 3) -> Path:
    from scipy import signal
    rng = np.random.default_rng(seed)
    n = int(dur * sr)
    noise = rng.normal(0, 1, n)
    out = np.zeros(n)
    blocks = 24
    for k in range(blocks):
        a, b = k * n // blocks, (k + 1) * n // blocks
        fc = 300 + 5000 * np.sin(np.pi * (k + 0.5) / blocks) ** 2
        sos = signal.butter(2, [fc * 0.7, min(fc * 1.4, sr / 2 - 100)], "bandpass", fs=sr, output="sos")
        out[a:b] = signal.sosfilt(sos, noise)[a:b]
    env = np.sin(np.pi * np.linspace(0, 1, n)) ** 2
    y = out * env
    y = 0.7 * y / np.abs(y).max()
    return _write_audio(path, y, sr)


def sfx_pop(path: Path, sr: int = 48000) -> Path:
    t = np.arange(int(0.12 * sr)) / sr
    y = 0.8 * np.sin(2 * np.pi * (900 - 500 * t / 0.12) * t) * np.exp(-t * 45)
    return _write_audio(path, y, sr)


def sfx_impact(path: Path, sr: int = 48000, seed: int = 5) -> Path:
    rng = np.random.default_rng(seed)
    t = np.arange(int(0.9 * sr)) / sr
    y = 0.9 * np.sin(2 * np.pi * (45 + 60 * np.exp(-t * 20)) * t) * np.exp(-t * 5)
    y += 0.25 * rng.normal(0, 1, len(t)) * np.exp(-t * 40)
    return _write_audio(path, y / np.abs(y).max() * 0.9, sr)


def build_starter_sfx_library(root: Path) -> list[dict]:
    """Generate the CC0 starter SFX set with searchable metadata (library/sfx/index.json)."""
    root.mkdir(parents=True, exist_ok=True)
    items = [
        ("whoosh_soft_01.wav", sfx_whoosh, ["whoosh", "transition", "swipe", "camera-move"], "soft airy pass, 0.6 s"),
        ("pop_01.wav", sfx_pop, ["pop", "text", "caption", "ui", "click"], "short tonal pop for text reveals"),
        ("impact_low_01.wav", sfx_impact, ["impact", "bass-hit", "punch-in", "emphasis"], "low boom, 0.9 s"),
    ]
    meta = []
    for name, fn, tags, desc in items:
        p = root / name
        if not p.exists():
            fn(p)
        meta.append({"file": name, "tags": tags, "description": desc,
                     "license": "CC0 - generated by Phase1Media engine (testmedia.py)", "source": "self-generated"})
    (root / "index.json").write_text(json.dumps(meta, indent=2))
    return meta
