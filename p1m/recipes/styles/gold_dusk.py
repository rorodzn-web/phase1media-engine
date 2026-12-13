"""Gold Dusk = the "Gold Dusk Kinetic" style board (References/style_boards/DfSU1lKPC2w, skill gold-dusk) with the
owner's overrides (References/style_boards/INDEX.md), ported 1:1 from the approved test edit
projects/gold-dusk-0088 (make_plan.py + make_look_lut.py; timeline v11 = the owner's "v9" render plus the v9
review: warmer subject, taps only on the white chest words).

The look: low-key dusk grade (look LUT, subject warm and a touch more vibrant, only the background dimmed: 35 % black
rect + depth blur + heavy vignette), stacked headline LOCKUPS in the head band (small white Poppins setup line,
small white connector, one big gold Anton payoff word BEHIND the head, slight 3D tilt), single white chest words
between lockups (hard swap on the word, subtle iPhone taps), breathing push / pull camera that keeps the head top at
y 0.30, and - only when the beat sheet asks for it - a glitch into a black end card where the last lockup holds.

beats.extra schema (all optional; word = index into ctx.words, times = timeline seconds)
{
  "lockups": [                                   # default: derived from beats.heroes (see derive_lockups)
    {"setup": [0, 1, 2, 3],                      # white setup line above the head (<= 4 words, Poppins 700 0.088)
     "connector": [4, 5],                        # small white connector (Poppins 700; 0.062 under a setup line,
                                                 #   0.075 as a tag on the keyword's top-left when there is no setup)
     "payoff": 6,                                # the big word behind the head (Anton, gold)
     "text": "CHILD",                            # keyword text (default: the spoken word, cleaned, caps); a
                                                 #   trailing ? / ! of the spoken word becomes a separate white glyph
     "color": "gold",                            # gold (default) | white
     "until": 1.58,                              # lockup end (default: the next spoken word / the end card)
     "exit": "split"}                            # split | dissolve | flicker (default: rotated, never repeated)
  ],
  "chest": [[7], [8], [9]],                      # chest pages (default: every other word, one per page)
  "end_card": {"at": 3.04,                       # black end card from here (default: the first cut after the last
                                                 #   word); needs a tail after the speech (see the skill)
               "from_last_lockup": true,         # the last lockup holds alone on black (default true)
               "lines": [{"text": "@handle", "color": "white"}],   # owner-GIVEN text only (never invented)
               "transition": "glitch"},          # glitch (default, needs a cut at `at`) | none
  "head_top": 0.235,                             # measured plate head top at zoom 1 (default: the subject track)
  "lut": "path/to/look.cube"                     # use this look LUT instead of the generated gold_dusk.cube
}
No end_card -> no end card (and a ctx.notes line): the style never invents branding or an outro.

Grade: `ensure_look_lut()` writes projects/<p>/luts/gold_dusk.cube from `look()` (make_look_lut.py, verbatim) the
first time a plan is built and reuses it after that, so a per-project retune of the cube survives re-plans.

Camera: the style's own breathing camera replaces effects.subtle_zoom (it is emitted when "subtle_zoom" is selected,
and "subtle_zoom" is then taken out of sel.effects so the generic punch-ins don't override it)."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .. import kit
from ..beats import Beats, _phrase_ends, auto_beats, clean
from ..captions import _hide_burn_in
from ..context import Ctx
from .base import Selection, StyleSpec

# ------------------------------------------------------------------ tokens (board + v9 build)
GOLD, GOLD_GLOW, WHITE = "#F5CC11", "#DEB20D", "#FDFDFD"
SETUP_FONT, KEY_FONT = "Poppins", "Anton"          # board: Poppins ExtraBold (library has Bold) + Anton
SETUP_W, KEY_W = 700, 400
SHADOW = {"x": 0, "y": 3, "blur": 12, "color": "rgba(0,0,0,0.35)"}
HEAD_Y = 0.30                                      # the camera keeps the head top here: head band 0.13-0.36 above
SAFE_L, SAFE_R = 0.07, 0.86                        # keyword safe width (75 px left, 150 px right margin)
KEY_MAX, KEY_FIT = 0.34, 0.79                      # keyword size cap / fit width (CHILD 0.34, LIFETIME? 0.21)
GLYPH_GAP = 0.012
SETUP = {"y": 0.195, "size": 0.088}
STACK = {"conn_y": 0.248, "conn_size": 0.062, "conn_dx": 0.10, "key_y": 0.33}     # setup + connector + keyword
TAG = {"conn_y": 0.25, "conn_size": 0.075, "conn_in": 0.09, "key_y": 0.338}        # connector tag + keyword
CHEST = {"y": 0.675, "size": 0.095, "min_page": 0.10}
TILTS = (7.0, -6.0)                                # lockup tilt alternates (board 3-8 deg)
EXITS = ("split", "dissolve", "flicker")           # board: never the same exit twice in a row
FLICKER = [1, 0.15, 1, 0, 0.7, 0]                  # board exit #40-44: 5-frame flicker
CENTRED = 0.06                                     # |head x - 0.5| below this = centred subject (anchor x 0.5)
MAX_PRE = 4                                        # derived lockups: words before the payoff
DY_DEADBAND = 0.02                                 # head-top offsets below this don't move the words

# camera (board 07): fast opening pull-out, push x1.2-1.4 onto each payoff, pull x0.75 as the chest words run
OPEN_FROM, OPEN_TO, OPEN_FRAMES = 1.80, 1.32, 26
PUSH = (1.66, 1.72, 1.60, 1.70)
PULL = (1.24, 1.32, 1.20, 1.28)
AMP = {"light": 0.6, "balanced": 1.0, "energetic": 1.0}

# grade / background (board 09 + owner v7 / v9 review)
BG_DIM = {"opacity": 0.35, "fill": "#05080A"}
DEPTH_BLUR = {"focus": 0.42, "blur": 18}
VIGNETTE, GRAIN = 0.62, 0.05

# sound (board 10 + owner): SFX only on the big events, subtle taps on the white chest words only
TAP_DB, WHOOSH_DB, RISER_DB, END_WHOOSH_DB, IMPACT_DB = -17.0, -16.0, -20.0, -14.0, -18
WHOOSH = kit.REAL / "swoosh_air_qubodup.mp3"       # peak at 0.10 s
RISER = kit.REAL / "riser_rizzard_soft.wav"        # hit at 1.95 s
RISER_HIT = 1.95
WHOOSH_EVERY = 4                                   # whoosh into lockup 0, 4, 8 ... (the last gets the riser)
NONE = {"preset": "none", "duration": 0}


def mv(preset, dur, ease="out_expo", blur=16, dist=0.08, mb=True) -> dict:
    return {"preset": preset, "duration": dur, "easing": ease, "blur": blur, "distance": dist, "motion_blur": mb}


WORD_IN = mv("blur", 0.12, blur=14, mb=False)
BIRTH = mv("stretch", 0.14, blur=18, mb=False)     # the keyword resolves (no streak line: owner v7)
GLYPH_IN = mv("drop", 0.12, dist=0.10, mb=True)


# ================================================================== grade: the look LUT (make_look_lut.py, verbatim)
def _smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def look(rgb: np.ndarray) -> np.ndarray:
    """rgb: (..., 3) float32 display Rec.709 0-1 (R, G, B). Returns the graded rgb (approved v9 look: power 1.35,
    crushed blacks, wall yellows killed, background muted ~0.62 sat + green-warm bias, skin/hair/lips warmer and
    more saturated than the source)."""
    import cv2
    bgr = np.ascontiguousarray(rgb[..., ::-1]).astype(np.float32)
    lab = cv2.cvtColor(bgr.reshape(-1, 1, 3), cv2.COLOR_BGR2LAB).reshape(bgr.shape)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    h = np.degrees(np.arctan2(b, a)) % 360
    C = np.hypot(a, b)
    hw = (h + 40) % 360
    skin = _smooth(hw, 25, 45) * (1 - _smooth(hw, 100, 112)) * _smooth(C, 4, 10) * (1 - _smooth(C, 38, 58))
    yellow = _smooth(h, 66, 78) * (1 - _smooth(h, 104, 118)) * _smooth(C, 10, 22)
    bright = _smooth(L, 55, 82)
    Ln = 0.97 * (L / 100.0) ** 1.35 + 0.04 * skin * _smooth(L, 30, 60)
    Ln = Ln - 0.24 * yellow * bright * (1 - skin)
    Ln = np.clip((Ln - 0.035) / (1 - 0.035), 0, None)
    Ln = Ln + 0.05 * np.sin(np.pi * np.clip(Ln, 0, 1)) * (Ln - 0.35)
    hi = _smooth(Ln, 0.80, 1.05)
    Ln = Ln - hi * (Ln - 0.80) * 0.6
    L2 = np.clip(Ln, 0, 0.96) * 100
    s = 0.62 - 0.40 * yellow * (1 - skin) + 0.45 * skin
    s = np.clip(s, 0.2, 1.15)
    a2, b2 = a * s, b * s
    mids = _smooth(L2, 4, 22) * (1 - _smooth(L2, 70, 92))
    a2 = a2 - 2.5 * mids * (1 - skin) + 2.5 * skin
    b2 = b2 + 3.5 * mids + 3.0 * skin
    lab2 = np.stack([L2, a2, b2], -1).astype(np.float32)
    out = cv2.cvtColor(lab2.reshape(-1, 1, 3), cv2.COLOR_LAB2BGR).reshape(bgr.shape)[..., ::-1]
    return np.clip(out, 0, 1)


def write_look_lut(path: Path, n: int = 33) -> Path:
    """Write the Gold Dusk look as a 33-point .cube (same bytes as make_look_lut.py)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    g = np.linspace(0, 1, n, dtype=np.float32)
    bb, gg, rr = np.meshgrid(g, g, g, indexing="ij")          # .cube order: R fastest, then G, then B
    out = look(np.stack([rr, gg, bb], -1)).reshape(-1, 3)
    with path.open("w", newline="\n") as f:
        f.write('TITLE "gold dusk"\n# generated by make_look_lut.py (Gold Dusk board, section 09)\n')
        f.write(f"LUT_3D_SIZE {n}\nDOMAIN_MIN 0.0 0.0 0.0\nDOMAIN_MAX 1.0 1.0 1.0\n")
        for r, g_, b_ in out:
            f.write(f"{r:.6f} {g_:.6f} {b_:.6f}\n")
    return path


