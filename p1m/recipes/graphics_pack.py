"""HQ Editor step 4 "Graphics" (engine to-do v5 step 9): the Purple Pack listicles, charts, cards and overlays.

    selection.graphics = {
        "look": "match" | "pp_default" | "pp_data" | "pp_premium" | "pp_hype",
        "font": <LIBRARY_FONTS id>,                                   # optional headline font
        "listicles" | "charts" | "cards" | "overlays": {"mode": "auto" | "manual" | "off", "kinds": [ids]},
        "overlay_text": {"name_tag": {name, role}, "location_tag": {place}, "follow_cta": {text},
                         "hook_banner": {text}, "countdown": {seconds}},
    }

Ground rules (CLAUDE.md "the dialogue decides the graphic"):
- A graphic is added only where the speaker's own words support it: a spoken list, a stated number, a tip. Names,
  places and texts come only from the client's `overlay_text`. Nothing is invented.
- Auto = the engine picks what fits the script. Manual = only the picked kinds, still only where the script fits.
  Off = none. Ids this engine can't build yet are accepted and skipped with a note (HQ shows them as "Soon" until
  the catalog lists them).
- No more than two overlays on screen at once. Every graphic is animated (owner rule: never stills).
- The catalog lists an id only after a studio-PC render of it was checked (GRAPHICS_CHECKED).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import kit
from .beats import Beats, clean
from .context import Ctx

INK, GRAPHITE, BONE = "#0D0D0F", "#1C1C21", "#F4F1EA"
DEFAULT_ACCENT = "#FAC34F"                     # Gold Page honey (flat): the default captions' colour

# ---------- the pack (ids and labels match HQ's purple-pack.ts) ----------
GROUPS = ("listicles", "charts", "cards", "overlays")
ITEMS: dict[str, dict[str, str]] = {
    "listicles": {"numbered_stack": "Numbered Stack", "countdown_hero": "Countdown Hero", "checklist": "Checklist",
                  "step_progress": "Step Progress", "tier_list": "Tier List", "do_dont": "Do / Don't",
                  "vertical_timeline": "Vertical Timeline", "swipe_stack": "Swipe Card Stack",
                  "podium_top3": "Podium Top 3", "tabbed_categories": "Tabbed Categories",
                  "strike_list": "Strike-Through List", "icon_grid": "Icon Grid 2×2"},
    "charts": {"big_stat": "Big Stat Callout", "ab_bars": "A vs. B Bars", "highlight_bars": "Highlight Bar Chart",
               "growth_line": "Growth Line", "donut": "Donut", "goal_progress": "Goal Progress Bar",
               "gauge": "Gauge Meter", "before_after_stat": "Before → After Stat", "sparkline": "Sparkline Ticker",
               "stacked_100": "100% Stacked Bar", "leaderboard": "Ranked Leaderboard", "pictogram": "Pictogram Count"},
    "cards": {"quote": "Quote Card", "social_post": "Social Post Card", "comment_reply": "Comment Reply",
              "notification": "Notification Banner", "chat_thread": "Chat Thread", "kpi_card": "KPI Stat Card",
              "speaker_id": "Speaker ID Card", "product": "Product Card", "star_review": "Star Review",
              "pro_tip": "Pro Tip Card", "search_bar": "Search Bar", "event_card": "Date / Event Card"},
    "overlays": {"name_tag": "Lower-Third Name Tag", "follow_cta": "Follow CTA",
                 "progress_bar": "Chaptered Progress Bar", "callout": "Circle & Arrow Callout",
                 "hook_banner": "Hook Banner", "chapter_card": "Chapter Title Card", "location_tag": "Location Tag",
                 "sound_on": "Sound-On Badge", "countdown": "Countdown Timer", "logo_bug": "Logo Bug",
                 "save_prompt": "Save Prompt", "branded_wipe": "Branded Wipe"},
}
GROUP_OF = {i: g for g, items in ITEMS.items() for i in items}
LOOKS = {   # graphics font pairings (Font Library): headline, label, numbers
    "pp_default": {"label": "Default", "head": ("Montserrat", 900), "body": ("Inter", 600), "num": ("Montserrat", 900)},
    "pp_data": {"label": "Data driven", "head": ("Bebas Neue", 400), "body": ("Space Grotesk", 500),
                "num": ("Bebas Neue", 400)},
    "pp_premium": {"label": "Premium", "head": ("DM Serif Display", 400), "body": ("Inter", 500),
                   "num": ("DM Serif Display", 400)},
    "pp_hype": {"label": "Hype mode", "head": ("Anton", 400), "body": ("Permanent Marker", 400),
                "num": ("Anton", 400)},
}
FONTS = {"montserrat": ("Montserrat", 900), "inter": ("Inter", 600), "bebas": ("Bebas Neue", 400),
         "anton": ("Anton", 400), "archivo_black": ("Archivo Black", 400), "poppins": ("Poppins", 700),
         "space_grotesk": ("Space Grotesk", 600), "dm_serif": ("DM Serif Display", 400),
         "playfair_italic": ("Playfair Display", 400), "permanent_marker": ("Permanent Marker", 400),
         "caveat": ("Caveat", 700), "jetbrains_mono": ("JetBrains Mono", 500)}
FONT_ALIASES = {"bebas_neue": "bebas"}
TEXT_LIMITS = {"name": 40, "role": 60, "place": 40, "text": 60}

# ids with a builder below; the catalog advertises them once a render was checked on the studio PC
BUILT = {"numbered_stack", "checklist", "big_stat", "goal_progress", "pro_tip", "notification", "name_tag",
         "follow_cta", "progress_bar", "hook_banner", "location_tag", "sound_on", "countdown", "save_prompt"}
# render-checked on capsys-test 2026-12-13 (check/v2/grab_graphics_*): save_prompt never showed in a check render
GRAPHICS_CHECKED: set[str] = {"numbered_stack", "checklist", "big_stat", "goal_progress", "pro_tip", "notification",
                              "name_tag", "follow_cta", "progress_bar", "hook_banner", "location_tag", "sound_on",
                              "countdown", "looks"}
CHROME = {"progress_bar", "logo_bug", "countdown"}       # small corner / edge pieces, not counted


# ---------- options ----------
@dataclass
class GroupPick:
    mode: str = "auto"
    kinds: list[str] = field(default_factory=list)

    def allows(self, kind: str) -> bool:
        return self.mode == "auto" or (self.mode == "manual" and kind in self.kinds)


@dataclass
class GraphicsOptions:
    look: str = "match"
    font: str | None = None
    groups: dict[str, GroupPick] = field(default_factory=lambda: {g: GroupPick() for g in GROUPS})
    text: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict | None) -> "GraphicsOptions":
        d = dict(d or {})
        o = cls()
        o.look = d.get("look") or "match"
        if o.look != "match" and o.look not in LOOKS:
            raise KeyError(f"unknown graphics look '{o.look}' (have: match, {', '.join(LOOKS)})")
        f = d.get("font")
        if f:
            f = FONT_ALIASES.get(f, f)
            if f not in FONTS:
                raise KeyError(f"unknown graphics font '{f}' (have: {', '.join(FONTS)})")
            o.font = f
        for g in GROUPS:
            v = d.get(g)
            if v is None:
                continue
            if isinstance(v, list):                         # push-4 overlays: string[]
                v = {"mode": "manual" if v else "auto", "kinds": v}
            elif "on" in v and "mode" not in v:             # push-4 groups: {on, kinds}
                v = {"mode": ("manual" if v.get("kinds") else "auto") if v.get("on") else "off",
                     "kinds": v.get("kinds") or []}
            mode = v.get("mode", "auto")
            if mode not in ("auto", "manual", "off"):
                raise KeyError(f"graphics.{g}.mode must be auto, manual or off")
            kinds = [k for k in (v.get("kinds") or []) if isinstance(k, str)]
            bad = [k for k in kinds if GROUP_OF.get(k) != g]
            if bad:
                raise KeyError(f"unknown {g} id(s): {', '.join(bad)}")
            o.groups[g] = GroupPick(mode, kinds)
        o.text = _clean_text(d.get("overlay_text") or {})
        return o


def _clean_text(t: dict) -> dict:
    out = {}
    for k, v in t.items():
        if k not in ITEMS["overlays"] or not isinstance(v, dict):
            continue
        c = {}
        for f, val in v.items():
            if f == "seconds":
                try:
                    s = int(val)
                except (TypeError, ValueError):
                    continue
                if 5 <= s <= 90:
                    c["seconds"] = s
            elif isinstance(val, str) and val.strip():
                c[f] = " ".join(val.split())[:TEXT_LIMITS.get(f, 60)]
        if c:
            out[k] = c
    return out


# ---------- style ----------
@dataclass
class Style:
    head: tuple[str, int]
    body: tuple[str, int]
    num: tuple[str, int]
    accent: str


def style_for(ctx: Ctx, o: GraphicsOptions) -> Style:
    accent = DEFAULT_ACCENT
    head, body = ("League Spartan", 900), ("Inter", 600)
    co = getattr(ctx, "caption_options", None)
    if co:
        from .caption_system import Options, flat_hex, color
        opts = Options.from_dict(co)
        cc = opts.custom_color or {}
        accent = cc.get("solid") or (flat_hex(cc["gradient"], None) if cc.get("gradient") else
                                     flat_hex(color(opts.color).get("gradient"), color(opts.color).get("color")))
        pr = opts.pay_role()
        head = (pr["f"], pr["w"])
    st = Style(head, body, head, accent)
    if o.look in LOOKS:
        lk = LOOKS[o.look]
        st = Style(lk["head"], lk["body"], lk["num"], accent)
    if o.font:
        st.head = FONTS[o.font]
    return st


def _ink_on(accent: str) -> str:
    r, g, b = (int(accent[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return INK if 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.55 else "#FFFFFF"


# ---------- element helpers (groups with children, positions relative to the group) ----------
def _mv(preset, dur, ease="out_expo", delay=0.0, dist=0.06, blur=10):
    return {"preset": preset, "duration": dur, "easing": ease, "delay": delay, "distance": dist, "blur": blur}


def _kid(cid, kind, start, end, why, **kw) -> dict:
    e = {"id": cid, "type": kind, "start": round(start, 3), "end": round(end, 3), "reason": why}
    e.update(kw)
    return e


def _txt(text, size, fam, color, *, weight=None, tracking=-0.01) -> dict:
    sp = {"text": text, "font": fam[0], "weight": weight or fam[1], "size": size, "color": color,
          "tracking": tracking}
    if fam[0] == "Playfair Display":                 # the pack's accent serif is its italic
        sp["italic"] = True
    return sp


def _unique(kids: list[dict], tag: str) -> list[dict]:
    """Element ids must be unique across the whole timeline, children included."""
    for k in kids:
        k["id"] = f"{tag}_{k['id']}"
        if k.get("children"):
            _unique(k["children"], tag)
    return kids


def _group(ctx: Ctx, start, end, x, y, w, h, why, kids, *, z=30, enter=None, exit=None, sound=False) -> dict:
    kids = _unique(kids, f"gp{len(ctx.steps):03d}")
    extra = {}
    if sound:                                    # owner rule (2026-12-12): the woosh when a graphic comes in
        cue = kit.ui_cue(ctx)
        if cue:
            extra["sfx"] = [cue]
    return kit.element(ctx, "group", start, end, why, layer="foreground", z=z, x=round(x, 4), y=round(y, 4),
                       width=round(w, 4), height=round(h, 4), children=kids,
                       enter=enter or _mv("rise", 0.32, dist=0.04), exit=exit or _mv("fade", 0.18, "in_cubic"),
                       **extra)


def _ui_band(ctx: Ctx, start: float, end: float, h: float) -> float:
    """Centre y for a UI graphic of height h: between the chin and the running captions when there is room,
    else just inside the bottom safe line above where the running captions sit."""
    hm = ctx.head_mean(start, min(end, ctx.end), n=4)
    chin = hm.face_y + hm.face_r * ctx.width / ctx.height
    return round(min(max(chin + 0.03 + h / 2, 0.47), kit.SAFE_BOTTOM - 0.17 - h / 2), 4)


# ---------- script reading ----------
ORD = {"first": 1, "firstly": 1, "second": 2, "secondly": 2, "third": 3, "thirdly": 3, "fourth": 4, "fifth": 5,
       "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "1": 1, "2": 2, "3": 3, "4": 4, "5": 5}
LIST_NOUNS = {"things", "ways", "tips", "mistakes", "reasons", "steps", "rules", "signs", "secrets", "questions",
              "lessons", "habits", "tools", "items", "keys"}
TIP_CUES = [("pro", "tip"), ("my", "tip"), ("the", "secret"), ("the", "key"), ("top", "tip"), ("quick", "tip")]
NOTIF_CUES = {"booked", "sold", "paid", "closed", "signed", "hired", "approved", "accepted"}


def _w(ctx: Ctx, i: int) -> str:
    return clean(ctx.words[i]["text"]).lower()


def _phrase(ctx: Ctx, i: int, max_words: int, ends: set[int]) -> list[int]:
    out = []
    j = i
    while j < len(ctx.words) and len(out) < max_words:
        if clean(ctx.words[j]["text"]):
            out.append(j)
        if j in ends:
            break
        j += 1
    return out


def find_lists(ctx: Ctx) -> list[dict]:
    """Spoken enumerations: 'first … second … third' / 'number one … two', at least two items, each item the words
    that follow the marker (up to 4, to the phrase end)."""
    from .beats import phrase_ends
    ends = phrase_ends(ctx)
    marks = []
    for i in range(len(ctx.words)):
        w = _w(ctx, i)
        prev = _w(ctx, i - 1) if i else ""
        if w in ("first", "firstly", "second", "secondly", "third", "thirdly", "fourth", "fifth") or \
                (prev in ("number", "step", "tip", "reason") and w in ORD):
            n = ORD[w]
            item = [j for j in _phrase(ctx, i + 1, 4, ends) if _w(ctx, j) not in (",", "is", "the", "a")][:4]
            if item:
                marks.append({"n": n, "at": ctx.T(i), "item": item, "kind": prev if prev in ("step",) else "list"})
    lists, cur = [], []
    for m in marks:
        if cur and (m["n"] != cur[-1]["n"] + 1 or m["at"] - cur[-1]["at"] > 12):
            if len(cur) >= 2:
                lists.append(cur)
            cur = []
        if not cur and m["n"] != 1:
            continue
        cur.append(m)
    if len(cur) >= 2:
        lists.append(cur)
    return lists


UNITS = {"years", "year", "months", "month", "weeks", "week", "days", "day", "hours", "hour", "minutes", "seconds",
         "classes", "class", "clients", "client", "homes", "home", "houses", "bedrooms", "bedroom", "beds", "bathrooms",
         "baths", "followers", "subscribers", "views", "people", "students", "kids", "families", "members", "deals",
         "listings", "sales", "times", "sessions", "lessons", "videos", "posts", "customers", "buyers", "sellers",
         "offers", "reviews", "stars", "units", "doors", "acres", "square", "sqft", "pounds", "kilos", "miles",
         "steps", "calls", "leads", "orders", "projects", "employees", "locations", "countries", "cities", "books",
         "episodes", "likes", "shares", "comments", "dollars", "k", "million", "billion"}


def find_numbers(ctx: Ctx) -> list[dict]:
    """Numbers the speaker states WITH what they count (a unit word right after), or a % / $ figure. Years,
    addresses and list markers are skipped: a stat graphic must say what it measures."""
    from ..graphics.suggest import parse_number
    out = []
    toks = [w["text"] for w in ctx.words]
    i = 0
    while i < len(toks):
        num = parse_number(toks[i:i + 2])
        if not num:
            i += 1
            continue
        val, used = num
        raw = toks[i]
        prev = clean(toks[i - 1]).lower() if i else ""
        nxt = [clean(t).lower() for t in toks[i + used:i + used + 2]]
        pct = "%" in raw or bool(nxt and nxt[0] in ("percent", "%"))
        money = "$" in raw or bool(nxt and nxt[0] in ("dollars", "bucks"))
        unit = nxt[0] if nxt and nxt[0] in UNITS else None
        year = 1900 <= val <= 2100 and not (pct or money or unit) and float(val).is_integer()
        marker = prev in ("number", "step", "tip", "reason", "chapter", "part", "page")
        i += used
        if year or marker or not (pct or money or unit) or (val < 2 and not pct):
            continue
        if pct and val >= 100 and not (len(nxt) > 1 and nxt[1] in ("more", "growth", "increase", "of", "up")):
            continue                                 # "I'm 100 percent sure" is not a statistic
        label = ""
        if unit:
            label = unit if unit != "square" else "square feet"
        elif (pct or money) and nxt and (nxt[-1] if pct else nxt[0]) in ("off", "more", "less", "faster", "cheaper",
                                                                           "growth"):
            label = nxt[-1] if pct else nxt[0]
        out.append({"value": val, "pct": pct, "money": money, "at": ctx.T(i - used),
                    "end": ctx.E(min(len(toks) - 1, i - 1)), "label": label, "word": i - used})
    return out


def find_tip(ctx: Ctx) -> dict | None:
    from .beats import phrase_ends
    ends = phrase_ends(ctx)
    for i in range(len(ctx.words) - 1):
        if (_w(ctx, i), _w(ctx, i + 1)) in TIP_CUES:
            body = _phrase(ctx, i + 2, 8, ends)
            if body and _w(ctx, body[0]) in ("is", "was"):
                body = body[1:]
            if len(body) >= 2:
                return {"at": ctx.T(i), "words": body}
    return None


def find_notification(ctx: Ctx) -> dict | None:
    from .beats import phrase_ends
    ends = phrase_ends(ctx)
    for i in range(len(ctx.words)):
        if _w(ctx, i) in NOTIF_CUES:
            j = i
            while j > 0 and (j - 1) not in ends and i - j < 5:
                j -= 1
            words = _phrase(ctx, j, 8, ends)
            if len(words) >= 3:
                return {"at": ctx.T(j), "words": words}
    return None


def _say(ctx: Ctx, idx: list[int]) -> str:
    t = " ".join(clean(ctx.words[i]["text"]) for i in idx).strip()
    return t[:1].upper() + t[1:]


# ---------- builders ----------
class Plan:
    def __init__(self, ctx: Ctx, o: GraphicsOptions):
        self.ctx, self.o, self.st = ctx, o, style_for(ctx, o)
        self.placed: list[tuple[str, str, float, float]] = []      # (group, id, start, end)

    def free(self, group: str, a: float, b: float, limit: int = 1) -> bool:
        busy = [p for p in self.placed if p[2] < b and p[3] > a and (p[0] == group or group != "overlays")]
        if group == "overlays":     # the thin progress bar / logo bug are chrome, not counted
            return len([p for p in self.placed if p[0] == "overlays" and p[1] not in CHROME and p[2] < b
                        and p[3] > a]) < 2
        return len(busy) < limit

    def slot(self, group: str, a: float, dur: float, latest: float) -> float | None:
        """Earliest start >= a (up to `latest`) where a `dur`-long graphic fits the on-screen limits."""
        t = a
        while t <= latest and t + dur <= self.ctx.end + 1e-6:
            if self.free(group, t, t + dur):
                return round(t, 3)
            t += 0.25
        return None

    def add(self, group, gid, a, b):
        self.placed.append((group, gid, a, b))

    def clear_captions(self, a: float, b: float, y_from: float) -> None:
        """A tall graphic (a listicle) owns the chest while it is up: running-caption words below y_from that overlap
        it in time are dropped (they stay in the SRT/VTT), with their taps. Big words are never touched."""
        keep, dropped = [], 0
        for st in self.ctx.steps:
            e = st["args"].get("element") if st["op"] == "add_graphic" else None
            if (e and e["type"] == "text" and e.get("layer") == "foreground" and e["y"] >= y_from
                    and e["start"] < b and e["end"] > a and "on its onset" in e.get("reason", "")):
                dropped += 1
                continue
            keep.append(st)
        self.ctx.steps[:] = keep
        self.ctx.taps[:] = [(t, g) for t, g in self.ctx.taps if not a <= t <= b]
        if dropped:
            self.ctx.notes.append(f"Listicle {a:.1f}-{b:.1f}s: the running captions under it were left out while it "
                                  "is up (still in the SRT/VTT).")


def numbered_stack(p: Plan, lst: list[dict], checklist=False) -> None:
    ctx, st = p.ctx, p.st
    a = max(0.0, lst[0]["at"] - 0.1)
    last = max(m["at"] for m in lst)
    b = min(ctx.end, last + 3.0, max(last + 1.5, ctx.end - 2.7))     # leave the last seconds to the follow CTA
    n = len(lst)
    # under the LOWEST the chin gets while the list is up (render check 2026-12-13: he leans in mid-list)
    hs = [ctx.head(a + (b - a) * k / 8) for k in range(9)]
    top = max(x.face_y + x.face_r * ctx.width / ctx.height for x in hs) + 0.03
    room = kit.SAFE_BOTTOM - 0.02 - top
    row_h = max(0.034, min(0.048, (room - (n - 1) * 0.01) / n))
    h = n * row_h + (n - 1) * 0.01
    y = round(min(top + h / 2, kit.SAFE_BOTTOM - 0.02 - h / 2), 4)
    p.clear_captions(a, b, y - h / 2 - 0.02)
    kids = []
    for k, m in enumerate(lst):
        t0 = round(m["at"] - a, 3)
        ry = (k * (row_h + 0.01) + row_h / 2) / h
        kids.append(_kid(f"row{k}", "shape", t0, b - a, f"row {k + 1}", x=0.5, y=round(ry, 4), width=1.0,
                         height=round(row_h / h, 4), z=0, props={"kind": "pill"},
                         style={"fill": "rgba(13,13,15,0.78)", "stroke": {"width": 1.2, "color": "rgba(244,241,234,0.18)"}},
                         enter=_mv("slide_left", 0.3, dist=0.08)))
        mark = "✓" if checklist else str(m["n"])
        kids.append(_kid(f"badge{k}", "shape", t0 + 0.06, b - a, "number badge", x=0.07, y=round(ry, 4),
                         width=round(row_h * 0.78 * ctx.height / ctx.width / 0.8, 4), height=round(row_h * 0.78 / h, 4),
                         z=1, props={"kind": "pill"}, style={"fill": st.accent}, enter=_mv("pop", 0.22, "out_back")))
        kids.append(_kid(f"num{k}", "text", t0 + 0.08, b - a, "number", x=0.07, y=round(ry, 4), z=2,
                         props={"align": "center", "spans": [_txt(mark, 0.034, st.num, _ink_on(st.accent))]},
                         enter=_mv("fade", 0.12)))
        kids.append(_kid(f"item{k}", "text", t0 + 0.1, b - a, f"item {k + 1} in the speaker's words", x=0.15,
                         y=round(ry, 4), anchor=(0, 0.5), z=2,
                         props={"align": "left", "spans": [_txt(_say(ctx, m["item"]), 0.036, st.body, BONE)]},
                         enter=_mv("blur", 0.22)))
    _group(ctx, a, b, 0.5, y, 0.8, h, f"{'checklist' if checklist else 'numbered stack'}: the list the speaker says",
           kids, sound=True)


def big_stat(p: Plan, num: dict) -> None:
    ctx, st = p.ctx, p.st
    a, b = max(0.0, num["at"] - 0.1), min(ctx.end, num["end"] + 2.4)
    h = 0.12
    y = _ui_band(ctx, a, b, h)
    prefix = "$" if num["money"] else ""
    suffix = "%" if num["pct"] else ""
    v = num["value"]
    dec = 0 if float(v).is_integer() else 1
    kids = [
        _kid("bg", "shape", 0, b - a, "stat card", x=0.5, y=0.5, width=1, height=1, z=0, props={"kind": "rounded",
                                                                                                "radius": 30},
             style={"fill": "rgba(13,13,15,0.80)", "stroke": {"width": 1.2, "color": "rgba(244,241,234,0.16)"}},
             enter=_mv("grow", 0.24, "out_back")),
        _kid("num", "counter", 0.08, b - a, "the number the speaker states, counting up", x=0.5, y=0.40, z=1,
             props={"from": 0, "to": v, "decimals": dec, "prefix": prefix, "suffix": suffix, "duration": 0.9,
                    "easing": "out_expo"},
             style={"font": st.num[0], "weight": st.num[1], "size": 0.10, "color": st.accent},
             enter=_mv("fade", 0.15)),
    ]
    if num["label"]:
        kids.append(_kid("label", "text", 0.3, b - a, "what the number is, in the speaker's words", x=0.5, y=0.80,
                         z=1, props={"align": "center",
                                     "spans": [_txt(num["label"].upper(), 0.03, st.body, BONE, tracking=0.08)]},
                         enter=_mv("fade", 0.2)))
    _group(ctx, a, b, 0.5, y, 0.56, h, f"big stat: {prefix}{v:g}{suffix} (said at {num['at']:.2f}s)", kids,
           sound=True)


def goal_progress(p: Plan, num: dict) -> None:
    ctx, st = p.ctx, p.st
    a, b = max(0.0, num["at"] - 0.1), min(ctx.end, num["end"] + 2.4)
    h = 0.075
    y = _ui_band(ctx, a, b, h)
    v = max(0.0, min(100.0, num["value"]))
    kids = [
        _kid("bar", "bar", 0.1, b - a, "progress bar filling to the stated percent", x=0.5, y=0.74, width=1.0,
             height=0.24, z=0, props={"value": [0, round(v / 100, 4)], "duration": 0.9, "easing": "out_expo",
                                     "track": "rgba(244,241,234,0.18)"},
             style={"gradient": [st.accent, st.accent]}, enter=_mv("fade", 0.15)),
        _kid("pct", "counter", 0.1, b - a, "the stated percent", x=0.0, y=0.22, anchor=(0, 0.5), z=2,
             props={"from": 0, "to": v, "decimals": 0, "suffix": "%", "duration": 0.9, "easing": "out_expo"},
             style={"font": st.num[0], "weight": st.num[1], "size": 0.06, "color": BONE}, enter=_mv("fade", 0.15)),
    ]
    if num["label"]:
        kids.append(_kid("label", "text", 0.25, b - a, "label in the speaker's words", x=1.0, y=0.22, anchor=(1, 0.5),
                         z=2, props={"align": "right", "spans": [_txt(num["label"], 0.03, st.body, BONE)]},
                         enter=_mv("fade", 0.2)))
    _group(ctx, a, b, 0.5, y, 0.72, h, f"goal progress: {v:g}% (said at {num['at']:.2f}s)", kids, sound=True)


def card(p: Plan, a: float, b: float, label: str, body: str, why: str, *, notif=False) -> None:
    ctx, st = p.ctx, p.st
    h = 0.095 if not notif else 0.075
    y = _ui_band(ctx, a, b, h)
    kids = [
        _kid("bg", "shape", 0, b - a, "card", x=0.5, y=0.5, width=1, height=1, z=0,
             props={"kind": "pill" if notif else "rounded", "radius": 30},
             style={"glass": {"blur": 24, "tint": "rgba(28,28,33,0.72)", "saturate": 1.4},
                    "stroke": {"width": 1.2, "color": "rgba(244,241,234,0.16)"}},
             enter=_mv("grow", 0.22, "out_back")),
        _kid("tag", "text", 0.1, b - a, "card label", x=0.06, y=0.3, anchor=(0, 0.5), z=1,
             props={"align": "left", "spans": [_txt(label, 0.026, st.body, st.accent, tracking=0.1)]},
             enter=_mv("fade", 0.15)),
        _kid("body", "text", 0.16, b - a, "the speaker's own words", x=0.06, y=0.66, anchor=(0, 0.5), z=1,
             props={"align": "left", "spans": [_txt(body, 0.034, st.body, BONE)]}, enter=_mv("blur", 0.22)),
    ]
    _group(ctx, a, b, 0.5, y, 0.82, h, why, kids, sound=True)


def pill(p: Plan, a, b, x, y, text, why, *, icon=None, fill=None, color=None, w=None, sound=False) -> None:
    ctx, st = p.ctx, p.st
    fill = fill or st.accent
    color = color or _ink_on(fill)
    pad = 0.12 if icon else 0.08
    size = min(0.034, (0.78 - pad) / max(kit.text_w(text, 1.0, st.body[0], st.body[1]), 1e-6))   # never overflows
    tw = kit.text_w(text, size, st.body[0], st.body[1])
    w = w or tw + pad
    h = 0.05
    kids = [_kid("bg", "shape", 0, b - a, "pill", x=0.5, y=0.5, width=1, height=1, z=0, props={"kind": "pill"},
                 style={"fill": fill, "shadow": {"y": 8, "blur": 24, "color": "rgba(0,0,0,0.3)"}},
                 enter=_mv("grow", 0.24, "out_back"))]
    tx = 0.5
    if icon:
        kids.append(_kid("icon", "icon", 0.12, b - a, icon, x=round(0.05 / w + 0.02, 4), y=0.5, z=1,
                         props={"name": icon}, style={"size": 0.032, "color": color, "stroke_width": 2.4},
                         enter=_mv("pop", 0.2, "out_back")))
        tx = 0.5 + 0.03 / w
    kids.append(_kid("t", "text", 0.1, b - a, text, x=round(tx, 4), y=0.5, z=1,
                     props={"align": "center", "spans": [_txt(text, size, st.body, color)]}, enter=_mv("fade", 0.15)))
    _group(ctx, a, b, x, y, w, h, why, kids, sound=sound)


def progress_bar(p: Plan) -> None:
    ctx, st = p.ctx, p.st
    from .beats import phrase_ends
    ends = sorted(ctx.E(i) for i in phrase_ends(ctx))
    marks = []
    for k in (1, 2, 3):                                    # chapter ticks at the sentence ends nearest the quarters
        t = ctx.end * k / 4
        if ends:
            marks.append(min(ends, key=lambda e: abs(e - t)))
    y = round(kit.SAFE_TOP - 0.02, 4)
    kids = [_kid("bar", "bar", 0, ctx.end, "progress so far", x=0.5, y=0.5, width=1, height=1, z=0,
                 props={"value": [0, 1], "duration": round(ctx.end, 3), "easing": "linear",
                        "track": "rgba(244,241,234,0.22)"},
                 style={"gradient": [st.accent, st.accent]}, enter=_mv("fade", 0.3))]
    for k, t in enumerate(sorted(set(marks))):
        kids.append(_kid(f"tick{k}", "shape", 0, ctx.end, "chapter tick", x=round(t / ctx.end, 4), y=0.5,
                         width=0.006, height=1.6, z=2, props={"kind": "rect"}, style={"fill": INK},
                         enter=_mv("fade", 0.3)))
    _group(ctx, 0.0, ctx.end, 0.5, y, 0.86, 0.006, "chaptered progress bar (video over 30 s)", kids, z=40,
           enter=_mv("fade", 0.3), exit=_mv("none", 0))


# ---------- the step ----------
def build_graphics(ctx: Ctx, beats: Beats, graphics: dict | None) -> None:
    if not graphics:
        return
    o = GraphicsOptions.from_dict(graphics)
    p = Plan(ctx, o)
    skipped = sorted({k for g in GROUPS for k in o.groups[g].kinds if k not in BUILT})
    if skipped:
        ctx.notes.append("Graphics not built yet (skipped): " + ", ".join(ITEMS[GROUP_OF[k]][k] for k in skipped))

    # listicles: only when the speaker actually lists things
    lp = o.groups["listicles"]
    if lp.mode != "off":
        for lst in find_lists(ctx):
            kind = "checklist" if lp.allows("checklist") and (lp.mode == "manual" and "numbered_stack" not in
                                                                lp.kinds) else "numbered_stack"
            if not lp.allows(kind):
                kind = "checklist" if lp.allows("checklist") else None
            a = lst[0]["at"]
            b = min(ctx.end, lst[-1]["at"] + 3.0, max(lst[-1]["at"] + 1.5, ctx.end - 2.7))
            if kind and p.free("listicles", a, b):
                numbered_stack(p, lst, checklist=kind == "checklist")
                p.add("listicles", kind, a, b)
        if lp.mode == "manual" and not any(x[0] == "listicles" for x in p.placed):
            ctx.notes.append("Listicles: the speaker doesn't list things (first… second…), so none was added.")

    # charts: numbers the speaker states
    cp = o.groups["charts"]
    if cp.mode != "off":
        n_placed = 0
        for num in find_numbers(ctx):
            if n_placed >= 2:
                break
            a, b = num["at"], num["end"] + 2.4
            if not p.free("charts", a, b) or not p.free("listicles", a, b):
                continue
            if num["pct"] and cp.allows("goal_progress") and 0 < num["value"] <= 100:
                goal_progress(p, num)
                p.add("charts", "goal_progress", a, b)
            elif cp.allows("big_stat"):
                big_stat(p, num)
                p.add("charts", "big_stat", a, b)
            else:
                continue
            n_placed += 1
        if cp.mode == "manual" and not n_placed:
            ctx.notes.append("Charts: no number in the script fits the picked charts, so none was added.")

    # cards
    kp = o.groups["cards"]
    if kp.mode != "off":
        tip = find_tip(ctx) if kp.allows("pro_tip") else None
        if tip:
            a = tip["at"]
            b = min(ctx.end, ctx.E(tip["words"][-1]) + 2.0)
            if p.free("cards", a, b) and p.free("charts", a, b) and p.free("listicles", a, b):
                card(p, a, b, "PRO TIP", _say(ctx, tip["words"]), "pro tip card: the tip in the speaker's words")
                p.add("cards", "pro_tip", a, b)
        nt = find_notification(ctx) if kp.allows("notification") else None
        if nt:
            a = nt["at"]
            b = min(ctx.end, ctx.E(nt["words"][-1]) + 1.8)
            if p.free("cards", a, b):
                card(p, a, b, "NEW MESSAGE", _say(ctx, nt["words"]), "notification banner: the moment the speaker "
                     "describes, in their words", notif=True)
                p.add("cards", "notification", a, b)

    # overlays (max two at once)
    op, txt = o.groups["overlays"], o.text
    if op.mode != "off":
        def want(k, auto_ok=True):
            return (op.mode == "manual" and k in op.kinds) or (op.mode == "auto" and auto_ok)
        if want("hook_banner"):
            t = (txt.get("hook_banner") or {}).get("text")
            if not t:
                from .beats import phrase_ends
                t = _say(ctx, _phrase(ctx, 0, 4, phrase_ends(ctx)))
            a, b = 0.15, min(2.6, ctx.end)
            if t and p.free("overlays", a, b):
                pill(p, a, b, 0.5, round(kit.SAFE_TOP + 0.035, 4), t, "hook banner in the first seconds",
                     fill=BONE, color=INK, sound=True)
                p.add("overlays", "hook_banner", a, b)
        if want("sound_on", bool(ctx.tl.audio.music)):
            first_hero = min([ctx.T(h.word) for h in beats.heroes] or [ctx.end])
            a, b = 0.2, max(1.2, min(2.0, first_hero - 0.1, ctx.end))
            if p.free("overlays", a, b):
                pill(p, a, b, 0.5, round(kit.SAFE_TOP + 0.095, 4), "Sound on", "sound-on badge (first 2 s)",
                     icon="volume", fill="rgba(13,13,15,0.78)", color=BONE)
                p.add("overlays", "sound_on", a, b)
        nt = txt.get("name_tag")
        if nt and want("name_tag") and nt.get("name"):
            a = p.slot("overlays", 0.6, 3.6, 8.0)
            b = min((a or 0) + 3.6, ctx.end)
            if a is not None:
                from ..graphics.effects import build as fx_build
                for e in fx_build("lower_third", {"start": a, "end": b, "name": nt["name"],
                                                  "title": nt.get("role", ""), "brand": p.st.accent,
                                                  "y": _ui_band(ctx, a, b, 0.08)}):
                    e["id"] = ctx.next_id()
                    _unique(e.get("children") or [], e["id"])
                    ctx.S("add_graphic", "lower-third name tag (client's text)", element=e)
                p.add("overlays", "name_tag", a, b)
        elif op.mode == "manual" and "name_tag" in op.kinds:
            ctx.notes.append("Name tag: no name given in the Graphics step, so it was left out.")
        lt = txt.get("location_tag")
        if lt and want("location_tag"):
            top_busy = max([e for g, i, _, e in p.placed if i == "hook_banner"] or [0.0])   # one at a time up top
            a = p.slot("overlays", max(1.0, top_busy + 0.1), 3.0, 12.0)
            b = min((a or 0) + 3.0, ctx.end)
            if a is not None:
                pill(p, a, b, 0.5, round(kit.SAFE_TOP + 0.035, 4), lt["place"], "location tag (client's text)",
                     icon="pin", fill="rgba(13,13,15,0.78)", color=BONE)
                p.add("overlays", "location_tag", a, b)
        elif op.mode == "manual" and "location_tag" in op.kinds:
            ctx.notes.append("Location tag: no place given, so it was left out.")
        cd = (txt.get("countdown") or {}).get("seconds")
        if cd and want("countdown"):
            a, b = 0.0, min(float(cd), ctx.end)
            if True:                                                    # corner chrome: not counted
                kids = [_kid("bg", "shape", 0, b - a, "timer disc", x=0.5, y=0.5, width=1, height=1, z=0,
                             props={"kind": "circle"}, style={"fill": "rgba(13,13,15,0.78)"},
                             enter=_mv("pop", 0.22, "out_back")),
                        _kid("n", "counter", 0.05, b - a, "seconds left", x=0.5, y=0.5, z=1,
                             props={"from": cd, "to": max(0, cd - (b - a)), "decimals": 0, "duration": b - a,
                                    "easing": "linear", "rounding": "ceil", "format": "mm:ss" if cd >= 60 else None},
                             style={"font": p.st.num[0], "weight": p.st.num[1], "size": 0.04,
                                    "color": p.st.accent}, enter=_mv("fade", 0.15))]
                _group(ctx, a, b, 0.12, 0.40, 0.11, round(0.11 * ctx.width / ctx.height, 4),
                       f"countdown timer from {cd} s (client's setting)", kids)
                p.add("overlays", "countdown", a, b)
        if want("progress_bar", ctx.end > 30):
            p.add("overlays", "progress_bar", 0.0, ctx.end)
            progress_bar(p)
        has_list = any(x[0] == "listicles" for x in p.placed)
        cta_a = max(0.0, ctx.end - 2.6)
        if want("save_prompt", has_list) and ctx.end > 8:
            a, b = max(0.0, cta_a - 2.4), cta_a
            busy = any(g != "overlays" and s0 < b and e0 > a for g, _, s0, e0 in p.placed)
            if busy:
                ctx.notes.append("Save prompt: a graphic is still up before the follow CTA, so it was left out.")
            elif p.free("overlays", a, b):
                pill(p, a, b, 0.5, round(kit.SAFE_BOTTOM - 0.2, 4), "Save this for later", "save prompt",
                     icon="bookmark", fill="rgba(13,13,15,0.78)", color=BONE)
                p.add("overlays", "save_prompt", a, b)
        if want("follow_cta", ctx.end >= 10):
            t = (txt.get("follow_cta") or {}).get("text") or "Follow for more"
            cta_a = max([cta_a] + [e0 for g, _, s0, e0 in p.placed if g != "overlays" and e0 > cta_a])
            if ctx.end - cta_a >= 1.2 and p.free("overlays", cta_a, ctx.end):
                pill(p, cta_a, ctx.end, 0.5, round(kit.SAFE_BOTTOM - 0.2, 4), t, "follow CTA (last seconds)",
                     icon="plus")
                p.add("overlays", "follow_cta", cta_a, ctx.end)
    if p.placed:
        ctx.notes.append("Graphics: " + ", ".join(f"{ITEMS[g][i]} at {a:.1f}s" for g, i, a, _ in p.placed))


def catalog_section() -> dict:
    """The `graphics` block HQ reads: only ids built AND render-checked are listed (the rest stay "Soon")."""
    ok = BUILT & GRAPHICS_CHECKED
    sec = {g: [{"id": i, "label": lab} for i, lab in items.items() if i in ok] for g, items in ITEMS.items()}
    if "looks" in GRAPHICS_CHECKED:
        sec["looks"] = [{"id": k, "label": v["label"]} for k, v in LOOKS.items()]   # "match" is HQ's own default
        sec["fonts"] = [{"id": k, "family": f, "weight": w} for k, (f, w) in FONTS.items()]
    return {k: v for k, v in sec.items() if v}
