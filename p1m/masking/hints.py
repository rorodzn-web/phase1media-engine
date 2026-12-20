"""Where to point SAM 2, and whether the cutout it makes of the head can be trusted (2026-12-20).

The person tracker's box often slices through a cap or tall hair. SAM 2 then leaves the cap out, or is only ~25 % sure
of it, and a word meant to go behind the head lands on top of the cap. No single hint is best everywhere: a taller box
fixes caps, but pulls in a Christmas tree behind the person. So a few hints are tried on the first frame, the head is
scored in each result, and the best one is used; the tracker's own box stays unless another is clearly better."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import cv2
import numpy as np

from ..util import params_key, write_json

UNSURE = (0.08, 0.75)      # probabilities in here are "undecided"
BAD_HEAD = 0.10            # undecided or missing parts bigger than this share of the head: not usable behind it
BETTER = 0.03              # another hint must beat the tracker's box by this much


def head_at(track: dict | None, t: float, w: int, h: int) -> tuple[float, float, float] | None:
    """(x, y, r) of the head in pixels of a w x h picture at source time t."""
    from ..analysis.tracking import subject_at
    s = subject_at(track, t) if track else None
    f = (s or {}).get("face")
    return (f["x"] * w, f["y"] * h, f["r"] * w) if f and f["r"] * w >= 12 else None


def _window(head, shape) -> tuple[slice, slice]:
    """Head and hat: where a word behind the head meets the person."""
    x, y, r = head
    H, W = shape
    return (slice(max(0, int(y - 1.7 * r)), max(1, min(H, int(y + 0.2 * r)))),
            slice(max(0, int(x - 1.3 * r)), max(1, min(W, int(x + 1.3 * r)))))


def unsure_head(prob: np.ndarray, head) -> float:
    """Share of the head that is undecided over more than a soft hair edge (0 = clean)."""
    r = head[2]
    win = prob[_window(head, prob.shape)]
    u = ((win > UNSURE[0]) & (win < UNSURE[1])).astype(np.uint8)
    k = max(5, int(0.085 * r) | 1)
    u = cv2.morphologyEx(u, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    return float(u.sum() / (np.pi * r * r))


def candidates(prompt: dict, w: int, h: int, head) -> dict[str, dict]:
    """The tracker's own hint first, then variations."""
    out = {"tracker": prompt}
    if not prompt.get("box") or head is None:
        return out
    x, y, r = head[0] / w, head[1] / h, head[2] / h
    b = prompt["box"]
    tall = [b[0], round(max(0.0, b[1] - 0.22 * r - 0.02), 4), b[2], b[3]]
    face = [round(x, 4), round(y, 4), 1]
    chest = [round(x, 4), round(min(0.97, y + 1.9 * r), 4), 1]
    out["tall box + face"] = {**prompt, "box": tall, "points": [face]}
    out["tall box"] = {k: v for k, v in {**prompt, "box": tall}.items() if k != "points"}
    out["tall box + face + chest"] = {**prompt, "box": tall, "points": [face, chest]}
    out["box"] = {k: v for k, v in prompt.items() if k != "points"}
    return out


def best(probs: dict[str, np.ndarray], head) -> tuple[str, dict[str, float]]:
    """(name, cost per hint). Cost = undecided head + head parts that another hint is sure of and this one lacks."""
    wins = {k: p[_window(head, p.shape)] for k, p in probs.items()}
    x, y, r = head
    ok = {}
    for k, p in probs.items():
        yy, xx = int(min(max(y, 0), p.shape[0] - 1)), int(min(max(x, 0), p.shape[1] - 1))
        if p[yy, xx] > 0.5:
            ok[k] = unsure_head(p, head)
    if not ok:
        return next(iter(probs)), {}
    # only hints that are clean themselves may vouch for a part: a hesitant one may be holding the background
    sure = [wins[k] > 0.8 for k, v in ok.items() if v < BAD_HEAD]
    union = np.logical_or.reduce(sure) if sure else None
    cost = {k: v + (float((union & (wins[k] <= 0.5)).sum() / (np.pi * r * r)) if union is not None else 0.0)
            for k, v in ok.items()}
    top = min(cost, key=cost.get)
    first = next(iter(probs))
    if first in cost and cost[first] - cost[top] < BETTER:
        top = first
    return top, {k: round(v, 3) for k, v in cost.items()}


