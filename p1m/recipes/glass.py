"""Glass captions, laid out automatically (look: p1m/graphics/glass.py, measured on the owner's reel Dd76h-2RpSv).

  groups     as Every Word (recipes/everyword.py): one big glass word with small white words tucked against it, behind the
             head and on the chest. A group flies in as one, its words 1-2 frames apart.
  colours    by meaning: green for money and good news, red for bad news, aqua and blue in turn for the rest (or the brand's)
  whites     thin for connecting words, bold for words that carry something, side by side in one line
  one word   now and then a quick connecting line runs as single white words on the chest, cut or flying past
  holograms  a glass object or light graphic for a word that names it (graphics/hologram.py), in the largest free space
             beside or above the person. That line's captions then stay on the chest, so the space is free.
  light      the first big word throws soft rays from a light that rises behind it (owner, 2026-12-31: on every opening)
  sounds     the style's own (sound_rules.GLASS)

Always flat: no tilt, no perspective (owner, 2026-12-31). By hand: `beats.extra`
  "blocks"      word grouping, as in Every Word
  "single"      [block numbers] shown one word at a time ([] = none)
  "colors"      {word index: "red" | "green" | "aqua" | ...}
  "holograms"   [{"word": 9, "kind": "object", "name": "gift", "tone": "ice", "label": "", "until": 4.2,
                  "x": .., "y": .., "w": ..}, ...] (only word is needed with name or kind; [] = none)
  "rays"        [word indexes] of the big words that get the moving light ([] = none)"""
from __future__ import annotations

import re

import numpy as np

from .. import sound_rules
from ..graphics import everyword as ew
from ..graphics import glass as look
from ..graphics import hologram as holo
from . import everyword as base
from . import kit
from .beats import Beats, clean
from .context import COLS, ROWS, Ctx

SIDES = (("left", "left"), ("left", "left"), ("top", "bottom"), ("left", "left"), ("top", "bottom"), ("left", "left"),
         ("bottom", "bottom"), ("top", "bottom"), ("left", "left"))
EXITS = ("blink", "whip_right", "shrink", "whip_left", "fade", "whip_up", "blink", "shrink", "whip_right", "fade")     # no genie: it bends the words
STEP = 1.5 / 30          # the words of a group fly in this far apart
EARLY = 0.10             # a group starts this long before its first word is said
TOGETHER = 0.6           # a second group said within this time comes in with the first
ROOM_W = 0.62            # two groups share the chest only when their big words can stay at least this wide
TIGHT, MOUTH = 0.16, 0.82       # less room than this under the chin is a close-up; the mouth ends this far down the face
LAND = 0.23              # the whoomp lands as the group settles
SINGLE_EVERY = 4         # at least this many blocks from one single-word line to the next
SINGLE_MIN = 0.2         # a single word shorter than this shares the screen with the next one
SINGLE_EM, SINGLE_W = 0.125, 0.62
HOLO_GAP = 2.4           # seconds from one hologram to the next
HOLO_ON = (1.0, 2.6)     # seconds on screen
HOLO_FULL = 1.7          # shorter than this: it comes up a little before its word, at most HOLO_LEAD, never before its line
HOLO_LEAD = 0.45
HOLO_W = (0.56, 0.50, 0.45, 0.40, 0.35, 0.31)     # tried from large to small (frame widths)
HOLO_HIDDEN = 0.10       # most of an object the person may cover (it stands behind them)
FLUTTER_GAP, RISE_GAP = 3.5, 9.0
TYPE = {"big": (look.BIG, look.TRACKING, True), "small": (look.THIN, look.TRACKING, True)}


def _runs(ctx: Ctx, idx: list[int]) -> list[tuple[str, int, int]]:
    """White words as (text, weight, first word) pieces: neighbours of the same weight stay together, unless one is said much later."""
    out: list[tuple[list[int], int]] = []
    for i in idx:
        w = look.white_weight(clean(ctx.words[i]["text"]))
        if out and (base._tail(ctx, i) or (out[-1][1] == w and ctx.T(i) - ctx.T(out[-1][0][0]) <= TOGETHER)):
            out[-1][0].append(i)
        else:
            out.append(([i], w))
    return [(base._text(ctx, ii), w, ii[0]) for ii, w in out]


