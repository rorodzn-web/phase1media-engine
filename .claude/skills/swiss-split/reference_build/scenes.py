"""Shared scene schedule for EyeFly v2 in the Swiss Split style (board p1m-swiss-split, skill swiss-split).

Timeline times (after the same pacing cut as eyefly-reel v0008: c001 0-10.12 | c002 10.12-29.10 | c003 29.10-32.68).
Each scene is (start, end, mode, field): mode 'split' = speaker card in the bottom third with a colour-field stage,
'full' = full-screen 9:16 plate. Layout switches sit on the jump cuts at 10.12 and 29.10 so they are never seen.
Run `python -I scenes.py` to write schedule.json (read by footage_src/eyefly/make_plate_split.py).
"""
import json
from pathlib import Path

END = 32.68
CLIPS = [(0.0, 10.12, 0.0), (10.36, 29.34, 10.12), (29.66, 33.24, 29.10)]   # (src_in, src_out, timeline start)

FIELDS = {"black": "#121619", "grey": "#E4E1DC", "cobalt": "#12679E", "orange": "#E6915B"}
TEXT_ON = {"black": "#FFFFFF", "cobalt": "#FFFFFF", "grey": "#121619", "orange": "#121619"}

SCENES = [
    (0.00, 2.38, "split", "black"),    # Welcome to the MASTERCLASS (typed)
    (2.38, 5.22, "split", "grey"),     # how to BUILD + steps / a successful coaching practice
    (5.22, 7.06, "full", None),        # and I'm really excited to be sharing it with you
    (7.06, 9.38, "split", "cobalt"),   # My name is / Eric Edmeades / your host
    (9.38, 10.12, "split", "orange"),  # here's why
    (10.12, 11.62, "full", None),      # Because if you're here right now  (hides the jump cut at 10.12)
    (11.62, 13.62, "split", "black"),  # it means that you're CURIOUS -> INTRIGUED (3D roll)
    (13.62, 16.84, "split", "grey"),   # A growing / or / B starting one
    (16.84, 20.48, "full", None),      # ... you and I have something in common
    (20.48, 24.76, "split", "cobalt"), # you like to help people / better results, better performance
    (24.76, 29.10, "split", "black"),  # maybe in their <word wheel>
    (29.10, 29.56, "full", None),      # Ultimately  (hides the jump cut at 29.10)
    (29.56, END, "split", "grey"),     # help people have a better QUALITY OF LIFE + four circles
]

# split layout (fractions of the 1080x1920 frame), measured from the layout reference
CARD = {"x0": 0.067, "x1": 0.934, "y0": 0.735, "y1": 0.918, "radius_w": 0.028}


def tl_to_src(t):
    for a, b, t0 in CLIPS:
        if t0 <= t < t0 + (b - a) + 1e-6:
            return a + (t - t0)
    return None


if __name__ == "__main__":
    out = {"end": END, "clips": CLIPS, "card": CARD, "fields": FIELDS,
           "scenes": [{"start": a, "end": b, "mode": m, "field": f, "color": FIELDS.get(f)} for a, b, m, f in SCENES]}
    (Path(__file__).parent / "schedule.json").write_text(json.dumps(out, indent=1))
    print("schedule.json:", len(SCENES), "scenes")
