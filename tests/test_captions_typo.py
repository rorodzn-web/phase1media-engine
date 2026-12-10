"""Mixed-typography captions: roles, stacked lines, gradients (libass band clips), reveal + blur-in, pagination ops."""
import re

import numpy as np
import pytest

from p1m.captions.ass import _Layout, build_ass, gradient_at, item_events, resolve_word
from p1m.captions.build import build_items
from p1m.captions.fonts import libass_dir, resolve
from p1m.timeline import ops
from p1m.timeline.schema import CaptionItem, CaptionStyle, CaptionWord, Output, Timeline
from p1m.util import ffmpeg_base, ffmpeg_filter_path, run

ROLES = {
    "emphasis": {"font_family": "DM Serif Display", "font_weight": 400, "italic": False, "case": "lower", "scale": 2.5,
                 "gradient": ["#FF0000", "#0000FF"], "outline": False, "break_before": True},
    "accent": {"font_family": "DM Serif Display", "italic": False, "color": "#00FF00", "break_before": True},
    "number": {"font_family": "Inter Display", "font_weight": 700, "italic": False, "scale": 1.3},
}


def style(**kw) -> CaptionStyle:
    base = dict(mode="reveal", animation="blur_in", font_family="Inter Display", font_weight=500, italic=True,
                uppercase=False, lowercase=True, outline_width=0, roles=ROLES, position_y=0.5)
    return CaptionStyle(**{**base, **kw})


def item(words) -> CaptionItem:
    ws = [CaptionWord(text=t, start=i * 0.4, end=i * 0.4 + 0.35, emphasis=e, role=r)
          for i, (t, e, r) in enumerate(words)]
    return CaptionItem(id="c", start=0, end=len(words) * 0.4, words=ws)


IT = item([("Give", False, None), ("your", False, None), ("CHILD", True, None), ("in", False, None),
           ("2027", False, None), ("forever", False, "accent")])


def test_roles_resolve_fonts_case_and_gradient():
    st = style()
    t = [resolve_word(st, w) for w in IT.words]
    assert (t[0].family, t[0].italic, t[0].text) == ("Inter Display", True, "give")
    assert t[0].path == resolve("Inter Display", 500, True)["path"]  # the real italic face, not a synthesised one
    assert (t[2].family, t[2].italic, t[2].text, t[2].scale) == ("DM Serif Display", False, "child", 2.5)
    assert t[2].gradient == ["#FF0000", "#0000FF"] and not t[2].outline
    assert (t[4].role, t[4].weight, t[4].italic) == ("number", 700, False)  # numerals get the number role
    assert (t[5].role, t[5].color) == ("accent", "#00FF00")


def test_stacked_lines_layout_and_export():
    lay = _Layout(Output(), style(), IT)
    assert [ln.words for ln in lay.lines] == [[0, 1], [2, 3, 4], [5]]  # break before each break_before role word
    ys = [ln.y for ln in lay.lines]
    assert ys == sorted(ys) and abs(sum(ys) / 3 - 960) < 200
    ex = lay.export()
    assert len(ex["lines"]) == 3 and ex["lines"][1]["words"] == [2, 3, 4]


def test_reveal_mode_steps_blur_and_bands():
    st = style()
    ev = item_events(Output(), st, IT)
    base = [e for e in ev if e.startswith("Dialogue: 0,")]
    bands = [e for e in ev if e.startswith("Dialogue: 1,")]
    # step i shows lines that have a visible word: 1 + 1 + 2 + 2 + 2 + 3 = 11 base events
    assert len(base) == 11
    first = base[0]
    assert "\\blur9\\t(0," in first and first.count("\\alpha&HFF&") >= 2  # "give" appears, "your" still hidden
    assert bands and all("\\clip(" in b for b in bands)
    assert len(bands) % 12 == 0  # 12 gradient bands per step in which "child" is visible


def test_phrase_and_highlight_modes_still_work():
    for mode in ("phrase", "highlight", "word"):
        ev = item_events(Output(), style(mode=mode, animation="pop"), IT)
        assert ev and all(e.startswith("Dialogue:") for e in ev)