def _line(runs: list[tuple[str, int]], size: float, width: float) -> list[tuple[str, int, float, float, float]]:
    """[(text, weight, size, x from the left, ink width)] of a white line, never wider than `width`."""
    ws = [ew.ink(t, w, look.TRACKING, True)[1] for t, w in runs]
    total = sum(ws) + 0.25 * (len(runs) - 1)
    size = min(size, width / max(total, 1e-6))
    out, x = [], 0.0
    for (t, w), n in zip(runs, ws):
        out.append((t, w, size, x, n * size))
        x += (n + 0.25) * size
    return out


def rays_for(cx: float, cy: float, half: float = 0.02, *, behind: bool = False, near_face: bool = False, bright: bool = True,
             size: float = 0.1) -> dict:
    """The reel's moving light for a word whose middle is at (cx, cy) and whose letters reach `half` up and down: from below it
    to just past its line. Behind the head it stops a little lower, or a wide word would swallow the flat rays. In front and
    close to the face it comes from above instead, so the rays fall on the chest and never wash over the face. Larger letters
    throw more light than the reel's small ones: on a dark picture it is turned down for them (owner: never too strong)."""
    x = min(max(cx, 0.2), 0.8)
    y0, y1 = (cy - half - 0.05, cy - 0.015) if near_face else (cy + half + 0.06, cy + half / 2 if behind else cy - 0.02)
    out = {"from": [round(x - 0.05, 4), round(min(max(y0, 0.03), 0.97), 4)], "to": [round(x - 0.07, 4), round(min(max(y1, 0.03), 0.97), 4)]}
    if not bright and size > 0.13:
        out["strength"] = round(max(0.4, 0.13 / size), 2)
    return out


def _one_by_one(ctx: Ctx, blocks: list[list[dict]], named: set[int], k: float) -> list[list[dict]]:
    """A close shot has no room for two groups under the chin: they then take turns, or become one when the first is too short
    to read, instead of lying on each other."""
    lo, hi = max(0.10, kit.SAFE_TOP * 0.9), kit.SAFE_BOTTOM
    out: list[list[dict]] = []
    for bi, b in enumerate(blocks):
        if len(b) == 2:
            t0 = max(0.0, ctx.T(base._first(b[0])) - EARLY)
            end = min(ctx.E(base._last(b[-1])) + 0.3, ctx.end)
            n = max(6, int((end - t0) / 0.15) + 1)
            heads = [ctx.head(t0 + (end - t0) * j / (n - 1)) for j in range(n)]
            room = hi - max(h.face_y + h.face_r * k for h in heads) - base.FACE_GAP
            small = [base._place(ctx, g, k, big_w=ROOM_W) for g in b]
            tight = sum(p["foot"] - p["top"] for p in small) + 0.012 > room
            if tight and ({i for g in b for r in ("pre", "big", "post") for i in g[r]} & named or base._behind_head(
                    ctx, b[0], k, ctx.head_mean(t0, end), heads, base._person(ctx, t0, end, heads), lo) is None):
                own, first = ctx.T(base._first(b[1])) - EARLY, sorted(i for r in ("pre", "big", "post") for i in b[0][r])
                if own - t0 < base.MIN_ON - 0.15 and len(first) + len(b[1]["pre"]) <= 5:       # too quick to read on its own:
                    out.append([{**b[1], "pre": first + b[1]["pre"]}])                         # it leads into the second one
                else:
                    b[1]["at"] = min(max(own, t0 + 0.6), own + 0.25)      # long enough to read the first, never late
                    out += [[b[0]], [b[1]]]
                continue
        out.append(b)
    return out


def _neutral(opts) -> list[tuple[str, str]] | None:
    if opts.brand_colors or opts.custom_color:
        return base.palette(opts)
    return None


