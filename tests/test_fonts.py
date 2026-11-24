"""Caption layout must predict libass text widths: libass sizes fonts by OS/2 win metrics (VSFilter compat)."""
import numpy as np
import pytest

from p1m.captions.fonts import libass_dir, libass_face, line_em, resolve, text_width
from p1m.util import ffmpeg_base, ffmpeg_filter_path, run


def test_line_em_uses_os2_win_metrics():
    assert line_em(resolve("Poppins", 700)["path"]) == pytest.approx(1.762, abs=1e-3)
    assert line_em(resolve("Anton", 400)["path"]) == pytest.approx(1.7334, abs=1e-3)


@pytest.mark.parametrize("family,weight", [("Poppins", 700), ("Anton", 400), ("Archivo Black", 400),
                                           ("Instrument Serif", 400),
                                           # variable fonts: static instance cut on demand at this weight
                                           ("Montserrat", 800), ("Bodoni Moda", 700), ("Inter", 300)])
def test_text_width_matches_libass(tmp_path, family, weight):
    W, H, F, text = 1600, 300, 110, "OCEAN VIEWS 1234"
    libass_face(family, weight, False)  # links static faces / instances variable ones into libass_dir()
    ass = tmp_path / "t.ass"
    ass.write_text(
        "[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding\nStyle: S,%s,%d,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,"
        "100,0,0,1,0,0,5,0,0,0,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
        "Effect, Text\nDialogue: 0,0:00:00.00,0:00:01.00,S,,0,0,0,,{\\pos(%d,%d)\\b%d}%s\n"
        % (W, H, family, F, W // 2, H // 2, weight, text), encoding="utf-8")
    out = run(ffmpeg_base() + ["-f", "lavfi", "-i", f"color=black:s={W}x{H}:d=0.1", "-vf",
                               f"ass={ffmpeg_filter_path(ass)}:fontsdir={ffmpeg_filter_path(libass_dir())}",
                               "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"]).stdout
    cols = np.nonzero(np.frombuffer(out, np.uint8).reshape(H, W).max(axis=0) > 128)[0]
    measured = cols[-1] - cols[0]  # ink width; advance width adds side bearings (a few px)
    assert text_width(text, family, weight, F) == pytest.approx(measured, rel=0.04)


def test_emphasis_font_does_not_leak_to_following_words():
    """libass override tags persist along a line: a word after an emphasis word must switch back explicitly."""
    from p1m.captions.ass import _Layout, _line
    from p1m.timeline.schema import CaptionItem, CaptionStyle, CaptionWord, Output
    st = CaptionStyle(font_family="Poppins", font_weight=700, emphasis_font_family="Anton")
    item = CaptionItem(id="c", start=0, end=1, words=[CaptionWord(text="PRICE", start=0, end=0.5, emphasis=True),
                                                      CaptionWord(text="drop", start=0.5, end=1)])
    line = _line(_Layout(Output(), st, item), item, None, pop=False)
    first, second = line.split(" ", 1)
    assert "\\fnAnton" in first and "\\fnPoppins" in second



def test_variable_font_weights_render_differently_in_libass():
    """Instanced weights are real: Montserrat 300 vs 800 at the same size differ clearly in width."""
    assert text_width("ESTATE", "Montserrat", 800, 100) > text_width("ESTATE", "Montserrat", 300, 100) * 1.04
    a, b = libass_face("Montserrat", 300, False), libass_face("Montserrat", 800, False)
    assert a == b == "Montserrat"
    assert len(list(libass_dir().glob("Montserrat-w*.ttf"))) >= 2


def test_import_fonts(tmp_path, monkeypatch):
    from p1m.captions import fonts as F
    src = resolve("Instrument Serif", 400)["path"]
    monkeypatch.setattr(F, "fonts_dir", lambda: tmp_path / "lib")
    F.index.cache_clear()
    try:
        added = F.import_fonts([src])
        assert added[0]["family"] == "Instrument Serif"
        assert (tmp_path / "lib" / "custom" / "instrumentserif").is_dir()
        assert any(e["family"] == "Instrument Serif" for e in F.index())
        with pytest.raises(Exception):
            F.import_fonts([tmp_path / "nope.txt"])
    finally:
        monkeypatch.undo()
        F.index.cache_clear()
