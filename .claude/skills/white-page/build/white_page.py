"""White Page style builder: turns a project's word timings + a small beat sheet into a `p1m timeline batch` plan.

    .venv\\Scripts\\python.exe .claude\\skills\\white-page\\build\\white_page.py <project> beats.json [--no-sound]
    .venv\\Scripts\\p1m.exe timeline batch <project> projects\\<project>\\plan.json

All numbers were measured frame by frame on the reference reel (see ../references/measurements.md). Word indices in the
beat sheet count the words of the timeline's captions (print them with --words).

beats.json (everything optional)
  {"opening_flash": true,                       negative flash 0.125-0.292 s
   "italic":  [12, 40],                         emphasis words: alone on screen, Palatino bold italic
   "groups":  [[0, 2], [3, 4]],                 force these words into one caption (first, last word)
   "text":    {"7": "Q4"},                      spelling / casing fixes by word index
   "pages":   [{"label": [8, 8],                small grey caps line (first, last word)
                "lines": [[9, 9], [10, 10]],    heavy black lines, in order
                "below": [13, 14],              small grey caps line under the headline (instead of label)
                "line_text": ["$10-12K"],       shown instead of the spoken words, one entry per line (null = spoken)
                "hold": 0.2,                    s the page stays after its last word
                "until": 8.03}],                or: exact second it is gone (e.g. 0.13 s after a cut it should hide)
   "punches": "auto" | [[4, 1.22], [14.65, 1.0]],  hard zoom cuts: [word index, scale]; a decimal number is a time in
                                                seconds (put it on a take change so both happen on the same frame;
                                                0.0 = the framing the video starts on, for a speaker far from the camera)
   "cuts":    [7.9, 14.65],                     take changes (s): a finished caption never hangs over into the next take
   "punch":   1.22,                             zoom used by "auto"
   "face":    [0.5, 0.3]}                       zoom anchor, fractions of the frame. If the chin gets close to the
                                                captions on the tight shots, move y down to the chin or lower "punch"
"""
from __future__ import annotations

import argparse
import json
import re
from functools import lru_cache
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import ImageFont

from p1m import sound_rules
from p1m.captions.fonts import resolve
from p1m.project import ENGINE_ROOT, LIBRARY_ROOT

W, H = 1080, 1920
PAGE_PNG = LIBRARY_ROOT / "textures" / "white_page.png"
FEATHER = 84

# ---------------------------------------------------------------- measured tokens
CAP_BASE, CAP_BASE_SPLIT = 0.6677, 0.5557           # caption baseline (fraction of H): full frame / split screen
CAP_TIERS = [(7, 0.1148), (10, 0.1010), (14, 0.0888), (99, 0.0796)]   # characters -> font size (fraction of W)
ITALIC_TIERS = [(7, 0.1280), (10, 0.1125), (14, 0.0990), (99, 0.0885)]
PAGE_MID = 0.459                                    # the type block is centred here (fraction of H)
INK, GREY = "#050903", "#53544F"
LABEL_PX, LABEL_TRACK, LABEL_TRACK_IN = 58, 0.165, 0.36
STACK_PX, SLAM_PX, LEAD_PX, FIT_W = 213, 244, 118, 0.868
GAP_LABEL, GAP_LINE = 45, 31
DRIFT = 0.022                                       # page type grows 2.2 % per second
WIPE, PAGE_OUT = 0.142, 0.125
BACK = "bezier(0.34,1.3,0.64,1)"                    # ~5 % overshoot
FLASH = (0.125, 0.292)                              # opening negative flash
LEAD = 0.06                                         # type starts this long before the word is heard
CYCLE = ["pop", "left", "top", "right", "pop", "below"]   # every caption enters differently, always in this order
FUNCTION = set("a an the of to for in on at by and or but so if as is are was were be been am it it's its i i'm you "
               "you're your we we're our they they're their he she his her my me us them that this these those who "
               "which what when where with from into than then not no do does did can could will would should just "
               "like have has had there here's that's every how i'll you'll we'll".split())


