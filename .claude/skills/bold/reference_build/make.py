"""Holiday promo (3 takes, 23.7 s) in the Gold Page Simple style WITHOUT paper pages (owner 2026-12-09: "use the
golden page style ... not the page cut aways - only the caption and zoom styles. I don't want wipe transitions, just
smooth zoom transitions. Adjust the color/white balance accordingly"). Script = the owner's script image; takes picked
to match it (5842 take 2 -> 5843 take 2 "you get $50 off" -> 5849). Sound = audition C (jingle bells intro + faint
xmas bells loop, both CC0).

  python -I make.py base    -> base version: 3 takes cut on the audio envelope, HDR->SDR, WB look LUT, zoom
                               transitions, no auto camera/sfx, captions hidden
  python -I make.py plan    -> plan.json  (then: p1m timeline batch img5842-gold build/plan.json)
  python -I make.py masks   -> new version: explicit SAM 2 prompts (box + face + hair) every 0.4 s per gold word
  python -I make.py heads   -> heads.json: head top measured on the masks of the last render (re-run plan after)
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from p1m.graphics.effects import _text_w  # noqa: E402
from p1m.project import LIBRARY_ROOT, Project  # noqa: E402

B = Path(__file__).parent
sys.path.insert(0, str(B))
P = "img5842-gold"
PROJ = ROOT / "projects" / P
REAL = LIBRARY_ROOT / "sfx" / "real"
# (clip id after base, source, src_in, src_out) - cut points read on the 50/20 ms RMS envelope:
#   5842 take 2 speech 9.60-16.95 (take 1 + "redo" before 9.0); 5843 take 2 speech 6.50-12.75 ("sorry, messed up"
#   ends 5.3, "Do I sound weird?" starts 13.24); 5849 speech 1.05-9.05 (clip ends 9.50)
# owner 2026-12-09 (v14 review): "cut out the first few frames and start it when she's smiling" -> 8.95 -> 9.35
TAKES = [("img_5842", 9.35, 17.25), ("img_5843", 6.25, 13.00), ("img_5849", 0.80, 9.45)]
STARTS = [0.0]
for _, a, b in TAKES:
    STARTS.append(round(STARTS[-1] + b - a, 3))
END = STARTS[-1]
WJ = json.loads((B / "words.json").read_text(encoding="utf-8"))
W = WJ["words"]
SHIFT = TAKES[0][1] - 8.95                                  # words.json was timed from src_in 8.95
for w in W:
    w["start"], w["end"] = round(w["start"] - SHIFT, 3), round(w["end"] - SHIFT, 3)
T = [w["start"] for w in W]
TRACKS = {s: json.loads((PROJ / "analysis" / f"{s}.report.json").read_text())["track"]["samples"] for s, *_ in TAKES}

# owner 2026-12-09: "a bright aqua/green for the big words" (left aqua -> right green)
GOLD = {"colors": ["#4DFFE4", "#1FE58E"], "angle": 90}
GOLD_GLOW = "#2AF5C066"
WHITE = "#FFFFFF"
HERO_F, CAP_F = "League Spartan", "Poppins"
CHEST_Y = 0.635            # her torso (shoulders ~0.55, waist ~0.78); clear of the chin on every punch-in
HERO_TUCK = 0.25           # gold-page-simple: only the bottom ~25 % of the letters behind the head
HERO_GROW = 1.15
SH_CAP = {"x": 0, "y": 4, "blur": 14, "color": "rgba(0,0,0,0.45)"}
SH_HERO = {"x": 0, "y": 6, "blur": 18, "color": "rgba(0,0,0,0.55)"}
NONE = {"preset": "none", "duration": 0}
PUNCH, EO = "ease_out_back", "ease_out"
LOOK = PROJ / "luts" / "wb_look.cube"
BELLS_SRC = REAL / "jingle_bells_toddcircle.mp3"
BELLS = PROJ / "audio" / "jingle_bells_intro.wav"          # derived (CC0): first 3.4 s, eased out
MUSIC = REAL / "xmas_bells_120bpm_phantastonia.mp3"

# owner 2026-12-10: "Do 2 more versions ... For both, make the jingles a little quieter, and keep the animated graphics"
#   P1M_VARIANT=rays   -> version 1: Premium Reel recipe C big words (orange/blue colorized difference + light rays)
#                         in front on her sweater, white small captions
#   P1M_VARIANT=impact -> version 2: same aqua/green, big words in Impact and a little bigger
#   (unset = the delivered v18 gold-page build)
VARIANT = os.environ.get("P1M_VARIANT", "gold")
BELLS_DB = 0.9 if VARIANT == "gold" else -3.1          # jingle bells intro: -4 dB
MUSIC_DB = -16.5 if VARIANT == "gold" else -18.5       # the bells loop under the voice: -2 dB
ORANGE = {"colors": ["#FFC61A", "#FF7A3D"], "angle": 90}   # recipe C orange (tokens sunset_deep)
BLUE = {"colors": ["#00BFFF", "#4A86FF"], "angle": 90}     # recipe C blue (tokens electric_deep)
# rays round 2 (owner 2026-12-10): "shouldn't the big words be behind her head and be bigger? ... the smaller white
# captions are way too low, they should be on the subject's torso" -> recipe C stack on behind_subject at the
# Gold Page size/position, captions back at CHEST_Y 0.635
if VARIANT == "impact":
    HERO_F, HERO_W, HERO_CAP = "Impact", 400, 0.72 * 0.791 / 0.661   # Impact cap 0.791 em vs League Spartan 0.661
    HERO_BIGGER = 1.25                                   # owner: "make the big words a little bigger" (cap height)
else:
    HERO_W, HERO_CAP = 900, 0.72


def mv(preset, dur, ease="out_expo", blur=16, dist=0.09):
    return {"preset": preset, "duration": dur, "easing": ease, "blur": blur, "distance": dist, "motion_blur": False}


MOVES = [(mv("zoom_through", 0.22), mv("slide_right", 0.14, "in_expo", dist=0.12)),
         (mv("stretch", 0.22), mv("drop", 0.14, "in_expo", dist=0.10)),
         (mv("slide_left", 0.2, dist=0.12), mv("rise", 0.14, "in_expo", dist=0.10)),
         (mv("rise", 0.2, dist=0.10), mv("slide_left", 0.14, "in_expo", dist=0.12)),
         (mv("swing", 0.26, "out_back"), mv("zoom_through", 0.18, "in_expo")),
         (mv("drop", 0.2, dist=0.10), mv("slide_right", 0.14, "in_expo", dist=0.12))]


def clip_at(t):
    k = max(i for i in range(len(TAKES)) if STARTS[i] <= t + 1e-6) if t < END else len(TAKES) - 1
    return k


def src_time(t):
    k = clip_at(t)
    return TAKES[k][0], TAKES[k][1] + t - STARTS[k]


def head_top_est(k):
    s, a, b = TAKES[k]
    tops = [x["person"][1] + 0.17 * (x["face"]["y"] - x["person"][1]) for x in TRACKS[s]
            if x.get("face") and a <= x["t"] <= b]
    return sorted(tops)[len(tops) // 5]


# ====================================================================== base
def base():
    from p1m.timeline import ops
    from p1m.timeline.store import TimelineStore
    BELLS.parent.mkdir(exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(BELLS_SRC), "-af",
                    "atrim=0:3.4,afade=t=in:d=0.05,afade=t=out:st=2.0:d=1.4", "-ar", "48000", str(BELLS)], check=True)
    st = TimelineStore(Project.open(P))
    tl = st.load(1)
    tl = ops.set_output(tl, width=1080, height=1920)
    tl = ops.remove_camera_moves(tl, 0.0, 1000.0)
    for s in list(tl.audio.sfx):
        tl, _ = ops.remove_sfx_near(tl, s.at)
    tl = ops.hide_captions(tl, 0.0, 1000.0)
    keep = [s for s, *_ in TAKES]
    for c in list(tl.clips):                        # owner's script: only the 3 matching takes, in script order
        if c.source not in keep:
            tl = ops.remove_clip(tl, c.id)
    for i, (s, a, b) in enumerate(TAKES):
        c = next(c for c in tl.clips if c.source == s)
        tl = ops.trim_clip(tl, c.id, src_in=a, src_out=b)
    order = [next(c.id for c in tl.clips if c.source == s) for s, *_ in TAKES]
    assert [c.id for c in tl.clips] == order, [c.id for c in tl.clips]
    for cid in order[:-1]:                          # owner: "no wipe transitions, just smooth zoom transitions"
        tl = ops.set_transition(tl, "zoom", clip_id=cid, duration=0.4)
    tl = ops.set_look_lut(tl, str(LOOK))            # owner: "Adjust the color/white balance" (make_wb_lut.py)
    tl = st.save(tl, "base: script takes 5842(2) / 5843(2) / 5849 cut on the envelope, zoom transitions, WB look "
                     "LUT, no auto camera/sfx, captions hidden")
    print("base", [(c.id, c.source, c.src_in, c.src_out, c.transition) for c in tl.clips], "dur", tl.duration)


# ====================================================================== plan
def plan():
    steps, taps, n, mvi = [], [], [0], [0]
    hp = B / "heads.json"
    heads = json.loads(hp.read_text()) if hp.exists() else {}
    skip = set()

    def S(op, why, **a):
        if op == "add_camera_move":
            a["reason"] = why
        steps.append({"op": op, "args": a, "why": why})

    def el(kind, start, end, why, **kw):
        n[0] += 1
        e = {"id": f"hp{n[0]:03d}", "type": kind, "start": round(max(0.0, start), 3), "end": round(min(end, END), 3),
             "reason": why}
        e.update(kw)
        S("add_graphic", why, element=e)
        return e

    def span(text, size, font, weight, color=None, grad=None, glow=None, shadow=SH_CAP):
        sp = {"text": text, "font": font, "weight": weight, "size": size, "tracking": -0.02, "shadow": shadow}
        if grad:
            sp["gradient"] = grad
        else:
            sp["color"] = color
        if glow:
            sp["glow"] = glow
        return sp

    S("add_effect", "minimal vignette", effect="vignette", params={"start": 0.0, "end": END, "strength": 0.16})
    S("add_effect", "minimal film grain", effect="grain", params={"start": 0.0, "end": END, "opacity": 0.07})

    # ---------------- camera: one keyframed move per take, anchored on her head top; punch on every gold word
    anchors = {k: heads.get(f"clip{k}", head_top_est(k)) for k in range(3)}
    cams = {
        0: ("take 1: punch on HOLIDAY SEASON, again on CONFIDENCE, ease back for family and friends, punch on "
            "COMPLETELY",
            [(0.0, 1.0), (T[1] - 0.08, 1.005), (T[1] + 0.14, 1.07, PUNCH), (T[11] - 0.08, 1.075),
             (T[11] + 0.14, 1.12, PUNCH), (T[13] + 0.05, 1.12), (T[13] + 0.5, 1.05, EO), (T[23] - 0.08, 1.055),
             (T[23] + 0.14, 1.12, PUNCH), (STARTS[1], 1.13)]),
        1: ("take 2: slow push through the referral line, punch on $50 OFF (the offer)",
            [(STARTS[1], 1.0), (T[43] - 0.08, 1.03), (T[43] + 0.14, 1.13, PUNCH), (STARTS[2], 1.14)]),
        2: ("take 3: punch on DECEMBER 14TH and JANUARY 8TH (the dates), pull out for HAPPY HOLIDAYS (her wave)",
            [(STARTS[2], 1.0), (T[68] - 0.08, 1.03), (T[68] + 0.14, 1.10, PUNCH), (T[71] - 0.08, 1.105),
             (T[71] + 0.14, 1.16, PUNCH), (T[73] - 0.1, 1.165), (T[73] + 0.3, 1.03, EO), (END, 1.04)]),
    }
    for k, (why, keys) in cams.items():
        a = [0.5, round(anchors[k], 4)]
        S("add_camera_move", why, kind="keyframes", start=STARTS[k], end=STARTS[k + 1],
          keys=[{"t": round(t, 3), "scale": s, "anchor": a, "easing": (e[0] if e else "ease_in_out")}
                for t, s, *e in keys])

    def zmax(a, b):
        k = clip_at(a + 0.06)
        return max([s for t, s, *_ in cams[k][1] if a - 0.1 <= t <= b + 0.3] or [1.0])

    # ---------------- gold words behind the head (owner's purple script words + the tagline + the sign-off)
    def hero(text, idx, start, end, width, why, hold=False, impact=True, lines=None):
        skip.update(idx)
        ent, ext = MOVES[mvi[0] % len(MOVES)]
        mvi[0] += 1
        w = min(0.94 / zmax(start, end), width * HERO_GROW * (1.1 if VARIANT == "rays" else 1.0))
        size = round(w / _text_w(text, "League Spartan", 900, 1.0), 4)
        if VARIANT == "impact":                          # same word, 25 % taller caps, never wider than 0.94/zoom
            ls_cap = size * 0.661
            size = round(min(ls_cap * HERO_BIGGER / 0.791, 0.94 / zmax(start, end) / _text_w(text, HERO_F, 400, 1.0)), 4)
        cap = size * 1080 / 1920 * HERO_CAP
        k = clip_at(start + 0.06)
        top = heads.get(f"{start:.2f}", anchors[k])
        y = round(top + HERO_TUCK * cap - 0.5 * cap, 4)
        print(f"  hero {text:16s} {start:6.2f}-{end:6.2f} size {size:.3f} y {y:.3f} (head top {top:.3f})")
        if VARIANT == "rays":
            return front(text, size, y, start, end, why, ent, NONE if hold else ext, impact, mvi[0] - 1)
        e = el("text", start, end, f"{why}: {text} (bright aqua/green) behind her head (SAM 2)", layer="behind_subject", z=4,
               x=0.5, y=y, opacity=1.0,
               props={"spans": [span(text, size, HERO_F, HERO_W, grad=GOLD, glow={"color": GOLD_GLOW, "blur": 14},
                                     shadow=SH_HERO)], "align": "center", "line_height": 1.25},
               enter=ent, exit=NONE if hold else ext)
        if impact:
            e["sfx"] = [{"on": "enter", "tag": "impact", "gain_db": -18}]

    def front(text, size, y, start, end, why, ent, ext, impact, k):
        """Version 1: recipe C (owner-approved Premium Reel front word) on her sweater - per line the 5-layer stack
        white difference -> gradient color -> soft-light -> screen lift 22 % -> blurred screen glow 18 %, with the
        owner-approved light rays (knockout, keeps the letter colour) on the colour layer. Orange and blue alternate."""
        g = ORANGE if k % 2 == 0 else BLUE
        for li, t in enumerate([text]):

            def sp(**kw):
                return {"spans": [{"text": t, "font": HERO_F, "weight": 900, "size": size, "tracking": -0.02, **kw}],
                        "align": "center", "line_height": 1.25}
            com = dict(layer="behind_subject", x=0.5, y=y, enter=ent, exit=ext)
            base = el("text", start, end, f"{why}: {text} [recipe C 1/5 white, difference] (owner v1: premium reel "
                      "captions, orange/blue, colour difference, light rays)", z=6, opacity=1.0,
                      props=sp(color=WHITE), style={"blend": "difference"}, **com)
            if impact and li == 0:
                base["sfx"] = [{"on": "enter", "tag": "impact", "gain_db": -18}]
            col = el("text", start, end, "recipe C 2/5 gradient, color", z=7, opacity=1.0, props=sp(gradient=g),
                     style={"blend": "color"}, **com)
            el("text", start, end, "recipe C 3/5 gradient, soft-light", z=8, opacity=1.0, props=sp(gradient=g),
               style={"blend": "soft-light"}, **com)
            el("text", start, end, "recipe C 4/5 gradient, screen lift", z=8, opacity=0.22, props=sp(gradient=g),
               style={"blend": "screen"}, **com)
            el("text", start, end, "recipe C 5/5 blurred gradient, screen glow", z=9, opacity=0.18,
               props=sp(gradient=g), style={"blend": "screen", "blur": 22}, **com)
            S("set_light_rays", f"light rays through '{t}' (owner-approved intensity, knockout keeps recipe C colour)",
              id=col["id"], rays={"knockout": True, **({} if g is ORANGE else {"color": "#1E7BFF"})})

    if VARIANT != "gold":
        S("set_music_gain", "owner: 'make the jingles a little quieter' (bells loop -2 dB)", music_id="mus1",
          gain_db=MUSIC_DB)
    CUT1, CUT2 = STARTS[1], STARTS[2]

    def gold_captions():
        hero("HOLIDAY SEASON", [1, 2], T[1] - 0.06, T[7] - 0.06, 0.9, "hook (script: purple)", impact=False,
             lines=["HOLIDAY", "SEASON"])
        hero("CONFIDENCE", [11], T[11] - 0.06, T[13] - 0.04, 0.82, "the gift of confidence (script: underlined tagline)")
        hero("COMPLETELY", [23], T[23] - 0.06, CUT1 - 0.3, 0.84, "the free trial (script: purple)")
        hero("$50 OFF", [43, 44], T[43] - 0.06, CUT2 - 0.3, 0.7, "the referral offer (script: purple)")
        hero("DECEMBER 14TH", [68, 69], T[68] - 0.06, T[70] - 0.04, 0.88, "start date (script: purple)",
             lines=["DECEMBER", "14TH"])
        hero("JANUARY 8TH", [71, 72], T[71] - 0.06, T[73] - 0.08, 0.84, "end date (script: purple)",
             lines=["JANUARY", "8TH"])
        hero("HAPPY HOLIDAYS!", [73, 74], T[73] - 0.06, END, 0.9, "sign-off (holds to the end)", hold=True,
             lines=["HAPPY", "HOLIDAYS!"])

        # ---------------- every other word: bold white chest captions, word by word, one line at a time
        def line(idx, end):
            idx = [i for i in idx if i not in skip]
            texts = [W[i]["text"] for i in idx]
            size = 0.08
            sp = _text_w(" ", CAP_F, 700, size)
            ws = [_text_w(t, CAP_F, 700, size) for t in texts]
            tot = sum(ws) + sp * (len(ws) - 1)
            if tot > 0.86:
                k = 0.86 / tot
                size, ws, sp, tot = size * k, [w * k for w in ws], sp * k, 0.86
            x = 0.5 - tot / 2
            cut = next((c for c in (CUT1, CUT2) if T[idx[0]] < c), END)
            end = min(end, cut - 0.03)
            for i, t, wd in zip(idx, texts, ws):
                st = max(T[i] - 0.02, next((c for c in (0.0, CUT1, CUT2) if c <= T[i] and T[i] - c < 0.05), 0.0))
                el("text", st, end, f"chest caption (bold white): '{t}' on its onset", layer="foreground", z=4,
                   x=round(x + wd / 2, 4), y=CHEST_Y, opacity=1.0,
                   props={"spans": [span(t, round(size, 4), CAP_F, 700, color=WHITE)], "align": "center",
                          "line_height": 1.25},
                   enter=mv("blur", 0.12, blur=14), exit=mv("blur", 0.1, "in_cubic", blur=12) if end < END - 0.01 else NONE)
                taps.append(T[i])
                x += wd + sp
            print(f"  chest {T[idx[0]]:6.2f}-{end:6.2f} " + " ".join(texts))

        nxt = lambda i: T[i] - 0.03
        G = [([0], T[3] - 0.03), ([3, 4, 5, 6], nxt(7)), ([7, 8, 9, 10], nxt(12)), ([12, 13, 14], nxt(15)),
             ([15, 16], nxt(17)), ([17, 18, 19], nxt(20)), ([20, 21, 22], nxt(24)), ([24, 25], END),
             ([26, 27, 28, 29], nxt(30)), ([30, 31, 32], nxt(33)), ([33, 34, 35], nxt(36)), ([36, 37, 38], nxt(39)),
             ([39, 40], nxt(41)), ([41, 42], nxt(45)), ([45, 46, 47, 48], END),
             ([49, 50, 51, 52, 53], nxt(54)), ([54, 55, 56], nxt(57)), ([57, 58, 59], nxt(60)),   # 'Stop by the' alone would flash 0.24 s
             ([60, 61, 62, 63], nxt(64)), ([64, 65, 66], nxt(67)), ([67], nxt(70)), ([70], T[73] - 0.08)]
        for idx, end in G:
            line(idx, end)
        # a line holds at most 0.6 s after its last word is said ... except while a gold word is up beside it

    if VARIANT == "bold":
        bold_captions(el, taps, heads, anchors, zmax, CUT1, CUT2)
    else:
        gold_captions()
    import gfx                                       # holiday graphics behind her (gfx.py)

    gfx.build(el, T, END, (CUT1, CUT2))
    # ---------------- sound: CC0 jingle bells intro + very faint xmas bells loop (audition C), taps on white words
    S("add_sfx", "jingle bells open the video (owner: 'start it with subtle jingle bells'; audition C)",
      path=str(BELLS), at=0.0, gain_db=BELLS_DB, tag="bells")
    last = -1.0
    for k, t in enumerate(sorted(taps)):
        t = max(t, last + 0.07)
        last = t
        S("add_sfx", f"word tap {k}", path=str(REAL / f"iphone_typing_caitlin_0{k % 6 + 1}.wav"), at=round(t, 3),
          gain_db=-12.0, tag="tick")
    (B / f"plan_{VARIANT}.json").write_text(json.dumps({"name": f"img5842 holiday promo - {VARIANT}",
                                             "steps": steps}, indent=1), encoding="utf-8")
    print(B / f"plan_{VARIANT}.json", len(steps), "steps,", len(taps), "taps")


# ====================================================================== Bold captions (version 3)
# owner 2026-12-10: "do a version using our new Bold style. But instead of big orange text, make it big aqua/green
# text. no black text at all, only white for the smaller words. Also do not do any black and white frames. I just
# want the caption styles from Bold" (Bold style board: claude.ai artifact 1q4V1rT8TCFoyMQg3kF7zN, ref reel
# DgKjt71xR3c). Caption system only - camera, transitions, grade, graphics and sound stay as in the other versions:
#   - running caption: ONE white word at a time, as spoken (lowercase, punctuation kept), Montserrat 800, soft
#     shadow, hard swap on each word onset, on her torso; hidden only while a lower (chest) stack fills the band
#   - hero stack: small white setup word overlapping the top of a huge payoff word (Montserrat 900, lowercase) that
#     sits BEHIND her head; payoff in the aqua/green gradient (Bold's orange swapped per the owner)
#   - optional lower stack in front at the chest; double stacks: upper from the left, lower from the right, they
#     leave together; single stacks rise in; 4-5 frame entrances/exits with motion blur
BOLD_F = "Montserrat"
RUN_Y, RUN_SIZE, RUN_FIT = 0.625, 0.115, 0.84
RUN_SH = {"x": 0, "y": 3, "blur": 10, "color": "rgba(0,0,0,0.35)"}
LOW_Y = 0.645                     # lower stack payoff (cap centre) on her chest, clear of the chin on punch-ins
CAP_EM = 0.70                     # Montserrat cap height (em)


def bmv(preset, dur, ease="out_expo", dist=0.06, delay=0.0):
    m = {"preset": preset, "duration": dur, "easing": ease, "blur": 8, "distance": dist, "motion_blur": True}
    if delay:
        m["delay"] = delay
    return m


def bold_captions(el, taps, heads, anchors, zmax, CUT1, CUT2):
    lows = []

    def sp(text, size, weight, grad=None, color=None, shadow=SH_HERO, glow=None):
        d = {"text": text, "font": BOLD_F, "weight": weight, "size": round(size, 4), "tracking": -0.02,
             "shadow": shadow}
        if grad:
            d["gradient"] = grad
        else:
            d["color"] = color
        if glow:
            d["glow"] = glow
        return {"spans": [d], "align": "center", "line_height": 1.2}

    def capH(size):
        return size * 1080 / 1920 * CAP_EM

    def setup_word(text, payoff_size, payoff_top, start, end, layer, enter, exit, why):
        ss = min(payoff_size * 0.5, 0.9 / _text_w(text, BOLD_F, 900, 1.0))
        ch = capH(ss)
        y = payoff_top - 0.15 * ch          # its bottom ~35 % overlaps the payoff's top (negative leading)
        el("text", start, end, f"Bold setup word (white): '{text}' {why}", layer=layer, z=6, x=0.5, y=round(y, 4),
           opacity=1.0, props=sp(text, ss, 900, color=WHITE, shadow=SH_CAP), enter=enter, exit=exit)
        print(f"     setup {text:10s} size {ss:.3f} top {y - 0.5 * ch:.3f}")

    def upper(setup, payoff, start, end, width, why, double=False, hold=False):
        k = clip_at(start + 0.06)
        top = heads.get(f"{start:.2f}", anchors[k])
        size = min(0.94 / zmax(start, end), width) / _text_w(payoff, BOLD_F, 900, 1.0)
        ch = capH(size)
        y = top - 0.28 * ch                 # baseline ~30 % of the x-height below her head top (behind the head)
        ent = bmv("slide_right", 0.16, dist=0.12) if double else bmv("rise", 0.16)
        ext = NONE if hold else (bmv("slide_right", 0.12, "in_expo", dist=0.12) if double
                                 else bmv("drop", 0.12, "in_expo"))
        e = el("text", start, end, f"Bold payoff (aqua/green, behind her head): '{payoff}' {why}",
               layer="behind_subject", z=4, x=0.5, y=round(y, 4), opacity=1.0,
               props=sp(payoff, size, 900, grad=GOLD, glow={"color": GOLD_GLOW, "blur": 14}), enter=ent, exit=ext)
        e["sfx"] = [{"on": "enter", "tag": "impact", "gain_db": -18}]
        print(f"  upper {setup or '':10s}/{payoff:10s} {start:6.2f}-{end:6.2f} size {size:.3f} y {y:.3f} "
              f"top {y - 0.5 * ch:.3f} (head {top:.3f})")
        if setup:
            setup_word(setup, size, y - 0.5 * ch, start, end, "behind_subject",
                       {**ent, "delay": 0.08}, ext, why)

    def lower(setup, payoff, start, end, width, why, grad=None):
        size = width / _text_w(payoff, BOLD_F, 900, 1.0)
        ch = capH(size)
        ent, ext = bmv("slide_left", 0.16, dist=0.12), bmv("slide_left", 0.12, "in_expo", dist=0.12)
        el("text", start, end, f"Bold lower stack (in front at the chest): '{payoff}' {why}", layer="foreground",
           z=5, x=0.5, y=LOW_Y, opacity=1.0,
           props=sp(payoff, size, 900, grad=grad, color=None if grad else WHITE,
                    glow={"color": GOLD_GLOW, "blur": 14} if grad else None), enter=ent, exit=ext)
        print(f"  lower {setup or '':10s}/{payoff:10s} {start:6.2f}-{end:6.2f} size {size:.3f} "
              f"top {LOW_Y - 0.5 * ch:.3f} bottom {LOW_Y + 0.5 * ch:.3f}")
        if setup:
            setup_word(setup, size, LOW_Y - 0.5 * ch, start, end, "foreground", {**ent, "delay": 0.08}, ext, why)
        lows.append((start, end))

    # the owner's purple script words are the payoffs; setup words are the words spoken with them
    upper("this", "holiday", T[1] - 0.06, T[5] - 0.03, 0.86, "(hook: 'This holiday season')", double=True)
    lower(None, "season,", T[2] - 0.06, T[5] - 0.03, 0.62, "(hook)", grad=GOLD)
    upper("the gift of", "confidence", T[11] - 0.06, T[15] - 0.04, 0.94, "(the tagline)")
    upper("program", "completely", T[23] - 0.06, CUT1 - 0.3, 0.94, "(script: purple)", double=True)
    lower(None, "for free.", T[24] - 0.06, CUT1 - 0.3, 0.66, "(the free trial)")
    upper("you get", "$50 off", T[43] - 0.06, CUT2 - 0.3, 0.80, "(the referral offer)")
    upper("december", "14th", T[68] - 0.06, T[73] - 0.08, 0.56, "(start date)", double=True)
    lower("january", "8th.", T[71] - 0.06, T[73] - 0.08, 0.40, "(end date)", grad=GOLD)
    upper("happy", "holidays!", T[73] - 0.06, END, 0.90, "(sign-off, holds to the end)", hold=True)

    # running caption: one white word at a time, hard swaps
    cuts = (CUT1, CUT2)
    shown = 0
    for i, w in enumerate(W):
        st = max(T[i], next((c for c in (0.0,) + cuts if c <= T[i] and T[i] - c < 0.05), 0.0))
        en = min(T[i + 1] if i + 1 < len(W) else END, T[i] + 0.9 if i + 1 < len(W) else END)
        cut = next((c for c in cuts if st < c), None)
        if cut is not None and en > cut - 0.03:
            en = cut - 0.03
        for a, b in lows:                     # hidden while a lower stack fills the chest band
            if a - 0.01 <= st < b:
                st = b
            if st < a < en:
                en = a
        if en - st < 0.06:
            continue
        t = w["text"]
        size = min(RUN_SIZE, RUN_FIT / _text_w(t, BOLD_F, 800, 1.0))
        el("text", st, en, f"Bold running caption (one white word): '{t}'", layer="foreground", z=4, x=0.5,
           y=RUN_Y, opacity=1.0, props=sp(t, size, 800, color=WHITE, shadow=RUN_SH), enter=NONE, exit=NONE)
        taps.append(st)
        shown += 1
    print(f"  running captions: {shown} of {len(W)} words shown")


def music():
    """The faint xmas bells loop (CC0, Freesound 337126) under the whole video; no ducking (owner: 'very faint
    Christmasy music in the background'; audition C had it ~21 LU under the voice, no ducking)."""
    from p1m.timeline.schema import MusicClip
    from p1m.timeline.store import TimelineStore
    st = TimelineStore(Project.open(P))
    tl = st.load()
    m = MusicClip(id="mus1", path=str(MUSIC), start=0.0, gain_db=-16.5, fade_in=1.5, fade_out=1.2,
                  duck={"enabled": False}, license="CC0 1.0 - 'xmas bellis2_120BPM.WAV' by phantastonia "
                  "(freesound.org/s/337126), licence checked on the source page by p1m sfx-source")
    tl = tl.model_copy(update={"audio": tl.audio.model_copy(update={"music": [m]})})
    tl = st.save(tl.model_validate(tl.model_dump()), "music: faint CC0 xmas bells loop, -16.5 dB, no ducking "
                                                     "(audition C)")
    print("music saved")


# ====================================================================== masks
def masks():
    from p1m.render.composite import depth_intervals, mask_plan
    from p1m.timeline.schema import MaskSpec
    from p1m.timeline.store import TimelineStore
    st = TimelineStore(Project.open(P))
    tl = st.load()
    specs = []
    for k, m in enumerate(mask_plan(tl.model_copy(update={"masks": []}), depth_intervals(tl))):
        prompts, t = [], m.src_in
        while t < m.src_out - 0.05 or not prompts:     # short ranges still get one prompt
            s = min(TRACKS[m.source], key=lambda s: abs(s["t"] - t))
            bx, f = s["person"], s["face"]
            top = bx[1] + 0.17 * (f["y"] - bx[1])
            prompts.append({"t": round(t, 3), "box": [round(v, 4) for v in bx],
                            "points": [[f["x"], f["y"], 1], [f["x"], round(top + 0.35 * (f["y"] - top), 4), 1]]})
            t += 0.4
        specs.append(MaskSpec(id=f"hero_{m.source}_{k}", source=m.source, src_in=m.src_in, src_out=m.src_out,
                              prompts=prompts))
        print(f"  mask {m.source} {m.src_in:.2f}-{m.src_out:.2f}: {len(prompts)} prompts")
    tl = st.save(tl.model_copy(update={"masks": specs}), "explicit hero masks: box + face + hair points every 0.4 s")
    print("saved")


# ====================================================================== heads
def heads():
    import cv2
    import numpy as np
    tl = json.loads(max((PROJ / "timelines").glob("v*.json")).read_text())
    out, per_clip = {}, {0: [], 1: [], 2: []}
    for g in tl["graphics"]:
        if g.get("layer") != "behind_subject":
            continue
        a, b = g["start"] + 0.05, g["end"]
        k = clip_at(a)
        s, sa = src_time(a)
        sb = TAKES[k][1] + min(b, STARTS[k + 1]) - STARTS[k]
        for d in [d for d in (PROJ / "masks" / s).iterdir() if (d / "meta.json").exists()]:
            m = json.loads((d / "meta.json").read_text())
            if m["t0"] <= sa + 1e-3 and m["t1"] >= sb - 0.2:
                tops = []
                for fi in range(int((sa - m["t0"]) * m["fps"]), min(m["frames"], int((sb - m["t0"]) * m["fps"]))):
                    im = cv2.imread(str(d / f"{fi:05d}.png"), cv2.IMREAD_GRAYSCALE)
                    if im is None:
                        continue
                    h, w = im.shape
                    rows = np.where((im[:, int(w * .25):int(w * .75)] > 128).sum(1) > w * 0.02)[0]
                    if len(rows):
                        tops.append(rows[0] / h)
                if tops:
                    key = f"{g['start']:.2f}"
                    out[key] = round(float(np.percentile(tops, 20)), 4)
                    per_clip[k] += tops
                    print(f"  {g['props']['spans'][0]['text']:16s} head top {out[key]:.3f} "
                          f"({min(tops):.3f}-{max(tops):.3f}, {len(tops)} frames)")
                break
    for k, v in per_clip.items():
        if v:
            out[f"clip{k}"] = round(float(np.percentile(v, 50)), 4)
    (B / "heads.json").write_text(json.dumps(out, indent=1))
    print(out)


if __name__ == "__main__":
    {"base": base, "plan": plan, "music": music, "masks": masks, "heads": heads}[sys.argv[1]]()
