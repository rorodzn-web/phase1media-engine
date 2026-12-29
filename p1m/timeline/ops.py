"""Targeted timeline edit operations. Each returns a NEW validated Timeline and touches only what it must,
so natural-language revisions ("remove the sound effect at 00:08") map to small, reviewable diffs."""
from __future__ import annotations

import re
from typing import Any, Iterable

from ..captions.build import display_text, rebuild_captions, words_on_timeline
from ..util import P1MError
from .schema import CameraMove, Clip, SfxEvent, Timeline


def _copy(tl: Timeline) -> dict:
    return tl.model_dump()


def _uid(prefix: str, existing: Iterable[str]) -> str:
    nums = [int(m.group(1)) for e in existing if (m := re.fullmatch(re.escape(prefix) + r"(\d+)", e))]
    return f"{prefix}{(max(nums) + 1 if nums else 1):03d}"


# ------------------------------------------------------------------ time mapping
def timeline_to_source(tl: Timeline, t: float) -> tuple[str, str, float]:
    """(clip_id, source_id, source_time) for a timeline time."""
    for c, s in zip(tl.clips, tl.clip_starts()):
        if s <= t < s + c.duration or c is tl.clips[-1]:
            return c.id, c.source, c.src_at(t - s)  # speed-aware (P4)
    raise P1MError("empty timeline")


def source_to_timeline(tl: Timeline, source: str, src_t: float, snap: bool = True) -> float | None:
    """Timeline time where `src_t` of `source` plays. If that moment was cut and snap=True, returns the
    closest kept moment of the same source."""
    best, best_d = None, float("inf")
    for c, s in zip(tl.clips, tl.clip_starts()):
        if c.source != source:
            continue
        if c.src_in <= src_t <= c.src_out:
            return s + c.tau_at(src_t)
        if snap:
            for edge_src, edge_tl in ((c.src_in, s), (c.src_out, s + c.duration)):
                d = abs(src_t - edge_src)
                if d < best_d:
                    best, best_d = edge_tl, d
    return best


def remap_events(old: Timeline, new_data: dict) -> dict:
    """After re-cutting, move timeline-anchored events so they stay on the same source moment."""
    new_tl = Timeline.model_validate({**new_data, "camera": [], "captions": {**new_data["captions"], "items": []},
                                      "audio": {**new_data["audio"], "sfx": []}, "graphics": []})

    def m(t: float) -> float:
        _, src, st = timeline_to_source(old, t)
        nt = source_to_timeline(new_tl, src, st)
        return round(nt if nt is not None else t, 3)

    total = new_tl.duration
    # graphics keep their timeline times; a shorter edit trims (or drops) the ones that now run past the end
    gs = []
    for g in new_data.get("graphics", []):
        if g["start"] >= total - 0.05:
            continue
        gs.append({**g, "end": round(min(g["end"], total), 3)})
    new_data["graphics"] = gs
    cams = []
    for c in new_data["camera"]:
        s, e = m(c["start"]), round(m(max(c["end"] - 1e-3, c["start"])) + 1e-3, 3)
        if e - s > 0.05:
            cams.append({**c, "start": s, "end": min(e, total)})
    # drop overlaps produced by compression
    cams.sort(key=lambda c: c["start"])
    kept: list[dict] = []
    for c in cams:
        if not kept or c["start"] >= kept[-1]["end"]:
            kept.append(c)
    new_data["camera"] = kept
    new_data["audio"]["sfx"] = [{**s, "at": m(s["at"])} for s in new_data["audio"]["sfx"]]

    def exact(t: float) -> float | None:
        _, src, st = timeline_to_source(old, t)
        return source_to_timeline(new_tl, src, st, snap=False)

    mapped = []
    for it in old.captions.items:
        words = []
        for w in it.words:
            ws = exact(w.start)
            if ws is None:
                continue  # the word was cut out of the edit
            we = exact(max(w.end - 1e-3, w.start)) or ws + (w.end - w.start)
            words.append({**w.model_dump(), "start": round(ws, 3), "end": round(max(we, ws + 0.04), 3)})
        # words that no longer play together (a cut through the caption, then a reorder) become separate captions:
        # a new run starts when a word goes backwards or more than 1 s after the previous one
        runs: list[list[dict]] = []
        for w in words:
            if runs and (w["start"] < runs[-1][-1]["end"] - 0.01 or w["start"] - runs[-1][-1]["end"] > 1.0):
                runs.append([w])
            elif runs:
                runs[-1].append(w)
            else:
                runs.append([w])
        for k, run in enumerate(runs):
            s = run[0]["start"]
            e = min(max(run[-1]["end"] + 0.2, s + 0.3), total)
            mapped.append({**it.model_dump(), "id": it.id if k == 0 else f"{it.id}_{k + 1}",
                           "start": s, "end": round(e, 3), "words": run})
    # a reorder (move_clip) can change the captions' order: sort before trimming overlaps, or a caption that now
    # comes earlier would cut the previous one down to nothing
    items = []
    for item in sorted(mapped, key=lambda i: i["start"]):
        if items and item["start"] < items[-1]["end"]:
            items[-1]["end"] = item["start"]
        items.append(item)
    new_data["captions"]["items"] = [i for i in items if i["end"] - i["start"] > 0.05]
    return new_data


