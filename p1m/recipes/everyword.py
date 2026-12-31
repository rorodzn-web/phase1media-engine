"""Every Word captions, laid out automatically (the look: p1m/graphics/everyword.py, measured on the owner's reel
DhVen0MRmFy). Every spoken word is on screen:

  block   what is up at one time: one or two groups of one phrase. Its words come in from one side, a few frames
          apart, keep drifting, and all leave together. Sides and exits rotate in the reel's own order.
  group   one big coloured word + the small white words before it (tucked on its top left) and after it (bottom right)
  layers  the first group at face height behind the head, the second in front on the chest

`beats.extra["blocks"]` can set the grouping by hand: [[{"pre": [0], "big": [1], "post": [2, 3]}, ...], ...] (word
indices). Colours come from the caption options: `brand_colors` (1-3, used in turn), else the picked colour.
The style has its own sounds (sound_rules.EVERY_WORD); the owner's click lands on every white caption and the two
Page 2 whooshes take turns on some of the big words (sound_rules.every_word_big)."""
from __future__ import annotations

import re
from contextvars import ContextVar

import numpy as np

from .. import sound_rules
from ..graphics import everyword as ew
from . import kit
from .beats import STOP, Beats, clean, phrase_ends
from .context import COLS, ROWS, Ctx

SIDES = ("bottom", "left", "left", "bottom", "right", "left", "bottom", "bottom", "left", "left")
EXITS = ("whip_right", "genie", "whip_right", "whip_left", "whip_right", "flicker", "whip_right", "whip_left",
         "whip_right", "flicker")
STEP = 4 / 30           # the pieces of a group come in this far apart
LEAD = 0.5              # a word is never shown earlier than this before it is said
BIG_W, BIG_EM = 0.84, 0.335      # big word: this wide, but never larger than this (em / frame width)
SMALL_EM, SMALL_W = 0.105, 0.70  # white words
SMALL_MIN = 0.07        # the reel's smallest white words
X_H, CAP = 0.55, 0.70   # x-height and capital height of the font (em)
HOOK_ROCK = [7, -7]     # degrees over the hook word's life (measured on the reel's opening word)
ROCK = 3                # the other big words swing this far each way, in turn (owner 2026-12-27; the reel keeps them straight)
HIDDEN = 0.34           # most of a big word the head may cover before the word moves up or to the chest
FACE_GAP = 0.03         # front words start this far under the chin
CLEAR = 0.03            # most of a white word the person may ever cover
AROUND = 0.012          # white words keep this far (frame widths) from the person: the picture zooms and drifts a little
SHRINK = (1.0, 0.92, 0.84, 0.76)     # a group that has no room above the head gets a little smaller, never less
TUCKED = (0.04, 0.085)  # a white word beside the head still belongs to its big word: at most this far off, at least this large
IN_SIGHT = 0.102        # a white word near the side it comes from is fully in the picture after 4 frames
HOLD = {"pre": 0.6, "big": 0.5, "post": 0.35}      # a quick word comes in a touch early, so it is up at least this long
MIN_ON = 0.75           # a block is up at least this long, or it joins its neighbour


# (weight, tracking) of the big and the white words; Glass sets its own while it lays out (recipes/glass.py)
TYPE: ContextVar = ContextVar("everyword_type", default={"big": (800, ew.TRACKING), "small": (800, ew.TRACKING)})


def _ink(text: str, role: str = "big") -> tuple[float, float]:
    return ew.ink(text, *TYPE.get()[role])


GLUE = set("a an the and or but of to in on at for with from by as is are was it its that this so if than then".split())


def _tail(ctx: Ctx, i: int) -> bool:
    """The second half of a hyphenated word ("one" + "-time")."""
    return bool(re.match(r"-\w", ctx.words[i]["text"]))


def _shown(w: str) -> str:
    """The word as spoken: capitals, ? and ! stay; commas, full stops and loose quotes go."""
    t = re.sub(r"[^\w'’%$&,.\-?!@#+/]", "", w)
    t = re.sub(r"(?<!\d)[,.]|[,.](?!\d)", "", t).strip("-")
    return t.replace("’", "'")


