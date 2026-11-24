"""Cut static Inter instances (libass handles static TTFs reliably). Usage: python -I make_inter_statics.py <dl_dir> <out_dir>"""
import sys
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

src, out = Path(sys.argv[1]), Path(sys.argv[2])
JOBS = [("Inter-VF.ttf", 600, False, "SemiBold"), ("Inter-VF.ttf", 700, False, "Bold"),
        ("Inter-Italic-VF.ttf", 500, True, "Medium Italic"), ("Inter-Italic-VF.ttf", 600, True, "SemiBold Italic")]
for fn, wght, italic, style in JOBS:
    vf = TTFont(src / fn)
    f = instantiateVariableFont(vf, {"wght": wght, "opsz": 32}, updateFontNames=False)
    # explicit, libass/fontconfig-friendly names: family "Inter Display", RIBBI-style subfamily via typographic names
    name = f["name"]
    fam, full = "Inter Display", f"Inter Display {style}"
    ps = "InterDisplay-" + style.replace(" ", "")
    legacy_fam = fam if style in ("Bold", "Italic", "Bold Italic", "Regular") else f"{fam} {style.replace(' Italic', '')}"
    legacy_sub = ("Bold " if style == "Bold" else "") + ("Italic" if italic else ("" if style == "Bold" else "Regular"))
    legacy_sub = legacy_sub.strip() or "Regular"
    for rec_id, val in ((1, legacy_fam), (2, legacy_sub), (4, full), (6, ps), (16, fam), (17, style), (3, ps)):
        name.setName(val, rec_id, 3, 1, 0x409)
        name.setName(val, rec_id, 1, 0, 0)
    for rec_id in (21, 22, 25):  # drop WWS / variations PS prefix names left over from the VF
        name.removeNames(nameID=rec_id)
    os2 = f["OS/2"]
    os2.usWeightClass = wght
    os2.fsSelection = (os2.fsSelection & ~0b1100001) | (0b1 if italic else 0) | (0b100000 if style == "Bold" else 0)
    if not italic and style != "Bold":
        os2.fsSelection |= 0b1000000  # REGULAR bit for non-RIBBI weights within their legacy family
    f["head"].macStyle = (0b10 if italic else 0) | (0b1 if style == "Bold" else 0)
    dst = out / f"{ps}.ttf"
    f.save(dst)
    print(dst.name, "|", legacy_fam, "|", legacy_sub, "| typo:", fam, style, "| wght", wght)
