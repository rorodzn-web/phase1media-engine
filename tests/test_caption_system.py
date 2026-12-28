"""Custom captions (2026-12-12, v2 2026-12-13): options, paint, catalog section, and the full custom layout on a
synthetic timeline (no project files, no renders)."""
import copy

import pytest

from p1m.recipes import caption_system as CS
from p1m.recipes.beats import load_beats
from p1m.recipes.caption_system import (COLORS, LOOKS, PAY_FONTS, PLACEMENTS, SMALL_FONTS, Options, catalog_section,
                                        custom, flat_hex, paint, split_lines)
from p1m.recipes.context import Ctx
from p1m.timeline.batch import apply_batch
from p1m.timeline.schema import Timeline
from p1m.recipes.catalog import catalog
from p1m.recipes.styles import STYLES


def test_options_fill_in_the_looks_defaults():
    o = Options.from_dict({"look": "dusk"})
    assert (o.color, o.finish, o.placement) == ("dusk", "glow", "stacked")
    assert Options.from_dict({"look": "bold", "words": 4}).words == 5
    assert Options.from_dict({"look": "bold", "words": 1}).words == 1


@pytest.mark.parametrize("bad", [{"look": "nope"}, {"color": "nope"}, {"finish": "matte"}, {"placement": "moon"},
                                 {"white_finish": "neon"}])
def test_unknown_choices_are_rejected(bad):
    with pytest.raises(KeyError):
        Options.from_dict({"look": "gold_page", **bad})


def test_flat_colours_match_the_board():
    assert flat_hex(["#FFE07A", "#F5A524"], None) == "#FAC34F"      # honey: even mix of two
    assert flat_hex(["#EADFFF", "#A98BE0", "#6E4AA8"], None) == "#A98BE0"   # lavender: middle stop
    assert flat_hex(None, "#F15A07") == "#F15A07"


def test_paint_per_finish():
    assert paint("honey", "glow")["glow"] == {"color": "#F5A52466", "blur": 14}
    assert paint("honey", "standard")["grad"]["colors"] == ["#FFE07A", "#F5A524"]
    assert paint("honey", "standard")["shadow"] is True
    flat = paint("honey", "flat")
    assert flat["grad"] is None and flat["glow"] is None and flat["color"] == "#FAC34F"
    assert paint("white", "glow")["glow"]["color"] == "#FFFFFF59"


def test_split_lines_caps_words_on_screen():
    assert split_lines([[0, 1, 2, 3, 4]], 3) == [[0, 1, 2], [3, 4]]
    assert split_lines([[0, 1]], 1) == [[0], [1]]


def test_catalog_exports_the_caption_system_and_the_custom_card():
    sec = catalog_section()
    assert len(sec["colors"]) == len(COLORS) == 25
    assert {l["id"] for l in sec["looks"]} == set(LOOKS)                        # v2 looks are render-checked
    listed = {p["id"] for p in sec["placements"]}
    assert set(PLACEMENTS) <= listed and "headroom" in listed and "shoulder" not in listed
    cat = catalog()
    assert "caption_system" in cat
    assert any(c["id"] == "custom" for c in cat["captions"])
    assert "custom" not in STYLES["swiss_split"].captions_allowed         # Swiss keeps its own typed captions
    assert all("custom" in STYLES[s].captions_allowed for s in ("talking_head", "page_cuts", "property_promo"))


# ---------------------------------------------------------------- v2 (HQ Captions step: placement, fonts, colours)
WORDS = [("This", 0.1, 0.3), ("home", 0.32, 0.6), ("just", 0.62, 0.8), ("sold", 0.82, 1.3), ("in", 1.6, 1.7),
         ("nine", 1.72, 1.95), ("days", 1.97, 2.4), ("for", 2.5, 2.6), ("the", 2.62, 2.7), ("asking", 2.72, 3.1),
         ("price.", 3.12, 3.6)]
BEATS = {"heroes": [{"word": 3, "text": "SOLD", "until": 2.4}]}