# ------------------------------------------------------------------ word lookup
def find_words(tl: Timeline, transcripts: dict[str, dict], query: str) -> list[dict]:
    """Occurrences of a word or phrase on the timeline (case/punctuation-insensitive)."""
    q = [re.sub(r"[^a-z0-9$%]", "", x.lower()) for x in query.split()]
    words = words_on_timeline(tl, transcripts)
    toks = [re.sub(r"[^a-z0-9$%]", "", display_text(w["text"]).lower()) for w in words]
    hits = []
    for i in range(len(toks) - len(q) + 1):
        if toks[i:i + len(q)] == q:
            hits.append({"start": words[i]["start"], "end": words[i + len(q) - 1]["end"],
                         "text": " ".join(w["text"] for w in words[i:i + len(q)])})
    return hits


# ------------------------------------------------------------------ camera
def add_camera_move(tl: Timeline, *, kind: str, start: float, end: float, reason: str, to_scale: float = 1.15,
                    from_scale: float = 1.0, anchor: tuple[float, float] = (0.5, 0.4), easing: str = "ease_in_out",
                    ramp: float | None = None, replace_overlapping: bool = True, keys: list | None = None,
                    lock: dict | None = None) -> Timeline:
    d = _copy(tl)
    end = min(end, tl.duration)
    new_id = _uid("cam", (c["id"] for c in d["camera"]))  # never reuse the id of a replaced move
    if replace_overlapping:
        d["camera"] = [c for c in d["camera"] if c["end"] <= start or c["start"] >= end]
    mv = CameraMove(id=new_id, kind=kind, start=round(start, 3),
                    end=round(end, 3), from_scale=from_scale, to_scale=to_scale, anchor=anchor, easing=easing,
                    ramp=ramp, keys=keys, lock=lock, reason=reason)
    d["camera"].append(mv.model_dump())
    d["camera"].sort(key=lambda c: c["start"])
    return Timeline.model_validate(d)


def lock_face(tl: Timeline, *, start: float = 0.0, end: float | None = None, at: tuple[float, float] = (0.5, 0.42),
              smoothing: float = 0.0, strength: float = 1.0, rotate: bool = False, auto_zoom: bool = True,
              reason: str = "face lock: keep the presenter's nose centred (stabilizer look)") -> Timeline:
    """'Keep the head centred the whole time': put a face lock on every camera move inside [start, end] and fill
    the gaps with plain (x1.0) locked moves. Moves that only partly overlap the range are locked whole.
    Use unlock_face to remove it."""
    from .schema import CameraLock
    end = tl.duration if end is None else min(end, tl.duration)
    lock = CameraLock(at=at, smoothing=smoothing, strength=strength, rotate=rotate, auto_zoom=auto_zoom).model_dump()
    d = _copy(tl)
    for c in d["camera"]:
        if c["end"] > start and c["start"] < end:
            c["lock"] = lock
    t, gaps = start, []
    for c in sorted(d["camera"], key=lambda c: c["start"]):
        if c["end"] <= start or c["start"] >= end:
            continue
        if c["start"] > t + 1e-3:
            gaps.append((t, c["start"]))
        t = max(t, c["end"])
    if end > t + 1e-3:
        gaps.append((t, end))
    for a, b in gaps:
        new_id = _uid("cam", (c["id"] for c in d["camera"]))
        d["camera"].append(CameraMove(id=new_id, kind="keyframes", start=round(a, 3), end=round(b, 3),
                                      keys=[{"t": round(a, 3), "scale": 1.0}], lock=lock, reason=reason).model_dump())
    d["camera"].sort(key=lambda c: c["start"])
    return Timeline.model_validate(d)


def unlock_face(tl: Timeline, *, start: float = 0.0, end: float | None = None) -> Timeline:
    """Remove the face lock from the camera moves inside [start, end] (the moves themselves stay)."""
    end = tl.duration if end is None else end
    d = _copy(tl)
    for c in d["camera"]:
        if c["end"] > start and c["start"] < end:
            c["lock"] = None
    return Timeline.model_validate(d)


def zoom_on_word(tl: Timeline, transcripts: dict[str, dict], query: str, *, occurrence: int = 0,
                 kind: str = "punch_in", scale: float = 1.15, hold: float = 1.2, lead: float = 0.05,
                 anchor: tuple[float, float] | None = None, reason: str | None = None) -> Timeline:
    if anchor is None:  # keep framing consistent with the edit's existing camera anchor
        anchor = tl.camera[0].anchor if tl.camera else (0.5, 0.4)
    hits = find_words(tl, transcripts, query)
    if len(hits) <= occurrence:
        raise P1MError(f"'{query}' not found on the timeline (found {len(hits)} occurrence(s))")
    h = hits[occurrence]
    start = max(0.0, h["start"] - lead)
    if kind == "push_in":
        return add_camera_move(tl, kind="push_in", start=start, end=h["end"] + hold, to_scale=scale,
                               anchor=anchor, easing="ease_in_out", reason=reason or f"emphasise '{h['text']}'")
    return add_camera_move(tl, kind=kind, start=start, end=h["end"] + hold, to_scale=scale, anchor=anchor,
                           easing="ease_out", reason=reason or f"emphasise '{h['text']}'")