def ensure_look_lut(project) -> Path:
    """projects/<p>/luts/gold_dusk.cube, generated on first use and then reused (so a per-project retune stays)."""
    p = Path(project.root) / "luts" / "gold_dusk.cube"
    if not p.exists():
        write_look_lut(p)
    return p.resolve()


# ================================================================== the layout (pure: computed once per build)
@dataclass
class Lockup:
    setup: list[int]
    connector: list[int]
    payoff: int
    text: str
    color: str = "gold"
    until: float | None = None
    exit: str | None = None
    glyph: str | None = None
    # computed
    start: float = 0.0
    end: float = 0.0
    rides: bool = False
    tilt: float = 0.0
    push_start: float = 0.0
    push_end: float = 0.0
    dy: float = 0.0
    elements: list[dict] = field(default_factory=list)

    @property
    def words(self) -> list[int]:
        return sorted(self.setup + self.connector + [self.payoff])


@dataclass
class Layout:
    lockups: list[Lockup]
    chest: list[list[int]]
    end_at: float | None
    end_card: dict | None
    keys: list[dict]
    camera: bool
    head_top: float | None


def _split_glyph(spoken: str) -> str | None:
    m = re.search(r"([?!])[\"')\]]*$", spoken.strip())
    return m.group(1) if m else None