class _Proj:
    def __init__(self, root):
        self.root, self.meta = root, {"sources": {}}

    def dir(self, key):
        return self.root / key


def _run(tmp_path, opts: dict, intensity="balanced"):
    ws = [{"text": t, "start": a, "end": b} for t, a, b in WORDS]
    tl = Timeline.model_validate({"project": "t", "sources": {"s": {"path": "x.mp4"}},
                                  "clips": [{"id": "c001", "source": "s", "src_in": 0.0, "src_out": 3.8}],
                                  "captions": {"items": [{"id": "cap000", "start": 0.1, "end": 3.6, "words": ws}]},
                                  "output": {"width": 1080, "height": 1920}})
    words = [{"i": i, "text": w["text"], "start": w["start"], "end": w["end"]} for i, w in enumerate(ws)]
    ctx = Ctx(project=_Proj(tmp_path), tl=tl, words=words, end=round(tl.duration, 3), width=1080, height=1920,
              cuts=[], caption_options=opts)
    custom(ctx, load_beats(ctx, copy.deepcopy(BEATS), intensity), intensity)
    apply_batch(tl, {}, {"steps": ctx.steps})                     # the plan must still be valid
    return ctx


def _els(ctx):
    return [s["args"]["element"] for s in ctx.steps if s["op"] == "add_graphic"]


def _span(e):
    return e["props"]["spans"][0]


def test_v2_fields_are_optional_and_old_style_key_is_ignored(tmp_path):
    base = _run(tmp_path, {"look": "gold_page"})
    again = _run(tmp_path, {"look": "gold_page", "style": "depth_split", "offsets": {}})
    assert _els(base) == _els(again)
    assert not any("_cap" in e for e in _els(base))                 # role tags never reach the timeline


def test_mixed_fonts_replace_the_looks_families(tmp_path):
    ctx = _run(tmp_path, {"look": "gold_page", "pay_font": "bebas", "small_font": "inter", "small_weight": 300})
    fams = {(_span(e)["font"], _span(e)["weight"]) for e in _els(ctx)}
    assert ("Bebas Neue", 400) in fams and ("Inter", 300) in fams
    assert not any(f in ("League Spartan", "Poppins") for f, _ in fams)
    o = Options.from_dict({"look": "p1m1", "pay_font": "montserrat"})
    assert o.pay_role()["f"] == "Montserrat" and "i" not in o.pay_role()          # italic comes from the font
    assert Options.from_dict({"look": "gold_page", "pay_font": "instrument_serif"}).pay_role()["i"] is True
    assert Options.from_dict({"look": "gold_page", "small_font": "caveat"}).small_role()["w"] == 700


@pytest.mark.parametrize("bad", [{"pay_font": "comic_sans"}, {"small_font": "nope"},
                                 {"small_font": "poppins", "small_weight": 300}, {"small_weight": 950}])
def test_unknown_fonts_and_weights_are_rejected(bad):
    with pytest.raises(KeyError):
        Options.from_dict({"look": "gold_page", **bad})


def test_font_lists_match_hq_and_are_bundled():
    from p1m.captions.fonts import resolve
    assert len(PAY_FONTS) == 18 and len(SMALL_FONTS) == 9
    for fam, w, it in PAY_FONTS.values():
        assert resolve(fam, w, it), fam
    for fam, ws in SMALL_FONTS.values():
        assert resolve(fam, ws[0]), fam
    for look in LOOKS.values():
        assert resolve(look["pay"]["f"], look["pay"]["w"]) and resolve(look["small"]["f"], look["small"]["w"])


def test_flat_running_captions_and_finish_labels():
    assert CS.FINISHES["standard"][0] == "Soft shadow" and CS.WHITE_FINISHES["glow"][0] == "Soft glow"
    assert CS._white(Options.from_dict({"white_finish": "flat"})) == {"color": "#FFFFFF", "glow": None,
                                                                      "shadow": False}


