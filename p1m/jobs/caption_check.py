"""The caption check every client edit passes before the final render and before delivery (2026-12-19, after three
test reels went out with a misheard word, small chest words, a clipped word and two captions on top of each other).

Looks at what is drawn, so it covers every style and every hand-made change. A finding blocks `p1m job render` and
`p1m job deliver` until it is fixed, or accepted with a reason when the style wants it that way."""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..graphics.effects import _text_w
from ..timeline.schema import Timeline

BIG = re.compile(r"^(sandwich:|big word|hero:|kinetic big word)")
# The custom captions only: Gold Page ("hero:") keeps the owner-approved moves, which may brush the frame edge.
CUSTOM = re.compile(r"^(sandwich:|big word|kinetic big word)")


def _boxes(tl: Timeline) -> list[dict]:
    """Every simple text element at rest: one style per element, upright, not riding a track."""
    k = tl.output.width / tl.output.height
    out = []
    for g in tl.graphics:
        if g.type != "text" or g.track or g.rotation or g.quad or g.keyframes:
            continue
        spans = (g.props or {}).get("spans") or []
        if not spans or any("\n" in s.get("text", "") for s in spans):
            continue
        text = " ".join(s.get("text", "") for s in spans)
        size = max(float(s.get("size") or 0) for s in spans)
        if not text.strip() or size <= 0:
            continue
        w = sum(_text_w(s.get("text", ""), s.get("font", "Poppins"), int(s.get("weight") or 700),
                        float(s.get("size") or size)) for s in spans) * g.scale
        align = (g.props or {}).get("align", "center")
        if align != "center" or tuple(g.anchor) != (0.5, 0.5):
            continue
        from ..recipes.kit import cap_metrics
        big = max(spans, key=lambda s: float(s.get("size") or 0))
        cap, shift = cap_metrics(big.get("font", "Poppins"), int(big.get("weight") or 700))
        h, y = size * cap * k * g.scale, g.y + shift * size * k * g.scale         # the letters as drawn
        out.append({"g": g, "text": text, "size": size * g.scale, "w": w, "x0": g.x - w / 2, "x1": g.x + w / 2,
                    "y0": y - h / 2, "y1": y + h / 2, "cap": size * cap * g.scale, "front": g.layer != "behind_subject"})
    return out


