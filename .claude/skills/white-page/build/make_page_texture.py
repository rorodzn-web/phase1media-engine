"""White Page background: a warm off-white page with a soft elliptical falloff and a feathered TOP edge (the edge that
leads the wipe). Colours measured on the reference reel: centre #FDFEF9, sides #F3F4EF, top/bottom #F0F1EC, corners
#E2E3DE. Dithered so the soft gradient does not band after Instagram's compression.
Run from the engine folder: .venv\\Scripts\\python.exe .claude\\skills\\white-page\\build\\make_page_texture.py"""
from pathlib import Path

import numpy as np
from PIL import Image

from p1m.project import LIBRARY_ROOT

W, H, FEATHER = 1080, 1920, 84                      # FEATHER px of alpha ramp above the page
OUT = LIBRARY_ROOT / "textures" / "white_page.png"


def build() -> Path:
    y, x = np.mgrid[0:H + FEATHER, 0:W].astype(np.float32)
    nx, ny = (x - W / 2) / (W / 2), (y - FEATHER - H / 2) / (H / 2)
    r2 = nx ** 2 + ny ** 2
    centre, corner = np.array([253.5, 254.5, 249.5]), np.array([227.0, 228.0, 223.0])
    fall = np.clip(r2 / 2, 0, 1) ** 1.25            # sides (r2 = 1) ~ 0.42, corners (r2 = 2) = 1
    rgb = centre + (corner - centre) * fall[..., None] * np.array([1, 1, 1])
    rgb += np.random.default_rng(7).uniform(-0.75, 0.75, rgb.shape[:2])[..., None]
    t = np.clip(y / FEATHER, 0, 1)
    a = (t * t * (3 - 2 * t)) * 255
    Image.fromarray(np.dstack([np.clip(rgb + 0.5, 0, 255), a]).astype(np.uint8), "RGBA").save(OUT, optimize=True)
    return OUT


if __name__ == "__main__":
    print(build())