@pytest.mark.parametrize("finish", ["standard", "glow", "flat"])
def test_custom_colour_paint(finish):
    solid = paint("honey", finish, {"solid": "#112233"})
    assert solid["grad"] is None
    assert (solid["color"] == "#112233") and (solid["glow"] is None or solid["glow"]["color"] == "#11223366")
    grad = paint("honey", finish, {"gradient": ["#FF0000", "#0000FF"], "angle": 45})
    if finish == "flat":
        assert grad["color"] == "#800080" and grad["grad"] is None
    else:
        assert grad["grad"] == {"colors": ["#FF0000", "#0000FF"], "angle": 45}
    if finish == "glow":
        assert grad["glow"]["color"] == "#80008066"


@pytest.mark.parametrize("bad", [{"solid": "red"}, {"solid": "#12345"}, {"gradient": ["#FFFFFF"]},
                                 {"gradient": ["#FFFFFF"] * 4}, {"gradient": ["#FFFFFF", "#000000"], "angle": 400},
                                 {"solid": "#FFFFFF", "angle": 3}])
def test_bad_custom_colours_are_rejected(bad):
    with pytest.raises(ValueError):
        Options.from_dict({"custom_color": bad})


def test_custom_colour_paints_the_big_words(tmp_path):
    ctx = _run(tmp_path, {"look": "gold_page", "custom_color": {"solid": "#3366FF"}})
    pay = [e for e in _els(ctx) if _span(e)["font"] == "League Spartan"]
    assert pay and all(_span(e).get("color") == "#3366FF" for e in pay)


def test_small_colour_paints_the_running_captions(tmp_path):
    base = _run(tmp_path, {"look": "gold_page"})
    gold = _run(tmp_path, {"look": "gold_page", "small_color": {"solid": "#FAC34F"}, "white_finish": "glow"})
    small = [e for e in _els(gold) if _span(e)["font"] == "Poppins"]
    assert small and all(_span(e)["color"] == "#FAC34F" for e in small)
    assert all(_span(e)["glow"]["color"] == "#FAC34F59" for e in small)
    assert Options.from_dict({"small_color": {"solid": "#ffffff"}}).small_color is None       # white = default
    same = _run(tmp_path, {"look": "gold_page", "small_color": {"solid": "#FFFFFF"}})
    assert _els(same) == _els(base)
    dark = _run(tmp_path, {"look": "gold_page", "small_color": {"solid": "#101010"}})
    assert any("hard to read" in n for n in dark.notes)
    with pytest.raises(ValueError):
        Options.from_dict({"small_color": {"solid": "white"}})


def test_offsets_shift_every_word_of_the_group(tmp_path):
    base = {e["id"]: e for e in _els(_run(tmp_path, {"look": "gold_page", "placement": "above_head"}))}
    moved = _run(tmp_path, {"look": "gold_page", "placement": "above_head",
                            "offsets": {"small": {"dx": 0.0, "dy": -0.05}}})
    n = 0
    for e in _els(moved):
        b = base[e["id"]]
        if _span(e)["font"] == "Poppins":
            assert e["y"] == pytest.approx(b["y"] - 0.05, abs=1e-3) and e["x"] == pytest.approx(b["x"], abs=1e-3)
            n += 1
        else:
            assert (e["x"], e["y"]) == (b["x"], b["y"])               # big words did not move
    assert n > 0


def test_resize_scales_sizes_and_gaps_around_the_group_centre(tmp_path):
    base = _run(tmp_path, {"look": "gold_page", "placement": "above_head"})
    big = _run(tmp_path, {"look": "gold_page", "placement": "above_head", "offsets": {"small": {"dx": 0, "dy": 0,
                                                                                               "s": 1.2}}})
    bs = {e["id"]: e for e in _els(base)}
    line = [e for e in _els(big) if _span(e)["font"] == "Poppins"]
    first_end = line[0]["end"]
    grp = [e for e in line if e["end"] == first_end]
    assert len(grp) >= 2
    for e in grp:
        assert _span(e)["size"] == pytest.approx(_span(bs[e["id"]])["size"] * 1.2, abs=1e-3)
    gap0 = bs[grp[1]["id"]]["x"] - bs[grp[0]["id"]]["x"]
    assert grp[1]["x"] - grp[0]["x"] == pytest.approx(gap0 * 1.2, abs=2e-3)
    mid0 = (bs[grp[0]["id"]]["x"] + bs[grp[-1]["id"]]["x"]) / 2
    assert (grp[0]["x"] + grp[-1]["x"]) / 2 == pytest.approx(mid0, abs=0.02)