def test_gradient_renders_top_to_bottom_in_libass(tmp_path):
    """Real libass render: the gradient word's ink is red at the top and blue at the bottom."""
    out = Output(width=1080, height=1920)
    it = item([("child", True, None)])
    tl = Timeline.model_validate({"project": "t", "output": out.model_dump(), "sources": {"s": {"path": "x.mp4"}},
                                  "clips": [{"id": "c1", "source": "s", "src_in": 0, "src_out": 2}],
                                  "captions": {"style": style(mode="phrase", animation="none").model_dump(),
                                               "items": [it.model_dump()]}})
    ass = tmp_path / "g.ass"
    ass.write_text(build_ass(tl), encoding="utf-8")
    raw = run(ffmpeg_base() + ["-f", "lavfi", "-i", "color=black:s=1080x1920:d=0.5", "-ss", "0.2", "-vf",
                               f"ass={ffmpeg_filter_path(ass)}:fontsdir={ffmpeg_filter_path(libass_dir())}",
                               "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]).stdout
    img = np.frombuffer(raw, np.uint8).reshape(1920, 1080, 3).astype(int)
    ink = img.sum(axis=2) > 120
    rows = np.nonzero(ink.any(axis=1))[0]
    assert len(rows) > 50, "nothing rendered"
    top, bot = rows[0] + 4, int(rows[0] + (rows[-1] - rows[0]) * 0.75)  # bottom of x-height region (no descenders)
    r_top, b_top = img[top][ink[top]][:, 0].mean(), img[top][ink[top]][:, 2].mean()
    r_bot, b_bot = img[bot][ink[bot]][:, 0].mean(), img[bot][ink[bot]][:, 2].mean()
    assert r_top > b_top + 60 and b_bot > r_bot + 40, (r_top, b_top, r_bot, b_bot)


def test_gradient_at():
    assert gradient_at(["#000000", "#FFFFFF"], 0) == "#000000"
    assert gradient_at(["#000000", "#FFFFFF"], 1) == "#FFFFFF"
    assert gradient_at(["#FF0000", "#00FF00", "#0000FF"], 0.5) == "#00FF00"


def test_end_page_on_emphasis_keeps_numbers_with_units():
    words = [{"text": t, "start": i * 0.3, "end": i * 0.3 + 0.25, "source": "s", "clip": "c"} for i, t in
             enumerate(["give", "your", "family", "a", "home", "listed", "at", "$1.2", "million."])]
    pages = build_items(words, style(max_words=8, max_chars=60, end_page_on_emphasis=True),
                        keywords={"family", "home"})
    texts = [[w.text for w in p.words] for p in pages]
    assert texts[0] == ["give", "your", "family"] and texts[1] == ["a", "home"]
    assert ["$1.2", "million"] == texts[2][-2:]


def _tl_with_pages():
    st = style()
    items = [item([("what", False, None), ("if", False, None), ("you", False, None)]).model_copy(update={"id": "cap001"}),
             CaptionItem(id="cap002", start=1.2, end=2.0, words=[CaptionWord(text="child", start=1.2, end=1.6)])]
    return Timeline.model_validate({"project": "t", "sources": {"s": {"path": "x.mp4"}},
                                    "clips": [{"id": "c1", "source": "s", "src_in": 0, "src_out": 3}],
                                    "captions": {"style": st.model_dump(), "items": [i.model_dump() for i in items]}})


def test_split_and_merge_caption_ops():
    tl = _tl_with_pages()
    t2 = ops.split_caption(tl, "cap001", 2)
    assert [[w.text for w in i.words] for i in t2.captions.items] == [["what", "if"], ["you"], ["child"]]
    assert t2.captions.items[0].end == t2.captions.items[1].start == t2.captions.items[1].words[0].start
    ids = [i.id for i in t2.captions.items]
    t3 = ops.merge_captions(t2, ids[1:])
    assert [[w.text for w in i.words] for i in t3.captions.items] == [["what", "if"], ["you", "child"]]
    with pytest.raises(Exception):
        ops.merge_captions(t3, [ids[0], ids[2]])  # not consecutive / missing


def test_emphasize_word_with_role():
    tl = ops.emphasize_word(_tl_with_pages(), "child", role="accent")
    w = tl.captions.items[1].words[0]
    assert w.emphasis and w.role == "accent"
    with pytest.raises(Exception):
        ops.emphasize_word(tl, "child", role="nope")


def test_ass_states_font_weight_italic_on_every_word():
    ev = item_events(Output(), style(mode="phrase", animation="none"), IT)
    spans = re.findall(r"\{\\fn[^}]*\}", "".join(ev))
    assert spans and all("\\b" in s and "\\i" in s for s in spans)



def test_word_mode_exports_single_word_layouts_like_libass():
    """Word mode: the Remotion preview must lay out each word on its own (as ass.item_events does), not shrink
    every word to fit the whole page (regression: long pages drew tiny words in the compositor)."""
    from p1m.render.composite import export_captions
    words = "we have finally tuned this thing to like it works and it crushes".split()
    ws = [CaptionWord(text=t, start=i * 0.3, end=i * 0.3 + 0.25) for i, t in enumerate(words)]
    long_item = CaptionItem(id="c0", start=0, end=len(words) * 0.3, words=ws)
    st = CaptionStyle(mode="word", max_words=1, font_family="Montserrat", font_weight=800, font_size=0.115,
                      animation="none", position_y=0.6, outline_width=0)
    tl = Timeline.model_validate({"project": "t", "output": {"width": 1080, "height": 1920},
                                  "sources": {"s": {"path": "x.mp4"}},
                                  "clips": [{"id": "c1", "source": "s", "src_in": 0, "src_out": 5}],
                                  "captions": {"style": st.model_dump(), "items": [long_item.model_dump()]}})
    d = tl.model_dump(mode="json")
    export_captions(tl, d)
    it = d["captions"]["items"][0]
    assert it["layout"]["fit"] < 0.5                      # the page as a whole would be shrunk...
    wl = it["word_layouts"]
    assert len(wl) == len(words)
    for w, lay in zip(words, wl):                         # ...but each word is laid out alone, like libass
        single = long_item.model_copy(update={"words": [next(x for x in ws if x.text == w)]})
        assert lay == _Layout(tl.output, st, single).export()
        assert lay["fit"] == 1.0 and len(lay["lines"]) == 1
        assert abs(lay["y"] - 0.6) < 0.02


def test_non_word_modes_export_no_word_layouts():
    from p1m.render.composite import export_captions
    st = style(mode="phrase")
    tl = Timeline.model_validate({"project": "t", "sources": {"s": {"path": "x.mp4"}},
                                  "clips": [{"id": "c1", "source": "s", "src_in": 0, "src_out": 3}],
                                  "captions": {"style": st.model_dump(), "items": [IT.model_dump()]}})
    d = tl.model_dump(mode="json")
    export_captions(tl, d)
    assert "word_layouts" not in d["captions"]["items"][0]
