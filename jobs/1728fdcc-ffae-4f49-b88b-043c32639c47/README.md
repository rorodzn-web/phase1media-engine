# Job 1728fdcc (Lovable "Untitled edit") - job state

- Request: Talking Head, captions `gold_heroes`, effects subtle_zoom + smooth_zoom, music `sfx_only`, 9:16 1080p,
  balanced intensity, no creative direction, no references.
- Delivered: timeline v0004 (32.16 s, 1080x1920), rendered from `untitled-edit-1728fdcc-v`.
- Footage is NOT stored here. The project's only source is a derived 9:16 plate
  (`talking_head_vplate.mp4`): face-tracked 760 px crop of the 16:9 original with extended headroom, built by
  `build/make_plate.py` from the original clip ("Talking Head Sample - EyeFly Films (1080p).mp4") and the face
  track of `p1m analyze` on that original. For a revision: download the original from the revision payload, run
  `p1m init/ingest/analyze` on it, rebuild the plate with `build/make_plate.py` (fix the SRC/OUT/REPORT paths),
  put it in `untitled-edit-1728fdcc-v/footage/talking_head_vplate.mp4`, then `p1m bundle import`.
- Build: `build/make_base.py` (v0002 base), `build/make_plan.py <v0002.json> plan.json` (v0003 design),
  `build/fix1.json` (v0004 QA fixes: chest captions lowered where he leans in, list numbers into safe area).
- Style: gold-hero talking-head system from the gold-page-cutaway reference build, without the paper pages.