def _key_text(text: str) -> str:
    """Keyword text: beats.clean() per word (keeps $9,997 / 4.5 / 100% / don't), caps."""
    out = " ".join(c for c in (clean(p) for p in text.split()) if c).upper()
    return out or text.strip().upper()


def derive_lockups(ctx: Ctx, beats: Beats) -> list[dict]:
    """No lockups in the beat sheet: one lockup per hero word (auto_beats picks the strongest word per phrase,
    spaced by the intensity's hero gap). The payoff is the hero word; the up-to-4 spoken words before it in the
    same phrase become the setup line and the connector (last 1-2). Only words that were said."""
    ends = _phrase_ends(ctx)
    out, taken = [], -1
    for h in sorted(beats.heroes, key=lambda h: h.word):
        p = h.word
        if p <= taken or p >= len(ctx.words):
            continue
        j = p
        while j - 1 > taken and (j - 1) not in ends and p - (j - 1) <= MAX_PRE:
            j -= 1
        pre = list(range(j, p))
        if len(pre) <= 2:
            setup, conn = [], pre
        else:
            k = 2 if len(pre) >= 4 else 1
            setup, conn = pre[:-k], pre[-k:]
        out.append({"setup": setup, "connector": conn, "payoff": p, "text": h.text})
        taken = p
    return out


def _lockups_from(ctx: Ctx, beats: Beats, intensity: str) -> list[Lockup]:
    raw = beats.extra.get("lockups")
    if raw is None:                    # no lockups and no heroes in the sheet: derive from the automatic heroes
        raw = derive_lockups(ctx, beats if beats.heroes else auto_beats(ctx, intensity))
    n = len(ctx.words)
    out, used = [], set()
    for d in raw:
        p = int(d["payoff"])
        setup = [int(i) for i in d.get("setup", [])]
        conn = [int(i) for i in d.get("connector", [])]
        idx = setup + conn + [p]
        if any(i < 0 or i >= n for i in idx) or used & set(idx):
            ctx.notes.append(f"Gold Dusk: skipped a lockup with invalid or reused word indices {idx}.")
            continue
        used |= set(idx)
        spoken = ctx.words[p]["text"]
        out.append(Lockup(setup=setup, connector=conn, payoff=p,
                          text=_key_text(d.get("text") or clean(spoken)), color=d.get("color", "gold"),
                          until=d.get("until"), exit=d.get("exit"), glyph=_split_glyph(spoken)))
    out.sort(key=lambda L: L.words[0])
    return out


def _end_at(ctx: Ctx, beats: Beats) -> tuple[float | None, dict | None]:
    ec = beats.extra.get("end_card")
    if not ec:
        ctx.notes.append("Gold Dusk: no end card - the beat sheet gave none (beats.extra.end_card), and the style "
                         "never invents an outro or branding. The edit ends on the speaker.")
        return None, None
    ec = dict(ec) if isinstance(ec, dict) else {}
    last_end = ctx.words[-1]["end"] if ctx.words else 0.0
    at = ec.get("at")
    if at is None:
        after = [c for c in ctx.cuts if c >= last_end - 0.05]
        if after:
            at = after[0]
        elif ctx.end - last_end >= 0.8:
            at = round(last_end + 0.25, 3)
    if at is None or float(at) > ctx.end - 0.3:
        ctx.notes.append("Gold Dusk: an end card was asked for, but the edit ends on the last word (no tail to hold "
                         "it). Add a ~1.5 s tail after the speech (see the gold-dusk skill) and re-plan.")
        return None, None
    return round(float(at), 3), ec