def _score(ctx: Ctx, i: int, heroes: set[int]) -> float:
    c = clean(ctx.words[i]["text"])
    if not c:
        return -1
    return ((100 if i in heroes else 0) + (0 if c.lower() in STOP else 20) + min(len(c), 9) +
            (12 if re.search(r"\d", c) else 0) - (6 if len(c) > 13 else 0) - (8 if c.lower() in GLUE else 0))


def _group(ctx: Ctx, idx: list[int], heroes: set[int]) -> dict:
    best = max(idx, key=lambda i: (_score(ctx, i, heroes), i))
    a = b = idx.index(best)
    while a > 0 and _tail(ctx, idx[a]):
        a -= 1
    while b + 1 < len(idx) and _tail(ctx, idx[b + 1]):
        b += 1
    return {"pre": idx[:a], "big": idx[a:b + 1], "post": idx[b + 1:]}


def _split(ctx: Ctx, idx: list[int], heroes: set[int]) -> list[dict]:
    """A phrase as groups of up to 5 words, cut where it leaves short white runs."""
    n = len(idx)
    if n <= 5 and len(" ".join(ctx.words[i]["text"] for i in idx)) <= 30:
        return [_group(ctx, idx, heroes)]
    parts = max(2, -(-n // 4)) if n > 1 else 1
    cuts = [round(k * n / parts) for k in range(parts + 1)]
    cuts = [c + 1 if 0 < c < n and _tail(ctx, idx[c]) else c for c in cuts]
    return [_group(ctx, idx[a:b], heroes) for a, b in zip(cuts, cuts[1:]) if b > a]


def auto_blocks(ctx: Ctx, beats: Beats) -> list[list[dict]]:
    heroes = {h.word for h in beats.heroes}
    ends = phrase_ends(ctx)
    phrases, cur = [], []
    for i in range(len(ctx.words)):
        if _shown(ctx.words[i]["text"]):
            cur.append(i)
        if i in ends and cur:
            phrases.append(cur)
            cur = []
    if cur:
        phrases.append(cur)

    def crosses(a: int, b: int) -> bool:
        return any(ctx.T(a) < c <= ctx.T(b) for c in ctx.cuts)
    joined: list[list[int]] = []                 # a phrase too short to read alone joins the next one
    for p in phrases:
        if joined and len(joined[-1]) + len(p) <= 5 and not crosses(joined[-1][0], p[0]) and \
                ctx.T(p[0]) - ctx.T(joined[-1][0]) < MIN_ON and ctx.T(p[0]) - ctx.E(joined[-1][-1]) < 0.4:
            joined[-1] = joined[-1] + p
        else:
            joined.append(p)
    groups = [(n, g) for n, p in enumerate(joined) for g in _split(ctx, p, heroes)]
    blocks: list[list[dict]] = []
    k = 0
    while k < len(groups):
        n, g = groups[k]
        block = [g]
        if k + 1 < len(groups):
            m, h = groups[k + 1]
            after = ctx.T(_first(groups[k + 2][1])) if k + 2 < len(groups) else ctx.end
            short = ctx.T(_first(h)) - ctx.T(_first(g)) < 1.2 or after - ctx.T(_first(h)) < 0.9
            if not crosses(_first(g), _first(h)) and ctx.T(_first(h)) - ctx.E(_last(g)) < 0.4 and (m == n or short):
                block.append(h)
        blocks.append(block)
        k += len(block)
    return blocks


def _first(g: dict) -> int:
    return min(g["pre"] + g["big"] + g["post"])


def _last(g: dict) -> int:
    return max(g["pre"] + g["big"] + g["post"])


def _text(ctx: Ctx, idx: list[int]) -> str:
    return "".join(("-" if _tail(ctx, i) else " ") + _shown(ctx.words[i]["text"]) for i in idx).strip()


def _em(text: str, width: float, cap: float, role: str = "big") -> tuple[float, float]:
    """(size, ink width) that makes `text` at most `width` wide and `cap` large."""
    w = max(_ink(text, role)[1], 1e-6)
    size = min(width / w, cap)
    return size, size * w


TALL = re.compile(r"[A-Zbdfhijklt0-9?!$%#&/'\"]")


def _tall_under(big: str, w: float, a: float, b: float) -> float:
    """How much of a..b (fractions of the frame, from the big word's left edge) has a tall letter of it underneath."""
    total = _ink(big)[1] or 1.0
    hit = 0.0
    for i, c in enumerate(big):
        if TALL.match(c):
            l = (_ink(big[:i])[1] if i else 0.0) / total * w
            r = _ink(big[:i + 1])[1] / total * w
            hit += max(0.0, min(b, r) - max(a, l))
    return hit / max(b - a, 1e-6)


def _beside_head(e: dict, left: float, right: float, side: str) -> bool:
    """Moves a white word that shares the layer behind the head into the free space next to it, a little smaller if
    needed. False when it doesn't fit there."""
    room = left - 0.04 if side == "left" else 0.96 - right
    s = min(1.0, room / max(e["w"], 1e-6))
    if e["size"] * s < SMALL_MIN:
        return False
    e["size"], e["w"] = e["size"] * s, e["w"] * s
    e["x"] = min(e["x"], left - e["w"]) if side == "left" else max(e["x"], right)
    return True


def _place(ctx: Ctx, g: dict, k: float, *, big_w: float = BIG_W) -> dict:
    """Sizes and offsets of one group, y measured from the big word's baseline (fractions of the height)."""
    big = _text(ctx, g["big"])
    size, w = _em(big, big_w, BIG_EM if len(big) > 3 else 0.40)
    tall = bool(re.search(r"[A-Zbdfhklt0-9?!$%]", big))
    out = {"big": (big, size, w, 0.0), "top": -(CAP if tall else X_H) * size * k, "foot": 0.0}
    if re.search(r"[gjpqy]", big):
        out["foot"] = 0.2 * size * k
    if g["pre"]:
        t = _text(ctx, g["pre"])
        s, pw = _em(t, SMALL_W, SMALL_EM, "small")
        y = -(X_H * size + 0.02 * s) * k                       # its feet touch the top of the big word's small letters
        x0 = min(0.13 * w, max(0.0, w - pw - 0.02))
        under = _tall_under(big, w, x0, x0 + pw)
        if under > 0:                                          # capitals, numbers or tall letters underneath: rise
            lift = min(1.0, under / 0.5)                       # toward their tops, all the way when they are the most
            y = -((X_H + (CAP - X_H) * lift) * size + (0.02 + 0.01 * lift) * s) * k
        out["pre"] = (t, s, pw, y, x0)
        out["top"] = min(out["top"], y - CAP * s * k)
    if g["post"]:
        t = _text(ctx, g["post"])
        s, pw = _em(t, SMALL_W + 0.06, SMALL_EM, "small")
        y = 0.13 * size * k + 0.25 * s * k
        x0 = max(0.0, w - pw - 0.08 * w)
        out["post"] = (t, s, pw, y, x0)
        out["foot"] = max(out["foot"], y + 0.2 * s * k)
    return out


def _person(ctx: Ctx, a: float, b: float, heads: list) -> np.ndarray:
    """What the person covers at some moment of a..b (ROWS x COLS): the real outline, caps and hair included; without
    one, a block from the top of the tracker's box down, as wide as the head."""
    m = ctx.outline(a, b)
    if m is None:
        m = np.zeros((ROWS, COLS), bool)
        for h in heads:
            x0, x1 = h.x - 0.95 * h.face_r, h.x + 0.95 * h.face_r
            m[max(0, round(h.top * ROWS)):, max(0, round(x0 * COLS)):max(0, round(x1 * COLS))] = True
    return m


def _grow(m: np.ndarray) -> np.ndarray:
    """The person with AROUND of air on every side."""
    n = max(1, round(AROUND * COLS))
    out = m.copy()
    for d in range(1, n + 1):
        out[:, d:] |= m[:, :-d]
        out[:, :-d] |= m[:, d:]
    wide = out.copy()
    for d in range(1, n + 1):
        out[:-d] |= wide[d:]
        out[d:] |= wide[:-d]
    return out


def _cells(m: np.ndarray, box: tuple[float, float, float, float]) -> np.ndarray:
    x0, x1, y0, y1 = box
    r0, c0 = int(max(0, min(ROWS - 1, y0 * ROWS))), int(max(0, min(COLS - 1, x0 * COLS)))
    return m[r0:max(r0 + 1, int(np.ceil(min(1.0, y1) * ROWS))), c0:max(c0 + 1, int(np.ceil(min(1.0, x1) * COLS)))]


def _covered(m: np.ndarray, box) -> float:
    return float(_cells(m, box).mean())


def _ink_box(p: dict, role: str, x0: float, y: float, k: float) -> tuple[float, float, float, float]:
    """Where the letters of one word are (x0, x1, y0, y1 in frame fractions), the big word's baseline at `y`."""
    text, size, w, dy = p[role][:4]
    left = x0 + (p[role][4] if role != "big" else 0.0)
    tall = CAP if re.search(r"[A-Zbdfhklt0-9?!$%]", text) else X_H
    foot = 0.2 if role != "big" and re.search(r"[gjpqy]", text) else 0.0
    return left, left + w, y + dy - tall * size * k, y + dy + foot * size * k


def _whites_clear(p: dict, x0: float, y: float, k: float, near: np.ndarray, tucked: bool) -> list[str]:
    """The white words of a group that would be hidden at this height. One that fits beside the head moves there
    (`tucked`: only when it stays close to its big word)."""
    bad = []
    for role in ("pre", "post"):
        if role not in p:
            continue
        box = _ink_box(p, role, x0, y, k)
        if _covered(near, box) <= CLEAR:
            continue
        cols = np.where(_cells(near, (0.0, 1.0, box[2], box[3])).any(axis=0))[0]
        t, s, w, dy, dx = p[role]
        e = {"size": s, "w": w, "x": x0 + dx}
        if _beside_head(e, cols[0] / COLS, (cols[-1] + 1) / COLS, "left" if role == "pre" else "right"):
            q = {**p, role: (t, e["size"], e["w"], dy, e["x"] - x0)}
            off = max(e["x"] - x0 - p["big"][2], x0 - e["x"] - e["w"])
            if tucked and (off > TUCKED[0] or e["size"] < min(s, TUCKED[1])):
                bad.append(role)
                continue
            if _covered(near, _ink_box(q, role, x0, y, k)) <= CLEAR:
                p[role] = q[role]
                continue
        bad.append(role)
    return bad


def _left(w: float) -> float:
    return min(max(0.5 - w / 2, 0.04), 0.96 - w)


def _behind_head(ctx: Ctx, g: dict, k: float, hm, heads: list, m: np.ndarray, lo: float):
    """(group, baseline, white words that must go in front) for the group behind the head, or None when there is no
    room: at face height while the big word can be read there, else above the head with only its feet covered. White
    words are never hidden: beside the head, else the group rises, else it gets a little smaller, else the white word
    alone goes in front of the hat or hair - never of the face."""
    near = _grow(m)
    fallback = None
    for shrink, tucked in [(v, True) for v in SHRINK[:2]] + [(v, False) for v in SHRINK]:
        p = _place(ctx, g, k)
        if shrink < 1:
            p = _place(ctx, g, k, big_w=p["big"][2] * shrink)
        text, size, w = p["big"][:3]
        x0, capy, floor = _left(w), CAP * size * k, lo - p["top"]
        limit = 0.26 if len(text) <= 4 else HIDDEN
        y = max(hm.face_y + capy * 0.45, floor)                # the capitals' middle at face height
        if 1.9 * hm.face_r / max(w, 1e-6) <= limit and _covered(m, _ink_box(p, "big", x0, y, k)) <= limit:
            q = dict(p)
            if not _whites_clear(q, x0, y, k, near, tucked):
                return q, y, []
        rows = np.where(_cells(m, (x0, x0 + w, 0.0, 1.0)).any(axis=1))[0]
        top = rows[0] / ROWS if len(rows) else min(h.top for h in heads)
        y = top + capy * 0.25                                  # a close-up: only the feet go behind the hair
        if y + p["top"] < lo - 0.02:
            continue                                           # no room above
        y = max(y, floor)
        while True:
            q = dict(p)
            bad = _whites_clear(q, x0, y, k, near, tucked)
            if not bad:
                return q, y, []
            if y <= floor + 1e-6:
                break
            y = max(floor, y - 0.004)
        if fallback is None and not tucked:
            fallback = q, y, bad
    if fallback:
        q, y, bad = fallback
        for role in bad:
            a, b, c, d = _ink_box(q, role, _left(q["big"][2]), y, k)
            if any(d > h.face_y - 0.8 * h.face_r * k and a < h.x + h.face_r and b > h.x - h.face_r for h in heads):
                return None
    return fallback


def _bright(ctx: Ctx, t: float, x: float, y: float, w: float, h: float) -> bool:
    from .caption_system import _on_bright
    return _on_bright(ctx, t, x, y, w, h)


def palette(opts) -> list[tuple[str, str]]:
    """The (light, deep) pairs the big words use in turn: the brand's colours, else the one picked colour."""
    from .caption_system import color
    if opts.brand_colors:
        cols = opts.brand_colors
    elif opts.custom_color:
        cols = opts.custom_color.get("gradient") or [opts.custom_color["solid"]]
    else:
        c = color(opts.color)
        cols = [c["flat"]]
    out: list[tuple[str, str]] = []
    for c in cols:
        p = ew.tones(c)
        if p not in out:
            out.append(p)
    return out[:3]


def layout(ctx: Ctx, beats: Beats, opts) -> list[dict]:
    """Adds the caption elements and their sounds; returns the elements."""
    if not ctx.words:
        return []
    k = ctx.width / ctx.height
    for m in ctx.tl.audio.music:                               # owner: the music never goes up and down around the words
        if m.duck.enabled:
            ctx.S("update_music", "one constant music level", music_id=m.id, steady=True)
    pairs = palette(opts)
    blocks = beats.extra.get("blocks") or auto_blocks(ctx, beats)
    blocks = [[{"pre": list(g.get("pre") or []), "big": list(g["big"]), "post": list(g.get("post") or [])} for g in b]
              for b in blocks]
    payoff = {h.word for h in beats.heroes if h.accent}
    off = opts.offsets or {}
    els: list[dict] = []
    pay_at: list[float] = []
    big_at: list[float] = []
    white_at: list[float] = []
    n_big = 0
    for bi, b in enumerate(blocks):
        side, out = SIDES[bi % len(SIDES)], EXITS[bi % len(EXITS)]
        t0 = max(0.0, ctx.T(_first(b[0])) - 0.07)
        said = ctx.E(_last(b[-1]))
        nxt = ctx.T(_first(blocks[bi + 1][0])) - 0.07 if bi + 1 < len(blocks) else ctx.end
        end = min(nxt if nxt - said <= 0.9 else said + 0.6, ctx.end)
        cut = next((c for c in ctx.cuts if t0 + 0.2 < c < end and c >= said - 0.05), None)
        if cut:                                                # the picture changes: the words leave with it
            end = cut
        if end - t0 < 0.45 and out == "genie":
            out = "whip_right"
        last = bi == len(blocks) - 1 and ctx.end - end < 0.05
        def seen(a: float) -> list:                            # the head all the time from a on: it moves a lot in 2 s
            n = max(6, int((end - a) / 0.15) + 1)
            return [ctx.head(a + (end - a) * j / (n - 1)) for j in range(n)]
        heads = seen(t0)
        hm = ctx.head_mean(t0, end)
        lo, hi = max(0.10, kit.SAFE_TOP * 0.9), kit.SAFE_BOTTOM
        for gi, g in enumerate(b):
            big_text = _text(ctx, g["big"])
            tg = max(t0, ctx.T(_first(g)) - 0.07) if gi else t0
            chin = max(h.face_y + h.face_r * k for h in (seen(tg) if gi else heads))
            behind = gi == 0 and not (len(b) == 1 and bi % 4 == 3)
            up_front: list[str] = []
            if behind:
                spot = _behind_head(ctx, g, k, hm, heads, _person(ctx, t0, end, heads), lo)
                behind = spot is not None                      # no room: it goes in front, on the chest
            if behind:
                p, y, up_front = spot
            else:
                p = _place(ctx, g, k)
            w = p["big"][2]
            if not behind:
                floor = chin + FACE_GAP                        # two front groups share the chest, one above the other
                if gi == 1 and in_front:
                    floor = max(floor, prev_foot + 0.012)
                room = hi - floor
                if gi == 0 and len(b) == 2:
                    room *= 0.52
                need = p["foot"] - p["top"]
                if need > room > 0.08:
                    p = _place(ctx, g, k, big_w=max(0.45, w * room / need))
                    w = p["big"][2]
                y = min(floor - p["top"], hi - p["foot"])
                if gi == 1 and els:                            # keep off the group above
                    y = max(y, min(prev_foot - p["top"] - 0.005, hi - p["foot"]))
            prev_foot, in_front = y + p["foot"], not behind
            x0 = _left(w)
            layer = "behind_subject" if behind else "foreground"
            pair = pairs[n_big % len(pairs)]
            n_big += 1
            step = 0
            for role in ("pre", "big", "post"):
                if role not in p:
                    continue
                text, size, ww = p[role][:3]
                base = y + p[role][3]
                left = x0 + (p[role][4] if role != "big" else 0.0)
                at = max(tg + step * STEP, ctx.T(g[role][0]) - LEAD)
                at = min(at, max(t0, end - HOLD[role]))
                step += 1
                lay = layer
                if role == "post" and behind and base - CAP * size * k > chin:
                    lay = "foreground"                         # below the chin it may sit in front
                if role in up_front:
                    lay = "foreground"
                o = off.get("pay" if role == "big" else "small") or {}
                sc = min(o.get("s", 1.0), 0.94 / ww)
                size, ww = size * sc, ww * sc
                cx = min(max(left + p[role][2] / 2 + o.get("dx", 0.0), 0.03 + ww / 2), 0.97 - ww / 2)
                cy = min(max(base - CAP / 2 * size * k + o.get("dy", 0.0), 0.05), 0.95)
                extra: dict = {}
                room = {"left": cx - ww / 2, "right": 1 - cx - ww / 2}.get(side)
                if role != "big" and room is not None and room < IN_SIGHT:
                    extra["dist"] = round(ew.SLIDE[0] * max(room, 0.02) / IN_SIGHT, 4)      # not cut off by the edge
                if out == "genie" and not last:
                    extra["target"] = [round(x0 + w, 4), round(min(y + p["foot"] + 0.02, 0.9), 4)]
                if role == "big" and bi == 0 and gi == 0:
                    extra["sweep"] = [0.08, 0.68]               # the hook word catches the light once
                    extra["rock"] = HOOK_ROCK                    # and swings over while it is up, as in the reel
                elif role == "big":
                    extra["rock"] = [ROCK, -ROCK] if n_big % 2 else [-ROCK, ROCK]
                if role != "big" and _bright(ctx, (at + end) / 2, cx, cy, ww, CAP * size * k):
                    extra["shadow"] = 0.7
                e = ew.word(ctx.next_id(), text, round(at, 3), round(end, 3), x=cx, y=cy, size=size, layer=lay,
                            pair=pair if role == "big" else None, color=None if role == "big" else opts.small_hex(),
                            from_=side, out="none" if last else out, z=4 if role == "big" else 5,
                            fit=round(ww, 5), reason=f"every word: '{text}'", **extra)
                els.append(e)
                ctx.S("add_graphic", e["reason"], element=e)
                if role == "big":
                    big_at.append(at)
                    if payoff & set(g["big"]):
                        pay_at.append(at)
                else:
                    white_at.append(at)
        if not last:
            _sound(ctx, {"genie": "suck", "flicker": "crackle"}.get(out, "exit"),
                   end - {"genie": 3, "flicker": 2}.get(out, 5) / 30, bi)
    order = sorted(big_at)
    for t, p in zip(order, sound_rules.every_word_big(order, {order.index(t) for t in pay_at})):
        _play(ctx, "word", t, p, "whoosh")
    last_tap = -1.0
    for j, t in enumerate(sorted(white_at)):                   # the click lands as the white words are there
        t = max(t + 2 / 30, last_tap + 0.07)
        last_tap = t
        _play(ctx, "white caption", t, sound_rules.pick("running_caption_word", j, gain_shift=sound_rules.EVERY_WORD_CLICK_UP),
              "tick")
    return els


def _sound(ctx: Ctx, event: str, t: float, n: int) -> None:
    _play(ctx, event, t, sound_rules.every_word(event, n), "whoosh")


def _play(ctx: Ctx, what: str, t: float, p: sound_rules.Pick, tag: str) -> None:
    if t < ctx.end:
        ctx.S("add_sfx", f"every word: {what}", path=p.path, at=round(max(0.0, t - p.peak_at), 3), gain_db=p.gain_db,
              tag=tag)
