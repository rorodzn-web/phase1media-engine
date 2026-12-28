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
