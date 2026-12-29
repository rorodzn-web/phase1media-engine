"""Talking Head = Premium Reel (skill premium-reel), the owner's default talking-head style: white word-by-word
chest captions with iPhone taps, coloured hero words (behind the head by default), head-anchored punch-ins,
minimal texture. Intensity picks the premium-reel mode (Light D / Balanced B / Energetic A)."""
from .base import StyleSpec

SPEC = StyleSpec(
    id="talking_head", label="Talking Head", skill="premium-reel",
    captions_default="behind_subject",
    captions_allowed=["behind_subject", "bold_pop", "gold_heroes", "clean_lower_third", "custom", "none", "release_test"],
    effects_default=["subtle_zoom"],
)
