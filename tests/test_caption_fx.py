"""The client's text animations on custom captions (2026-12-28): which ones suit a word, how fast, and what stays."""
import pytest

from p1m.graphics.textfx import TEXT_FX, length, validate
from p1m.recipes import caption_fx as CF
from p1m.recipes import caption_system as CS
from p1m.recipes import kit
from p1m.recipes.caption_system import Options, catalog_section, luminance

from test_caption_system import _els, _run


def _word(text="RESULT", dur=1.4, *, x=0.5, size=0.17, layer="behind_subject", font="Montserrat", leaves=True, kind="big",
          setup=False):
    e = {"start": 1.0, "end": 1.0 + dur, "x": x, "y": 0.2, "layer": layer,
         "enter": kit.mv("rise", 0.2), "exit": kit.mv("blur", 0.1) if leaves else dict(kit.NONE),
         "props": {"spans": [{"text": text, "size": size, "font": font, "weight": 900, "color": "#FFC83D"}]}}
    return CF.Word(e, kind, setup)


class _Ctx:
    width, height = 1080, 1920

    def __init__(self):
        self.notes = []


def _apply(words, picks, brand=None, kind="big"):
    els = [w.e for w in words]
    for w in words:
        w.e["_fx"] = w.kind
    ctx = _Ctx()
    used = CF.apply(ctx, els, Options.from_dict({"look": "gold_page", "animations": picks, "brand_colors": brand}), luminance)
    return els, used, ctx


def test_sixty_one_are_offered_and_the_rest_need_words_nobody_said():
    assert len(CF.OFFERED) == 61
    assert set(TEXT_FX) - set(CF.OFFERED) == {"strike_swap", "word_cycle", "circle_text"}
    assert CF.BEHIND_ONLY <= set(CF.OFFERED) and CF.INLINE <= set(CF.OFFERED)
    assert not CF.INLINE & CF.BEHIND_ONLY


@pytest.mark.parametrize("bad", ["pop_in", ["pop_in", 3], ["nope"], ["strike_swap"], list(CF.OFFERED[:11])])
def test_bad_picks_are_refused(bad):
    with pytest.raises((KeyError, ValueError)):
        Options.from_dict({"look": "gold_page", "animations": bad})
    assert Options.from_dict({"look": "gold_page", "animations": ["jelly", "jelly"]}).animations == ["jelly"]


def test_every_animation_fits_the_time_its_word_is_up():
    seen = set()
    for i in CF.OFFERED:
        text = "1,250" if i == "count_up" else "BIG" if i == "kinetic_stack" else "RESULT"
        for dur in (0.5, 0.8, 1.2, 2.5):
            w = _word(text, dur, layer="foreground" if i in CF.FRONT_ONLY else "behind_subject")
            if not w.suits(i):
                continue
            seen.add(i)
            for ent in (None, "pop_in"):
                p = w.plan(i, ent)
                validate({k: v for k, v in p.items()})
                n = len(text)
                used = sum(CF._native(p[s], n) / p[f"{s}_speed"] for s in ("in", "hold", "out") if p.get(s))
                assert used <= dur, (i, dur, p)
    assert seen == set(CF.OFFERED)                       # each of them plays on an ordinary word


def test_nothing_that_spreads_goes_in_front_of_the_person():
    front = _word(layer="foreground")
    assert not any(front.suits(i) for i in CF.BEHIND_ONLY)
    assert front.suits("pop_in") and _word().suits("bounce_drop")
    assert front.suits("count_in") and not _word().suits("count_in")     # its 3-2-1 would be hidden by the head
    key = _word(size=0.08, layer="foreground", kind="key")
    assert {i for i in CF.OFFERED if key.suits(i)} <= CF.INLINE


def test_numbers_length_fonts_and_words_that_stay():
    assert _word("1,250").suits("count_up") and not _word("SOLD").suits("count_up")
    assert not _word("9 DAYS", layer="foreground").suits("count_in")
    assert _word(font="Montserrat").suits("weight_shift") and not _word(font="Anton").suits("weight_shift")
    assert not _word("MASTERCLASS", size=0.1).suits("kinetic_stack")
    assert not _word(leaves=False).suits("gravity_fall")               # it stays up until the cut
    assert not _word(dur=0.3).suits("dust_away")                       # too short to be seen
    assert not _word(setup=True).suits("frame_draw")


def test_a_wide_one_makes_the_word_smaller_and_keeps_it_in_the_frame():
    els, used, _ = _apply([_word("RESULTS", size=0.17)], ["tracking_expand"])
    s = els[0]["props"]["spans"][0]
    assert used == ["tracking_expand"] and s["size"] < 0.17
    wide = kit.text_w(s["text"], s["size"], s["font"], 900) + 0.45 * 6 * s["size"]
    assert wide <= 0.951


