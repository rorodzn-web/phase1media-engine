"""Design tokens from styles/premium_editorial_reel.json (measured reference colours + inferred font matches).
Effects default to these; every value can be overridden per use."""
from __future__ import annotations

GRADIENTS = {
    "lavender": ["#EADFFF", "#A98BE0", "#6E4AA8"],      # measured purple family (#8768B0 / #74468E)
    "purple": ["#9A6CC0", "#74468E", "#5A2F73"],
    "teal": ["#D9F7FF", "#5BB6D6", "#2F7FA3"],          # visual estimate (too few pixels to measure)
    "rose": ["#FFF1EC", "#F2BDB5", "#D9959A"],
    "gold": ["#FFF0A6", "#F5E14B", "#C9A23A"],          # pill outline gold #F1CB40-#F5E14B
    "olive_gold": ["#D8CA86", "#9C8F55", "#6B5F3D"],    # measured #6B5F3D -> #776D4E, lifted for legibility
    "neon": {"colors": ["#FF5FCF", "#FFB3EC", "#A8FEFC"], "angle": 90},  # pink -> cyan across the word
    "white_silk": ["#FFFFFF", "#F2EEF8", "#D9D2E6"],
    # owner's Figma board (Premium Reel) + the owner-approved recipe-C variants (a touch deeper than the board)
    "sunset": {"colors": ["#FF7835", "#FFA500"], "angle": 90},
    "electric": {"colors": ["#00A8FF", "#00E5FF"], "angle": 90},
    "sunset_deep": {"colors": ["#FFC61A", "#FF7A3D"], "angle": 90},     # recipe C orange (owner: less bright)
    "electric_deep": {"colors": ["#00BFFF", "#4A86FF"], "angle": 90},   # recipe C blue
}
COLORS = {"white": "#FFFFFF", "purple": "#74468E", "purple_deep": "#662D71", "neon_pink": "#FF4FD8",
          "neon_cyan": "#A8FEFC", "gold": "#F1CB40", "charcoal": "#2B2B2B", "ink": "#151318"}
FONTS = {
    "hero_serif": {"font": "Instrument Serif", "weight": 400},
    "hero_italic": {"font": "Instrument Serif", "weight": 400, "italic": True},
    "display_serif": {"font": "Bodoni Moda", "weight": 600},
    "editorial_italic": {"font": "Playfair Display", "weight": 500, "italic": True},
    "hero_sans": {"font": "Montserrat", "weight": 800},
    "light": {"font": "Inter", "weight": 300},
    "regular": {"font": "Inter", "weight": 450},
    "bold_italic": {"font": "Inter", "weight": 700, "italic": True},
    "numeric": {"font": "Inter", "weight": 800},
    "grotesk": {"font": "Space Grotesk", "weight": 600},
    "kinetic_black": {"font": "League Spartan", "weight": 900},          # Premium Reel bold kinetic heroes
}
SHADOW_SOFT = {"x": 0, "y": 6, "blur": 22, "color": "rgba(0,0,0,0.35)"}

# Volumetric light rays (P4, owner ref: Pixel Film Studios ProRays). Intensity 1.0 was approved 2026-11-27 on
# flare-ref-test v7; on 2026-12-10 the owner found 1.0 "too strong" on the img5842 holiday promo and approved 0.4
# ("the light ray intensity is correct. Save that intensity going forward for this style") -> default 0.4. Rendered by RaysView (remotion/src/elements/ElementView.tsx).
LIGHT_RAYS = {"length": 1.6, "steps": 64, "color": "#FF8A1E", "intensity": 0.4, "blur": 4, "decay": 1.5,
              "delay": 0.12, "ramp": 0.45}


def grad(name_or_list):
    if isinstance(name_or_list, str):
        if name_or_list not in GRADIENTS:
            raise ValueError(f"unknown gradient '{name_or_list}' (known: {', '.join(GRADIENTS)})")
        return GRADIENTS[name_or_list]
    return name_or_list
