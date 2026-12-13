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
from pathlib import Path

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
BUILT = {"product", "star_review",
         "tier_list", "vertical_timeline", "swipe_stack", "tabbed_categories", "highlight_bars", "growth_line",
         "sparkline", "stacked_100", "leaderboard", "social_post", "comment_reply", "chat_thread", "logo_bug",
         "strike_list", "do_dont", "icon_grid", "podium_top3", "donut", "gauge", "pictogram", "quote",
         "chapter_card", "branded_wipe",
         "step_progress", "countdown_hero", "before_after_stat", "ab_bars", "kpi_card", "event_card", "search_bar",
         "speaker_id",
         "numbered_stack", "checklist", "big_stat", "goal_progress", "pro_tip", "notification", "name_tag",
         "follow_cta", "progress_bar", "hook_banner", "location_tag", "sound_on", "countdown", "save_prompt"}
# render-checked on capsys-test 2026-12-13 (check/v2/grab_graphics_*, grab_batch2_*)
GRAPHICS_CHECKED: set[str] = {"numbered_stack", "checklist", "big_stat", "goal_progress", "pro_tip", "notification",
                              "name_tag", "follow_cta", "progress_bar", "hook_banner", "location_tag", "sound_on",
                              "countdown", "looks",
                              # batch 2
                              "step_progress", "countdown_hero", "before_after_stat", "ab_bars", "kpi_card",
                              "event_card", "search_bar", "speaker_id", "save_prompt",
                              # batch 3 (capsys-test v44 + hormozi-dialed v45 for the tall ones on a mid shot)
                              "strike_list", "do_dont", "icon_grid", "podium_top3", "donut", "gauge", "pictogram",
                              "quote", "chapter_card", "branded_wipe",
                              # last batch (hormozi-dialed v46-v49)
                              "tier_list", "vertical_timeline", "swipe_stack", "tabbed_categories", "highlight_bars",
                              "growth_line", "sparkline", "stacked_100", "leaderboard", "social_post",
                              "comment_reply", "chat_thread", "logo_bug",
                              # client-given cards (hormozi-dialed v50: demo photo + demo reviews)
                              "product", "star_review"}
CHROME = {"progress_bar", "logo_bug", "countdown", "branded_wipe"}       # small corner / edge pieces, not counted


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
    logo: str | None = None              # local path of the client's logo (set by the job, never by HQ)
    cards: dict = field(default_factory=dict)   # client-given product / reviews (_clean_card_inputs)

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
        o.cards = _clean_card_inputs(d.get("card_inputs") or {})
        lg = d.get("logo")
        o.logo = lg if isinstance(lg, str) and lg else None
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
            _unique(k["children"], k["id"])       # nested groups: prefixed with their own parent's id
    return kids


def _clear_band(ctx: Ctx, a: float, b: float, y0: float, y1: float) -> int:
    """Running-caption words inside [y0, y1] while [a, b] is up step aside for a card (they stay in the SRT/VTT,
    their taps go too). Big words are never touched."""
    keep, dropped = [], 0
    for st in ctx.steps:
        e = st["args"].get("element") if st["op"] == "add_graphic" else None
        if (e and e["type"] == "text" and e.get("layer") == "foreground" and y0 <= e["y"] <= y1
                and e["start"] < b and e["end"] > a and "on its onset" in e.get("reason", "")):
            dropped += 1
            continue
        keep.append(st)
    if dropped:
        ctx.steps[:] = keep
        ctx.taps[:] = [(t, g) for t, g in ctx.taps if not a <= t <= b]
    return dropped


def _group(ctx: Ctx, start, end, x, y, w, h, why, kids, *, z=30, enter=None, exit=None, sound=False) -> dict:
    kids = _unique(kids, f"gp{len(ctx.steps):03d}")
    if y > 0.4 and _clear_band(ctx, start, end, y - h / 2 - 0.04, y + h / 2 + 0.05):     # render check: mid
        ctx.notes.append(f"{why.split(':')[0].capitalize()} {start:.1f}-{end:.1f}s: the running captions under "  # shots
                         "it step aside while it is up (still in the SRT/VTT).")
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
    hs = [ctx.head(start + (min(end, ctx.end) - start) * k / 6) for k in range(7)]
    chin = max(x.face_y + x.face_r * ctx.width / ctx.height for x in hs)      # the lowest the chin gets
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
                (prev in ("step", "tip", "reason") and w in ORD):
            n = ORD[w]
            step = prev == "step" or (i + 1 < len(ctx.words) and _w(ctx, i + 1) in ("step", "steps"))
            start = i + 2 if step and prev != "step" else i + 1
            item = [j for j in _phrase(ctx, start, 4, ends) if _w(ctx, j) not in (",", "is", "the", "a")][:4]
            if item:
                marks.append({"n": n, "at": ctx.T(i - 1 if prev == "step" else i), "item": item,
                              "kind": "step" if step else "list"})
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


# ---------- batch 2 readers (2026-12-13) ----------
WEEKDAYS = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
MONTHS = {"january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december", "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec"}
QUESTION_STARTS = {"how", "what", "why", "where", "when", "which", "should", "can", "is", "are", "do", "does"}
UP_WORDS = {"up", "increase", "increased", "grew", "grown", "growth", "rose", "jumped", "doubled", "higher", "more",
            "gained", "boosted"}
DOWN_WORDS = {"down", "dropped", "fell", "lower", "less", "decreased", "cut", "lost", "shrank"}
STOP = {"the", "a", "an", "and", "of", "to", "is", "was", "were", "in", "on", "at", "for", "it", "that", "this",
        "we", "i", "you", "they", "he", "she", "our", "my", "your", "their", "so", "but", "or", "with", "are",
        "were", "have", "has", "had", "will", "would", "can", "be", "been"}


def find_countdowns(ctx: Ctx) -> list[list[dict]]:
    """'Number three … number two … number one': at least three markers counting down to one, each item the words
    after the marker."""
    from .beats import phrase_ends
    ends = phrase_ends(ctx)
    marks = []
    for i in range(1, len(ctx.words)):
        if _w(ctx, i - 1) in ("number", "no") and _w(ctx, i) in ORD:
            item = [j for j in _phrase(ctx, i + 1, 4, ends) if _w(ctx, j) not in ("is", "the", "a")][:4]
            if item:
                marks.append({"n": ORD[_w(ctx, i)], "at": ctx.T(i - 1), "item": item, "kind": "countdown"})
    out, cur = [], []
    for m in marks:
        if cur and (m["n"] != cur[-1]["n"] - 1 or m["at"] - cur[-1]["at"] > 15):
            cur = []
        cur.append(m)
        if m["n"] == 1 and len(cur) >= 3:
            out.append(cur)
            cur = []
    return out


def find_before_after(ctx: Ctx) -> list[dict]:
    """'from 40 to 120 homes' / 'went from 3 percent to 9 percent': both numbers said, in that order."""
    from ..graphics.suggest import parse_number
    toks = [w["text"] for w in ctx.words]
    out = []
    for i, t in enumerate(toks):
        if clean(t).lower() != "from":
            continue
        a = parse_number(toks[i + 1:i + 3])
        if not a:
            continue
        j0 = i + 1 + a[1]
        for j in range(j0, min(j0 + 5, len(toks))):
            if clean(toks[j]).lower() == "to":
                b = parse_number(toks[j + 1:j + 3])
                if not b or b[0] == a[0]:
                    break
                k = j + 1 + b[1]
                nxt = [clean(x).lower() for x in toks[k:k + 2]]
                mid = [clean(x).lower() for x in toks[j0:j]]
                pct = "%" in toks[i + 1] or "%" in toks[j + 1] or "percent" in nxt[:1] + mid[:1]
                money = "$" in toks[i + 1] or "$" in toks[j + 1]
                unit = next((u for u in nxt[:1] + mid[:1] if u in UNITS), "")
                if pct or money or unit:
                    out.append({"from": a[0], "to": b[0], "pct": pct, "money": money, "unit": unit,
                                "at": ctx.T(i), "end": ctx.E(min(len(toks) - 1, k)), "word": i})
                break
    return out


def find_comparisons(ctx: Ctx, nums: list[dict]) -> list[tuple[dict, dict, list[int], list[int]]]:
    """Two figures with the same unit (or both %) said within 8 s: each bar is labelled with up to 3 words the
    speaker said just before its number."""
    out = []
    for x, y in zip(nums, nums[1:]):
        same = (x["label"] and x["label"] == y["label"]) or (x["pct"] and y["pct"]) or (x["money"] and y["money"])
        if same and y["at"] - x["at"] <= 8 and x["value"] != y["value"]:
            def lead(n):
                k = n["word"] - 1
                words = []
                while k >= 0 and len(words) < 3 and n["word"] - k <= 5:
                    if _w(ctx, k) and _w(ctx, k) not in STOP:
                        words.insert(0, k)
                    k -= 1
                return words
            out.append((x, y, lead(x), lead(y)))
    return out


def find_growth(ctx: Ctx, nums: list[dict]) -> list[dict]:
    """A figure said next to 'up / grew / doubled …' or 'down / dropped …' (within 3 words)."""
    out = []
    for n in nums:
        near = {_w(ctx, k) for k in range(max(0, n["word"] - 3), min(len(ctx.words), n["word"] + 4))}
        if near & UP_WORDS:
            out.append({**n, "dir": "up"})
        elif near & DOWN_WORDS:
            out.append({**n, "dir": "down"})
    return out


def find_dates(ctx: Ctx) -> list[dict]:
    """A weekday or a month the speaker names ('this Saturday from 2 to 4', 'December 14th'): the card shows those
    words, nothing else."""
    from .beats import phrase_ends
    ends = phrase_ends(ctx)
    out = []
    for i in range(len(ctx.words)):
        w = _w(ctx, i)
        day_follows = any(re.match(r"^\d", ctx.words[j]["text"]) or _w(ctx, j) in ORD
                          for j in range(i + 1, min(i + 3, len(ctx.words))))
        if w in WEEKDAYS or (w in MONTHS and day_follows):      # a month alone ("list in December") is no date
            s = i - 1 if i and _w(ctx, i - 1) in ("this", "next", "on") else i
            words = _phrase(ctx, s, 6, ends)
            out.append({"at": ctx.T(s), "words": words})
            break
    return out


def find_question(ctx: Ctx, within: float = 8.0) -> dict | None:
    """The hook question in the first seconds ('How do you price a home…'): a phrase starting with a question word,
    at least four words."""
    from .beats import phrase_ends
    ends = phrase_ends(ctx)
    starts = [0] + sorted(e + 1 for e in ends)
    for s in starts:
        if s >= len(ctx.words) or ctx.T(s) > within:
            break
        if _w(ctx, s) in QUESTION_STARTS:
            words = _phrase(ctx, s, 8, ends)
            if len(words) >= 4:
                return {"at": ctx.T(s), "words": words}
    return None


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


