"""Write tests/fixtures/editor_parity.json: engine ground truth for the app's timeline editor (R8 E3).

The app re-implements the manual-edit ops in TypeScript so the browser preview shows the edit before the engine
renders it. These cases (base timeline + steps -> the engine's result) are its parity tests: same ids, same times
(to 1 ms), same captions. Regenerate after changing any manual-edit op:  python scripts/make_editor_parity_fixtures.py
"""
from __future__ import annotations

import json
from pathlib import Path

from p1m.jobs.manual_edit import validate_steps
from p1m.timeline.batch import apply_batch
from p1m.timeline.schema import Timeline

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "editor_parity.json"


def base() -> dict:
    def words(spec):
        return [{"text": t, "start": s, "end": e} for t, s, e in spec]
    return {
        "project": "parity", "version": 1,
        "output": {"width": 1080, "height": 1920, "fps": 30},
        "sources": {"a": {"path": "a.mp4", "duration": 20, "fps": 30}, "b": {"path": "b.mp4", "duration": 10, "fps": 30}},
        "clips": [
            {"id": "c01", "source": "a", "src_in": 1.0, "src_out": 4.0},
            {"id": "c02", "source": "b", "src_in": 0.5, "src_out": 2.5, "transition": {"kind": "dissolve", "duration": 0.3}},
            {"id": "c03", "source": "a", "src_in": 6.0, "src_out": 10.0},
            {"id": "c04", "source": "a", "src_in": 12.0, "src_out": 14.0,
             "speed_ramp": [{"u": 0, "speed": 1}, {"u": 0.4, "speed": 3}, {"u": 0.6, "speed": 3}, {"u": 1, "speed": 1}]},
        ],
        "camera": [{"id": "cam1", "kind": "punch_in", "start": 5.2, "end": 6.4, "to_scale": 1.12, "reason": "test"}],
        "captions": {"items": [
            {"id": "cap001", "start": 0.1, "end": 1.2, "words": words([("hello", 0.1, 0.5), ("wrold", 0.6, 1.0)])},
            {"id": "cap002", "start": 3.2, "end": 4.4, "words": words([("from", 3.2, 3.5), ("the", 3.6, 3.8), ("b", 3.9, 4.2)])},
            {"id": "cap003", "start": 5.5, "end": 6.9, "words": words([("third", 5.5, 6.0), ("clip", 6.1, 6.7)])},
        ]},
        "graphics": [{"id": "g01", "type": "text", "start": 2.0, "end": 3.0, "reason": "test",
                      "props": {"spans": [{"text": "BIG", "font": "Anton"}]}},
                     {"id": "g02", "type": "shape", "start": 7.0, "end": 8.0, "reason": "test"}],
        "audio": {"music": [{"id": "m1", "path": "m.mp3", "license": "test"}],
                  "sfx": [{"id": "sfx001", "path": "w.wav", "at": 2.9}, {"id": "sfx002", "path": "w.wav", "at": 6.0}]},
    }