def _head_top(ctx: Ctx, t: float, override: float | None) -> float:
    if override is not None:
        return float(override)
    return ctx.head_mean(max(0.0, t - 0.25), min(ctx.end, t + 0.25), n=3).top


def _head_x(ctx: Ctx, a: float, b: float) -> float:
    hx = ctx.head_mean(max(0.0, a), min(ctx.end, max(a, b)), n=4).x
    return 0.5 if abs(hx - 0.5) < CENTRED else hx


def _anchor(ctx: Ctx, t: float, s: float, ht_over: float | None) -> tuple[list[float], bool]:
    """Keyframe anchor that keeps the head top at HEAD_Y for zoom s (v9 K()). Returns (anchor, clipped)."""
    if abs(s - 1) < 1e-6:
        return [0.5, 0.4], False
    ht = _head_top(ctx, t, ht_over)
    a = (HEAD_Y - ht * s) / (1 - s)
    hx = ctx.head_mean(max(0.0, t - 0.25), min(ctx.end, t + 0.25), n=3).x
    ax = 0.5 if abs(hx - 0.5) < CENTRED else round(float(hx), 4)
    return [ax, round(min(max(a, 0.0), 1.0), 4)], not (0.0 <= a <= 1.0)


def _dy_for(ctx: Ctx, lay_keys: list[dict], t: float, camera: bool, ht_over: float | None) -> float:
    """Offset of the head top from HEAD_Y at time t (0 when the camera holds it there), so the head-band and chest
    positions follow the head when the camera can't (anchor clipped, or no camera)."""
    ht = _head_top(ctx, t, ht_over)
    if camera and lay_keys:
        k = next((k for k in lay_keys if k["t"] >= t), lay_keys[-1])   # the key the camera is heading to
        s, ay = k["scale"], k["anchor"][1]
        if not k.get("_clipped"):
            return 0.0
        dy = ay + (ht - ay) * s - HEAD_Y
    else:
        dy = ht - HEAD_Y
    if abs(dy) < DY_DEADBAND:                      # small drifts: keep the words still (hard swaps in one spot)
        return 0.0
    return round(float(min(max(dy, -0.075), 0.25)), 4)


def _schedule(ctx: Ctx, L: list[Lockup], end_at: float | None) -> None:
    T, E = ctx.T, ctx.E
    n = len(ctx.words)
    for k, lk in enumerate(L):
        w = lk.words
        last = w[-1]
        nxt_first = L[k + 1].words[0] if k + 1 < len(L) else None
        nxt_word = last + 1 if last + 1 < n else None
        lk.tilt = TILTS[k % 2]
        lk.start = min(T(i) for i in w)
        lk.rides = end_at is not None and k == len(L) - 1 and (nxt_word is None or T(nxt_word) >= end_at)
        if lk.until is not None:
            lk.end = float(lk.until)
        elif lk.rides:
            lk.end = end_at
        else:
            base = T(nxt_word) if nxt_word is not None else E(last) + 0.6
            lk.end = max(base, T(lk.payoff) + 0.25)
            if nxt_first is not None:
                lk.end = min(lk.end, T(nxt_first) - 0.04)
        lk.end = round(min(lk.end, end_at if end_at is not None else ctx.end, ctx.end), 3)
        lk.push_start = round(max(T(lk.payoff) - 0.20, lk.start - 0.06), 3)
        lk.push_end = round(max(min(T(lk.payoff) + 0.40, lk.end - 0.06), lk.push_start + 0.2), 3)
    n_exit = 0
    for lk in L:
        if lk.rides:
            lk.exit = "ride"
        elif lk.exit not in EXITS:
            lk.exit = EXITS[n_exit % len(EXITS)]
        n_exit += 0 if lk.rides else 1


def _camera(ctx: Ctx, L: list[Lockup], end_at: float | None, intensity: str, ht_over: float | None) -> list[dict]:
    amp = AMP[intensity]
    F = 1.0 / ctx.tl.output.fps
    keys: list[dict] = []

    def S_(s):
        return round(1 + (s - 1) * amp, 3)

    def K(t, s, e="ease_in_out"):
        t = round(t, 3)
        if keys and t <= keys[-1]["t"] + 0.02:
            return
        anc, clipped = _anchor(ctx, t, s, ht_over)
        keys.append({"t": t, "scale": s, "anchor": anc, "easing": e, "_clipped": clipped})

    open_end = OPEN_FRAMES * F
    if L and L[0].push_start < open_end + 0.1:
        open_end = L[0].push_start - 0.1
    if open_end >= 0.3:
        K(0.0, S_(OPEN_FROM))
        K(open_end, S_(OPEN_TO), "ease_out")
    else:
        K(0.0, S_(OPEN_TO))
    lvl = S_(OPEN_TO)
    stop = end_at if end_at is not None else ctx.end
    for k, lk in enumerate(L):
        if lk.push_start >= stop:
            break
        K(lk.push_start, lvl)
        lvl = S_(PUSH[k % len(PUSH)])
        K(lk.push_end, lvl)
        if lk.rides:
            continue
        nxt = L[k + 1].push_start if k + 1 < len(L) else stop
        a, b = lk.end + 0.04, min(lk.end + 0.64, nxt - 0.05)
        if b - a >= 0.25:
            K(a, lvl)
            lvl = S_(PULL[k % len(PULL)])
            K(b, lvl)
    end_lvl = round(lvl + 0.02, 3)
    if end_at is not None:
        K(end_at, end_lvl, "ease_out")
    K(ctx.end, end_lvl)
    return keys