def _font(family, weight, italic, fallback):
    f = resolve(family, weight, italic)
    if f and f["family"].lower() == family.lower():
        return family, weight, italic
    print(f"NOTE: font '{family}' is not installed here, using {fallback[0]} instead (the look will differ)")
    return fallback


CAP_F = _font("Helvetica", 700, False, ("Inter", 700, False))
ITA_F = _font("Palatino Linotype", 700, True, ("DM Serif Display", 400, True))
PAGE_F, LABEL_F = ("Inter", 800, False), ("Inter", 600, False)


@lru_cache(maxsize=None)
def _pil(font):
    f = resolve(*font)
    n = ImageFont.truetype(f["path"], 1000)
    if f["variable"]:
        axes = n.get_variation_axes()
        n.set_variation_by_axes([32 if b"ptical" in a["name"] else font[1] for a in axes])
    return n


@lru_cache(maxsize=None)
def _mid_to_base(font):
    """Distance from the middle of a CSS line box down to the baseline, in em (Chrome uses the hhea metrics)."""
    t = TTFont(resolve(*font)["path"], fontNumber=0, lazy=True)
    u = t["head"].unitsPerEm
    return (t["hhea"].ascent + t["hhea"].descent) / 2 / u


def width(text, font, size, tracking=0.0):
    """Ink-ish width (same unit as size); letter-spacing after the last letter is not counted."""
    return size * (_pil(font).getlength(text) / 1000 + tracking * max(0, len(text) - 1))


def mv(preset, dur, ease="out_cubic", blur=0.0, dist=0.0417, delay=0.0):
    return {"preset": preset, "duration": dur, "easing": ease, "blur": blur, "distance": dist, "delay": delay}


NONE = {"preset": "none", "duration": 0}
ENTER = {  # 160 px sideways, 80 px up/down, 0.6 -> 1 pop; all ~0.2 s with a little overshoot and a blur that clears
    "pop": mv("scale", 0.2, BACK, 9), "left": mv("slide_right", 0.2, BACK, 10), "right": mv("slide_left", 0.2, BACK, 10),
    "top": mv("drop", 0.2, BACK, 8), "below": mv("rise", 0.2, BACK, 8)}
SHADOW = {"x": 0, "y": 3, "blur": 16, "color": "rgba(0,0,0,0.45)"}