CASES = [
    ("split a plain clip", [{"op": "split_clip", "args": {"clip_id": "c03", "at": 6.0}}]),
    ("split a ramped clip", [{"op": "split_clip", "args": {"clip_id": "c04", "at": 9.6}}]),
    ("split twice gives _001 then _002", [{"op": "split_clip", "args": {"clip_id": "c03", "at": 6.0}},
                                         {"op": "split_clip", "args": {"clip_id": "c03", "at": 5.5}}]),
    ("move a clip to the front", [{"op": "move_clip", "args": {"clip_id": "c03", "index": 0}}]),
    ("trim a clip's in point", [{"op": "trim_clip", "args": {"clip_id": "c01", "src_in": 1.5}}]),
    ("trim a clip's out point", [{"op": "trim_clip", "args": {"clip_id": "c03", "src_out": 8.0}}]),
    ("remove a clip", [{"op": "remove_clip", "args": {"clip_id": "c02"}}]),
    ("constant speed", [{"op": "set_clip_speed", "args": {"clip_id": "c03", "speed": 2}}]),
    ("speed ramp", [{"op": "set_clip_speed", "args": {"clip_id": "c01", "ramp": [
        {"u": 0, "speed": 1}, {"u": 0.5, "speed": 2.5}, {"u": 1, "speed": 1}]}}]),
    ("transition on a cut", [{"op": "set_transition", "args": {"kind": "whip_left", "clip_id": "c01", "duration": 0.25}}]),
    ("remove a transition", [{"op": "set_transition", "args": {"kind": None, "clip_id": "c02"}}]),
    ("spelling fix keeps timing", [{"op": "set_caption_text", "args": {"item_id": "cap001", "words": ["hello", "world"]}}]),
    ("caption text with a new word count", [{"op": "set_caption_text", "args": {"item_id": "cap002", "words": ["from", "clip", "two", "now"]}}]),
    ("caption timing", [{"op": "set_caption_timing", "args": {"item_id": "cap003", "start": 5.0, "end": 7.4}}]),
    ("one caption's style", [{"op": "set_caption_item_style", "args": {"item_id": "cap002", "style": {"primary_color": "#FF8A1E", "font_size": 0.09}}}]),
    ("all captions' style", [{"op": "set_caption_style", "args": {"primary_color": "#8E4FFF", "uppercase": False}}]),
    ("hide a caption", [{"op": "hide_captions", "args": {"item_ids": ["cap003"]}}]),
    ("clip volume and mute", [{"op": "set_clip_volume", "args": {"clip_id": "c02", "gain_db": -6, "muted": True}}]),
    ("music level, fades, lane", [{"op": "update_music", "args": {"music_id": "m1", "gain_db": -20, "fade_in": 1.0, "lane": 2}}]),
    ("move a sound effect", [{"op": "update_sfx", "args": {"sfx_id": "sfx002", "at": 1.5, "gain_db": -18, "lane": 1}}]),
    ("remove a sound effect", [{"op": "remove_sfx", "args": {"sfx_id": "sfx001"}}]),
    ("graphic timing and lane", [{"op": "update_graphic", "args": {"id": "g01", "changes": {"start": 2.5, "end": 4.0, "lane": 1, "y": 0.2}}}]),
    ("shift a graphic", [{"op": "shift_graphic", "args": {"id": "g02", "delta": -1.5}}]),
    ("remove a graphic", [{"op": "remove_graphic", "args": {"id": "g02"}}]),
    ("remove the zoom", [{"op": "remove_camera_moves", "args": {"start": 5.0, "end": 7.0}}]),
    ("add a library sound (app form)", [{"op": "add_sfx", "args": {"sfx": "real/swoosh_air_qubodup.mp3", "at": 4.25}}]),
    ("add a library sound with a level", [{"op": "add_sfx", "args": {"sfx": "pop_01.wav", "at": 0.5, "gain_db": -20}}]),
    ("add a punch-in (replaces the overlapping zoom)", [{"op": "add_camera_move", "args": {
        "kind": "punch_in", "start": 6.0, "end": 7.0, "to_scale": 1.12, "anchor": [0.5, 0.4]}}]),
    ("add a slow push-in", [{"op": "add_camera_move", "args": {"kind": "push_in", "start": 0.5, "end": 2.5,
                                                              "to_scale": 1.08}}]),
    ("edit graphic text and colour", [{"op": "update_graphic", "args": {"id": "g01", "changes": {
        "props": {"spans": [{"text": "BIGGER", "font": "Anton", "color": "#FF8A1E"}]}, "opacity": 0.8}}}]),
    ("split a caption page", [{"op": "split_caption", "args": {"item_id": "cap002", "before_word": 1}}]),
    ("merge two caption pages", [{"op": "merge_captions", "args": {"item_ids": ["cap001", "cap002"]}}]),
    ("shift a caption", [{"op": "shift_caption", "args": {"item_id": "cap003", "delta": 0.25}}]),
    ("mute the whole voice track (one undo group)", [
        {"op": "set_clip_volume", "args": {"clip_id": c, "muted": True}} for c in ("c01", "c02", "c03", "c04")]),
    ("trim a ramped clip", [{"op": "trim_clip", "args": {"clip_id": "c04", "src_out": 13.5}}]),
    ("chain: split, then move the new piece", [{"op": "split_clip", "args": {"clip_id": "c03", "at": 6.0}},
                                              {"op": "move_clip", "args": {"clip_id": "c03_001", "index": 0}}]),
]

KEEP = {
    "clips": ("id", "source", "src_in", "src_out", "speed", "speed_ramp", "transition", "gain_db", "muted"),
    "camera": ("id", "kind", "start", "end", "to_scale", "from_scale", "anchor", "easing"),
    "graphics": ("id", "start", "end", "lane", "x", "y"),
}


ENGINE_ONLY = {"follow"}   # captions.style.follow (Bold 1 head-following captions)


def summary(tl: Timeline) -> dict:
    d = tl.model_dump(mode="json")
    return {
        "duration": round(tl.duration, 4),
        "clip_starts": [round(s, 4) for s in tl.clip_starts()],
        "clips": [{k: c[k] for k in KEEP["clips"]} for c in d["clips"]],
        "camera": [{k: c[k] for k in KEEP["camera"]} for c in d["camera"]],
        # engine-only style fields the app's editor never sets are left out while unset (keeps app parity stable)
        "captions_style": {k: v for k, v in d["captions"]["style"].items() if not (k in ENGINE_ONLY and v is None)},
        "captions": [{"id": i["id"], "start": i["start"], "end": i["end"], "burn_in": i["burn_in"], "style": i["style"],
                      "words": [{"text": w["text"], "start": w["start"], "end": w["end"]} for w in i["words"]]}
                     for i in d["captions"]["items"]],
        "graphics": [{**{k: g.get(k) for k in KEEP["graphics"]}, "opacity": g.get("opacity"),
                      "spans": (g.get("props") or {}).get("spans")} for g in d["graphics"]],
        "music": [{k: m[k] for k in ("id", "start", "gain_db", "fade_in", "fade_out", "muted", "lane")} for m in d["audio"]["music"]],
        "sfx": [{k: s[k] for k in ("id", "at", "gain_db", "muted", "lane", "tag", "reason")} for s in d["audio"]["sfx"]],
    }


def main() -> None:
    b = Timeline.model_validate(base())
    out = {"note": "Engine ground truth (p1m manual-edit ops). Steps are in the app's form (what it saves and sends); "
                   "the engine validates them with its allow-list, then applies them. Compare numbers to 1e-3; ids "
                   "exactly. Regenerate with scripts/make_editor_parity_fixtures.py.",
           "base": b.model_dump(mode="json"), "base_summary": summary(b), "cases": []}
    for name, steps in CASES:
        # steps are in the APP's form; the engine's allow-list turns them into ops (e.g. add_sfx's library id)
        tl, _ = apply_batch(b, {}, {"steps": validate_steps(steps)})
        out["cases"].append({"name": name, "steps": steps, "expected": summary(tl)})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB, {len(CASES)} cases)")


if __name__ == "__main__":
    main()
