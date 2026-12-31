"""Short test videos with the real styles, from a private clip, on the computer that has to pass. Finds what a version number
can't: wrong colours, late captions, a missing cutout, a wrong size or a silent video. No Claude, no client footage."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

SECONDS = 7.0
EARLY_ROOM = 0.1
BRAND = ["#E0263A", "#1FA95B"]            # colours no preset uses: seeing them proves the brand's own were taken
CASES = {
    "standard": {"style": "talking_head", "captions": "behind_subject", "effects": ["subtle_zoom"], "intensity": "balanced"},
    "every_word": {"style": "talking_head", "captions": "custom", "effects": ["subtle_zoom"], "intensity": "balanced",
                   "caption_options": {"look": "gold_page", "placement": "every_word", "brand_colors": BRAND}},
    "glass": {"style": "talking_head", "captions": "custom", "effects": ["subtle_zoom"], "intensity": "balanced",
              "caption_options": {"look": "gold_page", "placement": "glass", "brand_colors": BRAND}},
    "brand_colour": {"style": "talking_head", "captions": "custom", "effects": [], "intensity": "light",
                     "caption_options": {"look": "gold_page", "placement": "above_head", "words": 3,
                                         "custom_color": {"solid": BRAND[1]}}},
}


def _near(frame, colour: str, tol: float = 22.0) -> int:
    """Pixels whose hue is the colour's (Every Word recolours the picture, so lightness may differ)."""
    import cv2
    import numpy as np
    rgb = np.uint8([[[int(colour[i:i + 2], 16) for i in (5, 3, 1)]]])
    want = int(cv2.cvtColor(rgb, cv2.COLOR_BGR2HSV)[0, 0, 0])
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    d = np.abs(hsv[..., 0].astype(int) - want)
    return int(((np.minimum(d, 180 - d) < tol / 2) & (hsv[..., 1] > 130) & (hsv[..., 2] > 70)).sum())


def _probe(f: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate:"
                        "format=duration", "-of", "json", str(f)], capture_output=True, text=True)
    return json.loads(r.stdout or "{}")


def _loudness(f: Path) -> float:
    import re
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(f), "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1]) if m else -99.0


def check_video(f: Path, tl, words: list[dict], report: dict, selection: dict, out: Path) -> list[str]:
    """What is wrong with a finished test video ([] = good)."""
    import cv2
    from ..recipes import everyword, glass
    from ..jobs.caption_check import check_captions, check_cutouts, check_hidden, check_music
    bad: list[str] = []
    info = _probe(f)
    v = next((s for s in info.get("streams", []) if s["codec_type"] == "video"), {})
    if (v.get("width"), v.get("height"), v.get("codec_name")) != (1080, 1920, "h264"):
        bad.append(f"format is {v.get('codec_name')} {v.get('width')}x{v.get('height')}, not h264 1080x1920")
    if abs(float(info.get("format", {}).get("duration", 0)) - tl.duration) > 0.15:
        bad.append("the video is not as long as its timeline")
    lufs = _loudness(f)
    if not -18 <= lufs <= -10:
        bad.append(f"loudness is {lufs} LUFS")
    comp = report.get("composite") or {}
    probs = [*check_captions(tl, None), *check_cutouts(tl, comp.get("masks") or []),
             *check_hidden(tl, comp.get("hidden_words") or []), *check_music(tl)]
    bad += [f"{p['t']:.2f}s {p['what']}" for p in probs]
    texts = [g for g in tl.graphics if g.type == "text"]
    shown = [(g.start, " ".join(s.get("text", "") for s in (g.props or {}).get("spans") or []) or
              ((g.props or {}).get("everyword") or {}).get("text", "")) for g in texts]
    shown += [(i.start, " ".join(w.text for w in i.words)) for i in tl.captions.items if i.burn_in] if tl.captions.enabled else []
    norm = lambda s: "".join(c for c in s.lower() if c.isalnum())      # noqa: E731
    # Every spoken word is on screen when it is said: Every Word lets it in up to LEAD early, other captions share a page.
    ew = (selection.get("caption_options") or {}).get("placement") in ("every_word", "glass")
    early, after = (max(everyword.LEAD, glass.TOGETHER) + EARLY_ROOM, 0.35) if ew else (1.2, 1.2)
    late = []
    for w in words:
        k = norm(w["text"])
        if k and not any(k in norm(s) and -early <= t - w["start"] <= after for t, s in shown):
            late.append(w["text"])
    if len(late) > 0.1 * len(words):
        bad.append(f"{len(late)} of {len(words)} words are missing or off their time: {', '.join(late[:6])}")
    if any(g.layer == "behind_subject" for g in texts) and not comp.get("masks"):
        bad.append("words belong behind the head, but no cutout was made")
    opts = selection.get("caption_options") or {}
    want = opts.get("brand_colors") or ([opts["custom_color"]["solid"]] if opts.get("custom_color") else [])
    cap, best = cv2.VideoCapture(str(f)), {c: 0 for c in want}
    fps, n, frames = cap.get(cv2.CAP_PROP_FPS) or 30, 0, []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if n % max(1, round(fps / 4)) == 0:
            for c in want:
                best[c] = max(best[c], _near(fr, c))
            frames.append(cv2.resize(fr, (216, 384)))
        n += 1
    cap.release()
    bad += [f"the brand colour {c} is nowhere in the video" for c, px in best.items() if px < 4000]
    rows = [cv2.hconcat(frames[i:i + 7]) for i in range(0, len(frames) - 6, 7)]
    if rows:
        cv2.imwrite(str(out), cv2.vconcat(rows))
    return bad


