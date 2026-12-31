"""Hologram graphics of the Glass style (owner reel Dd76h-2RpSv, 2026-12-31): glass objects and light graphics that come up
on the word that names them. Drawn by remotion/src/elements/Hologram.tsx; the 3D shapes are built in
remotion/src/holo/models.ts. Everything moves by itself, nothing is a still picture, nothing is downloaded.

`for_words(words)` reads the spoken words and proposes a graphic for the ones that name a thing; `hologram(...)` builds
one element. Where it goes on screen is decided in p1m/recipes/glass.py (free space around the person)."""
from __future__ import annotations

import re
from typing import Any, Optional

KINDS = ("object", "route", "cash", "confetti", "growth", "pill", "beam")
TONES = ("ice", "green", "red", "gold")
KEYS = {"kind", "name", "label", "tone", "yaw", "pitch", "roll", "spin", "n", "text", "over", "color", "colors", "seed"}

# object -> the spoken words that call it up (a trailing * matches any ending); phrases are
# listed in PHRASES and win over single words. Vague words (thing, way, good, right, back) are left out on purpose.
OBJECTS: dict[str, str] = {
    "camera": "camera* photograph* photo* videograph* film filming filmed footage",
    "phone": "phone* iphone* cellphone* app apps smartphone* texting|call us|call me|give us a call",
    "house": "house houses home homes property properties listing listings mortgage* real estate|open house|front door|condo* apartment* roof* residential",
    "key": "key keys unlock* move in|closing day",
    "dollar": "dollar dollars price prices pricing cost costs fee fees tuition payment payments pay",
    "coins": "coins savings budget cents penny pennies tax taxes",
    "cash": "cash loan loans paycheck* salary",
    "gift": "gift gifts present presents giveaway* bonus bonuses holiday holidays christmas surprise*",
    "calendar": "calendar* schedule* appointment* booking book now|date dates deadline* january february april june july august september october november december monday tuesday wednesday thursday friday saturday sunday weekly monthly",
    "clock": "clock* minutes minute hours hour o'clock|on time|save time|24/7|anytime late early",
    "hourglass": "waiting deadline running out|out of time|limited time|before it's too late",
    "trophy": "trophy trophies winner winners winning win champion* award* victory best in",
    "medal": "medal medals certified tournament* competition*",
    "heart": "heart hearts love loved loves healthy health caring wellness",
    "star": "star stars review reviews rating ratings five-star|5-star|testimonial*",
    "bulb": "idea ideas tip tips insight insights creative creativity inspiration light bulb|secret secrets",
    "rocket": "rocket* launch* skyrocket* startup*",
    "lock": "lock locked password* privacy secure security",
    "shield": "protect protects protection protected safe safety insurance insured warranty guarantee* self-defense|self defense|defend confidence confident",
    "search": "search searching google seo find us|looking for|inspection inspect*",
    "target": "target targets goal goals focus focused accuracy precise bullseye",
    "chart": "chart charts data analytics numbers statistics stats results report",
    "growth": "growing grow growth scale scales scaling increase increases increased revenue income profit profits",
    "globe": "world global globally worldwide online internet website websites international earth",
    "plane": "flight flights fly flying travel* airport* plane planes vacation*",
    "pin": "location locations address neighborhood* neighbourhood* nearby near you|local downtown visit us|stop by|come by|front desk",
    "car": "car cars vehicle* drive driving auto truck trucks tires",
    "dumbbell": "gym gyms workout* fitness exercise* muscle* weights strength stronger training train",
    "belt": "martial arts|karate jiu-jitsu|jiu jitsu|taekwondo black belt|white belt|belt belts dojo sensei",
    "certificate": "certificate* certification* diploma* license licensed voucher* coupon*",
    "document": "contract contracts paperwork document documents form forms agreement invoice* sign up|application",
    "mail": "email emails mail inbox letter letters newsletter*",
    "chat": "comment comments message messages dm text us|chat chatting conversation* talk to us",
    "mic": "podcast* microphone* interview* mic",
    "play": "video videos reel reels youtube watch content",
    "laptop": "laptop* computer* software editing edits",
    "crown": "king queen crown luxury vip royal premium",
    "fire": "fire hot burn burning calories flame flames",
    "bolt": "fast faster fastest energy electric power powerful electricity quick instantly",
    "book": "book books read reading learn learning study chapter",
    "graduation": "graduate graduated graduation college degree school student students class classes course courses",
    "person": "client clients customer customers member members patient patients myself",
    "team": "team teams staff community group groups people crew",
    "family": "family families parents kids children",
    "check": "approved done complete completed ready verified yes",
    "cross": "mistake mistakes wrong never failed fail failure",
    "question": "question questions why confused unsure",
    "percent": "percent percentage discount discounts off sale",
    "bag": "shop shopping store buy buying order orders purchase products product",
    "coffee": "coffee cafe breakfast morning",
    "food": "food burger* restaurant* lunch dinner menu meal meals delicious eat",
    "tooth": "tooth teeth dentist* dental smile smiles whitening braces",
    "scissors": "haircut* hair salon barber* stylist*",
    "tools": "repair repairs fix fixed renovation* renovate* contractor* construction plumbing plumber* build builder* maintenance install*",
    "megaphone": "announcement* marketing advertis* ads promote promotion promotions",
    "bell": "reminder* notification* alert alerts subscribe",
    "gear": "system systems process automate* automation setup settings mechanic*",
    "paw": "dog dogs cat cats pet pets puppy puppies vet veterinar*",
    "leaf": "natural organic plant plants garden* landscaping landscaper* lawn green eco*",
    "snowflake": "winter snow cold ac hvac cooling",
    "music": "music song songs dance dancing",
}
MOVES: dict[str, str] = {
    "route": "around the country|across the country|across town|all over the world|from here to there|flying around|traveling around",
    "cash": "money cash thousands million millions billion rich wealthy|making money",
    "growth": "scale scales scaling grew skyrocket* business grow|grow your business|growth",
    "confetti": "congratulations celebrate* celebration birthday happy holidays|happy new year|merry christmas|grand opening",
}
WEAK = {"home", "done", "ready", "find", "off", "people", "group", "date", "dates", "content", "watch", "never", "why", "yes", "fast", "hot", "pay",
        "late", "early", "green", "people", "read", "training", "train", "learn", "number", "numbers", "best", "power", "build", "myself", "class",
        "cost", "costs", "morning", "order", "form", "present", "drive", "light", "book", "process", "local", "client", "clients", "member", "members", "premium", "creative", "power", "focus", "focused", "love"}