def _singles(ctx: Ctx, beats: Beats, blocks: list[list[dict]], busy: set[int], shown: set[str]) -> dict[int, str]:
    """Which blocks run one word at a time: {block: "cut" | "pass"}."""
    if "single" in beats.extra:
        return {int(b): "cut" if n % 2 else "pass" for n, b in enumerate(beats.extra["single"] or [])}
    heroes = {h.word for h in beats.heroes}            # a word that names something new deserves glass
    named = {i for h in holo.for_words([w["text"] for w in ctx.words]) for i in range(h["word"], h["word"] + h["span"])
             if h["score"] >= 6 and (h.get("name") or h["kind"]) not in shown}
    out: dict[int, str] = {}
    for bi, b in enumerate(blocks):
        idx = [i for g in b for r in ("pre", "big", "post") for i in g[r]]
        if bi < 2 or bi in busy or bi == len(blocks) - 1 or (out and bi - max(out) < SINGLE_EVERY):
            continue
        plain = all(look.meaning(ctx.words[i]["text"]) == "neutral" and not re.search(r"\d", ctx.words[i]["text"]) for i in idx)
        if len(idx) >= 4 and plain and not (heroes | named) & set(idx) and ctx.E(max(idx)) - ctx.T(min(idx)) <= 3.0:
            out[bi] = "cut" if len(out) % 2 else "pass"
    return out


def _wanted(ctx: Ctx, beats: Beats) -> list[dict]:
    """The holograms to show, in time order: by hand, else picked from the words and spaced out."""
    n = len(ctx.words)
    if "holograms" in beats.extra:
        out = []
        for h in beats.extra["holograms"] or []:
            h = {"kind": "object", "tone": "ice", "span": 1, **h}
            holo.validate({k: v for k, v in h.items() if k in holo.KEYS})
            if not 0 <= int(h["word"]) < n:
                raise ValueError(f"beats.extra.holograms: there is no word {h['word']}")
            out.append(h)
        return sorted(out, key=lambda h: h["word"])
    heroes = {h.word for h in beats.heroes}
    found = [h for h in holo.for_words([w["text"] for w in ctx.words]) if h["score"] >= 4]
    what_is = [h.get("name") or h["kind"] for h in found]

    def weight(h: dict) -> float:
        """The thing the video keeps coming back to, and the word that is the thing itself, count for more."""
        what = h.get("name") or h["kind"]
        said = " ".join(clean(ctx.words[i]["text"]).lower() for i in range(h["word"], min(n, h["word"] + h["span"])))
        return h["score"] + 0.75 * min(what_is.count(what) - 1, 3) + (what in said) + (2 if h["word"] in heroes else 0)
    chosen: list[dict] = []
    for h in sorted(found, key=lambda h: (-weight(h), h["word"])):
        what = h.get("name") or h["kind"]
        t = ctx.T(h["word"])
        if t > ctx.end - 0.8 or any(abs(t - ctx.T(c["word"])) < HOLO_GAP for c in chosen):
            continue
        if any((c.get("name") or c["kind"]) == what and c.get("label") == h.get("label") for c in chosen):
            continue
        chosen.append(h)
    return sorted(chosen, key=lambda h: h["word"])


def _call(ctx: Ctx) -> dict | None:
    """"comment GUIDE" / "DM me GUIDE" near the end: the word people should write."""
    ws = [clean(w["text"]) for w in ctx.words]
    for i in range(len(ws) - 1, 0, -1):
        if ws[i - 1].lower() in ("comment", "type", "dm") or (i > 1 and ws[i - 2].lower() in ("comment", "dm", "text", "type")
                                                             and ws[i - 1].lower() in ("me", "us", "the", "word")):
            if ctx.T(i) > ctx.end * 0.6 and ws[i].lower() not in base.GLUE | {"below", "down", "here", "me", "us", "the", "word"}:
                a = i - 1 if ws[i - 1].lower() in ("comment", "type", "dm") else i - 2
                return {"word": i, "first": a, "over": ws[a].lower(), "text": f'"{ws[i][:1].upper() + ws[i][1:]}"'}
    return None