def _chest_pages(ctx: Ctx, beats: Beats, L: list[Lockup], end_at: float | None) -> list[list[int]]:
    if beats.extra.get("chest") is not None:
        return [[int(i) for i in pg] for pg in beats.extra["chest"]]
    taken = {i for lk in L for i in lk.words}
    stop = end_at if end_at is not None else ctx.end
    free = [i for i in range(len(ctx.words)) if i not in taken and ctx.T(i) < stop - 0.05]
    pages: list[list[int]] = []
    for i in free:
        if pages and pages[-1][-1] == i - 1 and len(pages[-1]) < 2 \
                and ctx.T(i) - ctx.T(pages[-1][0]) < CHEST["min_page"]:
            pages[-1].append(i)                    # a word too fast to read alone shares the page with the next
        else:
            pages.append([i])
    return pages


def layout(ctx: Ctx, beats: Beats, intensity: str, camera: bool = True) -> Layout:
    cached = getattr(ctx, "_gold_dusk", None)
    if cached is not None:
        return cached
    ht_over = beats.extra.get("head_top")
    if ctx.words and not ctx.has_subject_track() and ht_over is None:
        ctx.notes.append("Gold Dusk: no subject track - the head band and camera anchors use the default head "
                         "position (run p1m analyze, or give beats.extra.head_top).")
    end_at, ec = _end_at(ctx, beats) if ctx.words else (None, None)
    L = _lockups_from(ctx, beats, intensity) if ctx.words else []
    if end_at is not None:
        late = [lk for lk in L if ctx.T(lk.payoff) >= end_at - 0.1]
        if late:
            ctx.notes.append(f"Gold Dusk: {len(late)} lockup(s) after the end card start were dropped.")
            L = [lk for lk in L if lk not in late]
    _schedule(ctx, L, end_at)
    keys = _camera(ctx, L, end_at, intensity, ht_over) if camera else []
    for lk in L:
        lk.dy = _dy_for(ctx, keys, lk.push_end, camera, ht_over)
    lay = Layout(lockups=L, chest=_chest_pages(ctx, beats, L, end_at), end_at=end_at, end_card=ec, keys=keys,
                 camera=camera, head_top=ht_over)
    ctx._gold_dusk = lay
    return lay


# ================================================================== emitters
def _span(text, size, font=SETUP_FONT, weight=SETUP_W, color=WHITE, glow=None) -> dict:
    sp = {"text": text, "font": font, "weight": weight, "size": size, "color": color, "tracking": -0.02,
          "shadow": SHADOW}
    if glow:
        sp["glow"] = glow
    return sp


def _el(ctx: Ctx, kind, start, end, why, **kw) -> dict:
    start = round(max(0.0, start), 3)
    end = round(min(end, ctx.end), 3)
    if end <= start:
        end = round(min(start + 1.0 / ctx.tl.output.fps, ctx.end), 3)
        start = min(start, round(end - 1.0 / ctx.tl.output.fps, 3))
    e = {"id": ctx.next_id("gd"), "type": kind, "start": start, "end": end, "reason": why}
    e.update(kw)
    ctx.S("add_graphic", why, element=e)
    return e


def _word(ctx, text, start, end, x, y, size, *, font=SETUP_FONT, weight=SETUP_W, color=WHITE, glow=None,
          layer="foreground", enter=None, exit=None, keys=None, tilt=0.0, z=4, why="") -> dict:
    kw = dict(layer=layer, z=z, x=round(x, 4), y=round(y, 4),
              props={"spans": [_span(text, size, font, weight, color, glow)], "align": "center", "line_height": 1.2},
              enter=enter or NONE, exit=exit or NONE)
    if tilt:
        kw.update(rotate_y=tilt, perspective=900)
    if keys:
        kw["keyframes"] = keys
    return _el(ctx, "text", start, end, why or f"'{text}'", **kw)


def _w(text, size, font=SETUP_FONT, weight=SETUP_W) -> float:
    return kit.text_w(text, size, font, weight)


def _flicker(start: float, at: float, F: float, frames: int = 5) -> list[dict]:
    return [{"t": round(at - start + i * F, 4), "opacity": o, "easing": "linear"}
            for i, o in enumerate(FLICKER[: frames + 1])]


def _line_layout(texts: list[str], size: float, cx: float, max_w: float = 0.84) -> tuple[float, list[float]]:
    sp = _w(" ", size)
    ws = [_w(t, size) for t in texts]
    total = sum(ws) + sp * (len(ws) - 1)
    if total > max_w:
        size = size * max_w / total
        sp, ws = _w(" ", size), [_w(t, size) for t in texts]
        total = sum(ws) + sp * (len(ws) - 1)
    cx = min(max(cx, SAFE_L + total / 2), 1 - SAFE_L - total / 2)
    x = cx - total / 2
    xs = []
    for wd in ws:
        xs.append(x + wd / 2)
        x += wd + sp
    return size, xs


