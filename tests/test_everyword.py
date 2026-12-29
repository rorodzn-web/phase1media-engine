"""Every Word captions: brand colours -> tones, the automatic layout on a synthetic timeline, sounds, the quality check."""
import pytest

from p1m import sound_rules
from p1m.graphics import everyword as ew
from p1m.jobs.caption_check import check_captions
from p1m.recipes.caption_system import Options, catalog_section
from p1m.timeline.schema import Element
from tests.test_caption_system import _els, _run

OPTS = {"placement": "every_word", "brand_colors": ["#1877F2", "#F5A524"]}


def _words(ctx):
    return [e for e in _els(ctx) if "everyword" in (e["props"] or {})]


@pytest.mark.parametrize("c", ["#1877F2", "#0B1F4B", "#D4AF37", "#7A0019", "#111111", "#FFFFFF", "#35D06A", "#5A2F73"])
def test_any_brand_colour_reads_on_a_dark_picture(c):
    light, deep = ew.tones(c)
    assert ew.luma(light) >= ew.MIN_LUMA - 0.01
    assert ew.luma(deep) <= ew.luma(light)
    assert ew.curve(light, deep) in ("soft", "hard", "late")


def test_the_reels_own_colours_keep_their_measured_curves():
    assert {k: ew.curve(*v) for k, v in ew.REEL.items()} == {"pink": "hard", "green": "late", "blue": "soft"}
    assert ew.tones("#0D9DF5") == ew.REEL["blue"]


def test_every_spoken_word_is_shown_once_and_big_words_take_turns(tmp_path):
    ctx = _run(tmp_path, OPTS)
    els = _words(ctx)
    shown = " ".join(e["props"]["everyword"]["text"] for e in els).split()
    from p1m.recipes.everyword import _shown
    assert sorted(shown) == sorted(_shown(w["text"]) for w in ctx.words if _shown(w["text"]))
    pairs = [(e["props"]["everyword"]["light"], e["props"]["everyword"]["deep"]) for e in els
             if e["props"]["everyword"].get("light")]
    want = [ew.tones(c) for c in OPTS["brand_colors"]]
    assert pairs == [want[i % 2] for i in range(len(pairs))]
    assert all(e["props"]["everyword"]["color"] == "#FFFFFF" for e in els if not e["props"]["everyword"].get("light"))
    for e in els:
        Element.model_validate(e)


def test_words_stay_in_the_frame_and_leave_together(tmp_path):
    ctx = _run(tmp_path, {**OPTS, "offsets": {"pay": {"dx": 0.4, "dy": 0, "s": 1.6}}})
    ends: dict[float, set] = {}
    for e in _words(ctx):
        p = e["props"]["everyword"]
        assert e["x"] - p["fit"] / 2 >= 0.02 and e["x"] + p["fit"] / 2 <= 0.98
        assert e["end"] - e["start"] >= 0.3
        ends.setdefault(e["end"], set()).add((p["from"], p["out"]))
    assert all(len(v) == 1 for v in ends.values())             # one side in, one way out per block


def test_white_words_are_not_buried_by_tall_letters_or_the_head():
    from p1m.recipes import everyword as R
    assert R._tall_under("$9,997", 0.84, 0.1, 0.7) > 0.5        # numbers: the white line stands on top
    assert R._tall_under("more", 0.84, 0.1, 0.7) == 0            # small letters: it touches them, as in the reel
    e = {"size": 0.105, "w": 0.47, "x": 0.39}
    assert R._beside_head(e, 0.3, 0.62, "right") and e["x"] >= 0.62 and e["x"] + e["w"] <= 0.961
    assert not R._beside_head({"size": 0.105, "w": 0.7, "x": 0.2}, 0.3, 0.7, "right")