def check_captions(tl: Timeline, transcripts: dict[str, dict] | None = None) -> list[dict]:
    """[{"key", "t", "what"}]: what a viewer would notice. `key` stays the same while the problem does."""
    out: list[dict] = []

    def add(kind: str, t: float, key: str, what: str) -> None:
        out.append({"key": f"{kind}:{key}", "t": round(t, 2), "what": what})

    shown = any(g.type == "text" for g in tl.graphics) or (tl.captions.enabled and any(i.burn_in for i in
                                                                                       tl.captions.items))
    for sid, tr in sorted((transcripts or {}).items()) if shown else ():          # no words on screen: nothing to settle
        for r in tr.get("review") or []:
            used = any(c.source == sid and c.src_in < r["end"] and c.src_out > r["start"] for c in tl.clips)
            if r["status"] == "open" and used:
                alt = f", the second listen heard '{r['alt']}'" if r.get("alt") is not None else ""
                add("word", r["start"], f"{sid}@{r['start']}",
                    f"doubtful word '{r['heard']}' at {r['start']:.2f}s of the clip{alt}: settle it with `p1m words`")

    for g in tl.graphics:                                  # Every Word: its tucked, overlapping words are the style
        ew = (g.props or {}).get("everyword") if g.type == "text" else None
        if ew:
            from ..graphics.everyword import ink, slide_at
            w = ew.get("fit") or ink(ew["text"], int(ew.get("weight") or 800), float(ew.get("tracking", -0.07)))[1] * ew["size"]
            h = 0.7 * ew["size"] * tl.output.width / tl.output.height
            if g.x - w / 2 < -0.005 or g.x + w / 2 > 1.005 or g.y - h / 2 < -0.005 or g.y + h / 2 > 1.005:
                add("clipped", g.start, f"{ew['text']}@{g.start}", f"'{ew['text']}' runs past the edge of the frame")
            elif ew.get("from") in ("left", "right") and not ew.get("quick"):          # still cut by the edge when it can be read (0.2 s in)
                d = slide_at(0.2, g.end - g.start, ew.get("dist") or 0.28)
                if (d - (g.x - w / 2) if ew["from"] == "left" else g.x + w / 2 + d - 1) > 0.012:
                    add("clipped", g.start, f"{ew['text']}@{g.start}:comes in",
                        f"'{ew['text']}' is cut off by the frame edge while it comes in: move it away from the edge, or "
                        "give it a smaller `dist`")
            if g.end - g.start < (0.15 if ew.get("quick") else 0.3):       # quick: Glass showing one word at a time
                add("short", g.start, f"{ew['text']}@{g.start}", f"'{ew['text']}' is on screen for only {g.end - g.start:.2f}s")
    boxes = _boxes(tl)
    for b in boxes:
        g = b["g"]
        if b["x0"] < -0.005 or b["x1"] > 1.005 or b["y0"] < -0.005 or b["y1"] > 1.005:
            add("clipped", g.start, f"{b['text']}@{g.start}", f"'{b['text']}' runs past the edge of the frame")
        elif CUSTOM.match(g.reason or ""):
            from ..recipes.kit import _half_out
            for side, m in (("comes in", g.enter), ("leaves", g.exit)):
                if m and m.duration > 0 and m.preset in ("zoom_through", "stretch", "slide_left", "slide_right") and \
                        _half_out({"preset": m.preset, "distance": m.distance}, g.x, b["w"],
                                  tl.output.height / tl.output.width) > 0.10:
                    add("clipped", g.start, f"{b['text']}@{g.start}:{side}",
                        f"'{b['text']}' is cut off by the frame edge while it {side} ({m.preset}): use rise or drop")
    small = [b["cap"] for b in boxes if not BIG.match(b["g"].reason or "")]
    run = sorted(small)[len(small) // 2] if small else 0.0
    for b in boxes:
        if b["front"] and BIG.match(b["g"].reason or "") and b["w"] < 0.6 and b["cap"] < max(1.5 * run, 0.1):
            add("small", b["g"].start, f"{b['text']}@{b['g'].start}",
                f"big word '{b['text']}' is only {b['cap'] / run if run else 0:.1f}x the running captions: make it "
                "bigger, or put it behind the head")
    front = sorted((b for b in boxes if b["front"]), key=lambda b: b["g"].start)
    for i, a in enumerate(front):
        for b in front[i + 1:]:
            if b["g"].start >= a["g"].end:
                break
            t0, t1 = b["g"].start, min(a["g"].end, b["g"].end)
            if t1 - t0 < 0.08 or a["text"] == b["text"]:
                continue
            ox = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
            oy = min(a["y1"], b["y1"]) - max(a["y0"], b["y0"])
            if ox > 0.005 and oy > 0.002:
                add("overlap", t0, f"{a['text']}+{b['text']}@{t0}",
                    f"'{a['text']}' and '{b['text']}' sit on top of each other ({t0:.2f}-{t1:.2f}s)")
            elif oy > 0.5 * min(a["y1"] - a["y0"], b["y1"] - b["y0"]) and -0.02 < ox <= 0.005 and \
                    max(a["size"], b["size"]) > 1.3 * min(a["size"], b["size"]):
                add("overlap", t0, f"{a['text']}+{b['text']}@{t0}",
                    f"'{a['text']}' and '{b['text']}' run into each other on one line ({t0:.2f}-{t1:.2f}s)")
    for a in (b for b in boxes if not b["front"]):         # front words on top of a word behind the head (2026-12-20)
        for b in front:
            t0, t1 = max(a["g"].start, b["g"].start), min(a["g"].end, b["g"].end)
            ox = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
            oy = min(a["y1"], b["y1"]) - max(a["y0"], b["y0"])
            if t1 - t0 > 0.15 and a["text"] != b["text"] and ox > 0.005 and oy > 0.002:
                add("overlap", t0, f"{a['text']}+{b['text']}@{t0}",
                    f"'{b['text']}' is drawn over the big word '{a['text']}' behind the head ({t0:.2f}-{t1:.2f}s): make "
                    "the big word smaller or move one of them")
    return sorted(out, key=lambda p: p["t"])


def check_cutouts(tl: Timeline, masks: list[dict]) -> list[dict]:
    """Words behind the head while the render's cutout was unsure about the head or hat (`unsure_head` in the render
    report): the word then lands on top of the cap instead of behind it."""
    out = []
    for g in tl.graphics:
        if g.layer != "behind_subject":
            continue
        spans = (g.props or {}).get("spans") or []
        text = " ".join(s.get("text", "") for s in spans).strip() or (g.props or {}).get("text") or g.id
        hit = 0.0
        for c, cs in zip(tl.clips, tl.clip_starts()):
            for m in masks:
                for a, b in (m.get("unsure_head") or []) if m["source"] == c.source else []:
                    lo, hi = max(a, c.src_in), min(b, c.src_out)
                    if hi > lo:
                        hit += max(0.0, min(g.end, cs + c.tau_at(hi)) - max(g.start, cs + c.tau_at(lo)))
        if hit >= 0.1:
            out.append({"key": f"cutout:{text}@{g.start}", "t": round(g.start, 2), "what":
                        f"'{text}' goes behind the head, but the cutout is unsure about the head or hat for {hit:.1f}s: "
                        "look at the frames, then move the word in front (above the head or on the chest) or correct "
                        "the mask with `masks[].prompts`"})
    return out


def check_hidden(tl: Timeline, hidden: list[dict]) -> list[dict]:
    """Every Word captions the render found behind the person (`hidden_words` in the render report)."""
    ids = {g.id for g in tl.graphics}
    return [{"key": f"hidden:{h['text']}@{h['t']}", "t": h["t"], "what":
             f"'{h['text']}' is hidden behind the person (up to {h['share']:.0%} of it, for {h['seconds']:.1f}s): move it up "
             "or beside the head, or put it in front where it doesn't cover the face"} for h in hidden if h["id"] in ids]


def check_music(tl: Timeline) -> list[dict]:
    """Every Word keeps the music at one level (owner, 2026-12-27: no music going up and down around the words)."""
    if not any("everyword" in (g.props or {}) for g in tl.graphics):
        return []
    return [{"key": f"music:{m.id}", "t": round(m.start, 2), "what":
             f"the music '{m.id}' goes down under the voice and comes back up: keep it at one level with `p1m timeline "
             f"apply <project> update_music '{{\"music_id\":\"{m.id}\",\"steady\":true}}'`"}
            for m in tl.audio.music if m.duck.enabled and m.duck.depth_db > 0 and not m.muted]


def _last_render(proj, version: int) -> dict:
    """What the newest render of this timeline version found ({} when it has not been rendered yet)."""
    from ..util import read_json
    files = [f for d in ("previews", "exports") for f in Path(proj.dir(d)).glob("*.render.json")]
    for f in sorted(files, key=lambda p: p.stat().st_mtime, reverse=True):
        r = read_json(f)
        if r.get("timeline_version") == version:
            return r.get("composite") or {}
    return {}


def _accepted_file(project_id: str) -> Path:
    from . import job_dir
    return job_dir(project_id) / "captions_accepted.json"


def open_problems(project_id: str) -> list[dict]:
    """The job's caption problems that are neither fixed nor accepted."""
    from ..project import Project
    from ..timeline.store import TimelineStore
    from ..util import read_json
    from . import load_job
    proj = Project.open(load_job(project_id).slug)
    trs = {sid: read_json(p) for sid in proj.meta["sources"]
           if (p := proj.dir("transcripts") / f"{sid}.json").exists()}
    f = _accepted_file(project_id)
    ok = set(json.loads(f.read_text(encoding="utf-8"))) if f.exists() else set()
    tl = TimelineStore(proj).load()
    seen = _last_render(proj, tl.version)
    probs = (check_captions(tl, trs) + check_cutouts(tl, seen.get("masks") or []) +
             check_hidden(tl, seen.get("hidden_words") or []) + check_music(tl))
    return [p for p in sorted(probs, key=lambda p: p["t"]) if p["key"] not in ok]


def accept(project_id: str, reason: str) -> list[dict]:
    """Accept every problem open right now, with the reason. Later changes are checked again."""
    probs = open_problems(project_id)
    f = _accepted_file(project_id)
    cur = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    cur.update({p["key"]: reason for p in probs})
    f.write_text(json.dumps(cur, indent=1), encoding="utf-8")
    return probs