def remove_camera_moves(tl: Timeline, start: float, end: float) -> Timeline:
    d = _copy(tl)
    d["camera"] = [c for c in d["camera"] if c["end"] <= start or c["start"] >= end]
    return Timeline.model_validate(d)


# ------------------------------------------------------------------ audio
def add_sfx(tl: Timeline, path: str, at: float, *, gain_db: float = -8.0, tag: str | None = None,
            reason: str | None = None) -> Timeline:
    d = _copy(tl)
    d["audio"]["sfx"].append(SfxEvent(id=_uid("sfx", (s["id"] for s in d["audio"]["sfx"])), path=path,
                                      at=round(at, 3), gain_db=gain_db, tag=tag, reason=reason).model_dump())
    d["audio"]["sfx"].sort(key=lambda s: s["at"])
    return Timeline.model_validate(d)


def remove_sfx_near(tl: Timeline, t: float, tolerance: float = 0.5) -> tuple[Timeline, list[str]]:
    d = _copy(tl)
    removed = [s["id"] for s in d["audio"]["sfx"] if abs(s["at"] - t) <= tolerance]
    if not removed:
        raise P1MError(f"No sound effect within {tolerance}s of {t:.2f}s")
    d["audio"]["sfx"] = [s for s in d["audio"]["sfx"] if s["id"] not in removed]
    return Timeline.model_validate(d), removed


def set_music_gain(tl: Timeline, music_id: str, gain_db: float) -> Timeline:
    d = _copy(tl)
    for m in d["audio"]["music"]:
        if m["id"] == music_id:
            m["gain_db"] = gain_db
            return Timeline.model_validate(d)
    raise P1MError(f"no music clip {music_id}")


# ------------------------------------------------------------------ captions
def set_caption_style(tl: Timeline, **changes: Any) -> Timeline:
    d = _copy(tl)
    d["captions"]["style"].update(changes)
    return Timeline.model_validate(d)


def set_caption_text(tl: Timeline, item_id: str, words: list[str]) -> Timeline:
    """Manual text override that keeps the item's timing (word times are spread across the item)."""
    d = _copy(tl)
    words = [str(w).strip() for w in words if str(w).strip()]
    if not words:
        raise P1MError("set_caption_text needs at least one word (use hide_captions to hide a caption)")
    for it in d["captions"]["items"]:
        if it["id"] == item_id:
            if len(words) == len(it["words"]):      # a spelling fix: keep each word's timing, emphasis and colour
                for w, text in zip(it["words"], words):
                    w["text"] = text
                return Timeline.model_validate(d)
            n = len(words)
            span = (it["end"] - it["start"]) / max(n, 1)
            it["words"] = [{"text": w, "start": it["start"] + i * span, "end": it["start"] + (i + 1) * span,
                            "emphasis": False, "color": None, "scale": None} for i, w in enumerate(words)]
            return Timeline.model_validate(d)
    raise P1MError(f"no caption item {item_id}")


def hide_captions(tl: Timeline, start: float | None = None, end: float | None = None,
                  item_ids: list[str] | None = None, show: bool = False) -> Timeline:
    """Stop burning in the caption items that overlap [start, end) (or the given ids) because a graphic carries those
    words on screen. Sidecar SRT/VTT keep them. `show: true` reverses it."""
    if item_ids is None and (start is None or end is None):
        raise P1MError("hide_captions needs start+end or item_ids")
    d = _copy(tl)
    hit = []
    for it in d["captions"]["items"]:
        if (item_ids is not None and it["id"] in item_ids) or (
                item_ids is None and it["start"] < end - 1e-6 and it["end"] > start + 1e-6):
            it["burn_in"] = show
            hit.append(it["id"])
    if not hit:
        raise P1MError("no caption items matched")
    return Timeline.model_validate(d)


def shift_caption(tl: Timeline, item_id: str, delta: float) -> Timeline:
    d = _copy(tl)
    for it in d["captions"]["items"]:
        if it["id"] == item_id:
            it["start"] += delta
            it["end"] += delta
            for w in it["words"]:
                w["start"] += delta
                w["end"] += delta
            return Timeline.model_validate(d)
    raise P1MError(f"no caption item {item_id}")


def emphasize_word(tl: Timeline, query: str, color: str | None = None, scale: float | None = None,
                   role: str | None = None) -> Timeline:
    """Mark a word as emphasis; optionally give it a named typography role (key of captions.style.roles)."""
    d = _copy(tl)
    q = query.lower()
    n = 0
    if role and role not in d["captions"]["style"].get("roles", {}) and role not in ("emphasis", "number"):
        raise P1MError(f"role '{role}' is not defined in captions.style.roles")
    for it in d["captions"]["items"]:
        for w in it["words"]:
            if w["text"].lower().strip(".,!?") == q:
                w["emphasis"] = True
                w["color"] = color or w.get("color")
                w["scale"] = scale or w.get("scale")
                w["role"] = role or w.get("role")
                n += 1
    if not n:
        raise P1MError(f"word '{query}' not in captions")
    return Timeline.model_validate(d)


