"""P5 acceptance: does `p1m analyze-ref` reproduce the values measured BY HAND for known references?

Ground truth = the hex colours / gradient endpoints / timings in the hand-written findings
(.claude/skills/premium-reel/references/videos/V5119.md, V14457.md). Colour match = CIE76 delta E <= 10 against
the event fill or, for gradients, both endpoints (best orientation). Run after:
    p1m analyze-ref ../References/Video-5119.mp4  --out ../References/_analysis/V5119/auto
    p1m analyze-ref ../References/Video-14457.mp4 --out ../References/_analysis/V14457/auto
    python scripts/validate_analyze_ref.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from p1m.analysis.reference import delta_e, norm_text  # noqa: E402

REF = Path(__file__).resolve().parents[2] / "References" / "_analysis"
GT = {
    "V5119": {"colours": {
        "you're": ["#F48847", "#F3A118"], "stop": "#EE2620", "why": "#FDFDFD",
        "videographer": ["#47BEF6", "#31D2F5"], "instagram": ["#F5D027", "#F3A131"],
        "clients": ["#EE8F14", "#E05A28"], "real": "#4A99F8", "aoc": ["#3A9CF6", "#6C9DF8"],
        "realtor": ["#57AEF8", "#5DF6FA"], "focus": ["#3EB5F8", "#46A9F7"], "opportunity": ["#2DFFF9", "#5AFFFC"],
        "camera": ["#EE8748", "#F1854C"]},
        "timing": {"videographer": (0.17, 2.5), "why": (7.5, 10.6)},
        # hand notes (V5119.md section 5): default hero entrance = ~115 % + heavy blur -> sharp in 2-3 frames;
        # "if you want to learn" floats up and fades
        "motion": [("you're", 0.0, "enter", "blur_scale_down_in"), ("want", 25.0, "exit", "drift_up_out"),
                   ("camera", 5.5, "enter", "slide_from_left"), ("realtor", 8.25, "enter", "slide_from_left"),
                   ("who", 17.0, "exit", "explode_out"),
                   # checked frame by frame during the P5b motion work (regression checks, NOT blind)
                   ("realtor", 22.75, "enter", "slide_from_left"), ("realtor", 22.75, "exit", "slide_out_right"),
                   ("most", 11.0, "exit", "shrink_out"), ("business", 10.0, "enter", "slide_from_left"),
                   ("videographers", 11.0, "enter", "blur_scale_down_in")]},
    "V14457": {"colours": {
        "cannot": "#5F87F9", "release": "#F467FA", "city": "#F6AC08", "captions": "#F48F08", "most": "#F06706",
        "don't": "#9180F8", "waitlist": "#F151F8", "secrets": "#F47BFA", "bounce": "#F6BA09",
        "course": "#F38C0B"}, "timing": {},
        # checked frame by frame during the P5b motion work (regression checks, NOT blind); the two cuts are
        # running-caption words swapped in place ("color" -> "grading.", "I'm" -> "tired")
        "motion": [("city", 3.0, "enter", "slide_from_left"), ("cannot", 0.4, "enter", "rise_from_below"),
                   ("grading", 17.3, "enter", "cut"), ("tired", 26.7, "enter", "cut")]},
}
TOL = 10.0


def _matches(word: str, ev: dict) -> bool:
    """Word match on the snapped text OR the raw OCR reading; plural / tense variants count (shared prefix of
    >= 5 letters covering all but the last 2 letters of the shorter word)."""
    w = norm_text(word)
    for tok in (ev["text"] + " " + ev.get("ocr_text", "")).split():
        t = norm_text(tok)
        if t == w:
            return True
        n = min(len(t), len(w))
        common = next((i for i in range(n) if t[i] != w[i]), n)
        if common >= 5 and common >= n - 2:
            return True
    return False


def score_event(ev: dict, gt) -> float:
    c = ev.get("colour") or {}
    cands = [x for x in (c.get("fill"),) if x]
    grads = [g[:2] for g in (c.get("gradient_lr"), c.get("gradient_tb")) if g]
    if isinstance(gt, str):
        pts = cands + [p for g in grads for p in g]
        return min((delta_e(gt, p) for p in pts), default=99.0)
    best = 99.0
    for g in grads:      # gradient vs gradient: both endpoints, best orientation
        best = min(best, max(delta_e(gt[0], g[0]), delta_e(gt[1], g[1])),
                   max(delta_e(gt[0], g[1]), delta_e(gt[1], g[0])))
    for f in cands:      # a flat measured fill should sit between the endpoints
        best = min(best, min(delta_e(gt[0], f), delta_e(gt[1], f)) + 2.0)
    return best


def main() -> int:
    total = passed = 0
    for vid, gt in GT.items():
        p = REF / vid / "auto" / "style.json"
        if not p.exists():
            print(f"{vid}: no auto analysis at {p}")
            return 2
        s = json.loads(p.read_text(encoding="utf-8"))
        evs = s["text_events"]
        print(f"\n{vid} ({len(evs)} events)")
        for word, col in gt["colours"].items():
            hits = [e for e in evs if _matches(word, e)]
            de = min((score_event(e, col) for e in hits), default=None)
            ok = de is not None and de <= TOL
            total += 1
            passed += ok
            print(f"  {'PASS' if ok else 'FAIL'} colour {word:13s} {str(col):26s} "
                  f"{'not found' if de is None else f'dE {de:5.1f}'} ({len(hits)} events)")
        for word, (a, b) in gt["timing"].items():
            hits = [e for e in evs if _matches(word, e)]
            best = min(hits, key=lambda e: abs(e["start"] - a) + abs(e["end"] - b)) if hits else None
            ok = best is not None and abs(best["start"] - a) <= 0.35 and abs(best["end"] - b) <= 0.35
            total += 1
            passed += ok
            print(f"  {'PASS' if ok else 'FAIL'} timing {word:13s} hand {a:.2f}-{b:.2f}s  auto "
                  f"{'-' if not best else f'{best[chr(115) + chr(116) + chr(97) + chr(114) + chr(116)]:.2f}-{best[chr(101) + chr(110) + chr(100)]:.2f}s'}")
    for vid, gt in GT.items():
        evs = json.loads((REF / vid / "auto" / "style.json").read_text(encoding="utf-8"))["text_events"]
        for word, near_t, phase, kind in gt.get("motion", []):
            hits = [e for e in evs if _matches(word, e) and abs(e["start"] - near_t) < 1.0 and phase in e]
            got = hits[0][phase]["kind"] if hits else None
            ok = got == kind
            total += 1
            passed += ok
            print(f"  {'PASS' if ok else 'FAIL'} motion {vid} {word} {phase}: hand {kind}, auto {got}")
    print(f"\n{passed}/{total} hand-measured values reproduced (colour dE <= {TOL}, timing +-0.35 s, motion kind)")
    return 0 if passed / max(1, total) >= 0.8 else 1


if __name__ == "__main__":
    raise SystemExit(main())