def _probability(pred, state, frame: int, prompt: dict, w: int, h: int) -> np.ndarray:
    import torch
    kw: dict = {}
    if prompt.get("box"):
        kw["box"] = np.array([v * s for v, s in zip(prompt["box"], (w, h, w, h))], np.float32)
    if prompt.get("points"):
        kw["points"] = np.array([[a * w, b * h] for a, b, _ in prompt["points"]], np.float32)
        kw["labels"] = np.array([int(v) for _, _, v in prompt["points"]], np.int32)
    _, _, logits = pred.add_new_points_or_box(state, frame_idx=frame, obj_id=1, **kw)
    p = torch.sigmoid(logits[0, 0].float()).cpu().numpy()
    pred.reset_state(state)
    return p


def pick(src: Path, fingerprint: str, fps: float, prompts: list[dict], track: dict | None, cache_root: Path,
         model: str, max_side: int = 1280, log=print) -> list[dict]:
    """The automatic prompts, each replaced by the hint that cuts the head out best. Remembered per footage, so a
    later render asks for the same cached mask."""
    import torch
    from .sam2_masks import _predictor, effective_model, extract_frames
    f = Path(cache_root) / "hints" / f"{params_key(fingerprint, fps, prompts, model, max_side, 'hints-v1')}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))["prompts"]
    pred = _predictor(effective_model(model, torch.cuda.is_available()))
    out, notes = [], []
    for p in prompts:
        with tempfile.TemporaryDirectory(prefix="p1m_hint_") as td:
            d = Path(td) / "f"
            _, w, h = extract_frames(src, p["t"], p["t"] + 1.5 / fps, fps, d, max_side)
            for extra in sorted(d.glob("*.jpg"))[1:]:
                extra.unlink()
            head = head_at(track, p["t"], w, h)
            opts = candidates(p, w, h, head)
            if len(opts) == 1:
                out.append(p)
                continue
            with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16,
                                                        enabled=torch.cuda.is_available()):
                state = pred.init_state(str(d), offload_video_to_cpu=True)
                name, cost = best({k: _probability(pred, state, 0, v, w, h) for k, v in opts.items()}, head)
        out.append(opts[name])
        notes.append({"t": p["t"], "hint": name, "cost": cost})
        if name != "tracker":
            log(f"  [mask] {p['t']:.2f}s: the person box cuts into the head, using '{name}'")
    write_json(f, {"prompts": out, "notes": notes})
    return out


def check_head(seq, track: dict | None) -> list[list[float]]:
    """Per frame of a mask sequence: drop a close-up that lost part of the head, then list the source ranges (3+
    frames) where the head is still undecided. The dropped frames are in `seq.dropped`; nothing on disk changes."""
    m = seq.meta
    w, h, fps, t0 = m["width"], m["height"], m["fps"], m["t0"]
    seq.dropped, bad = [], []
    for i in range(m["frames"]):
        head = head_at(track, t0 + i / fps, w, h)
        if head is None:
            continue
        main = seq.frame(i)
        cost = unsure_head(main, head)
        close = seq.head.at(i) if seq.head is not None else None
        if close is not None:
            pm, (x0, y0, x1, y1) = close
            a, b, c, d = int(round(x0 * w)), int(round(y0 * h)), int(round(x1 * w)), int(round(y1 * h))
            full = main.copy()
            full[b:d, a:c] = cv2.resize(pm, (c - a, d - b), interpolation=cv2.INTER_AREA)
            win = _window(head, main.shape)
            lost = float(((main[win] > 0.8) & (full[win] < 0.5)).sum() / (np.pi * head[2] ** 2))
            # a close-up that says "not the person" where the main mask was undecided settles nothing (it is prompted
            # from the main mask, so it repeats the same mistake with more confidence)
            open_ = (main > UNSURE[0]) & (main < UNSURE[1]) & (full < 0.5)
            c2 = unsure_head(np.where(open_, main, full), head)
            if lost > 0.05 or c2 > cost + BETTER:
                seq.dropped.append(i)
                seq.head.meta["frames"].pop(str(i), None)
            else:
                cost = c2
        if cost > BAD_HEAD:
            bad.append(i)
    out, run = [], []
    for i in bad + [None]:
        if run and (i is None or i > run[-1] + 2):
            if len(run) >= 3:
                out.append([round(t0 + run[0] / fps, 3), round(t0 + (run[-1] + 1) / fps, 3)])
            run = []
        if i is not None:
            run.append(i)
    return out