@pytest.mark.parametrize("bad", [{"pay": {"dx": 0.6, "dy": 0}}, {"pay": {"dx": 0, "dy": -0.7}},
                                 {"small": {"dx": 0, "dy": 0, "s": 0.4}}, {"small": {"dx": 0, "dy": 0, "s": 1.7}},
                                 {"words": {"dx": 0, "dy": 0}}, {"pay": {"dx": 0, "dy": 0, "z": 1}}])
def test_bad_offsets_are_rejected(bad):
    with pytest.raises(ValueError):
        Options.from_dict({"offsets": bad})


def test_offsets_keep_words_in_frame_and_note_the_safe_zone(tmp_path):
    ctx = _run(tmp_path, {"look": "gold_page", "placement": "above_head", "offsets": {"pay": {"dx": 0, "dy": -0.5}}})
    pay = [e for e in _els(ctx) if _span(e)["font"] == "League Spartan"]
    for e in pay:
        hh = _span(e)["size"] * 0.7 * 1080 / 1920 / 2
        assert e["y"] - hh >= -1e-3
    assert any("Big words sit under the Reels" in n for n in ctx.notes)


@pytest.mark.parametrize("look", ["swiss", "pp_default", "pp_data", "pp_premium", "pp_hype"])
@pytest.mark.parametrize("placement", list(PLACEMENTS))
def test_new_looks_build_valid_plans_everywhere(tmp_path, look, placement):
    ctx = _run(tmp_path, {"look": look, "placement": placement})
    assert _els(ctx)


def test_catalog_v2_is_gated_until_render_checked(monkeypatch):
    assert {"looks_v2", "fonts", "white_flat", "custom_colors", "small_colors", "offsets"} <= CS.RENDER_CHECKED
    assert "shoulder" not in CS.ALL_PLACEMENTS                         # dropped by the owner 2026-12-13
    assert Options.from_dict({"look": "gold_page", "placement": "shoulder"}).placement == "behind_chest"
    monkeypatch.setattr(CS, "RENDER_CHECKED", set())
    sec = catalog_section()
    assert sec["version"] == 2
    assert sec["safe_zone"] == {"top": 0.1146, "bottom": 0.2188, "left": 0.0556, "right": 0.1296}
    assert "fonts" not in sec and "offsets" not in sec and "custom_colors" not in sec
    assert all(f["id"] != "flat" for f in sec["white_finishes"])
    assert [f["label"] for f in sec["finishes"]] == ["Soft shadow", "Soft glow", "Flat"]
    monkeypatch.setattr(CS, "RENDER_CHECKED", {"looks_v2", "fonts", "white_flat", "custom_colors", "small_colors",
                                               "offsets"})
    sec = catalog_section()
    assert {l["id"] for l in sec["looks"]} == set(LOOKS)
    assert {l.get("source") for l in sec["looks"]} == {None, "library", "pack"}     # studio looks carry no source
    assert len(sec["fonts"]["pay"]) == 18 and len(sec["fonts"]["small"]) == 9
    assert {"italic": True} .items() <= next(f for f in sec["fonts"]["pay"] if f["id"] == "instrument_serif").items()
    assert sec["custom_colors"] and sec["small_colors"] and sec["offsets"]
    assert any(f["id"] == "flat" for f in sec["white_finishes"])


