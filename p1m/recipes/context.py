"""Recipe context: what a style generator needs to know about a project, read from the engine's own data.

- words: every spoken word in TIMELINE time (from the caption track, so retake/pacing cuts are already applied)
- head(t): the speaker's head in OUTPUT-normalised coordinates at zoom 1 (from the analysis subject track,
  mapped through the clip's source time and reframe), so hero words and camera anchors land on the head for any
  source aspect (9:16 phone or 16:9 camera reframed to 9:16)
- cuts: timeline times of clip boundaries (jump cuts) - where transitions and page cutaways go
- steps: the batch plan being built (`S()` appends ops in the format `p1m timeline batch` applies)

A context never edits the timeline; `p1m recipe` turns its steps into one new timeline version."""
from __future__ import annotations

from functools import lru_cache

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from ..project import Project
from ..render.camera import affine_for
from ..timeline.schema import Timeline

ROWS, COLS = 320, 180              # size of Ctx.outline pictures
FALLBACK_HEAD = {"x": 0.5, "top": 0.27, "face_y": 0.36, "face_r": 0.07}


@dataclass
class Head:
    x: float          # head centre x
    top: float        # top of the head (person box top)
    face_y: float     # face centre y
    face_r: float     # face radius (fraction of output width)
    tracked: bool     # False = fallback position (no subject track for this time)


