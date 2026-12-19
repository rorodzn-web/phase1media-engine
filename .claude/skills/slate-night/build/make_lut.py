"""Slate Night grade: writes a look LUT fitted to ONE project's footage (projects/<p>/luts/slate_night.cube).

    .venv\\Scripts\\python.exe .claude\\skills\\slate-night\\build\\make_lut.py <project> [--sample clip.mp4]
            [--strength 1.0] [--background 0.35] [--box 0.25,0.15,0.75,0.6] [--preview out.jpg]
    .venv\\Scripts\\p1m.exe timeline apply <project> set_look_lut '{"lut":"<path printed>"}'

--sample      video the skin is measured on. Default: the first proxy (normal SDR footage). For log or HDR footage pass
              an UNGRADED draft render, because the LUT is applied after the engine's conversion to Rec.709.
--strength    1.0 = the reference look, 0.6 = lighter version, 0 = no change
--background  how much further everything that is not skin is pulled down (0 = only the tone curve)
--bright-room white walls, windows or lamps in shot: near-grey tones are pulled down much less and blend softly into the
              skin, so pale skin, windows and white objects don't break into patches
--after       a .cube already used on the project (white balance): it is baked in first, because a timeline holds one
              look LUT. Pass a --sample rendered WITH that LUT
--box         x0,y0,x1,y1 of the area holding the face, fractions of the frame
Targets measured on the reference reel: blacks L* 0.8-2, shadows a* -2.9 b* -2.5 (slate teal), skin median L* 40-45 with
chroma 15 at hue 45 deg, brightest skin L* ~65, nothing above ~L* 74."""
import argparse
from pathlib import Path

import cv2
import numpy as np

from p1m.project import Project

N = 33
SKIN_L, SKIN_HI, TOP, SKIN_C, SKIN_H = 44.0, 66.0, 74.0, 16.5, 45.0


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def to_lab(bgr):
    return cv2.cvtColor(np.ascontiguousarray(bgr, np.float32).reshape(-1, 1, 3), cv2.COLOR_BGR2LAB).reshape(bgr.shape)


def skin_weight(L, C, h, soft=False):
    """Smooth 0-1 weight of skin-like hues (wraps through red so lips stay with the face)."""
    hw = (h + 40) % 360
    return smooth(hw, 38, 60) * (1 - smooth(hw, 104, 120)) * smooth(C, *((1, 20) if soft else (3, 10))) * (1 - smooth(C, 48, 66))


def measure(path, box):
    cap = cv2.VideoCapture(str(path))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    px = []
    for f in np.linspace(n * 0.05, n * 0.95, 16).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(f))
        ok, im = cap.read()
        if ok:
            H, W = im.shape[:2]
            im = im[int(box[1] * H):int(box[3] * H), int(box[0] * W):int(box[2] * W)]
            px.append(to_lab(cv2.resize(im, (120, 160), interpolation=cv2.INTER_AREA) / 255.0).reshape(-1, 3))
    lab = np.concatenate(px)
    L, C, h = lab[:, 0], np.hypot(lab[:, 1], lab[:, 2]), np.degrees(np.arctan2(lab[:, 2], lab[:, 1])) % 360
    m = (skin_weight(L, C, h) > 0.6) & (L > 25)
    if m.sum() < 400:
        raise SystemExit("not enough skin found: pass --box around the face (or --sample with a clear face)")
    q = np.percentile(L[m], [50, 92])
    hue = np.degrees(np.arctan2(np.median(lab[m, 2]), np.median(lab[m, 1])))
    return {"L50": float(q[0]), "L92": float(q[1]), "C": float(np.median(C[m])), "hue": float(hue), "share": float(m.mean())}


def read_cube(path):
    rows = [ln.split() for ln in Path(path).read_text().splitlines() if ln and (ln[0].isdigit() or ln[0] == "-")]
    v = np.array(rows, np.float32)
    n = round(len(v) ** (1 / 3))
    return v.reshape(n, n, n, 3)                                        # [b, g, r] -> rgb


def apply_cube(bgr, cube):
    from scipy.interpolate import RegularGridInterpolator
    ax = np.linspace(0, 1, cube.shape[0])
    return RegularGridInterpolator((ax, ax, ax), cube)(np.clip(bgr, 0, 1))[:, ::-1].astype(np.float32)