def split_caption(tl: Timeline, item_id: str, before_word: int) -> Timeline:
    """Split a caption page before word index `before_word` (manual pagination). Both halves get new ids."""
    d = _copy(tl)
    items = d["captions"]["items"]
    for k, it in enumerate(items):
        if it["id"] == item_id:
            if not 0 < before_word < len(it["words"]):
                raise P1MError(f"{item_id}: before_word must be 1..{len(it['words']) - 1}")
            a, b = it["words"][:before_word], it["words"][before_word:]
            ids = [x["id"] for x in items]
            ida = _uid("cap", ids)
            idb = _uid("cap", ids + [ida])
            first = {**it, "id": ida, "words": a, "end": b[0]["start"]}
            second = {**it, "id": idb, "words": b, "start": b[0]["start"]}
            items[k:k + 1] = [first, second]
            return Timeline.model_validate(d)
    raise P1MError(f"no caption item {item_id}")


def merge_captions(tl: Timeline, item_ids: list[str]) -> Timeline:
    """Merge consecutive caption pages into one (keeps word timings; per-item style/position from the first)."""
    d = _copy(tl)
    items = d["captions"]["items"]
    idx = [k for k, it in enumerate(items) if it["id"] in item_ids]
    if len(idx) != len(item_ids) or len(idx) < 2 or idx != list(range(idx[0], idx[0] + len(idx))):
        raise P1MError("merge_captions needs >= 2 existing, consecutive item ids")
    group = [items[k] for k in idx]
    merged = {**group[0], "id": _uid("cap", [x["id"] for x in items]),
              "words": [w for it in group for w in it["words"]], "end": group[-1]["end"]}
    items[idx[0]:idx[-1] + 1] = [merged]
    return Timeline.model_validate(d)


def set_caption_page(tl: Timeline, start: float, end: float) -> Timeline:
    """Make the words spoken in [start, end) one caption page, whatever the current pagination (time-based, so it
    works from a phrase-anchored plan without knowing item ids). Pages it cuts through keep their other words as
    their own pages; style/position come from the first page involved."""
    eps = 1e-6
    d = _copy(tl)
    items = d["captions"]["items"]
    ids = [x["id"] for x in items]
    out, page, proto, k_page = [], [], None, None
    last_full = None  # the last item whose words all went into the page (its hold time is kept)
    for it in items:
        inside = [w for w in it["words"] if start - eps <= w["start"] < end - eps]
        if not inside:
            out.append(it)
            continue
        before = [w for w in it["words"] if w["start"] < start - eps]
        after = [w for w in it["words"] if w["start"] >= end - eps]
        if before:
            nid = _uid("cap", ids)
            ids.append(nid)
            out.append({**it, "id": nid, "words": before, "end": inside[0]["start"]})
        if proto is None:
            proto, k_page = (it, bool(before)), len(out)
            out.append(None)
        page += inside
        last_full = None if after else it
        if after:
            nid = _uid("cap", ids)
            ids.append(nid)
            out.append({**it, "id": nid, "words": after, "start": after[0]["start"]})
    if not page:
        raise P1MError(f"no caption words between {start:.2f} and {end:.2f} s")
    first, had_before = proto
    p_start = page[0]["start"] if had_before else min(first["start"], page[0]["start"])
    p_end = last_full["end"] if last_full is not None else page[-1]["end"]
    nxt = next((x for x in out[k_page + 1:] if x is not None), None)
    if nxt is not None:
        p_end = min(p_end, nxt["start"])
    nid = _uid("cap", ids)
    out[k_page] = {**first, "id": nid, "words": page, "start": p_start, "end": max(p_end, page[-1]["end"])}
    d["captions"]["items"] = out
    return Timeline.model_validate(d)


# ------------------------------------------------------------------ pacing
def tighten_pacing(tl: Timeline, transcripts: dict[str, dict], max_gap: float = 0.25, pad: float = 0.06) -> Timeline:
    """Faster pacing WITHOUT changing the dialogue: every kept word stays, silent gaps longer than
    `max_gap` inside clips are removed. Camera moves and SFX are remapped to the same source moments and
    captions are rebuilt from the transcript."""
    new_clips: list[dict] = []
    for c in tl.clips:
        tr = transcripts.get(c.source)
        words = [w for s in (tr or {"segments": []})["segments"] for w in s["words"]
                 if c.src_in <= (w["start"] + w["end"]) / 2 < c.src_out]
        if not words:
            new_clips.append(c.model_dump())
            continue
        groups = [[words[0]]]
        for a, b in zip(words, words[1:]):
            if b["start"] - a["end"] > max_gap:
                groups.append([b])
            else:
                groups[-1].append(b)
        for gi, g in enumerate(groups):
            s = max(c.src_in, g[0]["start"] - pad) if gi else c.src_in
            e = min(c.src_out, g[-1]["end"] + pad) if gi < len(groups) - 1 else c.src_out
            if e - s > 0.04:
                new_clips.append({**c.model_dump(), "id": f"{c.id}" if len(groups) == 1 else f"{c.id}_{gi}",
                                  "src_in": round(s, 3), "src_out": round(e, 3)})
    d = _copy(tl)
    d["clips"] = new_clips
    d["captions"]["items"] = []
    d = remap_events(tl, d)
    new = Timeline.model_validate(d)
    return rebuild_captions(new, transcripts) if tl.captions.items else new