def _emit_lockup(ctx: Ctx, k: int, lk: Lockup, first_word: int) -> None:
    F = 1.0 / ctx.tl.output.fps
    T, E = ctx.T, ctx.E
    dy = lk.dy
    cx = _head_x(ctx, lk.push_start, lk.push_end)
    ride = lk.exit == "ride"
    tail = lk.end + 6 * F                                      # the keyword outlives the line by its flicker
    kend = lk.end if ride else tail

    def w_start(i):
        return 0.03 if (i == first_word and T(i) < 0.15) else T(i) - 0.02   # frame-1 hook word

    def exits(role):
        if ride:
            return NONE, None, lk.end
        if lk.exit == "split":
            if role == "setup":
                return mv("slide_left", 0.14, "in_expo", dist=0.12), None, lk.end
            if role == "connector":
                return mv("slide_right", 0.14, "in_expo", dist=0.12), None, lk.end
            return NONE, "flicker", tail
        if lk.exit == "dissolve":
            if role in ("setup", "connector"):
                return mv("blur", 0.14, "in_cubic", blur=14, mb=False), None, lk.end
            return mv("fade", 0.18, "in_cubic", mb=False), None, tail
        return NONE, "flicker", tail                            # flicker: every element flickers out

    # ---- keyword geometry (fit, glyph, safe width)
    gold = lk.color != "white"
    kc, kglow = (GOLD, {"color": GOLD_GLOW + "99", "blur": 16}) if gold else (WHITE, {"color": "#FFFFFF33",
                                                                                       "blur": 14})
    w1 = _w(lk.text, 1.0, KEY_FONT, KEY_W)
    q1 = _w(lk.glyph, 1.0, KEY_FONT, KEY_W) if lk.glyph else 0.0
    fit = (KEY_FIT - (GLYPH_GAP if lk.glyph else 0.0)) / max(w1 + q1, 1e-6)
    ks = min(KEY_MAX, math.floor(fit * 100) / 100)
    kw, qw = _w(lk.text, ks, KEY_FONT, KEY_W), (_w(lk.glyph, ks, KEY_FONT, KEY_W) if lk.glyph else 0.0)
    tw = kw + (GLYPH_GAP + qw if lk.glyph else 0.0)
    lo, hi = SAFE_L + tw / 2, SAFE_R - tw / 2
    pc = (SAFE_L + SAFE_R) / 2 if hi - lo < 0.01 else min(max(cx, lo), hi)
    kx = pc - tw / 2 + kw / 2
    qx = kx + kw / 2 + qw / 2 + GLYPH_GAP
    stack = bool(lk.setup)
    geo = STACK if stack else TAG
    key_y = geo["key_y"] + dy
    lk.elements = []

    def put(e, role):
        lk.elements.append(e)
        return e

    # ---- setup line (white, above the head)
    if lk.setup:
        texts = [ctx.words[i]["text"] for i in lk.setup]
        size, xs = _line_layout(texts, SETUP["size"], cx)
        ex, kf, end = exits("setup")
        for i, t, x in zip(lk.setup, texts, xs):
            e = _word(ctx, t, w_start(i), end, x, SETUP["y"] + dy, size, tilt=lk.tilt, enter=WORD_IN, exit=ex,
                      why=f"lockup {k + 1} setup (white): '{t}' on its onset")
            if kf:
                e["keyframes"] = _flicker(e["start"], lk.end, F)
            put(e, "setup")
    # ---- connector (small white: under the setup, offset right / or a tag on the keyword's top-left)
    if lk.connector:
        texts = [ctx.words[i]["text"] for i in lk.connector]
        if stack:
            size, xs = _line_layout(texts, geo["conn_size"], cx + geo["conn_dx"])
        else:
            size0 = geo["conn_size"]
            cw = _w(" ".join(texts), size0)
            size, xs = _line_layout(texts, size0, kx - kw / 2 + max(geo["conn_in"], cw / 2 + 0.02))
        ex, kf, end = exits("connector")
        for i, t, x in zip(lk.connector, texts, xs):
            e = _word(ctx, t, w_start(i), end, x, geo["conn_y"] + dy, size, tilt=lk.tilt, enter=WORD_IN, exit=ex,
                      why=f"lockup {k + 1} connector (small white): '{t}' on its onset")
            if kf:
                e["keyframes"] = _flicker(e["start"], lk.end, F)
            put(e, "connector")
    # ---- the payoff keyword (gold, behind the head)
    ex, kf, _ = exits("keyword")
    e = _word(ctx, lk.text, T(lk.payoff) - 0.06, kend, kx, key_y, ks, font=KEY_FONT, weight=KEY_W, color=kc,
              glow=kglow, layer="behind_subject", enter=BIRTH, exit=ex, tilt=lk.tilt,
              why=f"lockup {k + 1} payoff {lk.text}: the one {'gold' if gold else 'white'} word, behind the head "
                  "(SAM 2 matte)")
    if kf:
        e["keyframes"] = _flicker(e["start"], lk.end, F)
    put(e, "keyword")
    # ---- the spoken ? / ! as its own white glyph dropped onto the keyword (board: AVERAGE?)
    q_in = E(lk.payoff) + 0.02
    if lk.glyph and kend - q_in >= 0.15:
        g = _word(ctx, lk.glyph, q_in, kend, qx, key_y, ks, font=KEY_FONT, weight=KEY_W, tilt=lk.tilt,
                  layer="behind_subject", enter=GLYPH_IN, exit=ex,
                  why=f"separate white '{lk.glyph}' dropped onto the keyword (board: AVERAGE?)")
        if kf:
            g["keyframes"] = _flicker(g["start"], lk.end, F)
        g["sfx"] = [{"on": "enter", "tag": "impact", "gain_db": IMPACT_DB}]
        put(g, "glyph")