def test_resized_groups_never_clip_a_word(tmp_path):
    """Render check 2026-12-13: big words at 130 % ran off both edges. A group grows at most to the frame width and
    is moved back inside as a whole."""
    from p1m.recipes import kit
    ctx = _run(tmp_path, {"look": "pp_premium", "placement": "behind_chest",
                          "offsets": {"pay": {"dx": 0.3, "dy": 0.0, "s": 1.6}}})
    for e in _els(ctx):
        sp = _span(e)
        w = kit.text_w(sp["text"], sp["size"], sp.get("font", kit.MICRO_F), sp.get("weight", 700))
        assert e["x"] - w / 2 >= 0.03 - 1e-3 and e["x"] + w / 2 <= 0.97 + 1e-3, sp["text"]


# ---------------------------------------------------------------- v2 placements (to-do step 5)
@pytest.mark.parametrize("placement", list(CS.PLACEMENTS_V2) + list(CS.PLACEMENTS_NEED_SECOND))
@pytest.mark.parametrize("look", ["gold_page", "pp_hype", "editorial"])
def test_v2_placements_build_valid_plans(tmp_path, look, placement):
    ctx = _run(tmp_path, {"look": look, "placement": placement, "words": 3})
    els = _els(ctx)
    assert els
    behind = any(e.get("layer") == "behind_subject" for e in els)
    assert behind == CS.ALL_PLACEMENTS[placement].get("mask", False), placement
    for e in els:                                          # running captions stay inside the Reels safe height
        if e["type"] == "text" and e.get("_cap", "small") == "small" and e.get("layer") != "behind_subject":
            assert 0.08 <= e["y"] <= 0.82, (placement, _span(e)["text"], e["y"])
    if placement in CS.PLACEMENTS_NEED_SECOND:
        assert any("needs a second video" in n for n in ctx.notes)


def test_v2_placement_details(tmp_path):
    k = _run(tmp_path, {"look": "gold_page", "placement": "kinetic"})
    assert any(e["type"] == "shape" and e["opacity"] == 0.55 for e in _els(k))           # the frame dims
    lb = _run(tmp_path, {"look": "gold_page", "placement": "letterbox"})
    assert sum(1 for e in _els(lb) if e["type"] == "shape") == 2
    assert all(0.7 < e["y"] < 0.78 for e in _els(lb) if e["type"] == "text")            # words in the band
    hr = _run(tmp_path, {"look": "gold_page", "placement": "headroom"})
    pay = next(e for e in _els(hr) if e.get("layer") == "behind_subject")
    assert pay["y"] < 0.27                                                               # above the head top


@pytest.mark.parametrize("gone,to", [("shoulder", "behind_chest"), ("shoulders_low", "behind_chest"),
                                     ("free_side", "centered"), ("follows_head", "centered"),
                                     ("framing", "above_head"), ("seam", "centered"), ("green", "centered"),
                                     ("split_seam", "centered"), ("green_screen", "centered")])
def test_dropped_placements_are_gone_and_old_picks_still_render(tmp_path, gone, to):
    """Owner 2026-12-13: Free side, Off-centre shoulder, Behind the shoulders, Follows the head, Framing the face,
    Split-screen seam and Green-screen split are no longer offered."""
    assert gone not in CS.ALL_PLACEMENTS
    assert gone not in {p["id"] for p in catalog_section()["placements"]}
    assert Options.from_dict({"look": "gold_page", "placement": gone}).placement == to
    assert _els(_run(tmp_path, {"look": "gold_page", "placement": gone}))


def test_a_comma_in_a_big_chest_number_clears_the_line_below(tmp_path):
    ctx = _run(tmp_path, {"look": "gold_page", "placement": "sandwich"})
    h = type("H", (), {"width": 0.7, "text": "1250"})()
    o = Options.from_dict({"look": "gold_page", "placement": "sandwich"})
    a = CS._chest_fit(ctx, h, o, 0.5, setup=False, below=True)
    h.text = "1,250"
    b = CS._chest_fit(ctx, h, o, 0.5, setup=False, below=True)
    gap = lambda f: f["line_y"] - f["mid"] - f["cap"] / 2                # noqa: E731
    assert gap(b) - gap(a) > 0.1 * b["size"] * 1080 / 1920 and CS._chest_fit(ctx, h, o, 0.5, setup=False, below=False)