def test_a_face_that_fills_the_frame_sends_both_groups_to_the_chest(tmp_path, monkeypatch):
    from p1m.recipes.context import Ctx, Head
    close = Head(x=0.5, top=0.05, face_y=0.24, face_r=0.23, tracked=True)
    monkeypatch.setattr(Ctx, "head", lambda self, t: close)
    monkeypatch.setattr(Ctx, "head_mean", lambda self, a, b: close)
    els = _words(_run(tmp_path, OPTS))
    assert els and all(e["layer"] == "foreground" for e in els)
    chin = close.face_y + close.face_r * 1080 / 1920
    for e in els:
        assert chin < e["y"] - 0.35 * e["props"]["everyword"]["size"] * 1080 / 1920 and e["y"] < 0.82


def test_a_bright_brand_colour_gets_a_clearly_darker_tone_for_bright_walls():
    light, deep = ew.tones("#D4AF37")
    assert light == "#D4AF37" and ew.luma(light) - ew.luma(deep) > 0.18 and ew.curve(light, deep) == "hard"


def test_bright_orange_blends_between_two_tones_like_the_blue():
    light, deep = ew.tones("#FF8A00")
    assert ew.curve(light, deep) == "soft" and ew.luma(light) - ew.luma(deep) > 0.2
    assert ew.tones("#D4AF37")[1] == "#A56A04"                  # gold is not an orange


def test_the_hook_word_swings_and_every_other_big_word_tilts_gently_in_turn(tmp_path):
    els = _words(_run(tmp_path, OPTS))
    big = [e["props"]["everyword"] for e in els if e["props"]["everyword"].get("light")]
    assert big[0]["rock"] == [7, -7] and len(big) > 2
    assert [p["rock"] for p in big[1:]] == [[3, -3] if i % 2 else [-3, 3] for i in range(len(big) - 1)]
    white = [e for e in els if not e["props"]["everyword"].get("light")]
    assert all("rock" not in e["props"]["everyword"] and e["z"] > 4 for e in white)    # never under a tilted letter


def test_it_has_its_own_sounds_and_a_click_on_every_white_caption(tmp_path):
    ctx = _run(tmp_path, OPTS)
    assert not ctx.taps
    sfx = [s["args"] for s in ctx.steps if s["op"] == "add_sfx"]
    clicks = [a for a in sfx if a["tag"] == "tick"]
    rest = {a["path"].replace("\\", "/").rsplit("/", 1)[-1] for a in sfx if a["tag"] != "tick"}
    assert rest and all(f.startswith("ew_") for f in rest)
    whites = [e for e in ctx.steps if e["op"] == "add_graphic" and e["args"]["element"]["props"]["everyword"].get("light") is None]
    assert len(clicks) == len(whites) > 0
    ats = sorted(a["at"] for a in clicks)
    assert all(b - a >= 0.069 for a, b in zip(ats, ats[1:]))
    for ev, (names, _, _) in sound_rules.EVERY_WORD.items():
        for k in range(len(names)):
            from pathlib import Path
            assert Path(sound_rules.every_word(ev, k).path).exists(), ev


def test_brand_colours_are_checked_and_the_catalog_offers_them():
    assert Options.from_dict({"placement": "every_word", "brand_colors": ["#1877f2"]}).brand_colors == ["#1877F2"]
    for bad in (["blue"], ["#111111"] * 4, "#111111"):
        with pytest.raises(ValueError):
            Options.from_dict({"placement": "every_word", "brand_colors": bad})
    sec = catalog_section()
    assert sec.get("brand_colors") is True and any(p["id"] == "every_word" for p in sec["placements"])


def test_the_caption_check_accepts_the_overlaps_but_not_a_clipped_word():
    from p1m.timeline.schema import Timeline
    tl = Timeline.model_validate({"project": "t", "sources": {"s": {"path": "x.mp4"}},
                                  "clips": [{"id": "c1", "source": "s", "src_in": 0, "src_out": 3}], "graphics": [
        ew.word("a", "more", 0, 2, x=0.5, y=0.4, size=0.33, layer="foreground", pair=ew.tones("#1877F2"), fit=0.84),
        ew.word("b", "but we got", 0, 2, x=0.4, y=0.37, size=0.1, layer="foreground", fit=0.5)]})
    assert check_captions(tl) == []
    tl.graphics[0].x = 0.8
    assert [p["key"].split(":")[0] for p in check_captions(tl)] == ["clipped"]


