"""Where the person really is, before anything is rendered (2026-12-29).

Caption layouts used to guess the head from the tracker: a box and a face circle. The box slices through caps and tall
hair, so small words the layout thought were free ended up behind them. Here SAM 2 cuts the person out of a few still
frames (4 a second) while the captions are being placed. Small, cached per footage, and only on a graphics card: a
CPU host keeps the tracker's estimate, and the render's own check (`hidden_words`) still finds what went wrong."""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import numpy as np

from ..util import params_key, require_tool

FPS = 4.0              # stills a second
SIDE = 640             # long side of the stills
WIDTH = 180            # width of the kept outline
VERSION = "outline-v1"


def outlines(src: Path, times: list[float], track: dict, cache_dir: Path, model: str = "large", log=print
             ) -> dict[int, np.ndarray]:
    """{k: person mask (bool, WIDTH wide, the whole source picture)} for source time k / FPS near each asked time."""
    from ..util import fingerprint
    want = sorted({max(0, round(t * FPS)) for t in times})
    f = Path(cache_dir) / f"{params_key(fingerprint(src), model, FPS, SIDE, WIDTH, VERSION)}.npz"
    have: dict[int, np.ndarray] = {}
    if f.exists():
        with np.load(f) as z:
            have = {int(k): z[k] for k in z.files}
    todo = [k for k in want if k not in have]
    if todo:
        new = _cut(Path(src), todo, track, model)
        if new:
            log(f"  [outline] person outline on {len(new)} still frame(s)")
            have.update(new)
            f.parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(f, **{str(k): v for k, v in have.items()})
    return {k: have[k] for k in want if k in have}


def _cut(src: Path, ks: list[int], track: dict, model: str) -> dict[int, np.ndarray]:
    import cv2
    import torch
    if not torch.cuda.is_available():
        return {}
    from ..analysis.tracking import subject_at
    from .hints import _probability, best, candidates, head_at
    from .sam2_masks import _predictor
    out: dict[int, np.ndarray] = {}
    with tempfile.TemporaryDirectory(prefix="p1m_outline_") as td:
        d = Path(td)
        a, b = ks[0], ks[-1]
        subprocess.run([require_tool("ffmpeg"), "-v", "error", "-ss", f"{a / FPS:.3f}", "-i", str(src), "-t",
                        f"{(b - a + 1) / FPS:.3f}", "-vf",
                        f"fps={FPS}:round=near,scale='if(gt(iw,ih),{SIDE},-2)':'if(gt(iw,ih),-2,{SIDE})'", "-q:v", "2",
                        "-start_number", "0", str(d / "a%05d.jpg")], capture_output=True)      # past the end: no stills, no error
        kept = []
        for i, p in enumerate(sorted(d.glob("a*.jpg"))):
            if a + i in ks:
                p.rename(d / f"{len(kept):05d}.jpg")
                kept.append(a + i)
            else:
                p.unlink()
        if not kept:
            return out
        h, w = cv2.imread(str(d / "00000.jpg")).shape[:2]
        pred = _predictor(model)
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
            state = pred.init_state(str(d), offload_video_to_cpu=True)
            for i, k in enumerate(kept):
                s = subject_at(track, k / FPS)
                if not (s and s.get("person")):
                    continue
                prompt: dict = {"t": k / FPS, "box": [float(v) for v in s["person"]]}
                if s.get("face"):
                    prompt["points"] = [[float(s["face"]["x"]), float(s["face"]["y"]), 1]]
                head = head_at(track, k / FPS, w, h)
                probs = {n: _probability(pred, state, i, c, w, h) for n, c in candidates(prompt, w, h, head).items()}
                p = probs[best(probs, head)[0]] if head else next(iter(probs.values()))
                out[k] = cv2.resize(p, (WIDTH, round(WIDTH * h / w)), interpolation=cv2.INTER_AREA) > 0.5
    return out
