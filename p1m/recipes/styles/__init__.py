"""Style registry for `p1m recipe` and the Editor app's option catalog (catalog/options.json)."""
from . import editorial, gold_dusk, page_cuts, property_promo, swiss_split, talking_head
from .base import Selection, StyleSpec, build

STYLES: dict[str, StyleSpec] = {m.SPEC.id: m.SPEC for m in (talking_head, page_cuts, swiss_split, gold_dusk,
                                                             editorial, property_promo)}

__all__ = ["STYLES", "Selection", "StyleSpec", "build"]