@pytest.mark.parametrize("bad", [{"text": ""}, {"size": 3}, {"out": "spin"}, {"light": "#FFFFFF"}, {"nope": 1}])
def test_bad_settings_are_rejected(bad):
    with pytest.raises(ValueError):
        ew.validate({"text": "hi", "size": 0.2, **bad})


# ---------------------------------------------------------------- 2026-12-29: caps, frame edges, steady music
def _cap_on(monkeypatch, top=0.21, half=0.20):
    """A person whose cap reaches higher and wider than the tracker thinks: a real outline from `top` down."""
    import numpy as np

    from p1m.recipes.context import COLS, ROWS, Ctx, Head
    m = np.zeros((ROWS, COLS), bool)
    m[round(top * ROWS):, round((0.5 - half) * COLS):round((0.5 + half) * COLS)] = True
    m[round(0.6 * ROWS):] = True                                 # shoulders
    monkeypatch.setattr(Ctx, "outline", lambda self, a, b: m)
    monkeypatch.setattr(Ctx, "head", lambda self, t: Head(x=0.5, top=top + 0.05, face_y=0.42, face_r=0.17, tracked=True))
    monkeypatch.setattr(Ctx, "head_mean", lambda self, a, b: self.head(a))
    return m


@pytest.mark.parametrize("top,half", [(0.21, 0.20), (0.26, 0.24), (0.31, 0.15), (0.17, 0.22)])
def test_small_words_are_never_behind_a_cap_the_tracker_missed(tmp_path, monkeypatch, top, half):
    from p1m.recipes import everyword as R
    m = _cap_on(monkeypatch, top, half)
    els = _words(_run(tmp_path, OPTS))
    k, seen = 1080 / 1920, 0
    for e in els:
        p = e["props"]["everyword"]
        if p.get("light"):
            continue
        h = 0.7 * p["size"] * k
        box = (e["x"] - p["fit"] / 2, e["x"] + p["fit"] / 2, e["y"] - h / 2, e["y"] + h / 2)
        if e["layer"] == "behind_subject":
            seen += 1
            assert R._covered(m, box) <= 0.04, p["text"]
        else:                                                    # in front of the cap is fine, of the face is not
            assert box[3] <= 0.42 - 0.8 * 0.17 * k + 0.002 or box[2] >= 0.42 + 0.17 * k - 0.002, p["text"]
    assert seen or top < 0.2


def test_a_small_word_near_the_side_it_comes_from_is_not_cut_off(tmp_path):
    ctx = _run(tmp_path, OPTS)
    side = [e for e in _words(ctx) if e["props"]["everyword"]["from"] in ("left", "right")]
    assert side
    for e in side:
        p = e["props"]["everyword"]
        if p.get("light"):
            continue
        room = e["x"] - p["fit"] / 2 if p["from"] == "left" else 1 - e["x"] - p["fit"] / 2
        assert ew.slide_at(4 / 30, e["end"] - e["start"], p.get("dist", ew.SLIDE[0])) <= max(room, 0.02) + 0.002


def test_the_slide_is_the_one_the_renderer_draws():
    import re
    from pathlib import Path
    src = (Path(__file__).parents[1] / "remotion/src/elements/EveryWord.tsx").read_text(encoding="utf-8")
    nums = re.search(r"const SLIDE = \[([^\]]+)\]", src).group(1)
    assert [float(v) for v in nums.split(",")] == list(ew.SLIDE)