def _box(e: dict, k: float) -> tuple[float, float, float, float]:
    p = e["props"]["everyword"]
    h = p["size"] * k
    return e["x"] - p["fit"] / 2, e["x"] + p["fit"] / 2, e["y"] - 0.5 * h, e["y"] + 0.55 * h


def free_space(ctx: Ctx, a: float, b: float, taken: list, w: float, h: float, *, hidden: float = HOLO_HIDDEN,
               top: float = 0.07, bottom: float = 0.74) -> tuple[float, float] | None:
    """The best middle for a w x h box (frame fractions) while a..b: clear of the captions, almost clear of the person,
    near the face. None when there is no room."""
    n = max(4, int((b - a) / 0.2) + 1)
    heads = [ctx.head(a + (b - a) * j / (n - 1)) for j in range(n)]
    m = base._person(ctx, a, b, heads).astype(np.float32)
    s = np.pad(m.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    hm = ctx.head_mean(a, b)
    bw, bh = max(1, round(w * COLS)), max(1, round(h * ROWS))
    best, spot = -1e9, None
    for r in range(int(top * ROWS), int(bottom * ROWS) - bh + 1, 3):
        for c in range(int(0.02 * COLS), int(0.98 * COLS) - bw + 1, 3):
            cov = float(s[r + bh, c + bw] - s[r, c + bw] - s[r + bh, c] + s[r, c]) / (bw * bh)
            if cov > hidden:
                continue
            x0, x1, y0, y1 = c / COLS, (c + bw) / COLS, r / ROWS, (r + bh) / ROWS
            if any(min(x1, q[1]) - max(x0, q[0]) > 0.012 and min(y1, q[3]) - max(y0, q[2]) > 0.006 for q in taken):
                continue
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            score = -2.2 * abs(cy - (hm.face_y - 0.03)) - 0.7 * abs(cx - hm.x) - 2.0 * cov
            if score > best:
                best, spot = score, (cx, cy)
    return spot


def layout(ctx: Ctx, beats: Beats, opts) -> list[dict]:
    """Adds captions, holograms and their sounds; returns the elements."""
    if not ctx.words:
        return []
    token = base.TYPE.set(TYPE)
    try:
        return _layout(ctx, beats, opts)
    finally:
        base.TYPE.reset(token)


def _layout(ctx: Ctx, beats: Beats, opts) -> list[dict]:
    k = ctx.width / ctx.height
    for m in ctx.tl.audio.music:                               # owner: one constant music level
        if m.duck.enabled:
            ctx.S("update_music", "one constant music level", music_id=m.id, steady=True)
    blocks = beats.extra.get("blocks") or base.auto_blocks(ctx, beats)
    blocks = [[{"pre": list(g.get("pre") or []), "big": list(g["big"]), "post": list(g.get("post") or [])} for g in b]
              for b in blocks]
    call = _call(ctx) if "holograms" not in beats.extra or beats.extra.get("call", True) else None
    if call:                                                   # the button says these words itself
        gone = set(range(call["first"], call["word"] + 1))
        blocks = [[g for g in b if not set(g["big"]) <= gone] for b in blocks]
        for b in blocks:
            for g in b:
                for r in ("pre", "big", "post"):
                    g[r] = [i for i in g[r] if i not in gone]
        blocks = [b for b in blocks if b]
    wants = _wanted(ctx, beats)
    if call:
        wants = [h for h in wants if abs(ctx.T(h["word"]) - ctx.T(call["first"])) > 1.2 and h.get("name") != "chat"]
    blocks = _one_by_one(ctx, blocks, {int(h["word"]) for h in wants}, k)
    where = {i: bi for bi, b in enumerate(blocks) for g in b for r in ("pre", "big", "post") for i in g[r]}
    busy = {where[h["word"]] for h in wants if h["word"] in where}
    single = _singles(ctx, beats, blocks, busy, {h.get("name") or h["kind"] for h in wants})
    colors = {int(i): look.PAIRS[c] if c in look.PAIRS else ew.tones(c) for i, c in (beats.extra.get("colors") or {}).items()}
    neutral = _neutral(opts)
    lit = {int(i) for i in beats.extra["rays"] or []} if "rays" in beats.extra else set(blocks[0][0]["big"] if blocks else [])
    off = opts.offsets or {}
    els: list[dict] = []
    seen_at: list[tuple[float, float, int]] = []               # (start, end, block)
    n_big = 0
    last_flutter = -9.0
    chimes = 0

    def add(e: dict) -> None:
        els.append(e)
        ctx.S("add_graphic", e["reason"], element=e)

    def begins(b: list[dict]) -> float:
        return max(0.0, b[0].get("at", ctx.T(base._first(b[0])) - EARLY))

    for bi, b in enumerate(blocks):
        t0 = begins(b)
        said = ctx.E(base._last(b[-1]))
        nxt = begins(blocks[bi + 1]) if bi + 1 < len(blocks) else ctx.end
        end = min(nxt if nxt - said <= 0.9 else said + 0.6, ctx.end)
        cut = next((c for c in ctx.cuts if t0 + 0.2 < c < end and c >= said - 0.05), None)
        end = cut or end
        last = bi == len(blocks) - 1 and ctx.end - end < 0.05
        seen_at.append((t0, end, bi))
        if bi in single:
            _single(ctx, b, t0, end, single[bi], k, add)
            continue
        out = "none" if last else EXITS[bi % len(EXITS)]
        sides = SIDES[bi % len(SIDES)]

        def heads_from(a: float) -> list:
            n = max(6, int((end - a) / 0.15) + 1)
            return [ctx.head(a + (end - a) * j / (n - 1)) for j in range(n)]
        heads = heads_from(t0)
        hm = ctx.head_mean(t0, end)
        lo, hi = max(0.10, kit.SAFE_TOP * 0.9), kit.SAFE_BOTTOM
        in_front, prev_foot = False, 0.0
        for gi, g in enumerate(b):
            tg = t0
            if gi:
                own = ctx.T(base._first(g)) - EARLY
                tg = t0 if own - t0 < TOGETHER else own
            side = sides[gi]
            chin = max(h.face_y + h.face_r * k for h in (heads_from(tg) if gi else heads))
            low = hi - chin - base.FACE_GAP < TIGHT            # a close-up: no room for words under the chin
            behind = gi == 0 and bi not in busy and (low or not (len(b) == 1 and bi % 4 == 3))
            up_front: list[str] = []
            if behind:
                spot = base._behind_head(ctx, g, k, hm, heads, base._person(ctx, t0, end, heads), lo)
                behind = spot is not None
            if behind:
                p, y, up_front = spot
            else:
                p = base._place(ctx, g, k)
                floor = chin + base.FACE_GAP
                if gi == 1 and in_front:
                    floor = max(floor, prev_foot + 0.012)
                room = hi - floor
                if gi == 0 and len(b) == 2:
                    room *= 0.52
                need = p["foot"] - p["top"]
                if low and need > room:                        # smaller, and just under the mouth: never over it
                    floor = max([h.face_y + MOUTH * h.face_r * k for h in (heads_from(tg) if gi else heads)] + [prev_foot + 0.012] * (gi and in_front))
                    room = hi - floor
                if need > room > 0.08:
                    p = base._place(ctx, g, k, big_w=max(0.45, p["big"][2] * room / need))
                y = min(floor - p["top"], hi - p["foot"])
                if gi == 1 and els:
                    y = max(y, min(prev_foot - p["top"] - 0.005, hi - p["foot"]))
            w = p["big"][2]
            prev_foot, in_front = y + p["foot"], not behind
            x0 = base._left(w)
            text = p["big"][0]
            pair = next((colors[i] for i in g["big"] if i in colors), None) or look.pair_for(text, n_big, neutral)
            n_big += 1
            step = 0
            for role in ("big", "pre", "post"):
                if role not in p:
                    continue
                size, ww = p[role][1:3]
                line_y = y + p[role][3]
                left = x0 + (p[role][4] if role != "big" else 0.0)
                lay = "behind_subject" if behind else "foreground"
                if (role == "post" and behind and line_y - base.CAP * size * k > chin) or role in up_front:
                    lay = "foreground"
                o = off.get("pay" if role == "big" else "small") or {}
                sc = min(o.get("s", 1.0), 0.94 / ww)
                runs = _runs(ctx, g[role]) if role != "big" else [(text, look.BIG, min(g["big"]))]
                pieces = [(text, look.BIG, size * sc, 0.0, ww * sc)] if role == "big" else \
                    _line([r[:2] for r in runs], size * sc, ww * sc)
                full = pieces[-1][3] + pieces[-1][4]
                cx0 = min(max(left + ww / 2 + o.get("dx", 0.0), 0.03 + full / 2), 0.97 - full / 2) - full / 2
                for (t, weight, s, dx, pw), (_, _, said1) in zip(pieces, runs):
                    at = min(max(tg + step * STEP, ctx.T(said1) - TOGETHER), max(t0, end - 0.35))       # never far ahead of the voice
                    step += 1
                    cx = cx0 + dx + pw / 2
                    cy = min(max(line_y - 0.35 * s * k + o.get("dy", 0.0), 0.05), 0.95)
                    extra: dict = {}
                    gap = {"left": cx - pw / 2, "right": 1 - cx - pw / 2}.get(side)
                    if role != "big" and gap is not None and gap < base.IN_SIGHT:
                        extra["dist"] = round(ew.SLIDE[0] * max(gap, 0.02) / base.IN_SIGHT, 4)
                    if role == "big":
                        extra["texture"] = 0.35                # keeps the glass alive over a plain wall or shirt
                        if (bi == 0 and gi == 0) or re.search(r"\$\d", t):
                            extra["sweep"] = [0.3, 0.62]
                        if lit & set(g["big"]):
                            half = base.CAP * s * k / 2
                            extra["rays"] = rays_for(cx, cy, half, behind=behind, size=s, near_face=not behind and y + p["top"] - chin < 0.13,
                                                     bright=base._bright(ctx, (at + end) / 2, cx, cy, pw, 4 * half))
                    elif base._bright(ctx, (at + end) / 2, cx, cy, pw, base.CAP * s * k):
                        extra["shadow"] = 0.7
                    add(ew.word(ctx.next_id(), t, round(at, 3), round(end, 3), x=cx, y=cy, size=s, layer=lay,
                                pair=pair if role == "big" else None, color=None if role == "big" else opts.small_hex(),
                                from_=side, out=out, weight=weight, tracking=look.TRACKING, z=4 if role == "big" else 5,
                                fit=round(pw, 5), reason=f"glass: '{t}'", **extra))
            if tg > t0 or gi == 0:
                _play(ctx, "word", tg + LAND, n_big)
        if out.startswith("whip") and end - last_flutter >= FLUTTER_GAP:
            _play(ctx, "flutter", end - 0.04, bi)
            last_flutter = end
        if bi % 3 == 2:
            _play(ctx, "chime", t0 + 0.35, chimes)
            chimes += 1
    done = _holograms(ctx, wants, els, seen_at, k, add)
    if call:
        _button(ctx, call, els, k, add)
    _rises(ctx, beats, seen_at, done)
    return els


def _single(ctx: Ctx, b: list[dict], t0: float, end: float, how: str, k: float, add) -> None:
    idx = sorted(i for g in b for r in ("pre", "big", "post") for i in g[r])
    parts: list[list[int]] = []
    for i in idx:                                              # very short words share the screen with the next one
        if parts and (base._tail(ctx, i) or ctx.T(i) - ctx.T(parts[-1][0]) < SINGLE_MIN):
            parts[-1].append(i)
        else:
            parts.append([i])
    if len(parts) > 1 and end - ctx.T(parts[-1][0]) < SINGLE_MIN:
        tail = parts.pop()
        parts[-1] += tail
    n = max(6, int((end - t0) / 0.15) + 1)
    chin = max(h.face_y + h.face_r * k for h in (ctx.head(t0 + (end - t0) * j / (n - 1)) for j in range(n)))
    hm = ctx.head_mean(t0, end)
    texts = [base._text(ctx, p) for p in parts]
    size = min(SINGLE_EM, *(SINGLE_W / max(ew.ink(t, look.BOLD, look.TRACKING, True)[1], 1e-6) for t in texts))
    y = min(chin + 0.055 + 0.35 * size * k, kit.SAFE_BOTTOM - 0.05)
    for j, (p, t) in enumerate(zip(parts, texts)):
        a = t0 if j == 0 else ctx.T(p[0]) - 0.04
        z = end if j == len(parts) - 1 else ctx.T(parts[j + 1][0]) - 0.04
        w = ew.ink(t, look.BOLD, look.TRACKING, True)[1] * size
        cx = min(max(hm.x, 0.05 + w / 2), 0.95 - w / 2)
        move = {"quick": 3.4, "dist": 0.6, "from_": "left", "out": "pass"} if how == "pass" else \
            {"quick": 1, "dist": 0, "from_": "left", "out": "none"}
        if how == "pass":                                      # they overlap while one leaves and the next arrives
            a, z = max(0.0, a - 0.05), min(z + 0.03, ctx.end)
        add(ew.word(ctx.next_id(), t, round(a, 3), round(z, 3), x=cx, y=y, size=size, layer="foreground", weight=look.BOLD,
                    tracking=look.TRACKING, z=5, fit=round(w, 5), shadow=0.4, reason=f"glass, one word at a time: '{t}'", **move))
    if how == "pass":
        for j, p in enumerate(parts[:-1:2]):
            _play(ctx, "conveyor", ctx.T(p[0]) + 0.15, j)
    else:
        _play(ctx, "word", t0 + 0.12, 0)


def _holograms(ctx: Ctx, wants: list[dict], els: list[dict], seen_at: list, k: float, add) -> list[float]:
    done: list[float] = []
    done_until = 0.0
    for n, h in enumerate(wants):
        i = int(h["word"])
        a = max(0.0, ctx.T(i) - 0.08)
        until = next((e for s, e, _ in seen_at if s - 0.01 <= ctx.T(i) < e), a + HOLO_ON[0])
        if until - a < HOLO_ON[0]:
            later = next((e for s, e, _ in seen_at if s >= until - 0.05), until)
            until = min(max(until, a + HOLO_ON[0] + 0.2), later)
        b = float(h.get("until") or min(until, a + HOLO_ON[1]))
        cut = next((c for c in ctx.cuts if a + 0.3 < c < b), None)
        b = min(cut or b, ctx.end)
        if b - a < HOLO_FULL:
            line = max([s for s, e, _ in seen_at if s <= a] + [c for c in ctx.cuts if c <= a], default=0.0) + 0.1
            a = max(min(a, line), a - HOLO_LEAD, b - HOLO_FULL, min(a, max(done_until, line)))
        near = next((c for c in ctx.cuts if a - 0.05 <= c <= a + 0.3), None)      # not across a cut
        a = near + 0.03 if near is not None and near > a else a
        if b - a < HOLO_ON[0] * 0.8:
            ctx.notes.append(f"No hologram for '{ctx.words[i]['text']}': it would be up for only {max(0, b - a):.1f}s.")
            continue
        taken = [_box(e, k) for e in els if e["type"] == "text" and e["start"] < b - 0.1 and e["end"] > a + 0.1]
        kind, name = h["kind"], h.get("name")
        props = {q: h[q] for q in ("name", "label", "tone", "yaw", "pitch", "roll", "spin", "n", "colors", "color") if h.get(q)}
        hm = ctx.head_mean(a, b)
        e = None
        if kind in ("cash", "confetti"):
            props.pop("name", None)
            e = holo.hologram(ctx.next_id("hg"), kind, a, b, x=hm.x, y=hm.face_y, w=1, h=1, z=-3, **props)
        elif kind == "growth":
            e = holo.hologram(ctx.next_id("hg"), kind, a, b, x=0.5, y=max(0.18, hm.face_y - 0.075), w=0.93, h=0.19, z=-3, **props)
        elif kind == "route" and hm.top > 0.14:
            e = holo.hologram(ctx.next_id("hg"), kind, a, b, x=min(max(hm.x, 0.44), 0.56), y=max(hm.top + 0.055, 0.2), w=0.86, h=0.238, **props)
        else:
            if kind == "route":
                props, name = {"name": "globe", "tone": "ice"}, "globe"
            if h.get("w") and h.get("x") is not None and h.get("y") is not None:
                spot, w = (float(h["x"]), float(h["y"])), float(h["w"])
            else:
                spot = w = None
                for w in ([float(h["w"])] if h.get("w") else HOLO_W):
                    spot = free_space(ctx, a, b, taken, w * 0.86, w * 0.86 * k)       # the object itself fills 86 % of its box
                    if spot:
                        break
            if not spot:
                ctx.notes.append(f"No hologram for '{ctx.words[i]['text']}': no free space beside or above the person.")
                continue
            props.setdefault("yaw", 26 if spot[0] < hm.x else -26)                     # it faces the person
            props.setdefault("seed", n + 1)
            e = holo.hologram(ctx.next_id("hg"), "object", a, b, x=spot[0], y=spot[1], w=w, aspect=k, **props)
        e["reason"] = f"hologram on '{ctx.words[i]['text']}': {name or kind}"
        add(e)
        _play(ctx, "holo", a + 0.3, n)
        done.append(a)
        done_until = b
    return done


def _button(ctx: Ctx, call: dict, els: list[dict], k: float, add) -> None:
    a, b = max(0.0, ctx.T(call["first"]) - EARLY), ctx.end
    taken = [_box(e, k) for e in els if e["type"] == "text" and e["start"] < b and e["end"] > a + 0.1]
    w, h = 0.42, 0.067
    spot = None
    for s in (1.25, 1.0, 0.85):
        spot = free_space(ctx, a, b, taken, w * s, (h * 1.95) * s, hidden=0.0, bottom=0.78)
        if spot:
            w, h = w * s, h * s
            break
    if not spot:                                               # no room beside the person: under the chin
        hm = ctx.head_mean(a, b)
        spot = (0.5, min(0.72, max([hm.face_y + hm.face_r * k + 0.14] + [q[3] + 0.09 for q in taken])))
    add(holo.hologram(ctx.next_id("hg"), "pill", a, b, x=spot[0], y=spot[1] + 0.45 * h, w=w, h=h, layer="foreground", z=6,
                      text=call["text"], over=call["over"], reason=f"call to action: comment {call['text']}"))
    _play(ctx, "chime", a + 0.35, 0)


def _rises(ctx: Ctx, beats: Beats, seen_at: list, holos: list[float]) -> None:
    """A thin sweep up to a cut or a payoff, a short breath up to another: rarely, never close together."""
    pay = [ctx.T(h.word) for h in beats.heroes if h.accent and h.word < len(ctx.words)]
    starts = [s for s, _, _ in seen_at]
    marks = sorted({*ctx.cuts, *(max((s for s in starts if s <= t), default=t) for t in pay)})
    prev = -RISE_GAP
    n = 0
    for t in marks:
        if t < 1.3 or t - prev < RISE_GAP * (0.6 if n % 2 else 1):
            continue
        _play(ctx, "rise" if n % 2 == 0 and t >= 2.75 else "air", t, n)
        prev = t
        n += 1


def _play(ctx: Ctx, event: str, t: float, k: int) -> None:
    p = sound_rules.glass(event, k)
    at = t - p.peak_at
    if t < ctx.end and at > -p.peak_at:
        ctx.S("add_sfx", f"glass: {event}", path=p.path, at=round(max(0.0, at), 3), gain_db=p.gain_db, tag="glass")
