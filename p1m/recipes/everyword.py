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

from .. import sound_rules
from ..graphics import everyword as ew
from . import kit
from .beats import STOP, Beats, clean, phrase_ends
from .context import Ctx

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
MIN_ON = 0.75           # a block is up at least this long, or it joins its neighbour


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


def _em(text: str, width: float, cap: float) -> tuple[float, float]:
    """(size, ink width) that makes `text` at most `width` wide and `cap` large."""
    w = max(ew.ink(text)[1], 1e-6)
    size = min(width / w, cap)
    return size, size * w


TALL = re.compile(r"[A-Zbdfhijklt0-9?!$%#&/'\"]")


def _tall_under(big: str, w: float, a: float, b: float) -> float:
    """How much of a..b (fractions of the frame, from the big word's left edge) has a tall letter of it underneath."""
    total = ew.ink(big)[1] or 1.0
    hit = 0.0
    for i, c in enumerate(big):
        if TALL.match(c):
            l = (ew.ink(big[:i])[1] if i else 0.0) / total * w
            r = ew.ink(big[:i + 1])[1] / total * w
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
        s, pw = _em(t, SMALL_W, SMALL_EM)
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
        s, pw = _em(t, SMALL_W + 0.06, SMALL_EM)
        y = 0.13 * size * k + 0.25 * s * k
        x0 = max(0.0, w - pw - 0.08 * w)
        out["post"] = (t, s, pw, y, x0)
        out["foot"] = max(out["foot"], y + 0.2 * s * k)
    return out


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
        heads = [ctx.head(t0 + (end - t0) * j / 5) for j in range(6)]
        hm = ctx.head_mean(t0, end)
        chin = max(h.face_y + h.face_r * k for h in heads)
        head_w = 1.9 * hm.face_r
        lo, hi = max(0.10, kit.SAFE_TOP * 0.9), kit.SAFE_BOTTOM
        for gi, g in enumerate(b):
            big_text = _text(ctx, g["big"])
            p = _place(ctx, g, k)
            w = p["big"][2]
            behind = gi == 0 and not (len(b) == 1 and bi % 4 == 3)
            if behind:
                limit = 0.26 if len(big_text) <= 4 else HIDDEN
                capy = CAP * p["big"][1] * k
                y = hm.face_y + capy * 0.45                    # the capitals' middle at face height
                if head_w / max(w, 1e-6) > limit:              # a close-up: only the feet go behind the hair
                    y = min(h.top for h in heads) + capy * 0.25
                    if y + p["top"] < lo - 0.02:
                        behind = False                         # no room above either: it goes in front, on the chest
                y = max(y, lo - p["top"])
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
            x0 = min(max(0.5 - w / 2, 0.04), 0.96 - w)
            if behind:                                         # white words don't hide behind the head
                hl = min(h.x - 1.1 * h.face_r for h in heads)
                hr = max(h.x + 1.1 * h.face_r for h in heads)
                htop = min(h.top for h in heads)
                for role in ("pre", "post"):
                    if role not in p or y + p[role][3] <= htop + 0.004:
                        continue
                    t_, s_, w_, y_, dx_ = p[role]
                    e_ = {"size": s_, "w": w_, "x": x0 + dx_}
                    if e_["x"] + w_ <= hl or e_["x"] >= hr:
                        continue
                    if _beside_head(e_, hl, hr, "left" if role == "pre" else "right"):
                        p[role] = (t_, e_["size"], e_["w"], y_, e_["x"] - x0)
                    elif role == "post":                       # too long: the whole group rises above the head
                        y = max(htop - y_, lo - p["top"])
            layer = "behind_subject" if behind else "foreground"
            pair = pairs[n_big % len(pairs)]
            n_big += 1
            tg = max(t0, ctx.T(_first(g)) - 0.07) if gi else t0
            step = 0
            for role in ("pre", "big", "post"):
                if role not in p:
                    continue
                text, size, ww = p[role][:3]
                base = y + p[role][3]
                left = x0 + (p[role][4] if role != "big" else 0.0)
                at = max(tg + step * STEP, ctx.T(g[role][0]) - LEAD)
                at = min(at, max(t0, end - 0.35))
                step += 1
                lay = layer
                if role == "post" and behind and base - CAP * size * k > chin:
                    lay = "foreground"                         # below the chin it may sit in front
                o = off.get("pay" if role == "big" else "small") or {}
                sc = min(o.get("s", 1.0), 0.94 / ww)
                size, ww = size * sc, ww * sc
                cx = min(max(left + p[role][2] / 2 + o.get("dx", 0.0), 0.03 + ww / 2), 0.97 - ww / 2)
                cy = min(max(base - CAP / 2 * size * k + o.get("dy", 0.0), 0.05), 0.95)
                extra: dict = {}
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