def trim_clip(tl: Timeline, clip_id: str, src_in: float | None = None, src_out: float | None = None) -> Timeline:
    d = _copy(tl)
    for c in d["clips"]:
        if c["id"] == clip_id:
            c["src_in"] = c["src_in"] if src_in is None else src_in
            c["src_out"] = c["src_out"] if src_out is None else src_out
            break
    else:
        raise P1MError(f"no clip {clip_id}")
    d = remap_events(tl, d)
    return Timeline.model_validate(d)


def remove_clip(tl: Timeline, clip_id: str) -> Timeline:
    d = _copy(tl)
    if not any(c["id"] == clip_id for c in d["clips"]):
        raise P1MError(f"no clip {clip_id}")
    d["clips"] = [c for c in d["clips"] if c["id"] != clip_id]
    return Timeline.model_validate(remap_events(tl, d))


def insert_clip(tl: Timeline, clip: Clip, index: int) -> Timeline:
    d = _copy(tl)
    d["clips"].insert(index, clip.model_dump())
    return Timeline.model_validate(remap_events(tl, d))


# ------------------------------------------------------------------ sources / framing / colour
def set_input_lut(tl: Timeline, source: str, lut: str | None) -> Timeline:
    """Attach a log->Rec.709 conversion LUT (e.g. Sony's official S-Log3/S-Gamut3.Cine LUT) to a source."""
    d = _copy(tl)
    if source not in d["sources"]:
        raise P1MError(f"no source {source}")
    d["sources"][source]["input_lut"] = lut
    return Timeline.model_validate(d)


def set_input_transform(tl: Timeline, source: str, transform: str | None) -> Timeline:
    """Enable/disable the built-in HDR (HLG/PQ) -> SDR Rec.709 conversion for a source ('hdr_to_sdr' or null)."""
    d = _copy(tl)
    if source not in d["sources"]:
        raise P1MError(f"no source {source}")
    d["sources"][source]["input_transform"] = transform
    return Timeline.model_validate(d)


def set_look_lut(tl: Timeline, lut: str | None) -> Timeline:
    """Creative look (grade) LUT for the whole timeline, applied after each source's input transform
    (log / HDR -> Rec.709). A .cube file, or null to remove the look."""
    if lut is not None and not str(lut).lower().endswith(".cube"):
        raise P1MError(f"look LUT must be a .cube file: {lut}")
    d = _copy(tl)
    d["color"]["lut"] = lut
    return Timeline.model_validate(d)


def set_reframe(tl: Timeline, focus: tuple[float, float], clip_ids: list[str] | None = None,
                mode: str = "cover") -> Timeline:
    """Set the crop focus for vertical reframing (all clips, or the listed ones)."""
    d = _copy(tl)
    for c in d["clips"]:
        if clip_ids is None or c["id"] in clip_ids:
            c["reframe"] = {"mode": mode, "focus": tuple(focus)}
    return Timeline.model_validate(d)


def set_output(tl: Timeline, width: int | None = None, height: int | None = None, fps: float | None = None) -> Timeline:
    """Change aspect/resolution (e.g. 1080x1350 for 4:5). Captions re-layout automatically at render."""
    d = _copy(tl)
    for k, v in (("width", width), ("height", height), ("fps", fps)):
        if v is not None:
            d["output"][k] = v
    return Timeline.model_validate(d)


# ------------------------------------------------------------------ Phase 2: compositions (graphics)
def add_effect(tl: Timeline, effect: str, params: dict, id_prefix: str | None = None) -> Timeline:
    """Build a registry effect (p1m/graphics/effects.py) and add its elements to the composition. Element ids are
    prefixed with a unique instance id (e.g. fx003_behind) so later ops can target one instance."""
    from ..graphics.effects import build
    d = _copy(tl)
    existing = [e["id"] for e in d["graphics"]]
    inst = id_prefix or _uid("fx", [i.split("_")[0] for i in existing])

    def prefix(e: dict) -> dict:
        e["id"] = f"{inst}_{e['id']}"
        for c in e.get("children", []):
            prefix(c)  # children ids are prefixed too (ids are unique across the whole tree)
        return e
    for e in build(effect, params):
        e = prefix(e)
        e["effect"] = effect
        e["effect_params"] = params
        d["graphics"].append(e)
    return Timeline.model_validate(d)


def add_graphic(tl: Timeline, element: dict) -> Timeline:
    """Add a hand-built element tree (any primitives) - the composition builder's free-form path."""
    d = _copy(tl)
    d["graphics"].append(element)
    return Timeline.model_validate(d)


def remove_graphic(tl: Timeline, id: str) -> Timeline:
    """Remove top-level elements whose id equals `id` or starts with `id_` (a whole effect instance)."""
    d = _copy(tl)
    before = len(d["graphics"])
    d["graphics"] = [e for e in d["graphics"] if not (e["id"] == id or e["id"].startswith(id + "_"))]
    if len(d["graphics"]) == before:
        raise P1MError(f"no graphic '{id}'")
    return Timeline.model_validate(d)


