"""Static artwork for the Swiss Split v2 (own work, CC0):
- field_<name>.png: 1080x1920 colour field with a rounded, antialiased card-shaped hole (the speaker card). Laid on the
  background layer, it hides the plate's rectangle above the card; the SAM 2 subject layer puts the head back on top,
  so the head breaks out of the card.
- dots_<white|ink>.png: a thin dotted circle (1024 px, dots every ~2.2 deg) for the stage diagrams.
Run: ..\\..\\.venv\\Scripts\\python.exe -I make_assets.py
"""
import json
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).parent
A = HERE / "assets"
A.mkdir(exist_ok=True)
S = json.loads((HERE / "schedule.json").read_text())
W, H = 1080, 1920
C = S["card"]
x0, x1, y0, y1 = round(C["x0"] * W), round(C["x1"] * W), round(C["y0"] * H), round(C["y1"] * H)
r = round(C["radius_w"] * W)
K = 4


def hole_alpha():
    big = np.full((H * K, W * K), 255, np.uint8)
    cv2.rectangle(big, ((x0 + r) * K, y0 * K), ((x1 - r) * K, y1 * K), 0, -1)
    cv2.rectangle(big, (x0 * K, (y0 + r) * K), (x1 * K, (y1 - r) * K), 0, -1)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
        cv2.circle(big, (cx * K, cy * K), r * K, 0, -1, lineType=cv2.LINE_AA)
    return cv2.resize(big, (W, H), interpolation=cv2.INTER_AREA)


alpha = hole_alpha()
for name, hx in S["fields"].items():
    bgr = (int(hx[5:7], 16), int(hx[3:5], 16), int(hx[1:3], 16))
    img = np.dstack([np.full((H, W), c, np.uint8) for c in bgr] + [alpha])
    cv2.imwrite(str(A / f"field_{name}.png"), img)


def dots(color, n=160, size=1024, dot=4.2):
    k = 4
    im = np.zeros((size * k, size * k, 4), np.uint8)
    R = (size / 2 - 8) * k
    for i in range(n):
        a = 2 * np.pi * i / n
        cx, cy = size * k / 2 + R * np.cos(a), size * k / 2 + R * np.sin(a)
        cv2.circle(im, (int(cx), int(cy)), int(dot * k), (*color, 255), -1, lineType=cv2.LINE_AA)
    return cv2.resize(im, (size, size), interpolation=cv2.INTER_AREA)


cv2.imwrite(str(A / "dots_white.png"), dots((255, 255, 255)))
cv2.imwrite(str(A / "dots_ink.png"), dots((0x19, 0x16, 0x12)))
print("assets ->", sorted(p.name for p in A.iterdir()))
