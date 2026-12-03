"""Vertical 1080x1920 plate from the 16:9 EyeFly talking head: face-tracked crop + extended headroom.

- Crop: 760 source px wide (keeps more of the hand gestures than a 608 px crop), centred on the smoothed face track
  from p1m analyze (projects/eyefly-th/analysis/talking_head_eyefly.report.json).
- Headroom: the studio backdrop is a smooth grey gradient that darkens toward the top (~0.1 level per row). We build
  271 source rows of backdrop *above* the frame by continuing that falloff per column (median of 23 frames, so the
  presenter never leaks in), smoothed horizontally, with a little grain so it doesn't band. Per frame, the extension
  is offset to the frame's own top-band brightness so the seam doesn't flicker. Head top lands at ~0.23 H.
- The original file is only read. Output: talking_head_eyefly_vplate.mp4 (+ original audio).
Run: phase1media/.venv/Scripts/python.exe -I make_plate.py [seconds]
"""
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).parent
SRC = Path('/home/user/phase1media-engine/projects/untitled-edit-1728fdcc/incoming/talking_head_sample.mp4')
OUT = Path('/tmp/claude-0/-home-user-phase1media-engine/1d2b1e41-9662-589d-bc37-9b9d00043fb6/scratchpad/plate/talking_head_vplate.mp4')
REPORT = Path('/home/user/phase1media-engine/projects/untitled-edit-1728fdcc/analysis/talking_head_sample.report.json')
W_OUT, H_OUT = 1080, 1920
CW = 760                                  # crop width in source px
S = W_OUT / CW                            # 1.421
EXT = int(round(H_OUT / S - 1080))        # 271 rows of extension (source px)
SEED = 7


def face_x_track(fps, n):
    smp = json.loads(REPORT.read_text())["track"]["samples"]
    t = np.array([s["t"] for s in smp if s.get("face")])
    x = np.array([s["face"]["x"] for s in smp if s.get("face")]) * 1920
    tt = np.arange(n) / fps
    xi = np.interp(tt, t, x)
    # heavy smoothing (~1.6 s gaussian) so the crop glides, never jitters
    k = int(fps * 1.6) | 1
    g = cv2.getGaussianKernel(k, k / 5).ravel()
    pad = np.pad(xi, (k // 2, k // 2), mode="edge")
    xs = np.convolve(pad, g, mode="valid")
    return np.clip(xs, CW / 2, 1920 - CW / 2)


def build_extension(cap, fps, dur):
    frames = []
    for s in np.linspace(0, dur - 0.5, 23):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(s * fps))
        ok, f = cap.read()
        frames.append(f[:90].astype(np.float32))
    med = np.median(np.stack(frames), 0)                       # (90, 1920, 3), presenter-free top band
    v0 = med[:6].mean(0)                                       # value at the frame's top edge
    v1 = med[50:70].mean(0)
    slope = np.clip((v1 - v0) / 54.0, 0.0, 0.25)               # brighter going down -> darker going up
    slope = cv2.GaussianBlur(slope, (0, 0), 30)
    k = np.arange(EXT, 0, -1, dtype=np.float32)[:, None, None]  # rows above the frame: EXT .. 1
    decay = 120.0                                              # falloff flattens with height (soft studio light)
    ext = v0[None] - slope[None] * decay * (1 - np.exp(-k / decay))
    ext = np.maximum(ext, v0[None] * 0.42)
    ext = cv2.GaussianBlur(ext, (0, 0), sigmaX=24, sigmaY=6)
    return ext, med[:6].mean(0)


def main():
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else None
    cap = cv2.VideoCapture(str(SRC))
    fps = cap.get(cv2.CAP_PROP_FPS)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if seconds:
        n = min(n, int(seconds * fps) + 1)
    dur = n / fps
    ext, top_ref = build_extension(cap, fps, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) / fps)
    xs = face_x_track(fps, n)
    rng = np.random.default_rng(SEED)
    grain = [rng.normal(0, 0.9, (EXT, 1920, 1)).astype(np.float32) for _ in range(6)]
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    ff = subprocess.Popen([
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W_OUT}x{H_OUT}",
        "-r", "30000/1001", "-i", "-", "-i", str(SRC), "-map", "0:v", "-map", "1:a", "-t", f"{dur:.3f}",
        "-c:v", "libx264", "-preset", "slow", "-crf", "14", "-pix_fmt", "yuv420p", "-color_primaries", "bt709",
        "-color_trc", "bt709", "-colorspace", "bt709", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(OUT)],
        stdin=subprocess.PIPE)
    blend = np.linspace(0, 1, 18, dtype=np.float32)[:, None, None]
    for i in range(n):
        ok, f = cap.read()
        if not ok:
            break
        f = f.astype(np.float32)
        # per-frame brightness match of the extension to this frame's top edge (broad, so no column flicker)
        off = cv2.GaussianBlur(f[:6].mean(0, keepdims=True) - top_ref[None], (0, 0), 40)
        e = ext + off + grain[i % 6]
        # feather: last 18 extension rows ease into the frame's own first row
        e[-18:] = e[-18:] * (1 - blend) + f[:1] * blend
        canvas = np.vstack([e, f])                               # (EXT+1080, 1920, 3)
        x0 = int(round(xs[i] - CW / 2))
        crop = canvas[:, x0:x0 + CW]
        out = cv2.resize(crop, (W_OUT, H_OUT), interpolation=cv2.INTER_LANCZOS4)
        ff.stdin.write(np.clip(out, 0, 255).astype(np.uint8).tobytes())
    ff.stdin.close()
    ff.wait()
    print("->", OUT, f"{n} frames, crop {CW}px, extension {EXT} rows, scale {S:.3f}")


if __name__ == "__main__":
    main()