def numbered_stack(p: Plan, lst: list[dict], checklist=False, until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    a = max(0.0, lst[0]["at"] - 0.1)
    last = max(m["at"] for m in lst)
    b = min(ctx.end, last + 3.0, max(last + 1.5, ctx.end - 2.7))     # leave the last seconds to the follow CTA
    b = min(b, until) if until else b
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


def big_stat(p: Plan, num: dict, until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    a, b = max(0.0, num["at"] - 0.1), min(ctx.end, num["end"] + 2.4)
    b = min(b, until) if until else b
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


def goal_progress(p: Plan, num: dict, until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    a, b = max(0.0, num["at"] - 0.1), min(ctx.end, num["end"] + 2.4)
    b = min(b, until) if until else b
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
# ---------- batch 2 builders (2026-12-13) ----------
def _dark_bg(dur, kind="rounded", radius=30):
    return _kid("bg", "shape", 0, dur, "card", x=0.5, y=0.5, width=1, height=1, z=0,
                props={"kind": kind, "radius": radius},
                style={"fill": "rgba(13,13,15,0.80)", "stroke": {"width": 1.2, "color": "rgba(244,241,234,0.16)"}},
                enter=_mv("grow", 0.24, "out_back"))


def _fmt(v: float, pct=False, money=False) -> tuple[str, str, int]:
    return ("$" if money else ""), ("%" if pct else ""), (0 if float(v).is_integer() else 1)


def step_progress(p: Plan, steps: list[dict], until: float | None = None) -> None:
    """'STEP 2 OF 4' over a dotted track; each step's dot fills and its words change on the step's marker."""
    ctx, st = p.ctx, p.st
    a = max(0.0, steps[0]["at"] - 0.1)
    b = min(ctx.end, steps[-1]["at"] + 3.0, max(steps[-1]["at"] + 1.5, ctx.end - 2.7))
    b = min(b, until) if until else b
    n, h = len(steps), 0.11
    y = _ui_band(ctx, a, b, h)
    kids = [_dark_bg(b - a),
            _kid("track", "shape", 0.05, b - a, "step track", x=0.5, y=0.5, width=0.84, height=0.03, z=1,
                 props={"kind": "pill"}, style={"fill": "rgba(244,241,234,0.18)"}, enter=_mv("fade", 0.2))]
    for k, s in enumerate(steps):
        t0 = round(s["at"] - a, 3)
        t1 = round((steps[k + 1]["at"] - a) if k + 1 < n else (b - a), 3)
        dx = 0.08 + 0.84 * (k / max(n - 1, 1))
        kids += [
            _kid(f"dot{k}", "shape", 0, b - a, f"step {k + 1} dot", x=round(dx, 4), y=0.5, width=0.05,
                 height=round(0.05 * ctx.width / ctx.height * 0.88 / h * 1.0, 4), z=2, props={"kind": "circle"},
                 style={"fill": "rgba(244,241,234,0.28)"}, enter=_mv("fade", 0.2)),
            _kid(f"on{k}", "shape", t0, b - a, f"step {k + 1} reached", x=round(dx, 4), y=0.5, width=0.05,
                 height=round(0.05 * ctx.width / ctx.height * 0.88 / h * 1.0, 4), z=3, props={"kind": "circle"},
                 style={"fill": st.accent}, enter=_mv("pop", 0.25, "out_back")),
            _kid(f"lab{k}", "text", t0, t1, f"step {k + 1} label", x=0.06, y=0.2, anchor=(0, 0.5), z=3,
                 props={"align": "left", "spans": [_txt(f"STEP {k + 1} OF {n}", 0.026, st.body, st.accent,
                                                        tracking=0.1)]},
                 enter=_mv("fade", 0.15), exit=_mv("fade", 0.1)),
            _kid(f"txt{k}", "text", t0, t1, f"step {k + 1} in the speaker's words", x=0.06, y=0.8, anchor=(0, 0.5),
                 z=3, props={"align": "left", "spans": [_txt(_say(ctx, s["item"]), 0.034, st.body, BONE)]},
                 enter=_mv("blur", 0.2), exit=_mv("fade", 0.1)),
        ]
    _group(ctx, a, b, 0.5, y, 0.84, h, f"step progress: {n} steps the speaker walks through", kids, sound=True)


def countdown_hero(p: Plan, items: list[dict], until: float | None = None) -> None:
    """'#3 … #2 … #1': one big number at a time with its words; #1 lands on the accent."""
    ctx, st = p.ctx, p.st
    a = max(0.0, items[0]["at"] - 0.1)
    b = min(ctx.end, items[-1]["at"] + 3.0, max(items[-1]["at"] + 1.5, ctx.end - 2.7))
    b = min(b, until) if until else b
    h = 0.12
    y = _ui_band(ctx, a, b, h)
    kids = [_dark_bg(b - a)]
    for k, m in enumerate(items):
        t0 = round(m["at"] - a, 3)
        t1 = round((items[k + 1]["at"] - a) if k + 1 < len(items) else (b - a), 3)
        last = m["n"] == 1
        if last:
            kids.append(_kid("win", "shape", t0, t1, "number one: the accent", x=0.5, y=0.5, width=1, height=1, z=1,
                             props={"kind": "rounded", "radius": 30}, style={"fill": st.accent},
                             enter=_mv("grow", 0.25, "out_back")))
        ink = _ink_on(st.accent) if last else st.accent
        kids += [
            _kid(f"n{k}", "text", t0, t1, f"countdown number #{m['n']}", x=0.16, y=0.5, z=2,
                 props={"align": "center", "spans": [_txt(f"#{m['n']}", 0.1, st.num, ink)]},
                 enter=_mv("zoom_through", 0.25), exit=_mv("fade", 0.1)),
            _kid(f"t{k}", "text", t0 + 0.05, t1, f"item #{m['n']} in the speaker's words", x=0.32, y=0.5,
                 anchor=(0, 0.5), z=2,
                 props={"align": "left", "spans": [_txt(_say(ctx, m["item"]), 0.038, st.body,
                                                        _ink_on(st.accent) if last else BONE)]},
                 enter=_mv("slide_left", 0.22, dist=0.04), exit=_mv("fade", 0.1)),
        ]
    _group(ctx, a, b, 0.5, y, 0.84, h, f"countdown: #{items[0]['n']} to #1, as the speaker counts down", kids,
           sound=True)


def before_after(p: Plan, d: dict, until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    a, b = max(0.0, d["at"] - 0.1), min(ctx.end, d["end"] + 2.4)
    b = min(b, until) if until else b
    h = 0.12
    y = _ui_band(ctx, a, b, h)
    pre, suf, dec = _fmt(max(d["from"], d["to"]), d["pct"], d["money"])
    dec = max(_fmt(d["from"])[2], _fmt(d["to"])[2])
    kids = [_dark_bg(b - a),
            _kid("was", "counter", 0.08, b - a, "the 'before' figure", x=0.24, y=0.42, z=1,
                 props={"from": d["from"], "to": d["from"], "decimals": dec, "prefix": pre, "suffix": suf,
                        "duration": 0.01},
                 style={"font": st.num[0], "weight": st.num[1], "size": 0.07, "color": "rgba(244,241,234,0.55)"},
                 enter=_mv("fade", 0.15)),
            _kid("arrow", "icon", 0.3, b - a, "arrow", x=0.5, y=0.42, z=1, props={"name": "arrow_right"},
                 style={"size": 0.05, "color": BONE, "stroke_width": 2.4}, enter=_mv("draw", 0.3)),
            _kid("now", "counter", 0.45, b - a, "the 'after' figure, counting from the 'before'", x=0.76, y=0.42, z=1,
                 props={"from": d["from"], "to": d["to"], "decimals": dec, "prefix": pre, "suffix": suf,
                        "duration": 0.9, "easing": "out_expo"},
                 style={"font": st.num[0], "weight": st.num[1], "size": 0.08, "color": st.accent},
                 enter=_mv("fade", 0.15))]
    if d["unit"]:
        kids.append(_kid("unit", "text", 0.5, b - a, "unit in the speaker's words", x=0.5, y=0.82, z=1,
                         props={"align": "center", "spans": [_txt(d["unit"].upper(), 0.026, st.body, BONE,
                                                                  tracking=0.1)]}, enter=_mv("fade", 0.2)))
    _group(ctx, a, b, 0.5, y, 0.7, h, f"before → after: {d['from']:g} to {d['to']:g} (said at {d['at']:.2f}s)", kids,
           sound=True)


def ab_bars(p: Plan, x: dict, y2: dict, lx: list[int], ly: list[int], until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    a, b = max(0.0, x["at"] - 0.1), min(ctx.end, max(x["end"], y2["end"]) + 2.4)
    b = min(b, until) if until else b
    h = 0.13
    y = _ui_band(ctx, a, b, h)
    top = max(x["value"], y2["value"])
    pre, suf, _ = _fmt(top, x["pct"], x["money"])
    kids = [_dark_bg(b - a)]
    for k, (n, lab, t0, ry) in enumerate(((x, lx, 0.1, 0.3), (y2, ly, round(y2["at"] - a, 3), 0.72))):
        txt = _say(ctx, lab) if lab else ""
        if txt:
            kids.append(_kid(f"l{k}", "text", t0, b - a, "bar label: the speaker's words before the figure", x=0.05,
                             y=round(ry - 0.16, 3), anchor=(0, 0.5), z=1,
                             props={"align": "left", "spans": [_txt(txt, 0.026, st.body, BONE)]},
                             enter=_mv("fade", 0.15)))
        kids.append(_kid(f"b{k}", "bar", t0, b - a, f"bar for {n['value']:g}", x=0.5, y=round(ry + 0.06, 3),
                         width=0.9, height=0.2, z=1,
                         props={"value": [0, round(n["value"] / top, 4)], "max_value": top, "duration": 0.8,
                                "easing": "out_expo", "label_format": f"{pre}{{v}}{suf}",
                                "decimals": 0 if float(n["value"]).is_integer() else 1,
                                "track": "rgba(244,241,234,0.12)"},
                         style={"gradient": [st.accent, st.accent] if k == 0 else ["#F4F1EA", "#F4F1EA"],
                                "label_color": INK}, enter=_mv("fade", 0.15)))
    _group(ctx, a, b, 0.5, y, 0.8, h, f"A vs B: {x['value']:g} vs {y2['value']:g} (said {x['at']:.1f}-"
           f"{y2['at']:.1f}s)", kids, sound=True)


def kpi_card(p: Plan, n: dict, until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    a, b = max(0.0, n["at"] - 0.1), min(ctx.end, n["end"] + 2.4)
    b = min(b, until) if until else b
    h = 0.11
    y = _ui_band(ctx, a, b, h)
    pre, suf, dec = _fmt(n["value"], n["pct"], n["money"])
    up = n["dir"] == "up"
    kids = [_dark_bg(b - a),
            _kid("lab", "text", 0.1, b - a, "what it measures, in the speaker's words", x=0.07, y=0.24,
                 anchor=(0, 0.5), z=1, props={"align": "left", "spans": [
                     _txt((n["label"] or "result").upper(), 0.024, st.body, "rgba(244,241,234,0.7)",
                          tracking=0.1)]}, enter=_mv("fade", 0.15)),
            _kid("num", "counter", 0.12, b - a, "the figure", x=0.07, y=0.64, anchor=(0, 0.5), z=1,
                 props={"from": 0, "to": n["value"], "decimals": dec, "prefix": pre, "suffix": suf, "duration": 0.9,
                        "easing": "out_expo"},
                 style={"font": st.num[0], "weight": st.num[1], "size": 0.075, "color": BONE},
                 enter=_mv("fade", 0.15)),
            _kid("chip", "shape", 0.4, b - a, "direction chip", x=0.8, y=0.6, width=0.26, height=0.42, z=1,
                 props={"kind": "pill"}, style={"fill": st.accent if up else "rgba(244,241,234,0.2)"},
                 enter=_mv("pop", 0.22, "out_back")),
            _kid("dir", "text", 0.45, b - a, "up or down, as the speaker says", x=0.8, y=0.6, z=2,
                 props={"align": "center", "spans": [_txt("↑ UP" if up else "↓ DOWN", 0.028, ("Inter", 800),
                                                          _ink_on(st.accent) if up else BONE, tracking=0.06)]},
                 enter=_mv("fade", 0.15))]
    _group(ctx, a, b, 0.5, y, 0.74, h, f"KPI card: {pre}{n['value']:g}{suf} {n['dir']} (said at {n['at']:.2f}s)",
           kids, sound=True)


def icon_card(p: Plan, a, b, icon, label, body, why) -> None:
    """Card with an accent icon tile (event / speaker / search cards)."""
    ctx, st = p.ctx, p.st
    h = 0.09
    y = _ui_band(ctx, a, b, h)
    tile_w = round(h * 0.62 * ctx.height / ctx.width / 0.82, 4)
    kids = [_dark_bg(b - a),
            _kid("tile", "shape", 0.08, b - a, "icon tile", x=round(0.04 + tile_w / 2, 4), y=0.5, width=tile_w,
                 height=0.62, z=1, props={"kind": "rounded", "radius": 22}, style={"fill": st.accent},
                 enter=_mv("pop", 0.24, "out_back")),
            _kid("icon", "icon", 0.15, b - a, icon, x=round(0.04 + tile_w / 2, 4), y=0.5, z=2, props={"name": icon},
                 style={"size": 0.04, "color": _ink_on(st.accent), "stroke_width": 2.4}, enter=_mv("draw", 0.3)),
            _kid("lab", "text", 0.12, b - a, "card label", x=round(0.08 + tile_w, 4), y=0.3, anchor=(0, 0.5), z=1,
                 props={"align": "left", "spans": [_txt(label, 0.024, st.body, st.accent, tracking=0.1)]},
                 enter=_mv("fade", 0.15)),
            _kid("body", "text", 0.18, b - a, "the card's words", x=round(0.08 + tile_w, 4), y=0.66, anchor=(0, 0.5),
                 z=1, props={"align": "left", "spans": [_txt(body, 0.034, st.head if label == "" else st.body,
                                                             BONE)]}, enter=_mv("blur", 0.2))]
    _group(ctx, a, b, 0.5, y, 0.82, h, why, kids, sound=True)


def search_bar(p: Plan, q: dict, until: float | None = None) -> None:
    """The hook question typed into a search bar (the speaker's words)."""
    ctx, st = p.ctx, p.st
    a = q["at"]
    b = min(ctx.end, ctx.E(q["words"][-1]) + 1.6)
    b = min(b, until) if until else b
    h = 0.06
    y = _ui_band(ctx, a, b, h)
    text = _say(ctx, q["words"])
    size = min(0.034, 0.62 / max(kit.text_w(text, 1.0, st.body[0], st.body[1]), 1e-6))
    kids = [_kid("bg", "shape", 0, b - a, "search bar", x=0.5, y=0.5, width=1, height=1, z=0, props={"kind": "pill"},
                 style={"fill": BONE, "shadow": {"y": 10, "blur": 30, "color": "rgba(0,0,0,0.35)"}},
                 enter=_mv("grow", 0.24, "out_back")),
            _kid("icon", "icon", 0.1, b - a, "search", x=0.07, y=0.5, z=1, props={"name": "search"},
                 style={"size": 0.034, "color": INK, "stroke_width": 2.4}, enter=_mv("pop", 0.2, "out_back")),
            _kid("q", "text", 0.15, b - a, "the hook question, typed", x=0.13, y=0.5, anchor=(0, 0.5), z=1,
                 props={"align": "left", "spans": [_txt(text, size, st.body, INK)]},
                 enter={"preset": "typewriter", "duration": round(min(1.4, max(0.5, (b - a) * 0.4)), 2),
                        "easing": "linear", "unit": "char", "stagger": 0.0})]
    _group(ctx, a, b, 0.5, y, 0.84, h, "search bar: the hook question in the speaker's words", kids, sound=True)


# ---------- batch 3 readers (2026-12-13) ----------
QUOTE_VERBS = {"said", "says", "told", "asked", "texted", "wrote"}
SMALL_NUMS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
              "ten": 10}


def _num_at(ctx: Ctx, i: int) -> float | None:
    from ..graphics.suggest import parse_number
    if i < 0 or i >= len(ctx.words):
        return None
    w = _w(ctx, i)
    if w in SMALL_NUMS:
        return float(SMALL_NUMS[w])
    r = parse_number([ctx.words[i]["text"]])
    return float(r[0]) if r else None


def find_strikes(ctx: Ctx) -> list[dict]:
    """'It's not about X, it's about Y' / 'it isn't X, it's Y': the wrong idea struck through, the right one shown."""
    from .beats import phrase_ends
    ends = phrase_ends(ctx)
    out = []
    n = len(ctx.words)
    for i in range(n):
        if _w(ctx, i) not in ("not", "isn't", "isnt", "aren't"):
            continue
        a = i + 1 + (1 if i + 1 < n and _w(ctx, i + 1) == "about" else 0)
        wrong = _phrase(ctx, a, 4, ends)
        if not wrong:
            continue
        for j in range(wrong[-1] + 1, min(wrong[-1] + 6, n - 1)):
            if _w(ctx, j) in ("it's", "its", "they're", "it") and _w(ctx, j + 1) not in ("not",):
                b = j + 1 + (1 if _w(ctx, j + 1) in ("is", "about") else 0)
                b += 1 if b < n and _w(ctx, b) == "about" else 0
                right = _phrase(ctx, b, 4, ends)
                if right:
                    out.append({"at": ctx.T(i), "wrong": wrong, "right": right, "right_at": ctx.T(right[0])})
                break
    return out


def find_do_donts(ctx: Ctx) -> list[dict]:
    """'Don't X … instead / do Y' (either order, within 25 words)."""
    from .beats import phrase_ends
    ends = phrase_ends(ctx)
    out = []
    for i in range(len(ctx.words)):
        if _w(ctx, i) not in ("don't", "dont", "never"):
            continue
        dont = _phrase(ctx, i + 1, 5, ends)
        if len(dont) < 2:
            continue
        for j in range(dont[-1] + 1, min(dont[-1] + 25, len(ctx.words))):
            if _w(ctx, j) in ("instead", "do", "always"):
                do = [k for k in _phrase(ctx, j + 1, 5, ends) if _w(ctx, k) not in ("is", "just")]
                if len(do) >= 2:
                    out.append({"at": ctx.T(i), "dont": dont, "do": do, "do_at": ctx.T(do[0])})
                break
    return out


def find_ratings(ctx: Ctx) -> list[dict]:
    """'a 9 out of 10' (gauge) and '1 in 5 people' / '3 out of 4 buyers' (pictogram, when a people word follows)."""
    from .beats import phrase_ends
    ends = phrase_ends(ctx)
    people = {"people", "buyers", "sellers", "agents", "clients", "homeowners", "renters", "families", "americans",
              "customers", "students", "kids", "adults", "of", "users"}
    out = []
    n = len(ctx.words)
    for i in range(n - 2):
        v = _num_at(ctx, i)
        if v is None:
            continue
        if _w(ctx, i + 1) == "out" and i + 3 < n and _w(ctx, i + 2) == "of":
            d, k = _num_at(ctx, i + 3), i + 3
        elif _w(ctx, i + 1) == "in":
            d, k = _num_at(ctx, i + 2), i + 2
        else:
            continue
        if not d or not 0 < v <= d <= 100:
            continue
        nxt = [_w(ctx, j) for j in range(k + 1, min(k + 3, n))]
        who = [j for j in _phrase(ctx, k + 1, 2, ends)] if nxt and nxt[0] in people else []
        kind = "pictogram" if who and d <= 10 else "gauge" if d in (5, 10, 100) else None
        if kind:
            out.append({"kind": kind, "value": v, "of": d, "who": who, "at": ctx.T(i), "end": ctx.E(k)})
    return out


def find_shares(nums: list[dict], ctx: Ctx) -> list[dict]:
    """'40 percent of buyers': a share of a whole (donut)."""
    out = []
    for n in nums:
        if not n["pct"] or not 0 < n["value"] < 100:
            continue
        k = n["word"]
        nxt = [_w(ctx, j) for j in range(k + 1, min(k + 4, len(ctx.words)))]
        if "of" in nxt[:2]:
            j0 = k + 1 + nxt.index("of") + 1
            label = []
            for j in range(j0, min(j0 + 4, len(ctx.words))):       # "of (all) the buyers" -> buyers; stop at a verb
                if _w(ctx, j) in STOP or _w(ctx, j) == "all":
                    if label:
                        break
                    continue
                label.append(j)
                if len(label) == 2:
                    break
            out.append({**n, "of_words": label})
    return out


def find_parts(ctx: Ctx) -> list[dict]:
    """'Part one … part two' / 'chapter one': chapter cards with the words that follow the marker."""
    from .beats import phrase_ends
    ends = phrase_ends(ctx)
    out = []
    for i in range(len(ctx.words) - 1):
        if _w(ctx, i) in ("part", "chapter") and _w(ctx, i + 1) in ORD:
            title = [j for j in _phrase(ctx, i + 2, 4, ends) if _w(ctx, j) not in ("is", "the", "a")]
            out.append({"n": ORD[_w(ctx, i + 1)], "at": ctx.T(i), "title": title,
                        "end": ctx.E(title[-1]) if title else ctx.E(i + 1)})
    return out if len(out) >= 2 else []


def find_quotes(ctx: Ctx) -> list[dict]:
    """'My client said …' / 'she told me …': the quoted words (3-9), credited with the words before the verb."""
    from .beats import phrase_ends
    ends = phrase_ends(ctx)
    out = []
    for i in range(1, len(ctx.words) - 3):
        if _w(ctx, i) not in QUOTE_VERBS:
            continue
        j = i + 1 + (1 if _w(ctx, i + 1) in ("me", "us") else 0)
        words = _phrase(ctx, j, 9, ends)
        start = max([e + 1 for e in ends if i - 4 <= e < i] + [max(0, i - 3)])     # same sentence only
        who = [k for k in range(start, i) if _w(ctx, k) not in ("and", "then", "so", "but")]
        if len(words) >= 3 and who:
            out.append({"at": ctx.T(who[0]), "who": who, "words": words, "end": ctx.E(words[-1])})
    return out


# ---------- batch 3 builders (2026-12-13) ----------
STRIKE_RED = "#E5322D"


def strike_list(p: Plan, d: dict, until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    a = max(0.0, d["at"] - 0.1)
    b = min(ctx.end, ctx.E(d["right"][-1]) + 2.2)
    b = min(b, until) if until else b
    h = 0.11
    y = _ui_band(ctx, a, b, h)
    wrong, right = _say(ctx, d["wrong"]), _say(ctx, d["right"])
    ws = min(0.04, 0.72 / max(kit.text_w(wrong, 1.0, st.body[0], st.body[1]), 1e-6))
    tw = kit.text_w(wrong, ws, st.body[0], st.body[1]) / 0.82
    t_r = round(max(0.35, d["right_at"] - a), 3)
    kids = [_dark_bg(b - a),
            _kid("wrong", "text", 0.05, b - a, "the idea the speaker rejects", x=0.06, y=0.3, anchor=(0, 0.5), z=1,
                 props={"align": "left", "spans": [_txt(wrong, ws, st.body, "rgba(244,241,234,0.6)")]},
                 enter=_mv("fade", 0.15)),
            _kid("strike", "shape", max(0.25, t_r - 0.35), b - a, "strike-through", x=round(0.06 + tw / 2, 4), y=0.3,
                 width=round(tw + 0.02, 4), height=0.05, z=2, props={"kind": "rect"}, style={"fill": STRIKE_RED},
                 enter=_mv("wipe_right", 0.3, "out_cubic")),
            _kid("right", "text", t_r, b - a, "what the speaker says instead", x=0.06, y=0.72, anchor=(0, 0.5), z=1,
                 props={"align": "left", "spans": [_txt(right, min(0.046, 0.72 / max(kit.text_w(
                     right, 1.0, st.head[0], st.head[1]), 1e-6)), st.head, st.accent)]},
                 enter=_mv("slide_left", 0.25, dist=0.04))]
    _group(ctx, a, b, 0.5, y, 0.82, h, f"strike-through: not '{wrong}', '{right}'", kids, sound=True)


def do_dont(p: Plan, d: dict, until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    first = min(d["at"], d["do_at"])
    a = max(0.0, first - 0.1)
    b = min(ctx.end, ctx.E(d["do"][-1]) + 2.2)
    b = min(b, until) if until else b
    h = 0.13
    y = _ui_band(ctx, a, b, h)
    kids = [_dark_bg(b - a)]
    for k, (tag, words, t0, col, icon) in enumerate((("DON'T", d["dont"], d["at"], STRIKE_RED, "x"),
                                                     ("DO", d["do"], d["do_at"], st.accent, "check"))):
        ry = 0.29 if k == 0 else 0.71
        t0 = round(max(0.0, t0 - a), 3)
        kids += [
            _kid(f"chip{k}", "shape", t0, b - a, f"{tag} chip", x=0.14, y=ry, width=0.2, height=0.34, z=1,
                 props={"kind": "pill"}, style={"fill": col}, enter=_mv("pop", 0.22, "out_back")),
            _kid(f"tag{k}", "text", t0 + 0.05, b - a, f"{tag} label", x=0.14, y=ry, z=2,
                 props={"align": "center", "spans": [_txt(tag, 0.026, ("Inter", 800),
                                                          "#FFFFFF" if k == 0 else _ink_on(st.accent),
                                                          tracking=0.08)]}, enter=_mv("fade", 0.15)),
            _kid(f"t{k}", "text", t0 + 0.08, b - a, f"{tag}: the speaker's words", x=0.28, y=ry, anchor=(0, 0.5), z=1,
                 props={"align": "left", "spans": [_txt(_say(ctx, words), min(0.036, 0.62 / max(kit.text_w(
                     _say(ctx, words), 1.0, st.body[0], st.body[1]), 1e-6)), st.body, BONE)]},
                 enter=_mv("slide_left", 0.22, dist=0.04))]
    _group(ctx, a, b, 0.5, y, 0.84, h, "do / don't: both in the speaker's words", kids, sound=True)


def gauge(p: Plan, r: dict, until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    a, b = max(0.0, r["at"] - 0.1), min(ctx.end, r["end"] + 2.4)
    b = min(b, until) if until else b
    h = 0.15
    y = _ui_band(ctx, a, b, h)
    v, d = r["value"], r["of"]
    kids = [_dark_bg(b - a),
            _kid("arc", "arc", 0.08, b - a, "gauge filling to the rating", x=0.5, y=0.7, z=1,
                 props={"radius": 0.1, "thickness": 13, "start": -110, "sweep": 220,
                        "progress": [0, round(v / d, 4)], "duration": 0.9, "easing": "out_expo",
                        "track": "rgba(244,241,234,0.18)", "knob": True, "knob_color": BONE},
                 style={"color": st.accent}, enter=_mv("fade", 0.15)),
            _kid("val", "text", 0.3, b - a, "the rating as said", x=0.5, y=0.74, z=2,
                 props={"align": "center", "spans": [_txt(f"{v:g}/{d:g}", 0.045, st.num, BONE)]},
                 enter=_mv("pop", 0.22, "out_back"))]
    _group(ctx, a, b, 0.5, y, 0.5, h, f"gauge: {v:g} out of {d:g} (said at {r['at']:.2f}s)", kids, sound=True)


def donut(p: Plan, s: dict, until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    a, b = max(0.0, s["at"] - 0.1), min(ctx.end, s["end"] + 2.4)
    b = min(b, until) if until else b
    h = 0.14
    y = _ui_band(ctx, a, b, h)
    v = s["value"]
    of = _say(ctx, s["of_words"]) if s["of_words"] else ""
    kids = [_dark_bg(b - a),
            _kid("ring", "arc", 0.08, b - a, "share of the whole", x=0.17, y=0.5, z=1,
                 props={"radius": 0.06, "thickness": 12, "start": 0, "sweep": 360, "progress": [0, round(v / 100, 4)],
                        "duration": 0.9, "easing": "out_expo", "track": "rgba(244,241,234,0.25)", "knob": False},
                 style={"color": st.accent}, enter=_mv("fade", 0.15)),
            _kid("pct", "counter", 0.12, b - a, "the stated percent", x=0.36, y=0.42, anchor=(0, 0.5), z=1,
                 props={"from": 0, "to": v, "decimals": 0, "suffix": "%", "duration": 0.9, "easing": "out_expo"},
                 style={"font": st.num[0], "weight": st.num[1], "size": 0.07, "color": BONE},
                 enter=_mv("fade", 0.15))]
    if of:
        kids.append(_kid("of", "text", 0.3, b - a, "of what, in the speaker's words", x=0.36, y=0.78,
                         anchor=(0, 0.5), z=1, props={"align": "left", "spans": [
                             _txt(f"of {of}".upper(), 0.026, st.body, "rgba(244,241,234,0.75)", tracking=0.08)]},
                         enter=_mv("fade", 0.2)))
    _group(ctx, a, b, 0.5, y, 0.6, h, f"donut: {v:g}% (said at {s['at']:.2f}s)", kids, sound=True)


def pictogram(p: Plan, r: dict, until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    a, b = max(0.0, r["at"] - 0.1), min(ctx.end, r["end"] + 2.4)
    b = min(b, until) if until else b
    n, k = int(r["of"]), int(round(r["value"]))
    h = 0.12
    y = _ui_band(ctx, a, b, h)
    kids = [_dark_bg(b - a)]
    step = 0.84 / n
    for i in range(n):
        kids.append(_kid(f"p{i}", "icon", 0.08 + 0.05 * i, b - a, f"person {i + 1}", x=round(0.08 + step * (i + 0.5),
                                                                                              4), y=0.4, z=1,
                         props={"name": "person"}, style={"size": min(0.05, step * 0.7), "stroke_width": 2.4,
                                                          "color": st.accent if i < k else "rgba(244,241,234,0.35)"},
                         enter=_mv("pop", 0.2, "out_back")))
    who = _say(ctx, r["who"]) if r["who"] else ""
    kids.append(_kid("lab", "text", 0.3, b - a, "the ratio in the speaker's words", x=0.5, y=0.82, z=1,
                     props={"align": "center", "spans": [_txt(f"{k} IN {n} {who}".upper().strip(), 0.028, st.body,
                                                              BONE, tracking=0.08)]}, enter=_mv("fade", 0.2)))
    _group(ctx, a, b, 0.5, y, 0.8, h, f"pictogram: {k} in {n} (said at {r['at']:.2f}s)", kids, sound=True)


def quote_card(p: Plan, q: dict, until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    a, b = max(0.0, q["at"] - 0.1), min(ctx.end, q["end"] + 2.2)
    b = min(b, until) if until else b
    h = 0.12
    y = _ui_band(ctx, a, b, h)
    text = "“" + _say(ctx, q["words"]) + "”"
    size = min(0.038, 0.74 / max(kit.text_w(text, 1.0, st.head[0], st.head[1]), 1e-6))
    kids = [_dark_bg(b - a),
            _kid("mark", "text", 0.05, b - a, "quote mark", x=0.08, y=0.3, z=1,
                 props={"align": "center", "spans": [_txt("“", 0.08, ("DM Serif Display", 400), st.accent)]},
                 enter=_mv("pop", 0.22, "out_back")),
            _kid("q", "text", 0.12, b - a, "the quoted words, as the speaker says them", x=0.15, y=0.42,
                 anchor=(0, 0.5), z=1, props={"align": "left", "spans": [_txt(text, size, st.head, BONE)]},
                 enter=_mv("blur", 0.25)),
            _kid("who", "text", 0.4, b - a, "who said it, in the speaker's words", x=0.15, y=0.78, anchor=(0, 0.5),
                 z=1, props={"align": "left", "spans": [_txt("— " + _say(ctx, q["who"]).lower(), 0.026, st.body,
                                                             st.accent)]}, enter=_mv("fade", 0.2))]
    _group(ctx, a, b, 0.5, y, 0.84, h, "quote card: the words the speaker quotes", kids, sound=True)


def tall_room(ctx: Ctx, a: float, b: float) -> float:
    """Height free between the lowest chin (while [a, b] is up) and the bottom safe line."""
    hs = [ctx.head(a + (b - a) * k / 8) for k in range(9)]
    return kit.SAFE_BOTTOM - 0.02 - (max(x.face_y + x.face_r * ctx.width / ctx.height for x in hs) + 0.03)


TALL_MIN = 0.15          # icon grid / podium need this much room under the chin (render check 2026-12-13)


def icon_grid(p: Plan, lst: list[dict], until: float | None = None) -> None:
    """Up to four items in a 2 x 2 grid, each tile landing when it's said."""
    ctx, st = p.ctx, p.st
    items = lst[:4]
    a = max(0.0, items[0]["at"] - 0.1)
    last = items[-1]["at"]
    b = min(ctx.end, last + 3.0, max(last + 1.5, ctx.end - 2.7))
    b = min(b, until) if until else b
    hs = [ctx.head(a + (b - a) * k / 8) for k in range(9)]
    top = max(x.face_y + x.face_r * ctx.width / ctx.height for x in hs) + 0.03
    h = min(0.2, kit.SAFE_BOTTOM - 0.02 - top)
    y = round(top + h / 2, 4)
    p.clear_captions(a, b, y - h / 2 - 0.02)
    kids = []
    for k, m in enumerate(items):
        cx, cy = (0.25 if k % 2 == 0 else 0.75), (0.25 if k < 2 else 0.75)
        t0 = round(m["at"] - a, 3)
        kids += [
            _kid(f"tile{k}", "shape", t0, b - a, f"tile {k + 1}", x=cx, y=cy, width=0.48, height=0.46, z=0,
                 props={"kind": "rounded", "radius": 26},
                 style={"fill": "rgba(13,13,15,0.80)", "stroke": {"width": 1.2, "color": "rgba(244,241,234,0.16)"}},
                 enter=_mv("pop", 0.25, "out_back")),
            _kid(f"n{k}", "text", t0 + 0.05, b - a, f"number {k + 1}", x=cx, y=cy - 0.09, z=1,
                 props={"align": "center", "spans": [_txt(str(m["n"]), 0.05, st.num, st.accent)]},
                 enter=_mv("fade", 0.15)),
            _kid(f"t{k}", "text", t0 + 0.1, b - a, f"item {k + 1} in the speaker's words", x=cx, y=cy + 0.1, z=1,
                 props={"align": "center", "spans": [_txt(_say(ctx, m["item"]), min(0.032, 0.36 / max(kit.text_w(
                     _say(ctx, m["item"]), 1.0, st.body[0], st.body[1]), 1e-6)), st.body, BONE)]},
                 enter=_mv("fade", 0.2))]
    _group(ctx, a, b, 0.5, y, 0.84, h, f"icon grid: {len(items)} items the speaker lists", kids, sound=True)


def podium(p: Plan, items: list[dict], until: float | None = None) -> None:
    """Top 3 on a podium: #3 (right) and #2 (left) build up, #1 (centre, accent) lands last."""
    ctx, st = p.ctx, p.st
    items = [m for m in items if m["n"] <= 3]
    a = max(0.0, items[0]["at"] - 0.1)
    last = items[-1]["at"]
    b = min(ctx.end, last + 3.0, max(last + 1.5, ctx.end - 2.7))
    b = min(b, until) if until else b
    hs = [ctx.head(a + (b - a) * k / 8) for k in range(9)]
    top = max(x.face_y + x.face_r * ctx.width / ctx.height for x in hs) + 0.03
    h = min(0.2, kit.SAFE_BOTTOM - 0.02 - top)
    y = round(top + h / 2, 4)
    p.clear_captions(a, b, y - h / 2 - 0.02)
    spots = {1: (0.5, 0.62), 2: (0.18, 0.45), 3: (0.82, 0.32)}        # x, block height (fraction of the group)
    kids = [_dark_bg(b - a)]                       # render check: on a white backdrop the podium vanished
    for m in items:
        x, bh = spots[m["n"]]
        t0 = round(m["at"] - a, 3)
        one = m["n"] == 1
        kids += [
            _kid(f"blk{m['n']}", "shape", t0, b - a, f"podium #{m['n']}", x=x, y=round(1 - bh / 2, 4), width=0.3,
                 height=bh, z=1, props={"kind": "rounded", "radius": 18},
                 style={"fill": st.accent if one else "rgba(244,241,234,0.28)"}, enter=_mv("wipe_up", 0.3)),
            _kid(f"num{m['n']}", "text", t0 + 0.1, b - a, f"podium number #{m['n']}", x=x, y=round(1 - bh + 0.12, 4),
                 z=2, props={"align": "center", "spans": [_txt(f"#{m['n']}", 0.045, st.num,
                                                               _ink_on(st.accent) if one else BONE)]},
                 enter=_mv("pop", 0.2, "out_back")),
            _kid(f"lab{m['n']}", "text", t0 + 0.15, b - a, f"#{m['n']} in the speaker's words", x=x,
                 y=round(1 - bh - 0.1, 4), z=2,
                 props={"align": "center", "spans": [_txt(_say(ctx, m["item"]), min(0.03, 0.27 / max(kit.text_w(
                     _say(ctx, m["item"]), 1.0, st.body[0], st.body[1]), 1e-6)), st.body, BONE)]},
                 enter=_mv("rise", 0.22, dist=0.03))]
    _group(ctx, a, b, 0.5, y, 0.84, h, "podium: the speaker's top 3", kids, sound=True)


def chapter_card(p: Plan, part: dict, until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    a = max(0.0, part["at"] - 0.1)
    b = min(ctx.end, part["end"] + 1.6)
    b = min(b, until) if until else b
    title = _say(ctx, part["title"]) if part["title"] else ""
    pill(p, a, b, 0.5, round(kit.SAFE_TOP + 0.035, 4), f"PART {part['n']}" + (f" · {title}" if title else ""),
         f"chapter card: part {part['n']} (the speaker's words)", fill=BONE, color=INK, sound=True)


def branded_wipe(p: Plan, t: float) -> None:
    """An accent band sweeps across a jump cut (0.5 s), angled 14 degrees."""
    ctx, st = p.ctx, p.st
    a, b = max(0.0, t - 0.25), min(ctx.end, t + 0.25)
    kit.element(ctx, "shape", a, b, f"branded wipe across the cut at {t:.2f}s", layer="overlay", z=60, x=-0.9,
                y=0.5, width=1.4, height=1.8, rotation=14.0, props={"kind": "rect"}, style={"fill": st.accent},
                keyframes=[{"t": 0.0, "x": -0.9, "easing": "in_out_cubic"}, {"t": round(b - a, 3), "x": 1.9}],
                enter=kit.NONE, exit=kit.NONE)


# ---------- batch 4 readers (2026-12-13) ----------
TIER_LETTERS = {"s", "a", "b", "c", "d", "f", "top", "bottom", "god"}
POST_VERBS = {"posted", "tweeted"}
COMMENT_CUES = {"commented", "comment", "comments"}
CHAT_VERBS = {"texted", "messaged", "dmd", "dm'd", "dmed"}


def find_tiers(ctx: Ctx) -> list[list[dict]]:
    """'X is S tier … Y is B tier': each tier with its item (the words before the tier, else after)."""
    from .beats import phrase_ends
    ends = phrase_ends(ctx)
    marks = []
    for i in range(len(ctx.words) - 1):
        if _w(ctx, i) in TIER_LETTERS and _w(ctx, i + 1) in ("tier", "tiers"):
            k = i - 1
            before = []
            while k >= 0 and len(before) < 3 and k not in ends:
                if _w(ctx, k) not in STOP:
                    before.insert(0, k)
                k -= 1
            item = before or [j for j in _phrase(ctx, i + 2, 4, ends) if _w(ctx, j) not in STOP][:3]
            if item:
                marks.append({"tier": _w(ctx, i).upper() if len(_w(ctx, i)) == 1 else _w(ctx, i).title(),
                              "at": ctx.T(min(item[0], i)), "item": item})
    return [marks] if len(marks) >= 2 else []


def find_timeline(ctx: Ctx) -> list[list[dict]]:
    """Years said in order ('in 2019 … by 2021 … 2024'): each year with the words after it."""
    from .beats import phrase_ends
    ends = phrase_ends(ctx)
    marks = []
    for i in range(len(ctx.words)):
        t = clean(ctx.words[i]["text"])
        if re.fullmatch(r"(19[5-9]\d|20[0-4]\d)", t):
            ev = [j for j in _phrase(ctx, i + 1, 4, ends) if _w(ctx, j) not in ("is", "the", "a", "and")][:4]
            if ev:
                marks.append({"year": t, "at": ctx.T(i), "item": ev})
    out, cur = [], []
    for m in marks:
        if cur and (int(m["year"]) <= int(cur[-1]["year"]) or m["at"] - cur[-1]["at"] > 15):
            if len(cur) >= 2:
                out.append(cur)
            cur = []
        cur.append(m)
    if len(cur) >= 2:
        out.append(cur)
    return out


def find_tabs(ctx: Ctx) -> list[list[dict]]:
    """'If you're a buyer … if you're a seller …': one tab per audience with the words after it."""
    from .beats import phrase_ends
    ends = phrase_ends(ctx)
    marks = []
    n = len(ctx.words)
    for i in range(n - 3):
        if _w(ctx, i) == "if" and _w(ctx, i + 1) in ("you're", "youre") and _w(ctx, i + 2) in ("a", "an"):
            lab = [i + 3]
            body = [j for j in _phrase(ctx, i + 4, 6, ends)]
            if body:
                marks.append({"label": lab, "at": ctx.T(i), "item": body})
    return [marks[:3]] if len(marks) >= 2 and marks[1]["at"] - marks[0]["at"] <= 20 else []


def find_series(ctx: Ctx, nums: list[dict]) -> list[list[dict]]:
    """Three or more figures with the same unit (or all % / all $) within 15 s - a ranking or a trend."""
    out, cur = [], []

    def same(x, y):
        return (x["label"] and x["label"] == y["label"]) or (x["pct"] and y["pct"]) or (x["money"] and y["money"])
    for n in nums:
        if cur and (not same(cur[-1], n) or n["at"] - cur[0]["at"] > 15):
            if len(cur) >= 3:
                out.append(cur)
            cur = []
        cur.append(n)
    if len(cur) >= 3:
        out.append(cur)
    return out


def _lead(ctx: Ctx, word: int, n: int = 3) -> list[int]:
    k, words = word - 1, []
    while k >= 0 and len(words) < n and word - k <= 5:
        if _w(ctx, k) and _w(ctx, k) not in STOP and not re.match(r"^\d", ctx.words[k]["text"]):
            words.insert(0, k)
        k -= 1
    return words


def find_splits(nums: list[dict]) -> list[list[dict]]:
    """Two or three percentages in a row that add up to about 100 ('60 percent … 40 percent')."""
    pcts = [n for n in nums if n["pct"]]
    out = []
    for k in range(len(pcts) - 1):
        for m in (3, 2):
            grp = pcts[k:k + m]
            if len(grp) == m and grp[-1]["at"] - grp[0]["at"] <= 10 and 97 <= sum(g["value"] for g in grp) <= 103:
                out.append(grp)
                break
    return out[:1]


def _said_after(ctx: Ctx, cues: set[str], skip: tuple = ("me", "us", "that", "saying", "on", "in", "the")) -> list:
    from .beats import phrase_ends
    ends = phrase_ends(ctx)
    out = []
    for i in range(len(ctx.words) - 2):
        if _w(ctx, i) in cues:
            j = i + 1
            while j < len(ctx.words) and _w(ctx, j) in skip and j - i <= 3:
                j += 1
            words = _phrase(ctx, j, 9, ends)
            if len(words) >= 3:
                out.append({"at": ctx.T(i), "cue": i, "words": words, "end": ctx.E(words[-1])})
    return out


def find_posts(ctx: Ctx) -> list[dict]:
    return _said_after(ctx, POST_VERBS)


def find_comments(ctx: Ctx) -> list[dict]:
    return _said_after(ctx, COMMENT_CUES)


def find_chats(ctx: Ctx) -> list[dict]:
    """'A client texted me … and I said …': their message and (when said) the speaker's reply."""
    out = []
    for m in _said_after(ctx, CHAT_VERBS):
        words = m["words"]                     # their message stops where "(and) I said …" starts
        for k, j in enumerate(words):
            if _w(ctx, j) == "i" and j + 1 < len(ctx.words) and _w(ctx, j + 1) in ("said", "replied", "told"):
                words = words[:k]
                break
        while words and _w(ctx, words[-1]) in ("and", "so", "then"):
            words = words[:-1]
        if len(words) < 2:
            continue
        m = {**m, "words": words, "end": ctx.E(words[-1])}
        reply = None
        for r in _said_after(ctx, {"said", "replied", "told"}):
            if r["at"] > m["end"] - 0.01 and r["at"] - m["end"] < 6 and r["cue"] > 0 and _w(ctx, r["cue"] - 1) == "i":
                reply = r
                break
        out.append({**m, "reply": reply})
    return out


# ---------- batch 4 builders (2026-12-13) ----------
TIER_COLORS = {"S": "#FF5F6D", "A": "#FFB347", "B": "#FFE07A", "C": "#7FE3FF", "D": "#B9A2FF", "F": "#9AA0A6"}


def _tall_window(p: Plan, items: list[dict], key="at") -> tuple[float, float, float, float]:
    """(a, b, y, h) for a tall graphic in the chest band, under the lowest chin; captions under it step aside."""
    ctx = p.ctx
    a = max(0.0, items[0][key] - 0.1)
    last = items[-1][key]
    b = min(ctx.end, last + 3.0, max(last + 1.5, ctx.end - 2.7))
    return a, b, 0.0, 0.0


def _chest_box(p: Plan, a: float, b: float, want_h: float) -> tuple[float, float]:
    ctx = p.ctx
    hs = [ctx.head(a + (b - a) * k / 8) for k in range(9)]
    top = max(x.face_y + x.face_r * ctx.width / ctx.height for x in hs) + 0.03
    h = max(0.06, min(want_h, kit.SAFE_BOTTOM - 0.02 - top))
    return round(top + h / 2, 4), h


def tier_list(p: Plan, rows: list[dict], until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    a, b, _, _ = _tall_window(p, rows)
    b = min(b, until) if until else b
    rows = rows[:5]
    y, h = _chest_box(p, a, b, 0.055 * len(rows) + 0.01)
    kids = [_dark_bg(b - a)]
    rh = 1 / len(rows)
    for k, r in enumerate(rows):
        ry = rh * (k + 0.5)
        t0 = round(max(0.0, r["at"] - a), 3)
        col = TIER_COLORS.get(r["tier"], st.accent)
        kids += [
            _kid(f"chip{k}", "shape", t0, b - a, f"tier {r['tier']}", x=0.09, y=round(ry, 4), width=0.12,
                 height=round(rh * 0.78, 4), z=1, props={"kind": "rounded", "radius": 14}, style={"fill": col},
                 enter=_mv("pop", 0.22, "out_back")),
            _kid(f"tl{k}", "text", t0 + 0.04, b - a, f"tier {r['tier']} letter", x=0.09, y=round(ry, 4), z=2,
                 props={"align": "center", "spans": [_txt(r["tier"], 0.034, st.num, INK)]}, enter=_mv("fade", 0.12)),
            _kid(f"it{k}", "text", t0 + 0.08, b - a, f"tier {r['tier']} item in the speaker's words", x=0.2,
                 y=round(ry, 4), anchor=(0, 0.5), z=1,
                 props={"align": "left", "spans": [_txt(_say(ctx, r["item"]), 0.034, st.body, BONE)]},
                 enter=_mv("slide_left", 0.22, dist=0.04))]
    _clear_band(ctx, a, b, y - h / 2 - 0.04, y + h / 2 + 0.05)
    _group(ctx, a, b, 0.5, y, 0.84, h, "tier list: the speaker's ranking", kids, sound=True)


def vertical_timeline(p: Plan, ev: list[dict], until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    ev = ev[:4]
    a, b, _, _ = _tall_window(p, ev)
    b = min(b, until) if until else b
    y, h = _chest_box(p, a, b, 0.06 * len(ev) + 0.02)
    kids = [_dark_bg(b - a),
            _kid("line", "shape", 0.05, b - a, "timeline line", x=0.12, y=0.5, width=0.008, height=0.84, z=1,
                 props={"kind": "rect"}, style={"fill": "rgba(244,241,234,0.3)"}, enter=_mv("wipe_down", 0.4))]
    rh = 0.84 / len(ev)
    for k, m in enumerate(ev):
        ry = 0.08 + rh * (k + 0.5)
        t0 = round(max(0.0, m["at"] - a), 3)
        kids += [
            _kid(f"dot{k}", "shape", t0, b - a, f"{m['year']} dot", x=0.12, y=round(ry, 4), width=0.04,
                 height=round(0.04 * ctx.width / ctx.height / h * 0.84, 4), z=2, props={"kind": "circle"},
                 style={"fill": st.accent}, enter=_mv("pop", 0.22, "out_back")),
            _kid(f"yr{k}", "text", t0 + 0.04, b - a, f"year {m['year']}", x=0.2, y=round(ry, 4), anchor=(0, 0.5), z=2,
                 props={"align": "left", "spans": [_txt(m["year"], 0.036, st.num, st.accent)]},
                 enter=_mv("fade", 0.15)),
            _kid(f"ev{k}", "text", t0 + 0.08, b - a, f"{m['year']} in the speaker's words", x=0.4, y=round(ry, 4),
                 anchor=(0, 0.5), z=2, props={"align": "left", "spans": [_txt(_say(ctx, m["item"]), min(
                     0.032, 0.52 / max(kit.text_w(_say(ctx, m["item"]), 1.0, st.body[0], st.body[1]), 1e-6)),
                     st.body, BONE)]}, enter=_mv("slide_left", 0.2, dist=0.03))]
    _clear_band(ctx, a, b, y - h / 2 - 0.04, y + h / 2 + 0.05)
    _group(ctx, a, b, 0.5, y, 0.84, h, "vertical timeline: the years the speaker names", kids, sound=True)


def swipe_stack(p: Plan, lst: list[dict], until: float | None = None) -> None:
    """Each item is a card that slides in on top of the last one (slightly turned), like a swiped stack."""
    ctx, st = p.ctx, p.st
    a, b, _, _ = _tall_window(p, lst)
    b = min(b, until) if until else b
    h = 0.1
    y = _ui_band(ctx, a, b, h)
    kids = []
    for k, m in enumerate(lst[:5]):
        t0 = round(max(0.0, m["at"] - a), 3)
        rot = (-4, 3, -2, 4, -3)[k % 5]
        txt = _say(ctx, m["item"])
        kids.append(_kid(f"card{k}", "group", t0, b - a, f"card {k + 1}", x=0.5, y=0.5, width=1, height=1, z=k,
                         rotation=rot, children=[
                             _kid("bg", "shape", 0, b - a - t0, "card", x=0.5, y=0.5, width=1, height=1, z=0,
                                  props={"kind": "rounded", "radius": 30},
                                  style={"fill": GRAPHITE if k % 2 else INK,
                                         "stroke": {"width": 1.2, "color": "rgba(244,241,234,0.2)"},
                                         "shadow": {"y": 10, "blur": 30, "color": "rgba(0,0,0,0.4)"}}),
                             _kid("n", "text", 0.05, b - a - t0, "card number", x=0.1, y=0.5, z=1,
                                  props={"align": "center", "spans": [_txt(str(m["n"]), 0.05, st.num, st.accent)]}),
                             _kid("t", "text", 0.08, b - a - t0, "the item in the speaker's words", x=0.2, y=0.5,
                                  anchor=(0, 0.5), z=1, props={"align": "left", "spans": [_txt(txt, min(
                                      0.036, 0.6 / max(kit.text_w(txt, 1.0, st.body[0], st.body[1]), 1e-6)),
                                      st.body, BONE)]})],
                         enter=_mv("slide_left", 0.28, dist=0.25)))
    _group(ctx, a, b, 0.5, y, 0.8, h, f"swipe stack: {len(lst)} items the speaker lists", kids, sound=True)


def tabbed(p: Plan, tabs: list[dict], until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    a, b, _, _ = _tall_window(p, tabs)
    b = min(b, until) if until else b
    h = 0.12
    y = _ui_band(ctx, a, b, h)
    n = len(tabs)
    kids = [_dark_bg(b - a)]
    tw = 0.9 / n
    for k, t in enumerate(tabs):
        t0 = round(max(0.0, t["at"] - a), 3)
        t1 = round((tabs[k + 1]["at"] - a) if k + 1 < n else (b - a), 3)
        tx = 0.05 + tw * (k + 0.5)
        lab = _say(ctx, t["label"]).upper()
        kids += [
            _kid(f"off{k}", "text", 0.05, b - a, f"tab {lab}", x=round(tx, 4), y=0.24, z=1,
                 props={"align": "center", "spans": [_txt(lab, 0.026, st.body, "rgba(244,241,234,0.5)",
                                                          tracking=0.08)]}, enter=_mv("fade", 0.15)),
            _kid(f"on{k}", "shape", t0, t1, f"tab {lab} active", x=round(tx, 4), y=0.24, width=round(tw * 0.92, 4),
                 height=0.3, z=2, props={"kind": "pill"}, style={"fill": st.accent}, enter=_mv("pop", 0.2, "out_back"),
                 exit=_mv("fade", 0.1)),
            _kid(f"onl{k}", "text", t0, t1, f"tab {lab} label active", x=round(tx, 4), y=0.24, z=3,
                 props={"align": "center", "spans": [_txt(lab, 0.026, st.body, _ink_on(st.accent), tracking=0.08)]},
                 enter=_mv("fade", 0.12), exit=_mv("fade", 0.1)),
            _kid(f"body{k}", "text", t0 + 0.05, t1, f"what the speaker says for {lab}", x=0.06, y=0.7,
                 anchor=(0, 0.5), z=1, props={"align": "left", "spans": [_txt(_say(ctx, t["item"]), min(
                     0.034, 0.84 / max(kit.text_w(_say(ctx, t["item"]), 1.0, st.body[0], st.body[1]), 1e-6)),
                     st.body, BONE)]}, enter=_mv("blur", 0.2), exit=_mv("fade", 0.1))]
    _group(ctx, a, b, 0.5, y, 0.84, h, "tabbed categories: one tab per audience the speaker names", kids, sound=True)


def series_bars(p: Plan, ser: list[dict], ranked: bool, until: float | None = None) -> None:
    """Highlight bars (said order, the top value in the accent) or a ranked leaderboard (sorted, numbered)."""
    ctx, st = p.ctx, p.st
    ser = ser[:5]
    a = max(0.0, ser[0]["at"] - 0.1)
    b = min(ctx.end, ser[-1]["end"] + 2.4)
    b = min(b, until) if until else b
    y, h = _chest_box(p, a, b, 0.045 * len(ser) + 0.02)
    top = max(n["value"] for n in ser)
    pre, suf, _ = _fmt(top, ser[0]["pct"], ser[0]["money"])
    order = sorted(ser, key=lambda n: -n["value"]) if ranked else ser
    kids = [_dark_bg(b - a)]
    rh = 0.9 / len(order)
    for k, n in enumerate(order):
        ry = 0.05 + rh * (k + 0.5)
        t0 = round(max(0.0, n["at"] - a), 3) if not ranked else round(0.1 + 0.12 * k, 3)
        lab = _say(ctx, _lead(ctx, n["word"]))
        hi = n["value"] == top
        x0 = 0.1 if ranked else 0.04
        if ranked:
            kids.append(_kid(f"r{k}", "text", t0, b - a, f"rank {k + 1}", x=0.055, y=round(ry, 4), z=1,
                             props={"align": "center", "spans": [_txt(str(k + 1), 0.03, st.num, st.accent)]},
                             enter=_mv("fade", 0.15)))
        kids += [
            _kid(f"l{k}", "text", t0, b - a, "label: the speaker's words before the figure", x=x0, y=round(ry, 4),
                 anchor=(0, 0.5), z=1, props={"align": "left", "spans": [_txt(lab or "-", min(0.026, (
                     0.27 if ranked else 0.3) * 0.84 / max(kit.text_w(lab or "-", 1.0, st.body[0], st.body[1]),
                                                             1e-6)), st.body, BONE)]},
                 enter=_mv("fade", 0.15)),
            _kid(f"b{k}", "bar", t0, b - a, f"bar for {n['value']:g}", x=0.7, y=round(ry, 4), width=0.56,
                 height=round(rh * 0.62, 4), z=1,
                 props={"value": [0, round(n["value"] / top, 4)], "max_value": top, "duration": 0.8,
                        "easing": "out_expo", "label_format": f"{pre}{{v}}{suf}",
                        "decimals": 0 if float(n["value"]).is_integer() else 1, "track": "rgba(244,241,234,0.1)"},
                 style={"gradient": [st.accent, st.accent] if hi else ["#F4F1EA", "#F4F1EA"], "label_color": INK},
                 enter=_mv("fade", 0.15))]
    _clear_band(ctx, a, b, y - h / 2 - 0.04, y + h / 2 + 0.05)
    _group(ctx, a, b, 0.5, y, 0.84, h, f"{'leaderboard' if ranked else 'highlight bars'}: {len(ser)} figures the "
           "speaker states", kids, sound=True)


def growth(p: Plan, ser: list[dict], spark: bool, until: float | None = None) -> None:
    """Growth line (a big line through the figures, the last one called out) or a compact sparkline ticker."""
    ctx, st = p.ctx, p.st
    a = max(0.0, ser[0]["at"] - 0.1)
    b = min(ctx.end, ser[-1]["end"] + 2.4)
    b = min(b, until) if until else b
    h = 0.08 if spark else 0.13
    y = _ui_band(ctx, a, b, h)
    vals = [n["value"] for n in ser]
    last = ser[-1]
    pre, suf, dec = _fmt(last["value"], last["pct"], last["money"])
    lw = 0.42 if spark else 0.84
    kids = [_dark_bg(b - a, kind="pill" if spark else "rounded"),
            _kid("line", "chart", 0.1, b - a, "line through the figures the speaker says", x=0.06 + lw / 2 if spark
                 else 0.5, y=0.5 if spark else 0.58, width=lw, height=0.5 if spark else 0.6, z=1,
                 props={"kind": "line", "values": vals, "max": max(vals) * 1.05, "duration": round(
                     max(0.6, min(2.0, ser[-1]["at"] - ser[0]["at"])), 2), "easing": "out_cubic"},
                 style={"color": st.accent, "width": 5 if spark else 7}, enter=_mv("fade", 0.15)),
            _kid("now", "counter", round(max(0.3, last["at"] - a), 3), b - a, "the latest figure", x=0.75 if spark
                 else 0.9, y=0.5 if spark else 0.18, anchor=(0.5, 0.5) if spark else (1, 0.5), z=2,
                 props={"from": vals[-2], "to": last["value"], "decimals": dec, "prefix": pre, "suffix": suf,
                        "duration": 0.7, "easing": "out_expo"},
                 style={"font": st.num[0], "weight": st.num[1], "size": 0.045 if spark else 0.05, "color": BONE},
                 enter=_mv("fade", 0.15))]
    unit = (last["label"] or ("percent" if last["pct"] else "")).upper()
    if unit and not spark:                         # render check: the line didn't say what it measures
        kids.append(_kid("unit", "text", 0.2, b - a, "what the line measures, in the speaker's words", x=0.06,
                         y=0.18, anchor=(0, 0.5), z=2, props={"align": "left", "spans": [
                             _txt(unit, 0.024, st.body, "rgba(244,241,234,0.75)", tracking=0.1)]},
                         enter=_mv("fade", 0.2)))
    if spark and len(vals) >= 2:
        up = vals[-1] >= vals[0]
        kids.append(_kid("dir", "text", 0.4, b - a, "direction", x=0.91, y=0.5, z=2,
                         props={"align": "center", "spans": [_txt("↑" if up else "↓", 0.04, ("Inter", 800),
                                                                  st.accent if up else STRIKE_RED)]},
                         enter=_mv("pop", 0.2, "out_back")))
    _group(ctx, a, b, 0.5, y, 0.6 if spark else 0.8, h, f"{'sparkline' if spark else 'growth line'}: "
           f"{len(vals)} figures the speaker states", kids, sound=True)


def stacked_100(p: Plan, grp: list[dict], until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    a = max(0.0, grp[0]["at"] - 0.1)
    b = min(ctx.end, grp[-1]["end"] + 2.4)
    b = min(b, until) if until else b
    h = 0.1
    y = _ui_band(ctx, a, b, h)
    tot = sum(g["value"] for g in grp)
    cols = [st.accent, "#F4F1EA", "rgba(244,241,234,0.45)"]
    kids = [_dark_bg(b - a)]
    x = 0.05
    for k, g in enumerate(grp):
        w = 0.9 * g["value"] / tot
        t0 = round(max(0.0, g["at"] - a), 3)
        lab = _say(ctx, _lead(ctx, g["word"], 2))
        kids += [
            _kid(f"seg{k}", "shape", t0, b - a, f"{g['value']:g}% segment", x=round(x + w / 2, 4), y=0.36,
                 width=round(w - 0.006, 4), height=0.32, z=1, props={"kind": "rounded", "radius": 10},
                 style={"fill": cols[k % 3]}, enter=_mv("wipe_right", 0.35, "out_cubic")),
            _kid(f"pct{k}", "text", t0 + 0.2, b - a, f"{g['value']:g}%", x=round(x + w / 2, 4), y=0.36, z=2,
                 props={"align": "center", "spans": [_txt(f"{g['value']:g}%", 0.03, st.num, INK)]},
                 enter=_mv("fade", 0.15)),
            _kid(f"lab{k}", "text", t0 + 0.25, b - a, "segment label: the speaker's words", x=round(x + w / 2, 4),
                 y=0.78, z=2, props={"align": "center", "spans": [_txt((lab or "").upper(), min(0.022, max(
                     0.012, (w - 0.02) / max(kit.text_w((lab or "-").upper(), 1.0, st.body[0], st.body[1]), 1e-6))),
                     st.body, BONE, tracking=0.06)]}, enter=_mv("fade", 0.2))]
        x += w
    _group(ctx, a, b, 0.5, y, 0.84, h, "100% stacked bar: the split the speaker gives", kids, sound=True)


def social_card(p: Plan, m: dict, kind: str, until: float | None = None) -> None:
    """Generic post / comment card (no platform logos): the words the speaker reads out."""
    ctx, st = p.ctx, p.st
    a, b = max(0.0, m["at"] - 0.1), min(ctx.end, m["end"] + 2.2)
    b = min(b, until) if until else b
    h = 0.12 if kind == "post" else 0.1
    y = _ui_band(ctx, a, b, h)
    who = _say(ctx, _lead(ctx, m["cue"], 2)) or ("Someone" if kind == "post" else "A viewer")
    text = _say(ctx, m["words"])
    size = min(0.032, 0.66 / max(kit.text_w(text, 1.0, st.body[0], st.body[1]), 1e-6))
    av = round(0.06 * ctx.width / ctx.height / h, 4)
    kids = [_kid("bg", "shape", 0, b - a, "card", x=0.5, y=0.5, width=1, height=1, z=0,
                 props={"kind": "rounded", "radius": 30}, style={"fill": BONE if kind == "post" else GRAPHITE,
                                                                  "shadow": {"y": 10, "blur": 30,
                                                                             "color": "rgba(0,0,0,0.3)"}},
                 enter=_mv("grow", 0.24, "out_back")),
            _kid("av", "shape", 0.08, b - a, "avatar", x=0.08, y=0.3 if kind == "post" else 0.5, width=0.07,
                 height=av, z=1, props={"kind": "circle"}, style={"fill": st.accent}, enter=_mv("pop", 0.2)),
            _kid("who", "text", 0.1, b - a, "who, in the speaker's words", x=0.15, y=0.3 if kind == "post" else 0.3,
                 anchor=(0, 0.5), z=1, props={"align": "left", "spans": [_txt(who, 0.026, ("Inter", 700),
                                                                          INK if kind == "post" else BONE)]},
                 enter=_mv("fade", 0.15)),
            _kid("t", "text", 0.16, b - a, f"the {kind} as the speaker reads it", x=0.15 if kind != "post" else 0.06,
                 y=0.68, anchor=(0, 0.5), z=1, props={"align": "left", "spans": [_txt(text, size, st.body,
                                                                                    INK if kind == "post" else BONE)]},
                 enter=_mv("blur", 0.22))]
    if kind == "comment":
        kids.append(_kid("reply", "shape", 0.5, b - a, "reply chip", x=0.86, y=0.3, width=0.18, height=0.34, z=1,
                         props={"kind": "pill"}, style={"fill": st.accent}, enter=_mv("pop", 0.2, "out_back")))
        kids.append(_kid("replyt", "text", 0.55, b - a, "reply label", x=0.86, y=0.3, z=2,
                         props={"align": "center", "spans": [_txt("REPLY", 0.022, ("Inter", 800), _ink_on(st.accent),
                                                                  tracking=0.08)]}, enter=_mv("fade", 0.12)))
    _group(ctx, a, b, 0.5, y, 0.84, h, f"{kind} card: the words the speaker reads out", kids, sound=True)


def chat_thread(p: Plan, c: dict, until: float | None = None) -> None:
    ctx, st = p.ctx, p.st
    end = c["reply"]["end"] if c["reply"] else c["end"]
    a, b = max(0.0, c["at"] - 0.1), min(ctx.end, end + 2.2)
    b = min(b, until) if until else b
    h = 0.15 if c["reply"] else 0.08
    y = _ui_band(ctx, a, b, h)
    msgs = [(c["words"], c["at"], False)] + ([(c["reply"]["words"], c["reply"]["at"], True)] if c["reply"] else [])
    kids = []
    for k, (words, t, mine) in enumerate(msgs):
        text = _say(ctx, words)
        size = min(0.032, 0.6 / max(kit.text_w(text, 1.0, st.body[0], st.body[1]), 1e-6))
        bw = min(0.78, kit.text_w(text, size, st.body[0], st.body[1]) / 0.84 + 0.08)
        ry = (0.25 if len(msgs) == 2 else 0.5) if k == 0 else 0.75
        bx = (1 - bw / 2) if mine else bw / 2
        t0 = round(max(0.0, t - a), 3)
        kids += [
            _kid(f"bub{k}", "shape", t0, b - a, "message bubble", x=round(bx, 4), y=ry, width=round(bw, 4),
                 height=0.44 if len(msgs) == 2 else 0.9, z=0, props={"kind": "pill"},
                 style={"fill": st.accent if mine else GRAPHITE}, enter=_mv("pop", 0.22, "out_back")),
            _kid(f"msg{k}", "text", t0 + 0.05, b - a, "the message in the speaker's words", x=round(bx, 4), y=ry, z=1,
                 props={"align": "center", "spans": [_txt(text, size, st.body, _ink_on(st.accent) if mine
                                                          else BONE)]}, enter=_mv("fade", 0.15))]
    _group(ctx, a, b, 0.5, y, 0.84, h, "chat thread: the messages the speaker describes", kids, sound=True)


def logo_bug(p: Plan, path: str) -> None:
    """The client's own logo (Brand Assets) in the top-left corner for the whole reel, a little transparent."""
    ctx = p.ctx
    kit.element(ctx, "media", 0.3, ctx.end, "logo bug: the client's logo from Brand Assets", layer="overlay", z=50,
                x=0.11, y=round(kit.SAFE_TOP + 0.035, 4), width=0.14, height=round(0.14 * ctx.width / ctx.height, 4),
                opacity=0.85, props={"src": path, "kind": "image", "fit": "contain"},
                enter=_mv("fade", 0.4), exit=kit.NONE)


# ---------- client-given cards (2026-12-13): product photo + real reviews from HQ's Graphics step ----------
REVIEW_CUES = {"review", "reviews", "rated", "rating", "stars", "testimonial", "testimonials"}


def _clean_card_inputs(d: dict) -> dict:
    out: dict = {}
    pr = d.get("product")
    if isinstance(pr, dict):
        p = {k: " ".join(str(pr[k]).split())[:40] for k in ("name", "detail") if isinstance(pr.get(k), str)
             and pr[k].strip()}
        if isinstance(pr.get("image"), str) and pr["image"]:
            p["image"] = pr["image"]                      # local path, set by `p1m job recipe` (never by HQ)
        if p.get("name") or p.get("image"):
            out["product"] = p
    rv = []
    for r in (d.get("reviews") or [])[:3]:
        if not isinstance(r, dict) or not str(r.get("text", "")).strip():
            continue
        try:
            stars = min(5, max(1, int(r.get("stars", 5))))
        except (TypeError, ValueError):
            stars = 5
        rv.append({"text": " ".join(str(r["text"]).split())[:160],
                   "name": " ".join(str(r.get("name", "")).split())[:40], "stars": stars})
    if rv:
        out["reviews"] = rv
    return out


def product_mention(ctx: Ctx, name: str) -> float | None:
    """When the speaker first says the product's name (its first word of 3+ letters that isn't a filler)."""
    keys = [w.lower() for w in re.findall(r"[A-Za-z0-9']+", name) if len(w) >= 3 and w.lower() not in STOP]
    for i in range(len(ctx.words)):
        if keys and _w(ctx, i) == keys[0]:
            return ctx.T(i)
    return None


def product_card(p: Plan, prod: dict, a: float, b: float) -> None:
    ctx, st = p.ctx, p.st
    h = 0.14
    y = _ui_band(ctx, a, b, h)
    tile = round(h * 0.78 * ctx.height / ctx.width / 0.84, 4)          # square photo, 78 % of the card's height
    kids = [_dark_bg(b - a)]
    if prod.get("image"):
        kids.append(_kid("photo", "media", 0.08, b - a, "the client's product photo", x=round(0.03 + tile / 2, 4),
                         y=0.5, width=tile, height=0.78, z=1,
                         props={"src": prod["image"], "kind": "image", "fit": "cover", "radius": 18},
                         enter=_mv("pop", 0.25, "out_back")))
    else:
        kids += [_kid("tile", "shape", 0.08, b - a, "product tile", x=round(0.03 + tile / 2, 4), y=0.5, width=tile,
                      height=0.78, z=1, props={"kind": "rounded", "radius": 18}, style={"fill": st.accent},
                      enter=_mv("pop", 0.25, "out_back")),
                 _kid("ico", "icon", 0.15, b - a, "product icon", x=round(0.03 + tile / 2, 4), y=0.5, z=2,
                      props={"name": "home"}, style={"size": 0.05, "color": _ink_on(st.accent), "stroke_width": 2.2},
                      enter=_mv("draw", 0.3))]
    tx = round(0.07 + tile, 4)
    name = prod.get("name", "")
    kids.append(_kid("lab", "text", 0.12, b - a, "card label", x=tx, y=0.24, anchor=(0, 0.5), z=1,
                     props={"align": "left", "spans": [_txt("FEATURED", 0.022, st.body, st.accent, tracking=0.12)]},
                     enter=_mv("fade", 0.15)))
    if name:
        kids.append(_kid("name", "text", 0.16, b - a, "the product's name (client's text)", x=tx, y=0.5,
                         anchor=(0, 0.5), z=1, props={"align": "left", "spans": [_txt(name, min(0.044, (0.9 - tx) * 0.84
                                                                                          / max(kit.text_w(name, 1.0, st.head[0], st.head[1]), 1e-6)), st.head, BONE)]},
                         enter=_mv("blur", 0.22)))
    if prod.get("detail"):
        kids.append(_kid("detail", "text", 0.25, b - a, "price / short line (client's text)", x=tx, y=0.78,
                         anchor=(0, 0.5), z=1, props={"align": "left", "spans": [_txt(prod["detail"], 0.03, st.num,
                                                                                      st.accent)]},
                         enter=_mv("fade", 0.2)))
    _group(ctx, a, b, 0.5, y, 0.84, h, f"product card: {name or 'the client’s product'} (client's photo and text)",
           kids, sound=True)


def star_review(p: Plan, r: dict, a: float, b: float) -> None:
    ctx, st = p.ctx, p.st
    h = 0.13
    y = _ui_band(ctx, a, b, h)
    text = "“" + r["text"] + "”"
    size = min(0.034, 0.76 / max(kit.text_w(text, 1.0, st.body[0], st.body[1]), 1e-6))
    kids = [_dark_bg(b - a)]
    for k in range(5):
        on = k < r["stars"]
        kids.append(_kid(f"s{k}", "icon", round(0.08 + 0.06 * k, 3), b - a, f"star {k + 1}", x=round(0.07 + 0.065 * k, 4),
                         y=0.24, z=1, props={"name": "star"},
                         style={"size": 0.035, "color": st.accent if on else "rgba(244,241,234,0.35)",
                                "fill": st.accent if on else "none", "stroke_width": 1.6},
                         enter=_mv("pop", 0.2, "out_back")))
    kids.append(_kid("q", "text", 0.35, b - a, "the review, word for word (client's text)", x=0.05, y=0.56,
                     anchor=(0, 0.5), z=1, props={"align": "left", "spans": [_txt(text, size, st.body, BONE)]},
                     enter=_mv("blur", 0.22)))
    if r.get("name"):
        kids.append(_kid("who", "text", 0.5, b - a, "who wrote it (client's text)", x=0.05, y=0.84, anchor=(0, 0.5),
                         z=1, props={"align": "left", "spans": [_txt("— " + r["name"], 0.026, st.body, st.accent)]},
                         enter=_mv("fade", 0.2)))
    _group(ctx, a, b, 0.5, y, 0.84, h, f"star review: {r['stars']} stars (a real review the client gave)", kids,
           sound=True)


def build_graphics(ctx: Ctx, beats: Beats, graphics: dict | None) -> None:
    if not graphics:
        return
    o = GraphicsOptions.from_dict(graphics)
    p = Plan(ctx, o)
    skipped = sorted({k for g in GROUPS for k in o.groups[g].kinds if k not in BUILT})
    if skipped:
        ctx.notes.append("Graphics not built yet (skipped): " + ", ".join(ITEMS[GROUP_OF[k]][k] for k in skipped))

    # every moment a graphic could start: a graphic's hold ends where the next one starts (>= 0.25 s after its
    # last item), so close moments don't block each other
    countdowns, lists, nums = find_countdowns(ctx), find_lists(ctx), find_numbers(ctx)
    marks = sorted({m[0]["at"] for m in countdowns + lists} | {n["at"] for n in nums}
                   | {d["at"] for d in find_before_after(ctx)}
                   | {x["at"] for x in (find_question(ctx), find_tip(ctx), find_notification(ctx)) if x}
                   | {e["at"] for e in find_dates(ctx)}
                   | {x["at"] for x in find_strikes(ctx) + find_do_donts(ctx) + find_ratings(ctx)
                      + find_parts(ctx) + find_quotes(ctx) + find_posts(ctx) + find_comments(ctx)
                      + find_chats(ctx)}
                   | {g[0]["at"] for g in find_tiers(ctx) + find_timeline(ctx) + find_tabs(ctx)})

    def trim(last_at, b):
        nxt = min([t for t in marks if t > last_at + 0.3], default=ctx.end + 9)
        return round(max(min(b, nxt - 0.15), min(b, last_at + 0.25)), 3)

    # listicles: only when the speaker actually lists things
    lp = o.groups["listicles"]
    if lp.mode != "off":
        def window(items):
            last = items[-1]["at"]
            return items[0]["at"], trim(last, min(ctx.end, last + 3.0, max(last + 1.5, ctx.end - 2.7)))
        for cd in countdowns:                            # "number three … number one"
            a, b = window(cd)
            pod = lp.allows("podium_top3") and lp.mode == "manual" and (
                "countdown_hero" not in lp.kinds or cd[0]["n"] == 3)
            fallback = False
            if pod and tall_room(ctx, a, b) < TALL_MIN:
                pod, fallback = False, True
                ctx.notes.append("Podium: not enough room under the speaker's chin here, so the countdown card was "
                                 "used instead.")
            if pod and p.free("listicles", a, b):
                podium(p, cd, until=b)
                p.add("listicles", "podium_top3", a, b)
            elif (lp.allows("countdown_hero") or fallback) and p.free("listicles", a, b):
                countdown_hero(p, cd, until=b)
                p.add("listicles", "countdown_hero", a, b)
        for kind, finder, build in (("tier_list", find_tiers, tier_list),               # "X is S tier"
                                    ("vertical_timeline", find_timeline, vertical_timeline),  # "in 2019 … 2021"
                                    ("tabbed_categories", find_tabs, tabbed)):          # "if you're a buyer …"
            for grp in (finder(ctx) if lp.allows(kind) else []):
                a, b = window(grp)
                if p.free("listicles", a, b):
                    build(p, grp, until=b)
                    p.add("listicles", kind, a, b)
        for d in (find_strikes(ctx) if lp.allows("strike_list") else []):      # "not X, it's Y"
            a, b = d["at"], trim(ctx.E(d["right"][-1]), ctx.E(d["right"][-1]) + 2.2)
            if p.free("listicles", a, b):
                strike_list(p, d, until=b)
                p.add("listicles", "strike_list", a, b)
        for d in (find_do_donts(ctx) if lp.allows("do_dont") else []):         # "don't X … instead Y"
            a, b = min(d["at"], d["do_at"]), trim(ctx.E(d["do"][-1]), ctx.E(d["do"][-1]) + 2.2)
            if p.free("listicles", a, b):
                do_dont(p, d, until=b)
                p.add("listicles", "do_dont", a, b)
        for lst in lists:
            steps = sum(m["kind"] == "step" for m in lst) * 2 >= len(lst)
            kind = None
            if steps and lp.allows("step_progress"):
                kind = "step_progress"
            elif lp.mode == "manual" and "swipe_stack" in lp.kinds and "numbered_stack" not in lp.kinds:
                kind = "swipe_stack"
            elif lp.mode == "manual" and "icon_grid" in lp.kinds and len(lst) <= 4:
                if tall_room(ctx, *window(lst)) >= TALL_MIN:
                    kind = "icon_grid"
                else:
                    kind = "numbered_stack"
                    ctx.notes.append("Icon grid: not enough room under the speaker's chin here, so the numbered "
                                     "list was used instead.")
            elif lp.allows("numbered_stack") and not (lp.mode == "manual" and "checklist" in lp.kinds
                                                       and "numbered_stack" not in lp.kinds):
                kind = "numbered_stack"
            elif lp.allows("checklist"):
                kind = "checklist"
            elif lp.allows("step_progress"):
                kind = "step_progress"
            a, b = window(lst)
            if kind and p.free("listicles", a, b):
                if kind == "step_progress":
                    step_progress(p, lst, until=b)
                elif kind == "icon_grid":
                    icon_grid(p, lst, until=b)
                elif kind == "swipe_stack":
                    swipe_stack(p, lst, until=b)
                else:
                    numbered_stack(p, lst, checklist=kind == "checklist", until=b)
                p.add("listicles", kind, a, b)
        if lp.mode == "manual" and not any(x[0] == "listicles" for x in p.placed):
            ctx.notes.append("Listicles: the speaker doesn't list, count down or walk through steps, so none was "
                             "added.")

    # charts and KPI cards: numbers the speaker states
    cp, kp = o.groups["charts"], o.groups["cards"]
    used: set[int] = set()
    n_charts = 0

    def fits(a, b):
        return all(p.free(g, a, b) for g in ("charts", "listicles", "cards"))
    if cp.mode != "off":
        for d in find_before_after(ctx):                 # "from 40 to 120 homes"
            a, b = d["at"], trim(d["end"], d["end"] + 2.4)
            if n_charts < 2 and cp.allows("before_after_stat") and fits(a, b):
                before_after(p, d, until=b)
                p.add("charts", "before_after_stat", a, b)
                n_charts += 1
                used.update(n["word"] for n in nums if d["word"] <= n["word"] <= d["word"] + 8)
        for ser in find_series(ctx, [n for n in nums if n["word"] not in used]):        # 3+ figures
            rising = all(y["value"] > x["value"] for x, y in zip(ser, ser[1:]))      # a trend, else a ranking
            pick = cp.kinds if cp.mode == "manual" else []
            if rising:
                kind = "sparkline" if "sparkline" in pick and "growth_line" not in pick else "growth_line"
            else:
                kind = "leaderboard" if "leaderboard" in pick and "highlight_bars" not in pick else "highlight_bars"
            if not cp.allows(kind):
                continue
            a, b = ser[0]["at"], trim(ser[-1]["end"], ser[-1]["end"] + 2.4)
            if n_charts < 2 and fits(a, b):
                if kind in ("growth_line", "sparkline"):
                    growth(p, ser, spark=kind == "sparkline", until=b)
                else:
                    series_bars(p, ser, ranked=kind == "leaderboard", until=b)
                p.add("charts", kind, a, b)
                n_charts += 1
                used.update(n["word"] for n in ser)
        for grp in (find_splits([n for n in nums if n["word"] not in used]) if cp.allows("stacked_100") else []):
            a, b = grp[0]["at"], trim(grp[-1]["end"], grp[-1]["end"] + 2.4)
            if n_charts < 2 and fits(a, b):
                stacked_100(p, grp, until=b)
                p.add("charts", "stacked_100", a, b)
                n_charts += 1
                used.update(n["word"] for n in grp)
        for x, y2, lx, ly in find_comparisons(ctx, [n for n in nums if n["word"] not in used]):
            a, b = x["at"], trim(y2["at"], max(x["end"], y2["end"]) + 2.4)
            if n_charts < 2 and cp.allows("ab_bars") and fits(a, b):
                ab_bars(p, x, y2, lx, ly, until=b)
                p.add("charts", "ab_bars", a, b)
                n_charts += 1
                used.update((x["word"], y2["word"]))
    if cp.mode != "off":
        for r in find_ratings(ctx):                      # "9 out of 10" / "1 in 5 people"
            a, b = r["at"], trim(r["end"], r["end"] + 2.4)
            if n_charts < 2 and cp.allows(r["kind"]) and fits(a, b):
                (gauge if r["kind"] == "gauge" else pictogram)(p, r, until=b)
                p.add("charts", r["kind"], a, b)
                n_charts += 1
                used.update(n["word"] for n in nums if abs(ctx.T(n["word"]) - r["at"]) < 0.8)
        for sh in find_shares([n for n in nums if n["word"] not in used], ctx):      # "40 percent of buyers"
            a, b = sh["at"], trim(sh["end"], sh["end"] + 2.4)
            if n_charts < 2 and cp.allows("donut") and fits(a, b):
                donut(p, sh, until=b)
                p.add("charts", "donut", a, b)
                n_charts += 1
                used.add(sh["word"])
    if kp.mode != "off" and kp.allows("kpi_card"):
        for n in find_growth(ctx, [n for n in nums if n["word"] not in used])[:1]:
            a, b = n["at"], trim(n["end"], n["end"] + 2.4)
            if fits(a, b):
                kpi_card(p, n, until=b)
                p.add("cards", "kpi_card", a, b)
                used.add(n["word"])
    if cp.mode != "off":
        for num in nums:
            if n_charts >= 2:
                break
            if num["word"] in used:
                continue
            a, b = num["at"], trim(num["end"], num["end"] + 2.4)
            if not fits(a, b):
                continue
            if num["pct"] and cp.allows("goal_progress") and 0 < num["value"] <= 100:
                goal_progress(p, num, until=b)
                p.add("charts", "goal_progress", a, b)
            elif cp.allows("big_stat"):
                big_stat(p, num, until=b)
                p.add("charts", "big_stat", a, b)
            else:
                continue
            n_charts += 1
        if cp.mode == "manual" and not n_charts:
            ctx.notes.append("Charts: no number in the script fits the picked charts, so none was added.")

    # cards
    op, txt = o.groups["overlays"], o.text
    if kp.mode != "off":
        q = find_question(ctx) if kp.allows("search_bar") else None
        if q:
            a, b = q["at"], trim(ctx.E(q["words"][-1]), min(ctx.end, ctx.E(q["words"][-1]) + 1.6))
            if fits(a, b):
                search_bar(p, q, until=b)
                p.add("cards", "search_bar", a, b)
        nt_text = txt.get("name_tag") or {}
        overlay_tag = (op.mode == "auto") or (op.mode == "manual" and "name_tag" in op.kinds)
        if nt_text.get("name") and kp.allows("speaker_id") and (kp.mode == "manual" or not overlay_tag):
            a = p.slot("cards", 0.6, 3.0, 8.0)
            if a is not None:
                icon_card(p, a, a + 3.0, "person", (nt_text.get("role") or "").upper(), nt_text["name"],
                          "speaker ID card (the client's name and role)")
                p.add("cards", "speaker_id", a, a + 3.0)
                if not (op.mode == "manual" and "name_tag" in op.kinds):
                    txt.pop("name_tag", None)              # one name card, not two
        elif kp.mode == "manual" and "speaker_id" in kp.kinds and not nt_text.get("name"):
            ctx.notes.append("Speaker ID card: no name given in the Graphics step, so it was left out.")
        prod = o.cards.get("product")
        if prod and kp.allows("product"):                # the client's own product: when it's named, else early on
            t = product_mention(ctx, prod.get("name", "")) or max(1.5, ctx.end * 0.25)
            a = p.slot("cards", t, 3.5, t + 10)
            if a is not None and all(p.free(g, a, a + 3.5) for g in ("charts", "listicles")):
                product_card(p, prod, a, a + 3.5)
                p.add("cards", "product", a, a + 3.5)
        elif kp.mode == "manual" and "product" in kp.kinds:
            ctx.notes.append("Product card: no product name or photo given in the Graphics step, so it was left out.")
        reviews = o.cards.get("reviews") or []
        if reviews and kp.allows("star_review"):          # real reviews only, as the client typed them
            cue = next((ctx.T(i) for i in range(len(ctx.words)) if _w(ctx, i) in REVIEW_CUES), None)
            starts = [cue] if cue is not None else []
            starts += [ctx.end * f for f in (0.4, 0.6, 0.8)]
            placed_r, last = 0, -99.0
            for t in starts:
                if placed_r >= len(reviews):
                    break
                a = p.slot("cards", max(t, last + 4.0), 3.5, max(t, last + 4.0) + 6)
                if a is None or a + 3.5 > ctx.end - 0.5:
                    continue
                if all(p.free(g, a, a + 3.5) for g in ("charts", "listicles")):
                    star_review(p, reviews[placed_r], a, a + 3.5)
                    p.add("cards", "star_review", a, a + 3.5)
                    placed_r, last = placed_r + 1, a
        elif kp.mode == "manual" and "star_review" in kp.kinds:
            ctx.notes.append("Star review: no review given in the Graphics step, so it was left out (only real "
                             "reviews are shown).")
        for ev in (find_dates(ctx) if kp.allows("event_card") else []):
            a, b = ev["at"], trim(ctx.E(ev["words"][-1]), min(ctx.end, ctx.E(ev["words"][-1]) + 2.4))
            if fits(a, b):
                icon_card(p, a, b, "calendar", "SAVE THE DATE", _say(ctx, ev["words"]),
                          "date card: the day the speaker names, in their words")
                p.add("cards", "event_card", a, b)
        for kind, finder in (("social_post", find_posts), ("comment_reply", find_comments)):
            for m in (finder(ctx) if kp.allows(kind) else [])[:1]:
                a, b = m["at"], trim(m["end"], m["end"] + 2.2)
                if fits(a, b):
                    social_card(p, m, "post" if kind == "social_post" else "comment", until=b)
                    p.add("cards", kind, a, b)
        for c in (find_chats(ctx) if kp.allows("chat_thread") else [])[:1]:     # "a client texted me …"
            end = c["reply"]["end"] if c["reply"] else c["end"]
            a, b = c["at"], trim(end, end + 2.2)
            if fits(a, b):
                chat_thread(p, c, until=b)
                p.add("cards", "chat_thread", a, b)
        for q in (find_quotes(ctx) if kp.allows("quote") else [])[:1]:           # "my client said …"
            a, b = q["at"], trim(q["end"], q["end"] + 2.2)
            if fits(a, b):
                quote_card(p, q, until=b)
                p.add("cards", "quote", a, b)
        tip = find_tip(ctx) if kp.allows("pro_tip") else None
        if tip:
            a = tip["at"]
            b = trim(ctx.E(tip["words"][-1]), min(ctx.end, ctx.E(tip["words"][-1]) + 2.0))
            if fits(a, b):
                card(p, a, b, "PRO TIP", _say(ctx, tip["words"]), "pro tip card: the tip in the speaker's words")
                p.add("cards", "pro_tip", a, b)
        nt = find_notification(ctx) if kp.allows("notification") else None
        if nt:
            a = nt["at"]
            b = trim(ctx.E(nt["words"][-1]), min(ctx.end, ctx.E(nt["words"][-1]) + 1.8))
            if fits(a, b):
                card(p, a, b, "NEW MESSAGE", _say(ctx, nt["words"]), "notification banner: the moment the speaker "
                     "describes, in their words", notif=True)
                p.add("cards", "notification", a, b)

    # overlays (max two at once)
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
        if want("chapter_card"):                         # "part one … part two"
            for part in find_parts(ctx):
                a = part["at"]
                b = trim(part["end"], part["end"] + 1.6)
                top_busy = any(i in ("hook_banner", "location_tag", "chapter_card") and s0 < b and e0 > a
                               for g, i, s0, e0 in p.placed)
                if not top_busy and p.free("overlays", a, b):
                    chapter_card(p, part, until=b)
                    p.add("overlays", "chapter_card", a, b)
        if want("branded_wipe", False):                  # picked only: an accent band across up to two cuts
            last = -99.0
            n_w = 0
            for t in ctx.cuts:
                if n_w >= 2 or t < 1.0 or t > ctx.end - 3.0 or t - last < 8.0:
                    continue
                branded_wipe(p, t)
                p.add("overlays", "branded_wipe", t - 0.25, t + 0.25)
                last, n_w = t, n_w + 1
            if not n_w:
                ctx.notes.append("Branded wipe: no jump cut in this edit to put it on.")
        if want("logo_bug", False):
            if o.logo and Path(o.logo).exists():
                logo_bug(p, o.logo)
                p.add("overlays", "logo_bug", 0.3, ctx.end)
            else:
                ctx.notes.append("Logo bug: no logo in Brand Assets reached the studio, so it was left out.")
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
