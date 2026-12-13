"""Custom captions (2026-12-12): options, paint, catalog section (no project needed)."""
import pytest

from p1m.recipes.caption_system import (COLORS, LOOKS, PLACEMENTS, Options, catalog_section, flat_hex, paint,
                                        split_lines)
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
    assert {l["id"] for l in sec["looks"]} == set(LOOKS)
    assert {p["id"] for p in sec["placements"]} == set(PLACEMENTS)
    cat = catalog()
    assert "caption_system" in cat
    assert any(c["id"] == "custom" for c in cat["captions"])
    assert "custom" not in STYLES["swiss_split"].captions_allowed         # Swiss keeps its own typed captions
    assert all("custom" in STYLES[s].captions_allowed for s in ("talking_head", "page_cuts", "property_promo"))
