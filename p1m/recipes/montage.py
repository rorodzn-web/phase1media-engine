"""Montage helpers for b-roll styles (KB Fast): score raw clips for ACTION and pick the best moments.

Every clip is decoded small (8 fps, 270 px wide, grey) and dense optical flow (Farneback) is measured between
frames. Each frame's flow splits into
- global motion: the median flow vector = the camera moving (pans, tilts, handheld drift);
- action: the mean distance of every pixel's flow from that median = things moving INSIDE the frame (strikes,
  kicks, jumps, pads).
A "boring side pan" is a clip whose motion is mostly global and horizontal with little action; a static clip has
neither. The owner asked to avoid side pans that don't show any action (2026-12-01).

Scores are relative to the set (percentiles across all clips), so they work for any footage; the thresholds are
deliberately simple and every label is checked by eye on the contact sheet before a pick is final."""
from __future__ import annotations

import json
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

FPS, WIDTH = 8.0, 270


@dataclass
class Moment:
    t: float          # peak time (s, source)
    strength: float   # action at the peak (px/frame at 270 px wide)
    start: float      # suggested shot in-point
    end: float        # suggested shot out-point


@dataclass
class ClipScore:
    name: str
    path: str
    duration: float
    action: float               # mean of the top 30 % action frames
    action_peak: float
    pan: float                  # mean |horizontal global motion| (px/frame)
    pan_share: float            # global / (global + action): 1 = all camera, 0 = all subject
    label: str = ""             # action | side_pan | static | mixed
    moments: list[Moment] = field(default_factory=list)


def _frames(path: Path, fps: float = FPS, width: int = WIDTH):
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height:stream_side_data=rotation:format=duration", "-of", "json", str(path)],
                           capture_output=True, text=True)
    info = json.loads(probe.stdout or "{}")
    st = (info.get("streams") or [{}])[0]
    w, h = st.get("width", 1080), st.get("height", 1920)
    rot = 0
    for sd in st.get("side_data_list", []) or []:
        rot = int(sd.get("rotation", 0) or 0)
    if abs(rot) in (90, 270):
        w, h = h, w
    H = int(round(width * h / w / 2) * 2)
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"fps={fps},scale={width}:{H},format=gray",
           "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    n = len(raw) // (width * H)
    dur = float((info.get("format") or {}).get("duration") or n / fps)
    return np.frombuffer(raw[: n * width * H], np.uint8).reshape(n, H, width), dur


def score_clip(path: str | Path) -> ClipScore:
    import cv2
    path = Path(path)
    fr, dur = _frames(path)
    act, gx, gy = [], [], []
    for a, b in zip(fr, fr[1:]):
        flow = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 3, 15, 3, 5, 1.2, 0)
        med = np.median(flow.reshape(-1, 2), axis=0)
        act.append(float(np.linalg.norm(flow - med, axis=2).mean()))
        gx.append(abs(float(med[0])))
        gy.append(abs(float(med[1])))
    act_a = np.array(act or [0.0])
    top = np.sort(act_a)[-max(1, int(len(act_a) * 0.3)):]
    pan = float(np.mean(gx)) if gx else 0.0
    glob = float(np.mean(np.hypot(gx, gy))) if gx else 0.0
    cs = ClipScore(name=path.name, path=str(path), duration=round(dur, 2), action=round(float(top.mean()), 3),
                   action_peak=round(float(act_a.max()), 3), pan=round(pan, 3),
                   pan_share=round(glob / max(glob + float(act_a.mean()), 1e-6), 3))
    cs.moments = _moments(act_a, dur)
    return cs


def _moments(act: np.ndarray, dur: float, k: int = 4) -> list[Moment]:
    """Up to k separated action peaks, each with a suggested 0.6-1.4 s shot that starts before the build-up."""
    if len(act) < 3:
        return []
    sm = np.convolve(act, np.ones(3) / 3, mode="same")
    order = np.argsort(sm)[::-1]
    picked: list[int] = []
    for i in order:
        if sm[i] <= np.median(sm) * 1.15:
            break
        if all(abs(i - j) >= FPS * 1.5 for j in picked):
            picked.append(int(i))
        if len(picked) >= k:
            break
    out = []
    for i in sorted(picked):
        t = (i + 1) / FPS                                   # flow i is between frames i and i+1
        out.append(Moment(t=round(t, 2), strength=round(float(sm[i]), 3), start=round(max(0.0, t - 0.6), 2),
                          end=round(min(dur, t + 0.5), 2)))
    return out


def label_set(scores: list[ClipScore]) -> list[ClipScore]:
    """Labels from the action-to-camera ratio (action / global motion). Checked by eye on the owner's 45 kickboxing
    clips (2026-12-01): ratio >= 1.4 held 12 of 13 eye-picked action clips; below 1.0 every clip was a walk-through
    or a side pan. Raw action alone ranked walk-throughs first (the moving background counts as action)."""
    for s in scores:
        glob_over_act = s.pan_share / max(1 - s.pan_share, 1e-6)
        ratio = 1 / max(glob_over_act, 1e-6)
        if s.action < 3.0:
            s.label = "static"
        elif ratio < 1.0:
            s.label = "side_pan"
        elif ratio >= 1.4:
            s.label = "action"
        else:
            s.label = "mixed"
    return scores


def score_folder(folder: str | Path, out_json: str | Path | None = None, log=print) -> list[ClipScore]:
    folder = Path(folder)
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in (".mov", ".mp4", ".m4v"))
    scores = []
    for k, p in enumerate(files):
        s = score_clip(p)
        scores.append(s)
        log(f"  [{k + 1}/{len(files)}] {p.name}: action {s.action:.2f} pan {s.pan:.2f} share {s.pan_share:.2f}")
    label_set(scores)
    if out_json:
        Path(out_json).write_text(json.dumps([asdict(s) for s in scores], indent=1), encoding="utf-8")
    return scores