@dataclass
class Ctx:
    project: Project
    tl: Timeline
    words: list[dict]                       # {"i", "text", "start", "end"} in timeline seconds
    end: float
    width: int
    height: int
    cuts: list[float]
    steps: list[dict] = field(default_factory=list)
    taps: list[tuple[float, float]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)       # what a selection could not do here (shown to the user)
    caption_options: dict | None = None     # selection.caption_options for the 'custom' caption preset
    n_el: int = 0
    n_move: int = 0
    n_hero_sfx: int = 0                  # rotation of the hero-word sound (sound_rules "hero_word")
    # Face Tracking effect: {"at": (x, y), "smoothing": s, "paths": {source: smoothed path},
    # "zoom": {clip id: base zoom}} - head() then answers where the head is AFTER the lock
    face_lock: dict | None = None
    _tracks: dict[str, Any] = field(default_factory=dict)
    _src_dims: dict[str, tuple[int, int]] = field(default_factory=dict)
    _head_cache: dict[float, Head] = field(default_factory=dict)
    _outlines: dict[str, dict] | None = None          # source -> {still number: person mask} (masking/outline.py)

    # ------------------------------------------------------------------ plan building
    def S(self, op: str, why: str, **args) -> dict:
        if op == "add_camera_move":
            args.setdefault("reason", why)
        step = {"op": op, "args": args, "why": why}
        self.steps.append(step)
        return step

    def next_id(self, prefix: str = "rc") -> str:
        self.n_el += 1
        return f"{prefix}{self.n_el:03d}"

    @property
    def aspect(self) -> float:
        return self.width / self.height

    def T(self, i: int) -> float:
        return self.words[i]["start"]

    def E(self, i: int) -> float:
        return self.words[i]["end"]

    # ------------------------------------------------------------------ subject / head position
    def _clip_at(self, t: float):
        starts = self.tl.clip_starts()
        for c, s in zip(self.tl.clips, starts):
            if s <= t < s + c.duration:
                return c, s
        return (self.tl.clips[-1], starts[-1]) if self.tl.clips else (None, 0.0)

    def _track(self, source: str):
        if source not in self._tracks:
            rep = self.project.dir("analysis") / f"{source}.report.json"
            tr = None
            if rep.exists():
                tr = (json.loads(rep.read_text(encoding="utf-8")) or {}).get("track")
            override = self.project.root / "subject_track.json"      # optional hand-made track (e.g. a crowd shot)
            if override.exists():
                ov = json.loads(override.read_text(encoding="utf-8"))
                tr = ov.get(source, tr) if isinstance(ov, dict) and "samples" not in ov else ov
            self._tracks[source] = tr
        return self._tracks[source]

    def _dims(self, source: str) -> tuple[int, int]:
        if source not in self._src_dims:
            info = (self.project.meta.get("sources", {}).get(source, {}) or {}).get("probe", {}).get("video", {})
            self._src_dims[source] = (int(info.get("width") or self.width), int(info.get("height") or self.height))
        return self._src_dims[source]

    def _mapping(self, c, src_t: float):
        """(to_out, scale): source point (fractions) -> output point (fractions) at zoom 1, after the face lock."""
        sw, sh = self._dims(c.source)
        lp, fl = None, self.face_lock
        if fl and c.source in fl["paths"]:
            from ..analysis.facelock import lock_at
            lp = lock_at(fl["paths"][c.source], src_t)
        if lp is not None:              # the lock holds the nose on `at`, zoomed by the clip's base zoom
            k = fl["zoom"].get(c.id, 1.0) * max(self.width / sw, self.height / sh)
            return (lambda x, y: (fl["at"][0] + (x - lp[0]) * sw * k / self.width,
                                  fl["at"][1] + (y - lp[1]) * sh * k / self.height)), k
        m = affine_for(sw, sh, self.width, self.height, tuple(c.reframe.focus), 1.0, (0.5, 0.5), c.reframe.mode)
        return (lambda x, y: ((m[0, 0] * x * sw + m[0, 2]) / self.width, (m[1, 1] * y * sh + m[1, 2]) / self.height)), m[0, 0]

    def outline(self, a: float, b: float):
        """Everything the person covers at some moment between timeline times a and b: a bool picture of the OUTPUT
        frame, ROWS x COLS, at zoom 1. None when there is no graphics card, footage or track to read it from."""
        from ..masking import outline as ol
        if self._outlines is None:
            self._outlines = {}
            need: dict[str, list[float]] = {}
            for c, s in zip(self.tl.clips, self.tl.clip_starts()):
                n = int(c.duration * ol.FPS * 2) + 2
                need.setdefault(c.source, []).extend(c.src_at(c.duration * i / (n - 1)) for i in range(n))
            for sid, ts in need.items():
                src, tr = self.tl.sources.get(sid), self._track(sid)
                p = Path(src.proxy or src.path) if src and tr else None
                p = p if p is None or p.is_absolute() else self.project.root / p
                if p is None or not p.exists():
                    continue
                try:
                    self._outlines[sid] = ol.outlines(p, ts, tr, self.project.dir("masks") / sid / "outline")
                except Exception as e:  # noqa: BLE001 - the tracker's estimate still works
                    self.notes.append(f"The person's outline couldn't be read ({type(e).__name__}: {e}); "
                                      "the captions were placed by the face tracker.")
        got, seen = None, set()
        xs, ys = (np.arange(COLS) + 0.5) / COLS, (np.arange(ROWS) + 0.5) / ROWS
        for i in range(int((b - a) * ol.FPS * 2) + 2):
            t = min(a + i / ol.FPS / 2, b)
            c, s = self._clip_at(t)
            if c is None:
                continue
            src_t = c.src_at(max(0.0, t - s))
            k = max(0, round(src_t * ol.FPS))
            m = self._outlines.get(c.source, {}).get(k)
            if m is None or (c.id, k) in seen:
                continue
            seen.add((c.id, k))
            to_out, _ = self._mapping(c, src_t)
            (x0, y0), (x1, y1) = to_out(0.0, 0.0), to_out(1.0, 1.0)
            ix = np.floor((xs - x0) / (x1 - x0) * m.shape[1]).astype(int)
            iy = np.floor((ys - y0) / (y1 - y0) * m.shape[0]).astype(int)
            pic = m[np.clip(iy, 0, m.shape[0] - 1)][:, np.clip(ix, 0, m.shape[1] - 1)].copy()
            pic[:, (ix < 0) | (ix >= m.shape[1])] = False
            pic[(iy < 0) | (iy >= m.shape[0])] = False
            got = pic if got is None else got | pic
        return got

    def head(self, t: float) -> Head:
        key = round(t, 2)
        if key in self._head_cache:
            return self._head_cache[key]
        from ..analysis.tracking import subject_at
        c, s = self._clip_at(t)
        h = None
        if c is not None:
            tr = self._track(c.source)
            sub = subject_at(tr, c.src_at(max(0.0, t - s))) if tr else None
            if sub and sub.get("person"):
                to_out, kx = self._mapping(c, c.src_at(max(0.0, t - s)))
                sw, _ = self._dims(c.source)
                b = sub["person"]
                f = sub.get("face")
                fx, fy = to_out(f["x"], f["y"]) if f else to_out((b[0] + b[2]) / 2, b[1] + (b[3] - b[1]) * 0.12)
                _, top = to_out(0, b[1])
                fr = (f["r"] * sw * kx / self.width) if f else 0.07
                h = Head(float(np.clip(fx, 0, 1)), float(np.clip(top, 0, 1)), float(np.clip(fy, 0, 1)),
                         float(fr), True)
        if h is None:
            h = Head(FALLBACK_HEAD["x"], FALLBACK_HEAD["top"], FALLBACK_HEAD["face_y"], FALLBACK_HEAD["face_r"], False)
        self._head_cache[key] = h
        return h

    def enable_face_lock(self, at=(0.5, 0.44), smoothing: float = 0.4) -> bool:
        """Plan every layout on where the head is AFTER the face lock (Face Tracking effect). Computes (or reads the
        cached) nose path per source and each clip's base zoom exactly as the render does. False if no source
        could be tracked (the effect is then skipped)."""
        from ..analysis.facelock import load_or_compute, lock_at, smoothed
        from ..render.camera import lock_zoom_needed
        from ..render.pipeline import make_resolver
        resolve = make_resolver(self.project.root)
        paths, zoom = {}, {}
        for sid in sorted({c.source for c in self.tl.clips}):
            src = self.tl.sources[sid]
            media = resolve(src, True)
            if not Path(media).exists():
                media = resolve(src, False)
            try:
                paths[sid] = smoothed(load_or_compute(self.project.dir("analysis"), sid, media), smoothing)
            except Exception as e:                       # no face found / no detector: skip that source
                self.notes.append(f"Face tracking: couldn't track the face in {sid} ({e}).")
        for c in self.tl.clips:
            if c.source not in paths:
                continue
            sw, sh = self._dims(c.source)
            n = max(2, int(c.duration * 10))
            pts = [lock_at(paths[c.source], c.src_at(c.duration * k / (n - 1))) for k in range(n)]
            pts = [(p[0], p[1]) for p in pts if p is not None]
            if pts:
                zoom[c.id] = min(4.0, max(1.0, lock_zoom_needed(sw, sh, self.width, self.height, pts, at,
                                                                None, c.reframe.mode) * 1.003))
        if not paths:
            return False
        self.face_lock = {"at": tuple(at), "smoothing": smoothing, "paths": paths, "zoom": zoom}
        self._head_cache.clear()
        return True

    def head_mean(self, a: float, b: float, n: int = 6) -> Head:
        hs = [self.head(a + (b - a) * k / max(1, n - 1)) for k in range(n)]
        return Head(float(np.mean([h.x for h in hs])), float(np.mean([h.top for h in hs])),
                    float(np.mean([h.face_y for h in hs])), float(np.mean([h.face_r for h in hs])),
                    any(h.tracked for h in hs))

    def luma(self, t: float, x: float, y: float, w: float = 0.6, h: float = 0.08) -> float | None:
        """Brightness (0..1, 70th-percentile luma) of the picture around output point (x, y) at timeline time t, read from the source
        proxy (zoom 1). None when no picture can be read (e.g. synthetic tests)."""
        c, s = self._clip_at(t)
        src = self.tl.sources.get(c.source) if c is not None else None
        path = (src.proxy or src.path) if src else None
        if not path:
            return None
        p = Path(path) if Path(path).is_absolute() else self.project.root / path
        if not p.exists():
            return None
        W4, H4 = self.width // 4, self.height // 4
        img = _gray_frame(str(p), round(c.src_at(max(0.0, t - s)), 3), W4, H4)
        if img is None:
            return None
        x0, x1 = int(max(0, (x - w / 2)) * W4), int(min(1, (x + w / 2)) * W4)
        y0, y1 = int(max(0, (y - h / 2)) * H4), int(min(1, (y + h / 2)) * H4)
        # 70th percentile, not the mean: a dark tree or head inside the box must not hide a bright wall
        return float(np.percentile(img[y0:y1, x0:x1], 70) / 255) if x1 > x0 and y1 > y0 else None

    def has_subject_track(self) -> bool:
        return any(self._track(c.source) for c in self.tl.clips)