class Plan:
    def __init__(self, words, end, beats, *, fps=30.0, sound=True, offset_cycle=0):
        self.w, self.end, self.b, self.fps = words, end, beats, fps
        self.steps, self.n, self.k, self.sound = [], 0, offset_cycle, sound
        self.fix = {int(i): t for i, t in (beats.get("text") or {}).items()}
        self.face = beats.get("face", [0.5, 0.3])

    # ------------------------------------------------ helpers
    def S(self, op, why, **args):
        if op == "add_camera_move":
            args["reason"] = why
        self.steps.append({"op": op, "args": args, "why": why})

    def id(self):
        self.n += 1
        return f"wp{self.n:03d}"

    def T(self, i):
        return self.w[i]["start"]

    def say(self, i):
        return self.fix.get(i, self.w[i]["text"].strip())

    def words(self, a, b):
        return [x for x in (self.say(i) for i in range(a, b + 1)) if x]

    @staticmethod
    def text_el(eid, text, font, size, track, color, base, x, start, end, why, *, enter, exit=NONE, keys=None, z=4,
                shadow=None, morph=None, lh=1.2):
        sp = {"text": text, "font": font[0], "weight": font[1], "size": round(size / W, 5), "tracking": track,
              "color": color}
        if font[2]:
            sp["italic"] = True
        if shadow:
            sp["shadow"] = shadow
        if morph:
            sp["morph"] = morph
        # trailing letter-spacing pushes the ink left of centre: move it back
        e = {"id": eid, "type": "text", "start": round(start, 3), "end": round(end, 3), "reason": why, "z": z,
             "layer": "foreground", "x": round(x + track * size / 2 / W, 5),
             "y": round(base - _mid_to_base(font) * size / H, 5),
             "props": {"spans": [sp], "align": "center", "line_height": lh}, "enter": enter, "exit": exit}
        if keys:
            e["keyframes"] = keys
        return e

    # ------------------------------------------------ opening
    def flash(self):
        box = dict(type="shape", start=FLASH[0], end=FLASH[1], layer="overlay", x=0.5, y=0.5, width=1.02, height=1.02,
                   props={"kind": "rect"}, enter=NONE, exit=NONE)
        self.S("add_graphic", "opening hook: 4-frame negative flash (greys out first)", element={
            **box, "id": self.id(), "z": 90, "style": {"fill": "#808080", "blend": "saturation"},
            "reason": "opening flash: colour out"})
        self.S("add_graphic", "opening hook: 4-frame negative flash", element={
            **box, "id": self.id(), "z": 91, "style": {"fill": "#FFFFFF", "blend": "difference"},
            "reason": "opening flash: negative"})

    # ------------------------------------------------ captions
    def groups(self, taken):
        """1-3 words per caption: small words lean on the next strong word, then the caption ends."""
        ital = set(self.b.get("italic") or [])
        forced = {a: b for a, b in (self.b.get("groups") or [])}
        out, i, n = [], 0, len(self.w)
        while i < n:
            if i in taken or not self.say(i):
                i += 1
                continue
            if i in forced:
                out.append((i, forced[i]))
                i = forced[i] + 1
                continue
            j = i
            while i not in ital:
                txt = " ".join(self.words(i, j))
                strong = re.sub(r"[^\w']", "", self.say(j).lower()) not in FUNCTION
                long_enough = self.w[j]["end"] - self.T(i) >= 0.24
                if re.search(r"[.,!?;:]$", self.say(j)) or j - i >= 2 or (strong and long_enough):
                    break
                nx = j + 1
                if nx >= n or nx in taken or nx in ital or nx in forced or self.T(nx) - self.w[j]["end"] > 0.28 \
                        or len(txt) + 1 + len(self.say(nx)) > 15:
                    break
                j = nx
            out.append((i, j))
            i = j + 1
        return out

    def captions(self, groups, page_spans):
        ital, taps = set(self.b.get("italic") or []), []
        for g, (a, b) in enumerate(groups):
            t0 = max(0.0, self.T(a) - LEAD)
            t1 = self.T(groups[g + 1][0]) - LEAD if g + 1 < len(groups) else self.end
            for s, e in page_spans:                          # cut by the page that wipes over it
                if t0 < s < t1:
                    t1 = s + WIPE
                if s <= t0 < e:
                    t0 = e - 0.06
            if self.b.get("opening_flash", True):            # never inside the negative (white type would turn black)
                t0 = max(t0, FLASH[1])
            t1 = min([t1, self.end] + [c for c in self.b.get("cuts") or [] if self.w[b]["end"] <= c + 0.05 and c > t0])
            if t1 - t0 < 0.09:
                continue
            txt = re.sub(r"[,;:]$", "", " ".join(self.words(a, b)))
            if a in ital:
                size = next(s for n, s in ITALIC_TIERS if len(txt) <= n) * W
                size = min(size, size * 0.84 * W / width(txt, ITA_F, size))
                el = self.text_el(self.id(), txt, ITA_F, size, 0, "#FFFFFF", CAP_BASE, 0.5, t0, t1,
                                  f"emphasis word '{txt}'", enter=mv("blur", 0.17, "out_quad", 22), shadow=SHADOW,
                                  keys=[{"t": 0, "scale": 1.4}, {"t": 0.19, "scale": 1.0, "easing": "out_cubic"}])
            else:
                size = next(s for n, s in CAP_TIERS if len(txt) <= n) * W
                size = min(size, size * 0.84 * W / width(txt, CAP_F, size))
                el = self.text_el(self.id(), txt, CAP_F, size, 0, "#FFFFFF", CAP_BASE, 0.5, t0, t1,
                                  f"caption '{txt}' ({CYCLE[self.k % 6]})", enter=ENTER[CYCLE[self.k % 6]], shadow=SHADOW)
            self.k += 1
            self.S("add_graphic", el["reason"], element=el)
            taps.append(t0 + LEAD)
        return taps

    # ------------------------------------------------ pages
    def page_times(self, p):
        idx = [i for r in ([p["label"]] if p.get("label") else []) + p["lines"] + ([p["below"]] if p.get("below") else [])
               for i in range(r[0], r[1] + 1)]
        a, b = min(idx), max(idx)
        s = max(0.0, self.T(a) - 0.06)
        nxt = self.T(b + 1) if b + 1 < len(self.w) else self.end
        e = min(self.end, max(self.w[b]["end"] + p.get("hold", 0.2), s + 0.9), max(nxt + 0.02, self.w[b]["end"]))
        if p.get("until"):
            e = min(self.end, max(float(p["until"]), self.w[b]["end"]))
        return s, e, set(range(a, b + 1))

    def page(self, p, s, e):
        s, e = round(s, 3), round(min(e, self.end), 3)
        dur = round(e - s, 3)
        lines = [self.words(*r) for r in p["lines"]]
        for k, t in enumerate(p.get("line_text") or []):
            if t:
                lines[k] = [t]
        lines = [[re.sub(r"[,;:]$", "", x) if x.upper() != x else x for x in ln] for ln in lines]
        up = lambda x: x if re.search(r"^[A-Z]{2,}s\b", x) else x.upper().replace("'", "\u2019")      # SOPs stays SOPs
        lines = [[up(x) for x in ln] for ln in lines]
        joined = [" ".join(ln) for ln in lines]
        slam = len(lines) == 2 and bool(p.get("slam", len(lines[0]) >= 2 and len(lines[1]) == 1)) or \
            (len(lines) == 1 and bool(p.get("label")) and p.get("slam", len(lines[0]) == 1))
        fit = lambda t, cap, tr: min(cap, FIT_W * W / width(t, PAGE_F, 1.0, tr))
        if slam:
            sizes = [fit(t, LEAD_PX, -0.03) for t in joined[:-1]] + [fit(joined[-1], SLAM_PX, -0.04)]
            tracks = [-0.03] * (len(lines) - 1) + [-0.04]
        else:
            z = min(fit(t, STACK_PX if len(lines) > 1 else SLAM_PX, -0.04) for t in joined)
            sizes, tracks = [z] * len(lines), [-0.04] * len(lines)
        cap = 0.727
        total = sum(x * cap for x in sizes) + GAP_LINE * (len(sizes) - 1) + \
            (LABEL_PX * cap + GAP_LABEL) * (bool(p.get("label")) + bool(p.get("below")))
        y = PAGE_MID * H - total / 2
        kids = []

        def label(r, top):
            t = " ".join(self.words(*r)).upper().replace("'", "\u2019")
            t = re.sub(r"[.,;:]$", "", t)
            px = min(LABEL_PX, 0.84 * W / width(t, LABEL_F, 1.0, LABEL_TRACK))
            t0 = max(0.07, self.T(r[0]) - LEAD - s)
            kids.append(self.text_el(self.id(), t, LABEL_F, px, LABEL_TRACK, GREY, (top + px * cap) / H, 0.5, t0, dur,
                                     f"page label '{t}'", enter=mv("fade", 0.26, "out_quad"),
                                     morph={"tracking": [LABEL_TRACK_IN, LABEL_TRACK], "duration": 0.36,
                                            "easing": "out_cubic"}))

        if p.get("label"):
            label(p["label"], y)
            y += LABEL_PX * cap + GAP_LABEL
        for k, (ln, px, tr) in enumerate(zip(lines, sizes, tracks)):
            base = (y + px * cap) / H
            space = width(" ", PAGE_F, px) + 2 * tr * px
            ws = [width(t, PAGE_F, px, tr) for t in ln]
            x = W / 2 - (sum(ws) + space * (len(ws) - 1)) / 2
            r = p["lines"][k]
            for j, (t, wd) in enumerate(zip(ln, ws)):
                wi = min(r[0] + j, r[1])
                t0 = max(0.08, self.T(wi) - LEAD - 0.012 - s)
                is_slam = slam and k == len(lines) - 1
                kw = dict(enter=mv("blur", 0.13, "out_quad", 22),
                          keys=[{"t": 0, "scale": 1.45},
                                {"t": 0.18, "scale": 1.0, "easing": "bezier(0.3,1.12,0.6,1)"}], z=13, lh=1.2) if is_slam \
                    else dict(enter=mv("reveal_up", 0.21, "out_cubic", 9), z=12, lh=1.08)
                kids.append(self.text_el(self.id(), t, PAGE_F, px, tr, INK, base, (x + wd / 2) / W, t0, dur,
                                         f"page {'payoff' if is_slam else 'line'} '{t}'", **kw))
                x += wd + space
            y += px * cap + GAP_LINE
        if p.get("below"):
            label(p["below"], y - GAP_LINE + GAP_LABEL)
        ypage = 0.5 - FEATHER / 2 / H
        kids_group = {"id": self.id(), "type": "group", "start": 0, "end": round(dur, 3), "z": 2, "x": 0.5, "y": PAGE_MID,
                      "anchor": [0.5, PAGE_MID], "width": 1, "height": 1, "enter": NONE, "exit": NONE,
                      "reason": "page type: slow push-in", "children": kids,
                      "keyframes": [{"t": 0, "scale": 1.0},
                                    {"t": round(dur, 3), "scale": round(1 + DRIFT * dur, 4), "easing": "linear"}]}
        sheet = {"id": self.id(), "type": "media", "start": 0, "end": round(dur, 3), "z": 1, "x": 0.5, "y": ypage,
                 "width": 1, "height": round((H + FEATHER) / H, 5),
                 "props": {"src": str(PAGE_PNG), "kind": "image", "radius": 0, "fit": "fill"},
                 "style": {"shadow": {"y": 0, "blur": 0, "color": "rgba(0,0,0,0)"}}, "enter": NONE, "exit": NONE,
                 "reason": "white page wipes up",
                 "keyframes": [{"t": 0, "y": ypage + 1.0}, {"t": WIPE, "y": ypage, "easing": "out_cubic"}]}
        last = e >= self.end - 0.02
        page = {"id": self.id(), "type": "group", "start": round(s, 3), "end": round(e, 3), "layer": "foreground", "z": 40,
                "x": 0.5, "y": PAGE_MID, "anchor": [0.5, PAGE_MID], "width": 1, "height": 1,
                "reason": f"page: {' / '.join(joined)}", "children": [sheet, kids_group], "enter": NONE,
                "exit": NONE if last else mv("fade", PAGE_OUT, "linear", 12)}
        if not last:
            page["keyframes"] = [{"t": 0, "scale": 1.0}, {"t": round(dur - PAGE_OUT, 3), "scale": 1.0},
                                 {"t": round(dur, 3), "scale": 1.11, "easing": "in_quad"}]
        self.S("add_graphic", page["reason"], element=page)

    # ------------------------------------------------ camera
    def punches(self, groups, spans):
        p = self.b.get("punches", "auto")
        if p == "auto":
            p, scale, last = [], 1.0, 0.0
            for a, _ in groups:
                t = self.T(a) - 0.04
                after_page = any(e - 0.15 <= t <= e + 0.4 for _, e in spans)
                sentence = a > 0 and re.search(r"[.!?,]$", self.w[a - 1]["text"].strip())
                if t - last > (2.0 if sentence or after_page else 3.4):
                    scale, last = (self.b.get("punch", 1.22) if scale == 1.0 else 1.0), t
                    p.append([a, scale])
        if not p:
            return
        first = 1.0
        if isinstance(p[0][0], float) and p[0][0] <= 0:              # [0.0, 1.12]: framing the video starts on
            first, p = p[0][1], p[1:]
        keys = [{"t": 0.0, "scale": first, "anchor": self.face, "easing": "hold"}]
        for a, sc in p:
            keys.append({"t": round(a if isinstance(a, float) else max(0.04, self.T(a) - 0.04), 3), "scale": sc, "anchor": self.face, "easing": "hold"})
        keys.append({"t": round(self.end, 3), "scale": keys[-1]["scale"], "anchor": self.face, "easing": "hold"})
        self.S("add_camera_move", "White Page: hard punch-in / pull-out cuts on new phrases (no smooth zooms)",
               kind="keyframes", start=0.0, end=self.end, keys=keys)

    # ------------------------------------------------ all
    def build(self):
        pages = [(p, *self.page_times(p)) for p in self.b.get("pages") or []]
        taken = set().union(*[t for *_, t in pages]) if pages else set()
        spans = [(s, e) for _, s, e, _ in pages]
        gs = self.groups(taken)
        self.punches(gs, spans)
        if self.b.get("opening_flash", True):
            self.flash()
        taps = self.captions(gs, spans)
        for p, s, e, _ in pages:
            self.page(p, s, e)
        if self.sound:
            last = -1.0
            for k, t in enumerate(taps):
                c = sound_rules.pick("running_caption_word", k)
                if c and t - last >= 0.07:
                    self.S("add_sfx", "caption tap (owner rule)", path=c.path, at=round(max(0, t - c.peak_at), 3),
                           gain_db=c.gain_db, tag="tick")
                    last = t
            for k, (s, _) in enumerate(spans):               # both Page 2 whooshes in turn (owner, 2026-12-27)
                c = sound_rules.pick("hero_word", k % 2) or sound_rules.pick("ui_enter", 0)
                if c:
                    self.S("add_sfx", "page swish (owner rule)", path=c.path, at=round(max(0, s + 0.07 - c.peak_at), 3),
                           gain_db=c.gain_db, tag="whoosh")
        return {"name": "White Page", "steps": self.steps}