NEGATIVE = set("not no never stop stops stopped stopping don't doesn't didn't isn't aren't won't can't cannot without lose losing lost".split())
RISING = {"growth", "cash", "coins", "trophy", "chart", "confetti"}      # these say it went well


def _norm(w: str) -> str:
    return re.sub(r"[^\w'/$%-]", "", w.lower().replace("’", "'")).strip("-'")


def _index(table: dict[str, str]) -> tuple[dict[tuple[str, ...], str], list[tuple[str, str]]]:
    exact: dict[tuple[str, ...], str] = {}
    prefix: list[tuple[str, str]] = []
    for name, spec in table.items():
        for phrase in PHRASES.get(name, ()):
            exact.setdefault(tuple(phrase.split()), name)
        for w in spec.replace("|", " ").split():
            if any(w in p.split() for p in PHRASES.get(name, ())) and w not in SOLO:
                continue
            if w.endswith("*"):
                prefix.append((w[:-1], name))
            else:
                exact.setdefault((w,), name)
    return exact, prefix


# the multi-word calls, spelled out (they beat single words)
PHRASES: dict[str, tuple[str, ...]] = {
    "phone": ("call us", "call me", "give us a call"), "house": ("real estate", "open house", "front door"),
    "key": ("move in", "closing day"), "calendar": ("book now",), "clock": ("o'clock", "on time", "save time", "24/7"),
    "hourglass": ("running out", "out of time", "limited time", "before it's too late"), "trophy": ("best in",),
    "star": ("five-star", "5-star", "five star", "5 star"), "bulb": ("light bulb",), "shield": ("self-defense", "self defense"),
    "search": ("find us", "looking for"), "target": (), "pin": ("near you", "visit us", "stop by", "come by", "front desk"),
    "belt": ("martial arts", "martial art", "jiu-jitsu", "jiu jitsu", "black belt", "white belt"), "document": ("sign up",),
    "chat": ("text us", "talk to us"), "certificate": ("gift certificate", "gift certificates", "gift card", "gift cards"),
    "route": ("around the country", "across the country", "across town", "all over the world", "from here to there", "flying around", "traveling around"),
    "cash": ("making money",), "growth": ("business grow", "grow your business"),
    "confetti": ("happy holidays", "happy new year", "merry christmas", "grand opening"),
}
SOLO = {"growth", "belt", "gift", "certificate", "certificates"}      # words that also count on their own
_OBJ = _index(OBJECTS)
_MOV = _index(MOVES)
MONTHS = "january february march april may june july august september october november december".split()
_ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
        "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14, "fifteenth": 15, "twentieth": 20, "thirtieth": 30, "thirty-first": 31}