def _tl(*els, music=None):
    from p1m.timeline.schema import Timeline
    return Timeline.model_validate({"project": "t", "output": {"width": 180, "height": 320, "fps": 24},
                                    "sources": {"s": {"path": "x.mp4"}}, "graphics": list(els),
                                    "clips": [{"id": "c1", "source": "s", "src_in": 0, "src_out": 3}],
                                    "audio": {"music": music or []}})


def test_the_check_stops_a_word_that_the_edge_cuts_while_it_comes_in():
    kw = dict(y=0.3, size=0.08, layer="behind_subject", from_="right", fit=0.07)
    assert [p["key"].split(":")[0] for p in check_captions(_tl(ew.word("a", "I'll", 0, 2, x=0.925, **kw)))] == ["clipped"]
    assert check_captions(_tl(ew.word("a", "I'll", 0, 2, x=0.925, dist=0.1, **kw))) == []
    assert check_captions(_tl(ew.word("a", "I'll", 0, 2, x=0.7, **kw))) == []


def test_the_render_measures_words_hidden_behind_the_person(tmp_path):
    import cv2
    import numpy as np

    from p1m.jobs.caption_check import check_hidden
    from p1m.render.composite import hidden_words
    pic = np.zeros((320, 180, 4), np.uint8)
    pic[96:, 60:120, 3] = 255                                    # a person in the middle, from 30 % down
    for f in range(48):
        cv2.imwrite(str(tmp_path / f"{f:06d}.png"), pic)
    kw = dict(size=0.105, layer="behind_subject", fit=0.3)
    tl = _tl(ew.word("under", "to do that", 0, 2, x=0.5, y=0.4, **kw), ew.word("above", "or five", 0, 2, x=0.5, y=0.2, **kw),
             ew.word("beside", "and", 0, 2, x=0.17, y=0.4, **kw),
             ew.word("wide", "years", 0, 2, x=0.5, y=0.4, size=0.33, layer="behind_subject", fit=0.84, pair=ew.tones("#1877F2")),
             ew.word("lost", "will", 0, 2, x=0.5, y=0.4, size=0.2, layer="behind_subject", fit=0.35, pair=ew.tones("#1877F2")))
    found = hidden_words(tl, tmp_path, list(range(48)), 24)
    assert {x["id"] for x in found} == {"under", "lost"}
    assert [p["key"].split(":")[0] for p in check_hidden(tl, found)] == ["hidden", "hidden"]
    assert check_hidden(_tl(), found) == []                      # the word is gone from the edit


def test_the_music_stays_at_one_level_in_this_style():
    from p1m.jobs.caption_check import check_music
    from p1m.timeline.ops import update_music
    music = [{"id": "mus1", "path": "m.mp3", "gain_db": -12, "license": "CC0"}]
    tl = _tl(ew.word("a", "hey", 0, 2, x=0.5, y=0.3, size=0.2, layer="foreground"), music=music)
    assert [p["key"] for p in check_music(tl)] == ["music:mus1"]
    tl = update_music(tl, "mus1", steady=True)
    assert check_music(tl) == [] and tl.audio.music[0].gain_db == -12
    assert check_music(_tl(music=music)) == []                   # other styles keep ducking


def test_a_still_past_the_end_of_the_clip_does_not_lose_the_others(tmp_path, monkeypatch):
    import numpy as np

    from p1m.masking import outline as ol
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"x" * 100)
    asked = []

    def cut(src, ks, track, model):
        asked.append(ks)
        return {k: np.ones((4, 4), bool) for k in ks if k < 8}      # the clip is 2 s long
    monkeypatch.setattr(ol, "_cut", cut)
    assert sorted(ol.outlines(clip, [0.0, 1.0, 1.75, 2.0], {}, tmp_path / "c")) == [0, 4, 7]
    assert sorted(ol.outlines(clip, [0.0, 1.0, 1.75, 2.0], {}, tmp_path / "c")) == [0, 4, 7] and asked[1] == [8]