@lru_cache(maxsize=64)
def _gray_frame(path: str, at: float, w: int, h: int):
    """One small grey picture of a clip (cached: several words are often checked against the same frame)."""
    import subprocess
    try:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{at:.3f}", "-i", path, "-frames:v", "1", "-vf",
                              f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"], capture_output=True, timeout=30).stdout
    except Exception:  # noqa: BLE001 - brightness is a hint, never required
        return None
    return np.frombuffer(raw[:w * h], np.uint8).reshape(h, w) if len(raw) >= w * h else None


def _spoken_stops(proj: Project, tl: Timeline) -> list[float]:
    """Start times of the words that end a sentence or clause. The caption track drops full stops and commas, so
    without this a line can join two sentences ("he did He")."""
    from ..captions.build import words_on_timeline
    trs = {}
    for sid in {c.source for c in tl.clips}:
        p = proj.dir("transcripts") / f"{sid}.json"
        if p.exists():
            trs[sid] = json.loads(p.read_text(encoding="utf-8"))
    return [w["start"] for w in words_on_timeline(tl, trs) if re.search(r"[.,!?;:][\"'\u201d\u2019)]*$", w["text"])]


def load_ctx(project: str | Path | Project, version: int | None = None) -> Ctx:
    from ..timeline.store import TimelineStore
    proj = project if isinstance(project, Project) else Project.open(project)
    tl = TimelineStore(proj).load(version)
    words = []
    for it in tl.captions.items:
        for w in it.words:
            words.append({"i": len(words), "text": w.text, "start": round(w.start, 3), "end": round(w.end, 3)})
    words.sort(key=lambda w: w["start"])
    stops = _spoken_stops(proj, tl)
    for i, w in enumerate(words):
        w["i"] = i
        if any(abs(w["start"] - s) < 0.03 for s in stops):
            w["stop"] = True
    starts = tl.clip_starts()
    return Ctx(project=proj, tl=tl, words=words, end=round(tl.duration, 3), width=tl.output.width,
               height=tl.output.height, cuts=[round(s, 3) for s in starts[1:]])