def spoken_words(project, tl):
    """Timeline words with their spoken punctuation back (caption items drop it, but sentence ends end a caption)."""
    words = [w.model_dump() for it in tl.captions.items for w in it.words]
    said = []
    for f in sorted((Path(project.root) / "transcripts").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        said += [w["text"].strip() for g in d.get("segments", []) for w in g.get("words", [])]
    key = lambda x: re.sub(r"[^\w]", "", x.lower())
    k = 0
    for w in words:
        for j in range(k, min(k + 25, len(said))):
            if key(said[j]) == key(w["text"]):
                tail = re.search(r"[.,!?;:]$", said[j])
                if tail and not re.search(r"[.,!?;:]$", w["text"].strip()):
                    w["text"] = w["text"].strip() + tail.group()
                k = j + 1
                break
    return words


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("beats", nargs="?")
    ap.add_argument("--words", action="store_true", help="print the word indices and stop")
    ap.add_argument("--no-sound", action="store_true")
    a = ap.parse_args()
    from p1m.project import Project
    from p1m.timeline.store import TimelineStore
    proj = Project.open(a.project)
    tl = TimelineStore(proj).load()
    words = spoken_words(proj, tl)
    if a.words:
        print(" ".join(f"{i}:{w['text'].strip()}@{w['start']:.2f}" for i, w in enumerate(words)))
        return
    beats = json.loads(Path(a.beats).read_text(encoding="utf-8")) if a.beats else {}
    plan = Plan(words, tl.duration, beats, fps=tl.output.fps, sound=not a.no_sound).build()
    out = ENGINE_ROOT / "projects" / a.project / "plan.json"
    out.write_text(json.dumps(plan, indent=1), encoding="utf-8")
    print(out, len(plan["steps"]), "steps")


if __name__ == "__main__":
    main()