def run(clip: Path, out: Path, only: list[str], root: Path) -> int:
    from ..cli import _transcripts
    from ..project import Project
    from ..recipes import make_plan
    from ..recipes.context import load_ctx
    from ..timeline.batch import apply_batch
    from ..timeline.store import TimelineStore
    from ..util import read_json
    from . import core
    out.mkdir(parents=True, exist_ok=True)
    exe = [sys.executable, "-m", "p1m.cli"]

    def p1m(*a: str) -> str:
        r = subprocess.run([*exe, *a], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode:
            raise RuntimeError(f"p1m {a[0]}: {core.why(r.stderr or r.stdout)}")
        return r.stdout

    t0 = time.time()
    rep = core.check(root)
    result: dict = {"sha": rep["sha"], "runner": rep["runner"], "check_ok": rep["ok"], "problems": rep["problems"], "cases": {}}
    slug = f"release-smoke-{rep['sha'][:7]}"
    proj_dir = Project.create(slug).root
    short = out / "clip.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(clip), "-t", str(SECONDS), "-c:v", "libx264", "-crf", "16", "-c:a",
                    "aac", str(short)], check=True)
    p1m("ingest", slug, str(short), "--copy")
    p1m("transcribe", slug)
    p1m("analyze", slug)
    p1m("plan", slug)
    st = TimelineStore(Project.open(slug))
    base = st.load().version
    for name in only or CASES:
        sel, t = CASES[name], time.time()
        try:
            proj = Project.open(slug)
            ctx = load_ctx(slug, base)
            plan = make_plan(proj, sel, version=base)
            tl, _ = apply_batch(st.load(base), _transcripts(proj), plan)
            tl = st.save(tl, f"smoke: {name}")
            f = out / f"{name}.mp4"
            p1m("render", slug, "--final", "--version", str(tl.version), "--out", str(f))
            bad = check_video(f, tl, ctx.words, read_json(f.with_suffix(".render.json")), sel, out / f"{name}.jpg")
            result["cases"][name] = {"ok": not bad, "problems": bad, "seconds": round(time.time() - t), "sha256": core.file_sha(f),
                                     "block": core.block_for(sel, core.load_manifest(root), rep["sha"])["options"]}
        except Exception as e:  # noqa: BLE001 - a broken style is a result, not a crash
            result["cases"][name] = {"ok": False, "problems": [f"{type(e).__name__}: {e}"[:600]], "seconds": round(time.time() - t)}
        print(f"  {name}: {'ok' if result['cases'][name]['ok'] else 'FAILED'} ({result['cases'][name]['seconds']} s) "
              + "; ".join(result["cases"][name]["problems"]), flush=True)
    result.update(ok=rep["ok"] and all(c["ok"] for c in result["cases"].values()), seconds=round(time.time() - t0))
    (out / "smoke.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    shutil.rmtree(proj_dir, ignore_errors=True)
    print(f"  {'passed' if result['ok'] else 'NOT passed'} in {result['seconds']} s")
    return 0 if result["ok"] else 1
