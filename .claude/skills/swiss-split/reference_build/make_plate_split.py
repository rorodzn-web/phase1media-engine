"""Swiss Split plate for EyeFly v2: speaker card in the bottom third, switching to the full-screen 9:16 plate.

Reads phase1media/projects/eyefly-swiss/schedule.json (timeline-time scenes) and maps them to source time through the
pacing-cut clips. Per source frame:
- 'full'  -> the existing 9:16 plate frame (talking_head_eyefly_vplate.mp4, face-tracked crop + extended headroom);
- 'split' -> a canvas in the scene's field colour, with the speaker scaled into the rounded card
  (x 0.067-0.934, y 0.735-0.918) PLUS the source rows above the card (a plain rectangle up to the head top), so the
  engine's SAM 2 subject layer can let the head break out of the card's top edge. The engine lays a field PNG with a
  rounded card-shaped hole on the background layer over this, so the rectangle above the card only shows through
  the presenter's matte.
The originals are only read. Output: talking_head_eyefly_splitplate.mp4 (+ original audio).
Run: phase1media/.venv/Scripts/python.exe make_plate_split.py [--card-only]
--card-only (used by EyeFly v2 v10+): every frame in the card layout, so the subject masks never cross a layout
cut; the timeline then cuts to talking_head_eyefly_vplate.mp4 (a second source) for the full-screen lines.
"""
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np

from make_plate import face_x_track

HERE = Path(__file__).parent
SRC = HERE / "talking_head_eyefly.mp4"
VPLATE = HERE / "talking_head_eyefly_vplate.mp4"
import sys
CARD_ONLY = "--card-only" in sys.argv   # every frame in the card layout (v2 timeline uses the 9:16 plate as a 2nd source for full-screen lines)
OUT = HERE / ("talking_head_eyefly_cardplate.mp4" if CARD_ONLY else "talking_head_eyefly_splitplate.mp4")
SCHED = json.loads(Path("Z:/Phase1Media-Editor/phase1media/projects/eyefly-swiss/schedule.json").read_text())
W, H = 1080, 1920
CARD = SCHED["card"]
CX0, CX1 = round(CARD["x0"] * W), round(CARD["x1"] * W)          # 72 .. 1009
CY0, CY1 = round(CARD["y0"] * H), round(CARD["y1"] * H)          # 1411 .. 1763
RAD = round(CARD["radius_w"] * W)
S = 0.64                       # source -> output scale (head ~0.09 H, close to the layout reference)
HEAD_TOP_SRC = 45              # source row of the head top (person box top 0.042 H)
BREAKOUT = 58                  # output px the head top sits above the card top
CARD_SRC_TOP = HEAD_TOP_SRC + BREAKOUT / S                          # source row at the card's top edge (~152)
SRC_W = (CX1 - CX0) / S                                           # ~1733 source px across the card
SRC_BOTTOM = CARD_SRC_TOP + (CY1 - CY0) / S                       # ~804
EXTRA_ABOVE = CARD_SRC_TOP                                        # show source rows 0..card top above the card


def hex_bgr(h):
    return (int(h[5:7], 16), int(h[3:5], 16), int(h[1:3], 16))


def tl_of_src(s):
    for a, b, t0 in SCHED["clips"]:
        if a - 1e-6 <= s < b:
            return t0 + (s - a)
    return None


def scene_at(t):
    for sc in SCHED["scenes"]:
        if sc["start"] - 1e-6 <= t < sc["end"]:
            return sc
    return SCHED["scenes"][-1]


def card_mask():
    m = np.zeros((H, W), np.uint8)
    # rounded rect (antialiased via supersampling)
    k = 4
    big = np.zeros(((CY1 - CY0) * k, (CX1 - CX0) * k), np.uint8)
    cv2.rectangle(big, (RAD * k, 0), ((CX1 - CX0 - RAD) * k, (CY1 - CY0) * k - 1), 255, -1)
    cv2.rectangle(big, (0, RAD * k), ((CX1 - CX0) * k - 1, (CY1 - CY0 - RAD) * k), 255, -1)
    for cx, cy in ((RAD, RAD), (CX1 - CX0 - RAD, RAD), (RAD, CY1 - CY0 - RAD), (CX1 - CX0 - RAD, CY1 - CY0 - RAD)):
        cv2.circle(big, (cx * k, cy * k), RAD * k, 255, -1, lineType=cv2.LINE_AA)
    m[CY0:CY1, CX0:CX1] = cv2.resize(big, (CX1 - CX0, CY1 - CY0), interpolation=cv2.INTER_AREA)
    # the rectangle above the card (source rows above the card top) - covered by the field PNG in the engine
    top = int(round(CY0 - EXTRA_ABOVE * S))
    m[top:CY0 + RAD, CX0:CX1] = 255
    return m.astype(np.float32)[..., None] / 255.0, top


def main():
    cap = cv2.VideoCapture(str(SRC))
    vp = cv2.VideoCapture(str(VPLATE))
    fps = cap.get(cv2.CAP_PROP_FPS)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    xs = face_x_track(fps, n)
    mask, top = card_mask()
    region_h = CY1 - top
    ff = subprocess.Popen([
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", "30000/1001",
        "-i", "-", "-i", str(SRC), "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "slow", "-crf", "14",
        "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", "-shortest", str(OUT)], stdin=subprocess.PIPE)
    last = SCHED["scenes"][0]
    counts = {"split": 0, "full": 0}
    for i in range(n):
        ok, f = cap.read()
        ok2, v = vp.read()
        if not ok:
            break
        t = tl_of_src(i / fps)
        sc = scene_at(t) if t is not None else last
        if CARD_ONLY and sc["mode"] == "full":
            sc = dict(sc, mode="split", color=last.get("color") or "#121619")   # never shown; keeps SAM 2 on one layout
        last = sc
        if sc["mode"] == "full" and ok2:
            out = v
        else:
            canvas = np.empty((H, W, 3), np.float32)
            canvas[:] = hex_bgr(sc["color"] or "#121619")
            x0 = int(round(np.clip(xs[i] - SRC_W / 2, 0, 1920 - SRC_W)))
            crop = f[0:int(round(SRC_BOTTOM)), x0:x0 + int(round(SRC_W))]
            sc_img = cv2.resize(crop, (CX1 - CX0, region_h), interpolation=cv2.INTER_AREA).astype(np.float32)
            reg = canvas[top:CY1, CX0:CX1]
            mm = mask[top:CY1, CX0:CX1]
            canvas[top:CY1, CX0:CX1] = reg * (1 - mm) + sc_img * mm
            out = np.clip(canvas, 0, 255).astype(np.uint8)
        counts[sc["mode"]] += 1
        ff.stdin.write(out.tobytes())
    ff.stdin.close()
    ff.wait()
    print("->", OUT, counts, f"scale {S}, card px x {CX0}-{CX1} y {CY0}-{CY1}, region top {top}")


if __name__ == "__main__":
    main()