def update_graphic(tl: Timeline, id: str, changes: dict) -> Timeline:
    """Deep-merge `changes` into the element with this id (searches children too)."""
    d = _copy(tl)

    def merge(a: dict, b: dict) -> None:
        for k, v in b.items():
            if isinstance(v, dict) and isinstance(a.get(k), dict):
                merge(a[k], v)
            else:
                a[k] = v

    def find(es: list) -> bool:
        for e in es:
            if e["id"] == id:
                merge(e, changes)
                return True
            if find(e.get("children", [])):
                return True
        return False
    if not find(d["graphics"]):
        raise P1MError(f"no graphic '{id}'")
    return Timeline.model_validate(d)


def set_transition(tl: Timeline, kind: str | None, *, clip_id: str | None = None, at: float | None = None,
                   duration: float = 0.3, color: str | None = None) -> Timeline:
    """Transition at a cut (P4): into the clip after `clip_id`, or at the cut nearest timeline time `at`.
    kind: dissolve | flash | dip_black | whip_left | whip_right | zoom | glitch | light_leak | wipe_left |
    wipe_right | flicker; None removes it.
    Centred on the cut using handles, so the timeline, captions and dialogue timing don't change."""
    d = _copy(tl)
    cuts = list(zip(tl.clips[:-1], tl.clip_starts()[1:]))
    if not cuts:
        raise P1MError("no cuts: a transition needs at least two clips")
    if clip_id is None:
        if at is None:
            raise P1MError("give clip_id or at")
        clip_id = min(cuts, key=lambda c: abs(c[1] - at))[0].id
    idx = next((i for i, (c, _) in enumerate(cuts) if c.id == clip_id), None)
    if idx is None:
        raise P1MError(f"clip '{clip_id}' is not followed by a cut")
    d["clips"][idx]["transition"] = None if kind is None else {"kind": kind, "duration": duration, "color": color}
    return Timeline.model_validate(d)


def set_clip_speed(tl: Timeline, clip_id: str, speed: float = 1.0, ramp: list | None = None) -> Timeline:
    """Constant speed (2 = twice as fast, 0.5 = slow motion) or a speed ramp: [{u, speed}] over the clip's output
    time (u 0..1), e.g. [{"u":0,"speed":1},{"u":0.4,"speed":4},{"u":0.6,"speed":4},{"u":1,"speed":1}]. The clip's
    timeline duration changes accordingly (later clips move). Ramped clips mute their dialogue (b-roll);
    constant-speed clips keep pitch-corrected dialogue."""
    d = _copy(tl)
    c = next((c for c in d["clips"] if c["id"] == clip_id), None)
    if c is None:
        raise P1MError(f"no clip '{clip_id}'")
    c["speed"] = speed
    c["speed_ramp"] = ramp or []
    return Timeline.model_validate(remap_events(tl, d))  # later captions / camera / sfx follow the new timing


SFX_HIT_OFFSET = {"whoosh": 0.10, "riser": 1.95, "impact": 0.0, "pop": 0.0, "click": 0.0}  # peak after `at` (s)


def music_beats(tl: Timeline, music_id: str | None = None) -> list[float]:
    """Beat grid of a music track on the TIMELINE (track start + beat - src_in)."""
    from ..analysis.audio import load_audio, tempo_and_beats
    if not tl.audio.music:
        raise P1MError("no music track: add one first (p1m plan --music ... --music-license ...)")
    mc = next((m for m in tl.audio.music if m.id == music_id), None) if music_id else tl.audio.music[0]
    if mc is None:
        raise P1MError(f"no music track '{music_id}'")
    dur = mc.duration or (tl.duration - mc.start)
    sr = 22050
    x = load_audio(mc.path, sr=sr, start=mc.src_in, duration=dur + 1.0)
    res = tempo_and_beats(x, sr)
    return [round(mc.start + b, 3) for b in res["beats"] if 0 <= mc.start + b <= tl.duration]


def snap_to_beats(tl: Timeline, transcripts: dict | None = None, beats: list[float] | None = None,
                  tolerance: float = 0.12, cuts: bool = True, sfx_tags: list[str] | None = None,
                  music_id: str | None = None) -> tuple[Timeline, str]:
    """Beat-synced editing (P4): move each cut onto the nearest music beat within `tolerance` s by trimming or
    extending the outgoing clip - ONLY where the source range gained or lost contains no spoken word (dialogue
    is never clipped; such cuts are reported and left alone). sfx_tags (e.g. ["whoosh","impact"]): also move
    those sound effects so their peak lands on the nearest beat. Beats default to the timeline's music track."""
    from ..captions.build import words_on_timeline  # noqa: F401  (transcript format reference)
    beats = sorted(beats if beats is not None else music_beats(tl, music_id))
    if not beats:
        raise P1MError("no beats found")

    def nearest(t: float) -> float | None:
        b = min(beats, key=lambda x: abs(x - t))
        return b if abs(b - t) <= tolerance else None
    notes, cur = [], tl
    if cuts:
        for k in range(len(cur.clips) - 1):
            c = cur.clips[k]
            cut = cur.clip_starts()[k + 1]
            b = nearest(cut)
            if b is None or abs(b - cut) < 1 / cur.output.fps / 2:
                continue
            if c.speed_ramp:
                notes.append(f"cut {cut:.2f}s: clip {c.id} is speed-ramped, left alone")
                continue
            delta_src = (b - cut) * c.speed
            new_out = round(c.src_out + delta_src, 3)
            lo, hi = sorted((c.src_out, new_out))
            words = [w for seg in ((transcripts or {}).get(c.source) or {}).get("segments", [])
                     for w in seg.get("words", [])]
            if any(w["start"] < hi and w["end"] > lo for w in words):
                notes.append(f"cut {cut:.2f}s -> beat {b:.2f}s skipped: would clip dialogue in {c.id}")
                continue
            if new_out - c.src_in < 0.2:
                notes.append(f"cut {cut:.2f}s skipped: clip {c.id} would get too short")
                continue
            cur = trim_clip(cur, c.id, src_out=new_out)
            notes.append(f"cut {cut:.2f}s -> {b:.2f}s ({b - cut:+.3f}s)")
    if sfx_tags:
        d = _copy(cur)
        moved = 0
        for e in d["audio"]["sfx"]:
            if e.get("tag") in sfx_tags:
                hit = e["at"] + SFX_HIT_OFFSET.get(e["tag"], 0.0)
                b = nearest(hit)
                if b is not None:
                    e["at"] = round(max(0.0, e["at"] + b - hit), 3)
                    moved += 1
        cur = Timeline.model_validate(d)
        notes.append(f"{moved} sfx ({', '.join(sfx_tags)}) quantised to beats")
    return cur, "; ".join(notes) or "nothing within tolerance"