def _day(w: str) -> Optional[str]:
    m = re.fullmatch(r"(\d{1,2})(st|nd|rd|th)?", w)
    n = int(m.group(1)) if m else _ORD.get(w)
    return str(n) if n and 1 <= n <= 31 else None


def _look(index, ws: list[str], i: int) -> Optional[tuple[str, int]]:
    exact, prefix = index
    for n in (4, 3, 2, 1):
        if i + n <= len(ws) and tuple(ws[i:i + n]) in exact:
            return exact[tuple(ws[i:i + n])], n
    return next(((name, 1) for p, name in prefix if ws[i].startswith(p)), None)


def for_words(words: list[str]) -> list[dict]:
    """Every word (or phrase) that names something we can draw: [{word, span, kind, name, label, tone, score}]. The
    caller spaces them out; score says how strongly the words call for the picture."""
    ws = [_norm(w) for w in words]
    out: list[dict] = []
    i = 0
    while i < len(ws):
        w = ws[i]
        if not w:
            i += 1
            continue
        hit: Optional[dict] = None
        if w in MONTHS and i + 1 < len(ws) and _day(ws[i + 1]):
            hit = {"span": 2, "kind": "object", "name": "calendar", "label": _day(ws[i + 1]), "tone": "ice", "score": 9}
        elif re.match(r"\$\d", w):
            hit = {"span": 1, "kind": "object", "name": "dollar", "tone": "green", "score": 9}
        elif re.fullmatch(r"\d+(\.\d+)?%", w):
            hit = {"span": 1, "kind": "object", "name": "percent", "tone": "green", "score": 8}
        else:
            mv, ob = _look(_MOV, ws, i), _look(_OBJ, ws, i)
            best = mv if mv and (not ob or mv[1] >= ob[1]) else None
            if best:
                hit = {"span": best[1], "kind": best[0], "tone": "ice", "score": 8 + best[1]}
            elif ob and w not in ("may", "march"):
                name, n = ob
                tone = "green" if name in ("dollar", "coins", "cash", "percent") else "red" if name == "cross" else "ice"
                hit = {"span": n, "kind": "object", "name": name, "tone": tone,
                       "score": 6 + 1.5 * (n - 1) + min(len(w), 9) / 9 - (4 if n == 1 and w in WEAK else 0)}
        if hit and (hit.get("name") or hit["kind"]) in RISING and len(NEGATIVE & set(ws[max(0, i - 3):i])) % 2:
            hit = None                                         # "stopped growing", "not making money": the picture would lie
        if hit:
            hit["word"] = i
            out.append(hit)
            i += hit["span"]
        else:
            i += 1
    return out


def names() -> list[str]:
    return list(OBJECTS)


def validate(p: Any) -> dict:
    if not isinstance(p, dict):
        raise ValueError("props.hologram must be an object")
    bad = set(p) - KEYS
    if bad:
        raise ValueError(f"props.hologram: unknown key(s) {sorted(bad)} (allowed: {sorted(KEYS)})")
    if p.get("kind", "object") not in KINDS:
        raise ValueError(f"props.hologram.kind must be one of {KINDS}")
    if p.get("kind", "object") == "object" and p.get("name") not in OBJECTS:
        raise ValueError(f"props.hologram.name must be one of {names()}")
    if p.get("tone", "ice") not in TONES:
        raise ValueError(f"props.hologram.tone must be one of {TONES}")
    if p.get("kind") == "pill" and not str(p.get("text") or "").strip():
        raise ValueError("props.hologram: a pill needs text")
    return p


def hologram(id: str, kind: str, start: float, end: float, *, x: float, y: float, w: float, h: Optional[float] = None,
             aspect: float = 9 / 16, layer: str = "behind_subject", z: int = -2, reason: str = "", **props: Any) -> dict:
    """One graphic. x, y = its middle, w = width (frame widths); objects are square unless h (frame heights) is given."""
    p = validate({"kind": kind, **{k: v for k, v in props.items() if v is not None}})
    return {"id": id, "type": "fx", "start": round(start, 4), "end": round(end, 4), "layer": layer, "z": z, "x": round(x, 5),
            "y": round(y, 5), "width": round(w, 5), "height": round(h if h is not None else w * aspect, 5),
            "props": {"hologram": p}, "enter": {"preset": "none", "duration": 0}, "exit": {"preset": "none", "duration": 0},
            "reason": reason or f"hologram: {props.get('name') or kind}"}