def _page_end(ctx: Ctx, lay: Layout, page: list[int]) -> float:
    nxt = page[-1] + 1
    stop = lay.end_at if lay.end_at is not None else ctx.end
    return min(ctx.T(nxt) - 0.01 if nxt < len(ctx.words) else ctx.E(page[-1]) + 0.6, ctx.E(page[-1]) + 1.2, stop)


def _emit_run(ctx: Ctx, lay: Layout, run: list[list[int]]) -> None:
    """A run of chest pages between two lockups: one fixed spot (hard swaps in place), low enough for the lowest
    head position in the run."""
    if not run:
        return
    t0, t1 = ctx.T(run[0][0]), _page_end(ctx, lay, run[-1])
    dy = max(_dy_for(ctx, lay.keys, ctx.T(pg[0]), lay.camera, lay.head_top) for pg in run)
    y = min(max(CHEST["y"] + dy, 0.5), kit.SAFE_BOTTOM - 0.05)
    wmax = max(_w(t, _chest_size(t)) for t in (_page_text(ctx, pg) for pg in run))
    cx = min(max(_head_x(ctx, t0, t1), SAFE_L + wmax / 2), max(SAFE_R - wmax / 2, SAFE_L + wmax / 2))
    for pg in run:
        _emit_chest(ctx, lay, pg, cx, y)


def _page_text(ctx: Ctx, page: list[int]) -> str:
    return " ".join(ctx.words[i]["text"] for i in page)


def _chest_size(text: str) -> float:
    return min(CHEST["size"], round(0.84 / max(_w(text, 1.0), 1e-6), 4))


def _emit_chest(ctx: Ctx, lay: Layout, page: list[int], cx: float, y: float) -> None:
    text = _page_text(ctx, page)
    t0 = ctx.T(page[0])
    end = _page_end(ctx, lay, page)
    _word(ctx, text, t0 - 0.01, end, cx, y, _chest_size(text), why=f"running chest word '{text}' (hard swap)")
    ctx.taps.extend((ctx.T(i), TAP_DB) for i in page)          # owner: subtle taps on the white chest words only


def gold_dusk_lockups(ctx: Ctx, beats: Beats, intensity: str) -> None:
    """The signature caption system: head-band lockups (white setup / connector, gold Anton payoff behind the head)
    alternating with single white chest words; taps only on the chest words."""
    _hide_burn_in(ctx)
    lay = layout(ctx, beats, intensity)
    if not ctx.words:
        return
    events = [(lk.start, 0, k) for k, lk in enumerate(lay.lockups)] + \
             [(ctx.T(pg[0]), 1, n) for n, pg in enumerate(lay.chest)]
    run: list[list[int]] = []
    for _, kind, k in sorted(events):
        if kind == 0:
            _emit_run(ctx, lay, run)
            run = []
            _emit_lockup(ctx, k, lay.lockups[k], 0)
        else:
            run.append(lay.chest[k])
    _emit_run(ctx, lay, run)


# ================================================================== style hooks
def before(ctx: Ctx, beats: Beats, sel: Selection) -> None:
    """Grade + background + texture + the breathing camera (board 09 / 07, owner v7 + v9 review)."""
    camera = "subtle_zoom" in sel.effects
    if camera:
        sel.effects = [e for e in sel.effects if e != "subtle_zoom"]     # the style's own camera replaces it
    lay = layout(ctx, beats, sel.intensity, camera=camera)
    lut = beats.extra.get("lut") or str(ensure_look_lut(ctx.project))
    ctx.S("set_look_lut", "board 09: low-key gold-dusk grade (crushed blacks, muted background, subject warm and a "
          "touch more vibrant - owner v9)", lut=lut)
    bg_end = round(lay.end_at + 0.1, 3) if lay.end_at is not None else ctx.end
    ctx.S("add_effect", "board 09: soft background (the reel's bokeh) - presenter stays sharp via the mask",
          effect="depth_blur", params={"start": 0.0, "end": bg_end, **DEPTH_BLUR})
    _el(ctx, "shape", 0.0, bg_end, "board 09: low-key - dim the background only, the presenter stays lit (owner v7)",
        layer="background", z=2, x=0.5, y=0.5, width=1.0, height=1.0, opacity=BG_DIM["opacity"],
        props={"kind": "rect"}, style={"fill": BG_DIM["fill"]})
    ctx.S("add_effect", "board 09: heavy vignette (corners ~43 % of centre luma)", effect="vignette",
          params={"start": 0.0, "end": ctx.end, "strength": VIGNETTE})
    ctx.S("add_effect", "minimal film grain", effect="grain", params={"start": 0.0, "end": ctx.end, "opacity": GRAIN})
    if camera and len(lay.keys) >= 2:
        ctx.S("remove_camera_moves", "Gold Dusk drives the camera itself", start=0.0, end=ctx.end)
        ctx.S("add_camera_move", "board 07: fast opening pull-out from a tight frame 1, then breathing push / pull "
              "per lockup (head top held at y 0.30)", kind="keyframes", start=0.0, end=ctx.end,
              keys=[{k: v for k, v in key.items() if not k.startswith("_")} for key in lay.keys])