def set_light_rays(tl: Timeline, id: str, rays: dict | None = None, *, origin: list | None = None,
                   origin_to: list | None = None, off: bool = False) -> Timeline:
    """Volumetric light rays streaming out of an element's glyphs (ProRays look; owner-approved defaults in
    graphics/tokens.LIGHT_RAYS). origin/origin_to: the light behind the element in frame fractions; the light
    travels from origin to origin_to over the element's life (default: from the left third of the element to the
    right, slightly below its centre). Put rays on ONE element of a stack (e.g. the 'color' layer of a
    colorized_difference instance), never on every layer. off=True removes them."""
    from ..graphics.tokens import LIGHT_RAYS
    d = _copy(tl)

    def find(es: list):
        for e in es:
            if e["id"] == id:
                return e
            hit = find(e.get("children", []))
            if hit:
                return hit
        return None
    e = find(d["graphics"])
    if e is None:
        raise P1MError(f"no graphic '{id}'")
    style = e.setdefault("style", {})
    if off:
        style.pop("rays", None)
        return Timeline.model_validate(d)
    spec = {**LIGHT_RAYS, **(rays or {})}
    x, y = e.get("x", 0.5), e.get("y", 0.5)
    spec["origin"] = list(origin) if origin else [round(x - 0.2, 4), round(y + 0.01, 4)]
    spec["origin_to"] = list(origin_to) if origin_to else [round(x + 0.22, 4), round(y + 0.01, 4)]
    style["rays"] = spec
    return Timeline.model_validate(d)


def shift_graphic(tl: Timeline, id: str, delta: float) -> Timeline:
    """Move an element (or a whole effect instance) in time."""
    d = _copy(tl)
    hit = False
    for e in d["graphics"]:
        if e["id"] == id or e["id"].startswith(id + "_"):
            e["start"] = max(0.0, e["start"] + delta)
            e["end"] = e["end"] + delta
            hit = True
    if not hit:
        raise P1MError(f"no graphic '{id}'")
    return Timeline.model_validate(d)


# ------------------------------------------------------------------ manual edits (timeline editor, R8)
def split_clip(tl: Timeline, clip_id: str, at: float) -> Timeline:
    """Blade cut: split the clip at timeline time `at` into two clips that play exactly as before (nothing moves).
    The second part keeps the clip's transition. A speed ramp is split with it (each half keeps its part of the
    curve)."""
    d = _copy(tl)
    starts = tl.clip_starts()
    i = next((k for k, c in enumerate(tl.clips) if c.id == clip_id), None)
    if i is None:
        raise P1MError(f"no clip '{clip_id}'")
    c = tl.clips[i]
    tau = at - starts[i]
    if tau < 0.05 or tau > c.duration - 0.05:
        raise P1MError(f"cut at {at:.2f}s is not inside clip {clip_id} (keep at least 0.05 s on each side)")
    src_cut = c.src_at(tau)
    first, second = dict(d["clips"][i]), dict(d["clips"][i])
    first["src_out"], first["transition"] = src_cut, None
    second["src_in"] = src_cut
    if c.speed_ramp:          # split the curve at u_c and stretch each half back to u 0..1 (durations stay exact)
        uc = tau / c.duration
        keys = [(k.u, k.speed) for k in c.speed_ramp]
        v_c = next(a[1] + (b[1] - a[1]) * (uc - a[0]) / (b[0] - a[0]) for a, b in zip(keys, keys[1:]) if a[0] <= uc <= b[0])
        left = [(u, v) for u, v in keys if u < uc] + [(uc, v_c)]
        right = [(uc, v_c)] + [(u, v) for u, v in keys if u > uc]
        first["speed_ramp"] = [{"u": round(u / uc, 6), "speed": v} for u, v in left]
        second["speed_ramp"] = [{"u": round((u - uc) / (1 - uc), 6), "speed": v} for u, v in right]
        first["speed_ramp"][-1]["u"] = 1.0
        second["speed_ramp"][-1]["u"] = 1.0
    second["id"] = _uid(clip_id + "_", (x["id"] for x in d["clips"]))
    d["clips"][i:i + 1] = [first, second]
    return Timeline.model_validate(d)