def test_boxes_and_waves_keep_off_the_lines_around_the_word():
    def pair(size):
        big, small = _word(size=size, layer="foreground"), _word("about", size=0.05, layer="foreground").e
        small["y"] = 0.2 + 0.45 * size * 9 / 16 + 0.4 * 0.05 * 9 / 16              # a line close under the big word
        ctx = _Ctx()
        big.e["_fx"] = "big"
        used = CF.apply(ctx, [big.e, small], Options.from_dict({"look": "gold_page", "animations": [i]}), luminance)
        return used, big.e["props"]["spans"][0]["size"]
    i = "letter_wave"
    used, size = pair(0.2)
    assert used == [i] and size * CF.TALL[i] <= 0.45 * 0.2 + 1e-3                  # a little smaller, clear of the line
    i = "brush_stroke"
    assert pair(0.2) == ([], 0.2)                                                  # too tall for the gap: another word
    i = "rise"
    assert pair(0.2) == ([], 0.2)                                                  # would climb through that line
    i = "fade_up"
    assert pair(0.2) == ([i], 0.2)


def test_three_a_video_in_turn_with_an_entrance_before_a_leave():
    ws = [_word(dur=1.6) for _ in range(5)]
    for k, w in enumerate(ws):
        w.e["start"] += 2 * k
        w.e["end"] += 2 * k
    els, used, _ = _apply(ws, ["pop_in", "gravity_fall", "light_sweep", "jelly"])
    fx = [e["props"]["textfx"] for e in els]
    assert used == ["pop_in", "gravity_fall", "light_sweep"]                # jelly waits for the next video
    assert [f.get("out") for f in fx] == [None, "gravity_fall", None, None, "gravity_fall"]
    assert all(f["in"] == "pop_in" for f in fx) and fx[2]["hold"] == "light_sweep"
    assert all(e["enter"]["preset"] == "none" for e in els)
    assert els[1]["exit"]["preset"] == "none" and els[0]["exit"]["preset"] == "blur"
    assert all("_fx" not in e for e in els)


def test_colours_come_from_the_brand():
    fx = _apply([_word()], ["pop_in"], ["#FFC83D", "#1E3A8A"])[0][0]["props"]["textfx"]
    assert (fx["accent"], fx["ink"]) == ("#1E3A8A", "#FFFFFF")              # not the word's own colour
    assert _apply([_word()], ["pop_in"], ["#FFC83D"])[0][0]["props"]["textfx"]["accent"] == "#FFFFFF"
    s = _apply([_word()], ["gradient_flow"], ["#1E3A8A"])[0][0]["props"]["spans"][0]
    assert s["gradient"]["colors"] == ["#FFC83D", "#1E3A8A"]                # never the reference's rainbow


def test_no_suitable_pick_keeps_the_usual_movement():
    els, used, ctx = _apply([_word("SOLD")], ["count_up"])
    assert used == [] and "textfx" not in els[0]["props"] and els[0]["enter"]["preset"] == "rise"
    assert "None of the chosen text animations" in ctx.notes[0]


def test_whole_captions_with_and_without(tmp_path):
    plain = _els(_run(tmp_path, {"look": "gold_page"}))
    assert not any("_fx" in e or e["props"].get("textfx") for e in plain)
    for pl in ("behind_chest", "sandwich", "stacked", "upper_third", "centered", "split_card"):
        els = _els(_run(tmp_path, {"look": "gold_page", "placement": pl, "animations": ["pop_in", "sine_wave", "fade_up"]}))
        fx = [e for e in els if e["props"].get("textfx")]
        assert fx and not any("_fx" in e for e in els), pl
        assert all(sum(length(e["props"]["textfx"], x) for x in ("in", "hold", "out")) <= e["end"] - e["start"] for e in fx)
    assert _els(_run(tmp_path, {"look": "gold_page", "placement": "under_speaker", "animations": ["pop_in"]})) == \
        _els(_run(tmp_path, {"look": "gold_page", "placement": "under_speaker"}))


def test_the_catalog_lists_them_once_checked(monkeypatch):
    monkeypatch.setattr(CS, "RENDER_CHECKED", CS.RENDER_CHECKED | {"animations"})
    assert catalog_section()["animations"] == {"max": 10, "per_video": 3, "ids": CF.OFFERED}
    monkeypatch.setattr(CS, "RENDER_CHECKED", CS.RENDER_CHECKED - {"animations"})
    assert "animations" not in catalog_section()