def after(ctx: Ctx, beats: Beats, sel: Selection) -> None:
    """End card (only when the beat sheet asks) + the few big SFX (board 10)."""
    lay = layout(ctx, beats, sel.intensity)
    cid = sel.captions or SPEC.captions_default
    shown = cid == "gold_dusk_lockups"
    L = lay.lockups
    # ---- black end card: the last lockup survives the glitch and holds alone on black
    if lay.end_at is not None:
        at, ec = lay.end_at, lay.end_card
        cut = next((c for c in ctx.cuts if abs(c - at) <= 0.02), None)
        if ec.get("transition", "glitch") == "glitch" and cut is not None:
            ctx.S("set_transition", "board 08 ending: glitch (RGB split + slices) into the black end card",
                  kind="glitch", at=cut, duration=0.26)
            ctx.cuts.remove(cut)                                   # picked transitions must not replace it
        _el(ctx, "shape", at + 0.02, ctx.end, "black end card (the subject drops away, the last lockup holds alone)",
            layer="foreground", z=1, x=0.5, y=0.5, width=1.0, height=1.0, props={"kind": "rect"},
            style={"fill": "#000000"}, enter=mv("fade", 0.10, "out_cubic", mb=False), exit=NONE)
        drift = [{"t": 0, "scale": 1.0, "easing": "linear"},
                 {"t": round(ctx.end - at, 3), "scale": 1.04, "easing": "linear"}]
        low = 0.40
        if ec.get("from_last_lockup", True) and L and shown:
            lk = L[-1]
            for e in lk.elements:
                sp = e["props"]["spans"][0]
                _word(ctx, sp["text"], at, ctx.end, e["x"], e["y"], sp["size"], font=sp["font"],
                      weight=sp["weight"], color=sp["color"], glow=sp.get("glow"), tilt=lk.tilt, z=6, keys=drift,
                      why=f"end card: '{sp['text']}' survives the transition and holds on black")
                low = max(low, e["y"] + 0.09)
        for n, line in enumerate(ec.get("lines") or []):          # owner-given text only
            text = str(line["text"])
            gold = line.get("color") == "gold"
            font, weight = (KEY_FONT, KEY_W) if line.get("font") == "keyword" else (SETUP_FONT, SETUP_W)
            size = min(float(line.get("size", 0.06)), round(0.84 / max(_w(text, 1.0, font, weight), 1e-6), 4))
            _word(ctx, text, at + 0.15 + 0.1 * n, ctx.end, 0.5, low + 0.07 * n, size, font=font, weight=weight,
                  color=GOLD if gold else WHITE, glow={"color": GOLD_GLOW + "99", "blur": 16} if gold else None,
                  enter=WORD_IN, z=6, keys=drift, why=f"end card line (owner-given): '{text}'")
        if not (ec.get("lines") or (ec.get("from_last_lockup", True) and L and shown)):
            ctx.notes.append("Gold Dusk: the end card has no words (no lockup on screen and no end_card.lines).")
    # ---- sound: only the big events
    if not (shown or lay.camera):
        return
    riser_k = len(L) - 1 if len(L) >= 2 else None
    for k, lk in enumerate(L):
        k_in = ctx.T(lk.payoff) - 0.06
        if k == riser_k:
            ctx.S("add_sfx", f"soft riser into {lk.text}", path=str(RISER), at=round(max(0.0, k_in - RISER_HIT), 3),
                  gain_db=RISER_DB, tag="riser")
        elif k % WHOOSH_EVERY == 0 and k_in - 0.10 >= 0:
            ctx.S("add_sfx", f"whoosh into the push onto {lk.text}", path=str(WHOOSH), at=round(k_in - 0.10, 3),
                  gain_db=WHOOSH_DB, tag="whoosh")
    if lay.end_at is not None:
        ctx.S("add_sfx", "whoosh into the glitch / end card", path=str(WHOOSH), at=round(lay.end_at - 0.10, 3),
              gain_db=END_WHOOSH_DB, tag="whoosh")


SPEC = StyleSpec(
    id="gold_dusk", label="Gold Dusk", skill="gold-dusk",
    captions_default="gold_dusk_lockups",
    captions_allowed=["gold_dusk_lockups", "clean_lower_third", "custom", "none"],
    effects_default=["subtle_zoom"],
    before=before, after=after,
    own_captions={"gold_dusk_lockups": gold_dusk_lockups},
    texture=(0.0, 0.0),
)