def look(bgr, s, strength, background, bright=False):
    lab = to_lab(bgr)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    C, h = np.hypot(a, b), np.degrees(np.arctan2(b, a)) % 360
    w = skin_weight(L, C, h, bright)
    # tone curve through the clip's own skin tones (monotone, so it can't posterise)
    xs = np.array([0, 4, s["L50"] * 0.5, s["L50"], max(s["L92"], s["L50"] + 6), 100])
    ys = np.array([0.8, 1.4, SKIN_L * 0.40, SKIN_L, SKIN_HI, TOP + 4])
    from scipy.interpolate import PchipInterpolator
    L2 = PchipInterpolator(xs, ys)(np.clip(L, 0, 100))
    grey = 0.25 + 0.75 * smooth(C, 6, 34) if bright else 1.0             # share of the pull-down near-greys get
    L2 = L2 * (1 - background * (1 - w) * grey * smooth(L2, 3, 30))
    # colour: skin keeps its life but muted and turned to 45 deg; the rest loses most colour and leans slate teal
    k_skin = np.clip(SKIN_C / max(s["C"], 1e-3), 0.45, 1.05)
    k = k_skin * w + 0.45 * (1 - w)
    turn = np.radians(np.clip(SKIN_H - s["hue"], -18, 18) * w * 0.8)
    a2 = (a * np.cos(turn) - b * np.sin(turn)) * k
    b2 = (a * np.sin(turn) + b * np.cos(turn)) * k
    tint = smooth(L2, 1, 12) * (1 - smooth(L2, 26, 52)) * (1 - 0.85 * w)
    a2, b2 = a2 - 2.7 * tint - 0.8 * (1 - smooth(L2, 2, 14)), b2 - 2.6 * tint - 0.5 * (1 - smooth(L2, 2, 14))
    out = np.stack([L2, a2, b2], -1).astype(np.float32)
    res = cv2.cvtColor(out.reshape(-1, 1, 3), cv2.COLOR_LAB2BGR).reshape(bgr.shape)
    return np.clip(bgr + (res - bgr) * strength, 0, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--sample")
    ap.add_argument("--strength", type=float, default=1.0)
    ap.add_argument("--background", type=float, default=0.35)
    ap.add_argument("--bright-room", action="store_true")
    ap.add_argument("--after", help="existing .cube to bake in first")
    ap.add_argument("--box", default="0.25,0.12,0.75,0.6")
    ap.add_argument("--preview")
    a = ap.parse_args()
    root = Path(Project.open(a.project).root)
    src = Path(a.sample) if a.sample else sorted((root / "proxies").glob("*.mp4"))[0]
    s = measure(src, [float(v) for v in a.box.split(",")])
    print("measured skin:", {k: round(v, 2) for k, v in s.items()}, "on", src.name)
    n = 65 if a.bright_room or a.after else N
    g = np.linspace(0, 1, n, dtype=np.float32)
    B, G, R = np.meshgrid(g, g, g, indexing="ij")                      # .cube order: red runs fastest
    grid = np.stack([B, G, R], -1).reshape(-1, 3)
    if a.after:
        grid = apply_cube(grid, read_cube(a.after))
    out = look(grid, s, a.strength, a.background, a.bright_room)[:, ::-1]
    dst = root / "luts" / "slate_night.cube"
    dst.parent.mkdir(exist_ok=True)
    dst.write_text(f'TITLE "Slate Night"\nLUT_3D_SIZE {n}\n' + "\n".join("%.6f %.6f %.6f" % tuple(v) for v in out) + "\n")
    print(dst)
    if a.preview:
        cap = cv2.VideoCapture(str(src))
        count, rows = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), []
        for f in (0.1, 0.5, 0.85):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(count * f))
            im = cv2.resize(cap.read()[1], (360, 640)) / np.float32(255)
            rows += [im, look(im.reshape(-1, 3), s, a.strength, a.background, a.bright_room).reshape(im.shape)]
        cv2.imwrite(a.preview, (np.hstack(rows) * 255).astype(np.uint8))


if __name__ == "__main__":
    main()