def move_clip(tl: Timeline, clip_id: str, index: int) -> Timeline:
    """Reorder: move the clip to position `index` (0-based) in the main track. Captions, camera moves and SFX
    anchored to its source moments travel with it; graphics keep their timeline times."""
    d = _copy(tl)
    i = next((k for k, c in enumerate(d["clips"]) if c["id"] == clip_id), None)
    if i is None:
        raise P1MError(f"no clip '{clip_id}'")
    if not 0 <= index < len(d["clips"]):
        raise P1MError(f"index {index} is outside 0..{len(d['clips']) - 1}")
    c = d["clips"].pop(i)
    d["clips"].insert(index, c)
    return Timeline.model_validate(remap_events(tl, d))


def set_clip_volume(tl: Timeline, clip_id: str, gain_db: float | None = None, muted: bool | None = None) -> Timeline:
    """Per-clip dialogue level (dB, -60..+12) and mute. Sound-only: `p1m remux-audio` can apply it."""
    d = _copy(tl)
    c = next((c for c in d["clips"] if c["id"] == clip_id), None)
    if c is None:
        raise P1MError(f"no clip '{clip_id}'")
    if gain_db is not None:
        c["gain_db"] = round(float(gain_db), 2)
    if muted is not None:
        c["muted"] = bool(muted)
    return Timeline.model_validate(d)


_MUSIC_FIELDS = ("start", "src_in", "duration", "gain_db", "fade_in", "fade_out", "muted", "lane")
_SFX_FIELDS = ("at", "gain_db", "fade_in", "fade_out", "pitch", "muted", "lane")


def update_music(tl: Timeline, music_id: str, **changes: Any) -> Timeline:
    """Move / trim / level / fade / mute a music clip, or put it on another editor lane. steady=True keeps it at one
    level (no ducking under the voice), steady=False ducks it again."""
    steady = changes.pop("steady", None)
    bad = set(changes) - set(_MUSIC_FIELDS)
    if bad:
        raise P1MError(f"update_music can't change {sorted(bad)}")
    d = _copy(tl)
    m = next((m for m in d["audio"]["music"] if m["id"] == music_id), None)
    if m is None:
        raise P1MError(f"no music clip {music_id}")
    m.update(changes)
    if steady is not None:
        m["duck"]["enabled"] = not steady
    return Timeline.model_validate(d)


def update_sfx(tl: Timeline, sfx_id: str, **changes: Any) -> Timeline:
    """Move / level / fade / mute one sound effect, or put it on another editor lane."""
    bad = set(changes) - set(_SFX_FIELDS)
    if bad:
        raise P1MError(f"update_sfx can't change {sorted(bad)}")
    d = _copy(tl)
    e = next((e for e in d["audio"]["sfx"] if e["id"] == sfx_id), None)
    if e is None:
        raise P1MError(f"no sound effect {sfx_id}")
    e.update(changes)
    if "at" in changes:
        e["at"] = round(float(e["at"]), 3)
        d["audio"]["sfx"].sort(key=lambda s: s["at"])
    return Timeline.model_validate(d)


def remove_sfx(tl: Timeline, sfx_id: str) -> Timeline:
    d = _copy(tl)
    if not any(e["id"] == sfx_id for e in d["audio"]["sfx"]):
        raise P1MError(f"no sound effect {sfx_id}")
    d["audio"]["sfx"] = [e for e in d["audio"]["sfx"] if e["id"] != sfx_id]
    return Timeline.model_validate(d)


def set_caption_timing(tl: Timeline, item_id: str, start: float, end: float) -> Timeline:
    """Move / stretch one caption to [start, end]; its word times scale with it."""
    if end - start < 0.05:
        raise P1MError("a caption needs at least 0.05 s")
    d = _copy(tl)
    for it in d["captions"]["items"]:
        if it["id"] == item_id:
            s0, e0 = it["start"], it["end"]
            k = (end - start) / max(e0 - s0, 1e-6)
            for w in it["words"]:
                w["start"] = round(start + (w["start"] - s0) * k, 3)
                w["end"] = round(start + (w["end"] - s0) * k, 3)
            it["start"], it["end"] = round(start, 3), round(end, 3)
            return Timeline.model_validate(d)
    raise P1MError(f"no caption item {item_id}")



def set_caption_item_style(tl: Timeline, item_id: str, style: dict) -> Timeline:
    """Style override for ONE caption (keys of CaptionStyle, e.g. primary_color, font_family, font_size,
    position_y, animation, uppercase); a null value removes that override. All captions: set_caption_style."""
    from .schema import CaptionStyle
    bad = set(style) - set(CaptionStyle.model_fields)
    if bad:
        raise P1MError(f"unknown caption style keys {sorted(bad)}")
    d = _copy(tl)
    for it in d["captions"]["items"]:
        if it["id"] == item_id:
            merged = {**it.get("style", {}), **style}
            it["style"] = {k: v for k, v in merged.items() if v is not None}
            CaptionStyle.model_validate({**d["captions"]["style"], **it["style"]})   # values must be valid too
            return Timeline.model_validate(d)
    raise P1MError(f"no caption item {item_id}")

