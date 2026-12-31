"""Cut "P1M Everyword", the caption font of the Every Word and Glass styles, from Montserrat (SIL OFL 1.1, no reserved name).

Static weights with Montserrat's own round `a` (ss01) as the default letter, plus three small changes measured on
the reference reel: a straight-legged y, narrow straight quote marks, and nothing else.
Usage: python scripts/make_everyword_font.py   (writes library/fonts/everyword/)"""
from pathlib import Path

from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[1] / "library" / "fonts"
FAMILY = "P1M Everyword"
WEIGHTS = {800: ("ExtraBold", 840), 700: ("Bold", 725), 600: ("SemiBold", 640), 500: ("Medium", 500), 400: ("Light", 385)}   # 400/500/600: Glass; css weight: (style, Montserrat weight drawn)
NARROW = 0.96                              # the reel's letters are a touch narrower than Montserrat's


def poly(pen, pts):
    pen.moveTo(pts[0])
    for p in pts[1:]:
        pen.lineTo(p)
    pen.closePath()


def straight_y(f, weight):
    """v's two arms, with the right one carried straight on below the baseline."""
    gs = f.getGlyphSet()
    from fontTools.pens.recordingPen import RecordingPen
    rec = RecordingPen()
    gs["v"].draw(rec)
    p = [a[0] for op, a in rec.value if op in ("moveTo", "lineTo")]
    # v: 0 bottom-left, 1 top-left, 2 left arm top-right, 3 crotch(L), 4 crotch(R), 5 right arm top-left, 6 top-right, 7 bottom-right
    (blx, _), (tlx, xh), (trx, _), _, (cx, cy), (rlx, _), (rrx, _), (brx, _) = p[:8]
    k = (rrx - brx) / xh                       # slope of the right arm
    d = -205
    left = lambda y: rlx - k * (xh - y)
    right = lambda y: rrx - k * (xh - y)
    m = (blx - tlx) / xh                       # slope of the left arm's outer edge
    yj = (left(0) - blx) / (-m - k)            # where that edge meets the right arm's inner edge
    pen = TTGlyphPen(None)
    r = lambda pts: [(round(x), round(y)) for x, y in pts]
    poly(pen, r([(tlx, xh), (trx, xh), (left(cy) + 40, cy), (left(yj), yj)]))
    poly(pen, r([(rlx, xh), (rrx, xh), (right(d), d), (left(d), d)]))
    f["glyf"]["y"] = pen.glyph()
    f["hmtx"]["y"] = (f["hmtx"]["v"][0], round(tlx))


def quotes(f, weight):
    w = 82 if weight >= 750 else 70 if weight >= 650 else 62 if weight >= 550 else 52 if weight >= 450 else 42
    top, bot, gap = 725, 435, 150
    for name, n in (("quotesingle", 1), ("quotedbl", 2)):
        pen = TTGlyphPen(None)
        for i in range(n):
            x = 45 + i * gap
            poly(pen, [(x, top), (x + w, top), (x + w, bot), (x, bot)])
        f["glyf"][name] = pen.glyph()
        f["hmtx"][name] = (90 + w + (n - 1) * gap, 45)


def narrow(f):
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    from fontTools.pens.transformPen import TransformPen
    gs, new = f.getGlyphSet(), {}
    for g in f.getGlyphOrder():
        rec = DecomposingRecordingPen(gs)
        gs[g].draw(rec)
        pen = TTGlyphPen(None)
        rec.replay(TransformPen(pen, (NARROW, 0, 0, 1, 0, 0)))
        new[g] = pen.glyph()
    for g, gl in new.items():
        f["glyf"][g] = gl
        aw, _ = f["hmtx"][g]
        gl.recalcBounds(f["glyf"])
        f["hmtx"][g] = (round(aw * NARROW), getattr(gl, "xMin", 0) or 0)
    if "GPOS" in f:                            # kerning is in the same units: scale it with the letters
        from fontTools.ttLib.tables import otTables
        def walk(o, seen):
            if id(o) in seen:
                return
            seen.add(id(o))
            if isinstance(o, otTables.ValueRecord) if hasattr(otTables, "ValueRecord") else o.__class__.__name__ == "ValueRecord":
                for k in ("XAdvance", "XPlacement"):
                    if getattr(o, k, None):
                        setattr(o, k, round(getattr(o, k) * NARROW))
                return
            for v in (vars(o).values() if hasattr(o, "__dict__") else o if isinstance(o, list) else ()):
                if isinstance(v, (list,)) or hasattr(v, "__dict__"):
                    walk(v, seen)
        f["GPOS"].ensureDecompiled(recurse=True)
        walk(f["GPOS"].table, set())


def main():
    out = ROOT / "everyword"
    out.mkdir(exist_ok=True)
    for w, (style, drawn) in WEIGHTS.items():
        f = instantiateVariableFont(TTFont(ROOT / "montserrat" / "Montserrat[wght].ttf"), {"wght": drawn})
        for t in f["cmap"].tables:
            if t.isUnicode():
                t.cmap[ord("a")] = "a.ss01"
                t.cmap[0x2019] = "quotesingle"
                t.cmap[0x201C] = t.cmap[0x201D] = "quotedbl"
        straight_y(f, w)
        quotes(f, w)
        narrow(f)
        for tag in ("GSUB",):                  # default letters are fixed above; no alternates needed
            if tag in f:
                del f[tag]
        name = f["name"]
        for i in (16, 17, 21, 22, 25):
            name.removeNames(nameID=i)
        ps = f"P1MEveryword-{style}"
        for i, v in ((1, f"{FAMILY} {style}"), (2, "Regular"), (3, ps), (4, f"{FAMILY} {style}"), (6, ps), (16, FAMILY), (17, style)):
            name.setName(v, i, 3, 1, 0x409)
        f["OS/2"].usWeightClass = w
        f.save(out / f"{ps}.ttf")
        print(ps, "written")
    (out / "OFL.txt").write_bytes((ROOT / "montserrat" / "OFL.txt").read_bytes())
    (out / "FONTLOG.txt").write_text("P1M Everyword: modified from Montserrat (c) The Montserrat.Git Project Authors, SIL OFL 1.1.\n"
                                     "Changes: static 400/500/600/700/800, round a by default, straight y, narrow straight quotes, 4% narrower.\n", encoding="utf-8")


if __name__ == "__main__":
    main()
