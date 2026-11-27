# V2-only motion graphics + texture + extra whooshes. exec()'d by make_plan.py when run with "v2" (shares its helpers:
# S, w, n, END, FRONT_Y, ELECTRIC, SUNSET, PUNCH_T). Everything is tied to a spoken word; no invented content.

# --- the 'tuning dial' motif, now a compact dial in the free white space RIGHT of his head (owner: the big ring
#     must not cover the words). It sweeps up on "tuned" (hook) and snaps to full on "dialed" (payoff).
GAUGE = {"radius": 0.062, "thickness": 9, "start": -135, "sweep": 270, "knob": True,
         "track": "rgba(18,18,20,0.12)"}        # faint ink track on the white cyc
DIAL_X, DIAL_Y = 0.79, 0.375


def gauge(start, end, frm, to, color, why, exit=None, dur=0.9, sfx=None):
    n[0] += 1
    el = {"id": f"g{n[0]:02d}", "type": "arc", "start": round(start, 3), "end": round(end, 3),
          "layer": "foreground", "x": DIAL_X, "y": DIAL_Y, "reason": why,
          "props": {**GAUGE, "progress": [frm, to], "duration": dur, "easing": "out_expo", "knob_color": color},
          "style": {"color": color, "glow": {"color": color, "blur": 12}},
          "enter": {"preset": "pop", "duration": 0.22, "easing": "out_back"},
          "exit": exit or {"preset": "scale", "duration": 0.16, "easing": "in_cubic"}}
    if sfx:
        el["sfx"] = sfx
    S("add_graphic", why, element=el)


gauge(w(6) - 0.10, 3.30, 0.10, 0.72, "#00A8FF", "hook: tuning dial sweeps up beside his head on 'tuned'",
      sfx=[{"on": "enter", "tag": "riser", "gain_db": -24}])
gauge(w(129) - 0.12, END, 0.55, 1.0, "#FF7835", "payoff: the dial snaps to full on 'dialed' and holds",
      exit={"preset": "none", "duration": 0}, dur=0.5)

# --- underline drawn under the front 'permanent.' (thesis)
n[0] += 1
S("add_graphic", "underline draws under 'permanent.' (thesis)",
  element={"id": f"u{n[0]:02d}", "type": "line", "start": round(w(94) + 0.12, 3), "end": 21.93,
           "layer": "foreground", "x": 0.16, "y": FRONT_Y + 0.058, "anchor": [0, 0], "reason": "thesis underline",
           "props": {"points": [[0, 0], [0.64, 0]]},
           "style": {"color": "#0A6CFF", "width": 10, "glow": {"color": "#00A8FF", "blur": 10}},
           "enter": {"preset": "draw", "duration": 0.3, "easing": "out_expo"},
           "exit": {"preset": "fade", "duration": 0.12}})

# --- owner rounds 2-4: whooshes, risers, chimes - now REAL recordings (CC0, Freesound, licences verified, see
#     library/sfx/CREDITS.md): air swoosh (qubodup 60026), riser (Rizzard 561207, peak at 1.95 s),
#     bell notification (Joao_Janz 504816)
WHOOSH = REAL / "swoosh_air_qubodup.mp3"          # peak at 0.10 s
# owner round 5: the riser was too aggressive -> softened derivative (band 120-5000 Hz, cosine ease-out ending on
# the hit at 1.95 s, 1.4 s reverb tail; `p1m sfx-source soften`), mixed ~8 dB lower. The Joao_Janz bell was rejected:
# P1M_CHIME picks a candidate (owner audition) or "none" removes the chime entirely.
import os as _os
RISER = REAL / "riser_rizzard_soft.wav"          # 3.4 s; hit (where the ease-out ends) at 1.95 s
RISER_GAIN = -20.0
CHIMES = {  # slug -> (file, gain_db): gains level-matched so each lands ~-30 dB (loudest 300 ms), ~2 dB under the
    # rejected bell; glass ding = first single hit cut from the 10 s three-ding take
    "jofae": ("chime_jofae.mp3", -12.0), "ding_greenvw": ("ding_greenvw.mp3", -23.0),
    "glass_ding": ("glass_ding_counter_01.wav", -10.5), "bell_short_3_joao": ("bell_short_3_joao.mp3", -6.5),
    "none": (None, None)}
CHIME_SLUG = _os.environ.get("P1M_CHIME", "none")
CHIME_FILE, CHIME_GAIN = CHIMES[CHIME_SLUG]
CHIME = REAL / CHIME_FILE if CHIME_FILE else None
for t in sorted(PUNCH_T):
    S("add_sfx", f"whoosh into the punch-in at {t:.2f}s", path=str(WHOOSH), at=round(max(0.0, t - 0.10), 3),
      gain_db=-15.0, tag="whoosh")
for t in (3.34, 11.54, 21.62, 28.96):
    S("add_sfx", f"whoosh on the jump cut at {t:.2f}s", path=str(WHOOSH), at=round(t - 0.10, 3), gain_db=-13.0,
      tag="whoosh")
for hit, why in ((w(6) - 0.08, "hook 'tuned'"), (w(94) - 0.03, "thesis 'permanent'"),
                 (w(108) - 0.04, "contrast 'strategy'"), (w(129) - 0.04, "payoff 'dialed'")):
    S("add_sfx", f"riser into {why}", path=str(RISER), at=round(max(0.0, hit - 1.95), 3), gain_db=RISER_GAIN,
      tag="riser")
for hit, why in ((w(6) - 0.08, "tuned"), (w(12) - 0.06, "works."), (w(94) - 0.03, "permanent."),
                 (w(118) - 0.04, "confident"), (w(129) - 0.04, "dialed.")):
    if CHIME is not None:
        S("add_sfx", f"chime ({CHIME_SLUG}) on '{why}'", path=str(CHIME), at=round(hit, 3), gain_db=CHIME_GAIN,
          tag="chime")

# --- minimal film texture over the whole reel (overlay layer, on top of everything incl. captions)
S("add_effect", "minimal film grain (texture)", effect="grain", params={"start": 0.0, "end": END, "opacity": 0.07})
S("add_effect", "very light vignette (texture, focuses the centre)", effect="vignette",
  params={"start": 0.0, "end": END, "strength": 0.16})
