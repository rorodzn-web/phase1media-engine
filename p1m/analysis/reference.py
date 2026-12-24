"""Reference-reel analysis (integration plan P5): `p1m analyze-ref <video>` -> style.json + findings.md.

Automates the manual method used for the owner's 11 reference reels (premium-reel/references/videos/V<id>.md):
cuts and rhythm, timestamped contact sheets, OCR'd on-screen text events (time, box, size), measured text
colours with gradient endpoints, placement relative to the face, caption timing against the spoken words, and
a transient / SFX-candidate map. Everything is MEASURED from pixels and audio; nothing is inferred except where
the output says so (fonts are never guessed here - match them by eye in findings, marked inferred).

OCR: RapidOCR (PP-OCR models, Apache-2.0, bundled in the pip wheel; CPU). Reference videos stay local / in the
job sandbox; they are never uploaded."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from ..util import P1MError, ffmpeg_base, require_tool, run, write_json

_OCR = None


def _ocr(own_threads: int | None = None):
    """The text reader. `own_threads`: a separate one that uses this many threads (for reading frames side by side)."""
    global _OCR
    if _OCR is None or own_threads:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError as e:  # pragma: no cover
            raise P1MError("RapidOCR is not installed: pip install rapidocr_onnxruntime --no-deps "
                           "pyclipper Shapely six tqdm PyYAML (keep opencv-python-headless)") from e
        if own_threads:
            return RapidOCR(intra_op_num_threads=own_threads, inter_op_num_threads=1)
        _OCR = RapidOCR()
    return _OCR


def norm_text(s: str) -> str:
    return re.sub(r"[^a-z0-9$%]", "", s.lower())


def _probe(path: Path) -> dict:
    out = subprocess.run([require_tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate:format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True).stdout
    j = json.loads(out)
    st = j["streams"][0]
    num, den = (int(x) for x in st["r_frame_rate"].split("/"))
    return {"width": st["width"], "height": st["height"], "fps": round(num / den, 3),
            "duration": float(j["format"]["duration"])}


def extract_frames(path: Path, out: Path, fps: float, width: int = 720) -> list[tuple[float, Path]]:
    out.mkdir(parents=True, exist_ok=True)
    run(ffmpeg_base() + ["-i", str(path), "-vf", f"fps={fps},scale={width}:-2", "-q:v", "2", str(out / "%04d.jpg")])
    files = sorted(out.glob("*.jpg"))
    return [((int(f.stem) - 1) / fps, f) for f in files]


def contact_sheets(frames: list[tuple[float, Path]], out: Path, cols: int = 8, rows: int = 4, thumb_w: int = 180):
    """Timestamped sheets (drawn with OpenCV - no font files needed)."""
    out.mkdir(parents=True, exist_ok=True)
    per = cols * rows
    sheets = []
    for k in range(0, len(frames), per):
        tiles = []
        for t, f in frames[k:k + per]:
            im = cv2.imread(str(f))
            im = cv2.resize(im, (thumb_w, int(im.shape[0] * thumb_w / im.shape[1])))
            cv2.rectangle(im, (0, 0), (64, 18), (0, 0, 0), -1)
            cv2.putText(im, f"{t:5.2f}s", (2, 13), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 255, 255), 1, cv2.LINE_AA)
            tiles.append(im)
        while len(tiles) < per:
            tiles.append(np.zeros_like(tiles[0]))
        grid = np.vstack([np.hstack(tiles[r * cols:(r + 1) * cols]) for r in range(rows)])
        p = out / f"sheet_{k // per + 1:02d}.jpg"
        cv2.imwrite(str(p), grid, [cv2.IMWRITE_JPEG_QUALITY, 88])
        sheets.append(p)
    return sheets


# ------------------------------------------------------------------ text events
def ocr_frames(frames: list[tuple[float, Path]], min_conf: float = 0.6, log=print, workers: int = 1) -> list[dict]:
    """`workers` > 1 reads that many frames at the same time, one thread each: the same result, sooner."""
    if workers > 1:
        local = threading.local()

        def read(item):
            if not hasattr(local, "ocr"):
                local.ocr = _ocr(own_threads=1)
            im = cv2.imread(str(item[1]))
            return im.shape[:2], local.ocr(im)[0]

        with ThreadPoolExecutor(workers) as pool:
            results = list(pool.map(read, frames))
    else:
        ocr = _ocr()
        results = ((im.shape[:2], ocr(im)[0]) for im in (cv2.imread(str(f)) for _, f in frames))
    dets = []
    for i, ((t, f), ((h, w), res)) in enumerate(zip(frames, results)):
        for box, txt, conf in res or []:
            if float(conf) < min_conf or not norm_text(txt):
                continue
            xs, ys = [p[0] for p in box], [p[1] for p in box]
            dets.append({"t": round(t, 3), "frame": str(f), "text": txt.strip(), "conf": round(float(conf), 3),
                         "box": [min(xs) / w, min(ys) / h, (max(xs) - min(xs)) / w, (max(ys) - min(ys)) / h]})
        if log and i % 20 == 0:
            log(f"  [ocr] {i + 1}/{len(frames)} frames")
    return dets


def _iou(a, b) -> float:
    ax1, ay1, bx1, by1 = a[0] + a[2], a[1] + a[3], b[0] + b[2], b[1] + b[3]
    iw, ih = max(0.0, min(ax1, bx1) - max(a[0], b[0])), max(0.0, min(ay1, by1) - max(a[1], b[1]))
    inter = iw * ih
    u = a[2] * a[3] + b[2] * b[3] - inter
    return inter / u if u > 0 else 0.0


def _same_element(a, b) -> bool:
    """Same on-screen element, possibly moving: horizontal overlap >= half the narrower box and vertical offset
    within 1.5 text heights (thin text boxes lose IoU on a small bounce)."""
    ox = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    return ox >= 0.5 * min(a[2], b[2]) and abs((a[1] + a[3] / 2) - (b[1] + b[3] / 2)) <= 1.5 * max(a[3], b[3])


def _similar(a: str, b: str) -> bool:
    if a == b:
        return True
    if min(len(a), len(b)) >= 3 and (a in b or b in a):
        return True   # OCR catching a word mid-reveal / mid-exit
    if abs(len(a) - len(b)) <= 1 and len(a) >= 4:
        return sum(x != y for x, y in zip(a, b)) <= 1
    return False


def text_events(dets: list[dict], step: float, max_gap: int = 2) -> list[dict]:
    """Link per-frame detections into events: same (fuzzy) text at an overlapping position."""
    open_ev: list[dict] = []
    done: list[dict] = []
    for t in sorted({d["t"] for d in dets}):
        now = [d for d in dets if d["t"] == t]
        # close events that went unseen for more than max_gap steps BEFORE matching (a word that comes back
        # after a gap is a new event)
        still = []
        for ev in open_ev:
            (still if t - ev["last"] <= max_gap * step + 1e-6 else done).append(ev)
        open_ev = still
        used = set()
        for ev in open_ev:
            best = None
            for k, d in enumerate(now):
                if k in used:
                    continue
                if _similar(norm_text(d["text"]), ev["key"]) and _same_element(d["box"], ev["dets"][-1]["box"]):
                    best = k
                    break
            if best is not None:
                used.add(best)
                ev["dets"].append(now[best])
                ev["last"] = t
        for k, d in enumerate(now):
            if k not in used:
                open_ev.append({"key": norm_text(d["text"]), "dets": [d], "first": t, "last": t})
        still = []
        for ev in open_ev:
            (still if t - ev["last"] <= max_gap * step + 1e-6 else done).append(ev)
        open_ev = still
    done += open_ev
    out = []
    for ev in done:
        ds = ev["dets"]
        txt = Counter(d["text"] for d in ds).most_common(1)[0][0]
        best = max(ds, key=lambda d: (len(norm_text(d["text"])), d["conf"]))
        box = np.median(np.array([d["box"] for d in ds]), axis=0).tolist()
        out.append({"text": best["text"] if len(norm_text(best["text"])) >= len(norm_text(txt)) else txt,
                    "start": ev["first"], "end": round(ev["last"] + step, 3), "frames": len(ds),
                    "box": [round(v, 4) for v in box], "height_frac": round(box[3], 4),
                    "mid_frame": ds[len(ds) // 2]["frame"], "conf": round(float(np.mean([d["conf"] for d in ds])), 3),
                    "samples": [(d["frame"], d["box"]) for d in ds]})
    return sorted(out, key=lambda e: (e["start"], e["box"][1]))


# ------------------------------------------------------------------ colour
def _hex(bgr) -> str:
    b, g, r = (int(round(float(v))) for v in bgr)
    return f"#{r:02X}{g:02X}{b:02X}"


def _lab(bgr) -> np.ndarray:
    px = np.uint8([[np.clip(bgr, 0, 255)]])
    return cv2.cvtColor(px, cv2.COLOR_BGR2LAB)[0, 0].astype(np.float32) * [100 / 255, 1, 1] - [0, 128, 128]


def delta_e(hex_a: str, hex_b: str) -> float:
    """CIE76 colour difference between two #RRGGBB colours (≈2.3 = just noticeable)."""
    def to_bgr(h):
        h = h.lstrip("#")
        return [int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16)]
    return float(np.linalg.norm(_lab(to_bgr(hex_a)) - _lab(to_bgr(hex_b))))


def text_colour(frame_path: str, box: list[float]) -> dict:
    """Fill colour (+ gradient endpoints) of the text inside `box`: pixels far from the surrounding background
    ring are text; the brightest-saturated cluster of those is the fill (shadows/outlines are darker)."""
    im = cv2.imread(frame_path)
    h, w = im.shape[:2]
    x, y, bw, bh = box
    x0, y0, x1, y1 = int(x * w), int(y * h), int((x + bw) * w), int((y + bh) * h)
    pad = max(3, int(bh * h * 0.25))
    X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), min(w, x1 + pad), min(h, y1 + pad)
    roi = im[y0:y1, x0:x1].reshape(-1, 3).astype(np.float32)
    ring_mask = np.ones((Y1 - Y0, X1 - X0), bool)
    ring_mask[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] = False
    ring = im[Y0:Y1, X0:X1][ring_mask].astype(np.float32)
    if len(roi) < 20 or len(ring) < 20:
        return {}
    bg = np.median(ring, axis=0)
    dist = np.linalg.norm(roi - bg, axis=1)
    thr = max(40.0, float(np.percentile(dist, 55)))
    txt_mask = dist > thr
    if txt_mask.sum() < 15:
        return {"background": _hex(bg)}
    pts = roi[txt_mask]
    # split fill from drop shadow / outline by LIGHTNESS only: clustering on full colour would cut a gradient word
    # in half (blue end vs cyan end) and report only one end as the fill
    light = cv2.cvtColor(pts.reshape(-1, 1, 3).astype(np.uint8), cv2.COLOR_BGR2LAB)[:, 0, 0].astype(np.float32)
    k = 2 if len(pts) > 40 else 1
    _, labels, _c = cv2.kmeans(light.reshape(-1, 1), k, None,
                               (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5), 3, cv2.KMEANS_PP_CENTERS)
    labels = labels.ravel()
    if k == 2 and abs(float(light[labels == 0].mean()) - float(light[labels == 1].mean())) < 25:
        labels[:] = 0                       # one lightness level: no shadow to separate
    centers = np.array([np.median(pts[labels == i], axis=0) if (labels == i).any() else np.zeros(3)
                        for i in range(k)], np.float32)
    # fill = cluster with the highest luminance*saturation score (drop shadows / outlines are dark)
    def score(c):
        hsv = cv2.cvtColor(np.uint8([[np.clip(c, 0, 255)]]), cv2.COLOR_BGR2HSV)[0, 0]
        return float(hsv[2]) * (0.5 + float(hsv[1]) / 255)
    fill_k = max(range(len(centers)), key=lambda i: score(centers[i]) * (labels == i).sum() ** 0.25)
    fill_pts = pts[labels == fill_k]
    coords = np.argwhere(txt_mask.reshape(y1 - y0, x1 - x0))[labels == fill_k]   # (row, col)
    res = {"fill": _hex(np.median(fill_pts, axis=0)), "background": _hex(bg),
           "text_pixel_frac": round(float(txt_mask.mean()), 3)}
    for axis, (name_a, name_b) in ((1, ("left", "right")), (0, ("top", "bottom"))):
        v = coords[:, axis]
        if len(v) < 30:
            continue
        lo, hi = np.percentile(v, 12), np.percentile(v, 88)
        ca, cb = np.median(fill_pts[v <= lo], axis=0), np.median(fill_pts[v >= hi], axis=0)
        de = float(np.linalg.norm(_lab(ca) - _lab(cb)))
        mid_sel = (v >= np.percentile(v, 42)) & (v <= np.percentile(v, 58))
        cm = np.median(fill_pts[mid_sel], axis=0) if mid_sel.any() else (ca + cb) / 2
        bend = float(np.linalg.norm(_lab(cm) - _lab((ca + cb) / 2)))
        if de > 8 or bend > 10:
            key = "gradient_" + ("lr" if axis == 1 else "tb")
            res[key] = [_hex(ca), _hex(cb), round(de, 1)]
            if bend > 10:                       # 3-stop gradient (e.g. yellow -> orange -> amber)
                res[key + "_mid"] = _hex(cm)
    return res


def _hex_to_bgr(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16)], np.float32)


def event_colour(ev: dict, n: int = 5) -> dict:
    """Colour measured on up to n frames spread through the event (skipping its first and last frame, which are
    usually mid-entrance / mid-exit), combined by per-channel median - a single frame can be blurred or partly
    animated. Gradients are kept when at least half of the frames show one."""
    smp = ev.get("samples") or [(ev["mid_frame"], ev["box"])]
    core = smp[1:-1] if len(smp) > 3 else smp
    idx = np.unique(np.linspace(0, len(core) - 1, min(n, len(core))).round().astype(int))
    meas = [m for m in (text_colour(core[i][0], core[i][1]) for i in idx) if m.get("fill")]
    if not meas:
        return {}
    med = lambda hs: _hex(np.median(np.stack([_hex_to_bgr(h) for h in hs]), axis=0))  # noqa: E731
    out = {"fill": med([m["fill"] for m in meas]), "background": med([m["background"] for m in meas]),
           "frames_measured": len(meas)}
    for key in ("gradient_lr", "gradient_tb"):
        gs = [m[key] for m in meas if key in m]
        if len(gs) * 2 >= len(meas):
            a, b = med([g[0] for g in gs]), med([g[1] for g in gs])
            out[key] = [a, b, round(delta_e(a, b), 1)]
            mids = [m[key + "_mid"] for m in meas if key + "_mid" in m]
            if len(mids) * 2 >= len(gs):
                out[key + "_mid"] = med(mids)
    return out


# ------------------------------------------------------------------ placement, timing, audio
def placement(box: list[float], subj: dict | None, aspect: float) -> str:
    """Text box vs the head. Tracker face radius is in frame-WIDTH units: convert with aspect = W/H.
    Head extent from the eye/nose centre: crown ~2.2 r above, chin ~1.6 r below (r = half the ear/eye spread)."""
    if not subj or not subj.get("face"):
        return "no face"
    f = subj["face"]
    fx, fy, rx = f["x"], f["y"], f["r"]
    ry = rx * aspect
    x, y, w, h = box
    crown, chin, eyes_lo, eyes_hi = fy - 2.2 * ry, fy + 1.6 * ry, fy - 0.6 * ry, fy + 0.9 * ry
    side = x + w < fx - 1.6 * rx or x > fx + 1.6 * rx
    if y + h <= crown:
        return "above head"
    if y >= chin:
        return "below face (chest)"
    if side:
        return "beside head"
    if y + h <= eyes_lo:
        return "head top (behind/over hair - check depth)"
    if y >= eyes_hi:
        return "chin / beard level"
    return "across the face (check depth / occlusion)"


def join_occluded(events: list[dict], words: list[dict], window: float = 1.5) -> list[dict]:
    """Text behind the presenter's head reaches OCR as fragments on one line ("Fo" | "us"). Join two
    fragments that share time, baseline and height, sit side by side with a gap, and together spell a nearby
    spoken word better than either alone; the joined event is marked as occluded = text BEHIND the subject."""
    import difflib
    used, out = set(), []
    evs = sorted(events, key=lambda e: e["box"][0])
    for i, a in enumerate(evs):
        if i in used:
            continue
        best = None
        for j, b in enumerate(evs):
            if j <= i or j in used:
                continue
            ax, ay, aw, ah = a["box"]
            bx, by, bw, bh = b["box"]
            if (abs(a["start"] - b["start"]) > 0.3 or abs((ay + ah / 2) - (by + bh / 2)) > 0.35 * max(ah, bh)
                    or not 0.6 < ah / max(bh, 1e-6) < 1.6 or bx <= ax + aw or bx - (ax + aw) > 2.5 * max(ah, bh)):
                continue
            joined = norm_text(a["text"]) + norm_text(b["text"])
            near = [w for w in words if min(a["start"], b["start"]) - window <= w["start"] <= max(a["end"], b["end"]) + 0.5]
            for w in near:
                r = difflib.SequenceMatcher(None, joined, norm_text(w["text"])).ratio()
                solo = max(difflib.SequenceMatcher(None, norm_text(x["text"]), norm_text(w["text"])).ratio()
                           for x in (a, b))
                if r >= 0.75 and r > solo + 0.1 and (best is None or r > best[0]):
                    best = (r, j, w)
        if best is None:
            out.append(a)
            continue
        _, j, w = best
        b = evs[j]
        used.add(j)
        x0, y0 = min(a["box"][0], b["box"][0]), min(a["box"][1], b["box"][1])
        x1 = max(a["box"][0] + a["box"][2], b["box"][0] + b["box"][2])
        y1 = max(a["box"][1] + a["box"][3], b["box"][1] + b["box"][3])
        big = a if a["box"][2] * a["box"][3] >= b["box"][2] * b["box"][3] else b
        out.append({**big, "text": re.sub(r"^[^\w$%]+|[^\w$%]+$", "", w["text"]),
                    "ocr_text": f"{a['text']} | {b['text']}", "start": min(a["start"], b["start"]),
                    "end": max(a["end"], b["end"]), "frames": max(a["frames"], b["frames"]),
                    "box": [round(x0, 4), round(y0, 4), round(x1 - x0, 4), round(y1 - y0, 4)],
                    "occluded": True, "placement": "behind subject (letters hidden by the head)"})
    return sorted(out, key=lambda e: (e["start"], e["box"][1]))


def clean_events(events: list[dict], words: list[dict], window: float = 1.5) -> tuple[list[dict], int]:
    """OCR reads motion-blurred entrance frames badly ("Irstaaram"). Snap each OCR token to the spoken word it
    most resembles nearby (difflib ratio >= 0.6; the on-screen spelling is kept when it matches exactly), drop
    one-frame events that match nothing, and merge fragments of the same text at the same place."""
    import difflib
    events = join_occluded(events, words, window)
    out, dropped = [], 0
    for ev in events:
        near = [w for w in words if ev["start"] - window <= w["start"] <= ev["end"] + 0.5]
        toks, snapped, hits = ev["text"].split(), [], 0
        confident = ev["frames"] >= 3 and ev["conf"] >= 0.9   # a steady, clear reading beats the transcript
        for tok in toks:
            nt = norm_text(tok)
            best, best_r = None, 0.0
            for w in near:
                r = difflib.SequenceMatcher(None, nt, norm_text(w["text"])).ratio()
                if r > best_r:
                    best, best_r = w, r
            if best is not None and best_r >= 0.6:
                hits += 1
                keep = norm_text(tok) == norm_text(best["text"]) or (confident and best_r < 0.75)
                snapped.append(tok if keep else
                               re.sub(r"^[^\w$%]+|[^\w$%]+$", "", best["text"]))
            else:
                snapped.append(tok)
        if ev["frames"] <= 1 and hits == 0:
            dropped += 1
            continue
        if snapped != toks:
            ev = {**ev, "ocr_text": ev["text"], "text": " ".join(snapped)}
        ev["speech_match"] = hits / max(1, len(toks))
        out.append(ev)
    merged: list[dict] = []
    for ev in sorted(out, key=lambda e: (norm_text(e["text"]), e["start"])):
        m = merged[-1] if merged else None
        if (m and norm_text(m["text"]) == norm_text(ev["text"]) and ev["start"] <= m["end"] + 0.6
                and _same_element(m["box"], ev["box"])):
            # the strongest member (most frames, then confidence) supplies box / size / colour
            if (ev["frames"], ev["conf"]) > (m["frames"], m["conf"]):
                for k in ("box", "height_frac", "colour", "placement", "conf", "text"):
                    if k in ev:
                        m[k] = ev[k]
            m["start"], m["end"] = min(m["start"], ev["start"]), max(m["end"], ev["end"])
            m["frames"] += ev["frames"]
            continue
        merged.append(dict(ev))
    return sorted(merged, key=lambda e: (e["start"], e["box"][1])), dropped


def caption_timing(events: list[dict], words: list[dict]) -> list[dict]:
    """Each event's first word matched to the transcript (nearest same word within 2 s) -> lead (s)."""
    out = []
    for ev in events:
        first = norm_text(ev["text"].split()[0]) if ev["text"].split() else ""
        cands = [w for w in words if first and (norm_text(w["text"]) == first or
                 (len(first) >= 4 and first[:4] == norm_text(w["text"])[:4])) and abs(w["start"] - ev["start"]) < 2.0]
        if cands:
            w = min(cands, key=lambda w: abs(w["start"] - ev["start"]))
            out.append({"text": ev["text"], "event_start": ev["start"], "word_start": round(w["start"], 3),
                        "lead": round(ev["start"] - w["start"], 3)})
    return out


def sfx_candidates(path: Path, words: list[dict], sr: int = 22050) -> list[dict]:
    """Transients that are not speech onsets, with a rough sound-type guess (duration + spectral centroid)."""
    from .audio import load_audio, onsets
    x = load_audio(path, sr=sr)
    if not len(x):
        return []
    ons = onsets(x, sr)
    speech = [w["start"] for w in words]
    out = []
    for t in ons:
        if any(abs(t - s) < 0.06 for s in speech):
            continue
        seg = x[int(t * sr): int((t + 1.2) * sr)]
        if len(seg) < 64:
            continue
        env = np.abs(seg)
        peak = float(env.max())
        dur = float(np.argmax(env < peak * 0.15) / sr) if (env < peak * 0.15).any() else 1.2
        spec = np.abs(np.fft.rfft(seg[: int(0.15 * sr)] * np.hanning(min(len(seg), int(0.15 * sr)))))
        freqs = np.fft.rfftfreq(min(len(seg), int(0.15 * sr)), 1 / sr)
        centroid = float((spec * freqs).sum() / (spec.sum() + 1e-9))
        kind = ("tap/click" if dur < 0.08 and centroid > 2500 else "impact" if centroid < 900 else
                "whoosh/swish" if 0.15 <= dur <= 0.8 else "riser/long" if dur > 0.8 else "hit")
        out.append({"t": round(t, 3), "kind_guess": kind, "dur": round(dur, 3), "centroid_hz": round(centroid),
                    "peak_db": round(20 * np.log10(peak + 1e-9), 1)})
    return out


# ------------------------------------------------------------------ main
def analyze_reference(path: Path, out_dir: Path, ocr_fps: float = 4.0, transcribe: bool = True,
                      log=print) -> dict:
    from .scenes import detect_cuts
    path, out_dir = Path(path), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    info = _probe(path)
    log(f"[analyze-ref] {path.name}: {info['width']}x{info['height']} {info['fps']} fps {info['duration']:.1f}s")
    cuts = detect_cuts(path)
    log(f"  cuts: {len(cuts)}")
    sheet_frames = extract_frames(path, out_dir / "f2", 2.0, width=360)
    sheets = contact_sheets(sheet_frames, out_dir)
    shutil.rmtree(out_dir / "f2", ignore_errors=True)
    frames = extract_frames(path, out_dir / f"f{int(ocr_fps)}", ocr_fps, width=720)
    dets = ocr_frames(frames, log=log)
    events = text_events(dets, 1.0 / ocr_fps)
    log(f"  text events: {len(events)}")
    track = None
    try:
        from .tracking import subject_at, track_subject
        track = track_subject(path, fps=2.0)
    except Exception as e:  # pragma: no cover - tracking is optional (torchvision)
        log(f"  (no subject tracking: {e})")
    for ev in events:
        ev["colour"] = event_colour(ev)
        ev["placement"] = placement(ev["box"], subject_at(track, (ev["start"] + ev["end"]) / 2) if track else None,
                                    info["width"] / info["height"])
    words = []
    if transcribe:
        try:
            from .transcribe import FasterWhisperTranscriber, all_words, transcribe_source
            tr, _ = transcribe_source(path, out_dir / "cache", FasterWhisperTranscriber(model="small.en"))
            words = all_words(tr)
        except Exception as e:  # pragma: no cover
            log(f"  (no transcript: {e})")
    events, dropped = clean_events(events, words)
    log(f"  after transcript snapping: {len(events)} events ({dropped} one-frame animation fragments dropped)")
    motion_profiles(path, events, log=log, cuts=[c["t"] for c in cuts])
    timing = caption_timing(events, words)
    sfx = sfx_candidates(path, words)
    heights = sorted(e["height_frac"] for e in events)
    style = {
        "source": path.name, **info,
        "cuts": [c["t"] for c in cuts], "shots_per_10s": round(10 * (len(cuts) + 1) / info["duration"], 2),
        "text_events": [{k: v for k, v in e.items() if k not in ("mid_frame", "samples")} for e in events],
        "caption_timing": {"matched": len(timing), "median_lead_s": float(np.median([m["lead"] for m in timing]))
                           if timing else None, "items": timing},
        "text_height_frac": {"p10": heights[int(0.1 * len(heights))] if heights else None,
                             "median": float(np.median(heights)) if heights else None,
                             "p90": heights[int(0.9 * len(heights))] if heights else None},
        "palette": [c for c, _ in Counter(e["colour"].get("fill") for e in events if e["colour"].get("fill"))
                    .most_common(12)],
        "sfx_candidates": sfx,
        "transcript": [{"t": round(w["start"], 2), "text": w["text"]} for w in words],
        "sheets": [p.name for p in sheets],
        "notes": ["measured, not inferred: OCR text events (RapidOCR), pixel colours, ffmpeg scene cuts, audio "
                  "onsets; fonts are NOT identified (match by eye and mark as inferred)",
                  "height_frac = OCR box height / frame height (≈ cap height x 1.3 for mixed-case words)"],
    }
    write_json(out_dir / "style.json", style)
    (out_dir / "findings.md").write_text(findings_md(style), encoding="utf-8")
    log(f"  -> {out_dir / 'style.json'}, findings.md, {len(sheets)} sheet(s)")
    return style


def remeasure_motion(path: Path, out_dir: Path, log=print) -> dict:
    """Re-run only the motion pass on an existing analysis (after the motion reader improves)."""
    out_dir = Path(out_dir)
    style = json.loads((out_dir / "style.json").read_text(encoding="utf-8"))
    for e in style["text_events"]:
        for k in ("enter", "exit", "visible"):
            e.pop(k, None)
    motion_profiles(Path(path), style["text_events"], log=log, cuts=style.get("cuts"))
    write_json(out_dir / "style.json", style)
    (out_dir / "findings.md").write_text(findings_md(style), encoding="utf-8")
    log(f"  -> {out_dir / 'style.json'} (motion re-measured)")
    return style


def _mv(m: dict | None) -> str:
    if not m:
        return ""
    return (m["kind"] + (f" {m['duration_s']:.2f}s" if m.get("duration_s") and m["kind"] != "cut" else "")
            + (" smeared" if m.get("smear", "").startswith("h0.1") or m.get("smear", "").startswith("h0.3")
               or m.get("method") == "colour_mass" else "")
            + (f" (with '{m['from_group']}')" if m.get("from_group") else "")
            + (" at cut" if m.get("at_cut") else "")
            + (f" (swap from '{m['swap_from']}')" if m.get("swap_from") else "")
            + (f" (swap to '{m['swap_to']}')" if m.get("swap_to") else ""))


def findings_md(s: dict) -> str:
    L = [f"# {s['source']} - automatic findings (p1m analyze-ref)", "",
         f"{s['width']}x{s['height']}, {s['fps']} fps, {s['duration']:.1f} s. Cuts: {len(s['cuts'])} "
         f"({s['shots_per_10s']} shots / 10 s). Sheets: {', '.join(s['sheets'])}.", "",
         "Measured automatically (OCR + pixels + audio). Fonts are not identified - add them by eye, marked "
         "*(inferred)*. Review every row against the sheets before adding rules to a style skill.", "",
         "## Text events", "", "| t | text | y | height % H | fill | gradient | placement | enter | exit |",
         "|---|---|---|---|---|---|---|---|---|"]
    for e in s["text_events"]:
        c = e.get("colour", {})
        g = c.get("gradient_lr") or c.get("gradient_tb")
        mid = c.get("gradient_lr_mid") if c.get("gradient_lr") else c.get("gradient_tb_mid")
        gtxt = (f"{'L->R' if c.get('gradient_lr') else 'T->B'} {g[0]}->{mid + '->' if mid else ''}{g[1]}"
                if g else "")
        L.append(f"| {e['start']:.2f}-{e['end']:.2f} | {e['text']} | {e['box'][1]:.2f} | {e['height_frac'] * 100:.1f} | "
                 f"{c.get('fill', '')} | {gtxt} | {e.get('placement', '')} | {_mv(e.get('enter'))} | {_mv(e.get('exit'))} |")
    ct = s["caption_timing"]
    L += ["", "## Caption timing", "",
          f"{ct['matched']} events matched to spoken words; median lead {ct['median_lead_s']} s "
          "(negative = text appears before the word)." if ct["median_lead_s"] is not None else "No transcript match.",
          "", "## Palette (most frequent fills)", "", ", ".join(s["palette"]), "",
          "## Cuts", "", ", ".join(f"{t:.2f}" for t in s["cuts"]) or "none", "",
          "## SFX candidates (transients that are not speech onsets)", "", "| t | guess | dur | centroid |", "|---|---|---|---|"]
    L += [f"| {x['t']:.2f} | {x['kind_guess']} | {x['dur']} | {x['centroid_hz']} Hz |" for x in s["sfx_candidates"][:60]]
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ motion (entrance / exit classification)
def _gray(frame: np.ndarray, width: int) -> np.ndarray:
    h, w = frame.shape[:2]
    return cv2.cvtColor(cv2.resize(frame, (width, int(h * width / w)), interpolation=cv2.INTER_AREA),
                        cv2.COLOR_BGR2GRAY)


def _read_window(cap, fps: float, t0: float, t1: float, width: int,
                 colour: bool = False) -> list[tuple[float, np.ndarray]]:
    i0 = max(0, int(round(t0 * fps)))
    cap.set(cv2.CAP_PROP_POS_FRAMES, i0)
    out = []
    for i in range(i0, int(round(t1 * fps)) + 1):
        ok, fr = cap.read()
        if not ok:
            break
        if colour:
            h, w = fr.shape[:2]
            out.append((i / fps, cv2.resize(fr, (width, int(h * width / w)), interpolation=cv2.INTER_AREA)))
        else:
            out.append((i / fps, _gray(fr, width)))
    return out


def _sharp(img: np.ndarray) -> float:
    return float(cv2.Laplacian(img, cv2.CV_32F).var())


_SMEAR = (("h", 0.06), ("h", 0.14), ("h", 0.3), ("v", 0.03), ("v", 0.07), ("v", 0.15))  # kernel / frame size


def _pad(gray: np.ndarray) -> tuple[np.ndarray, int, int]:
    """Frame padded with its median grey, so text that is partly OFF-SCREEN (slides in from the edge) can match."""
    H, W = gray.shape
    px, py = W // 2, H // 6
    return cv2.copyMakeBorder(gray, py, py, px, px, cv2.BORDER_CONSTANT, value=int(np.median(gray))), px, py


def _smear(t: np.ndarray, d: str, n: int) -> np.ndarray:
    """Template with directional motion blur of n px (grown by n so the streaks are not cut off)."""
    bg = int(np.median(t))
    if d == "h":
        t = cv2.copyMakeBorder(t, 0, 0, n // 2, n // 2, cv2.BORDER_CONSTANT, value=bg)
        k = np.ones((1, n), np.float32) / n
    else:
        t = cv2.copyMakeBorder(t, n // 2, n // 2, 0, 0, cv2.BORDER_CONSTANT, value=bg)
        k = np.ones((n, 1), np.float32) / n
    return cv2.filter2D(t, -1, k, borderType=cv2.BORDER_REPLICATE)


def _locate(gray: np.ndarray, tmpl: np.ndarray, box_px: tuple, scales, smear: bool = False,
            padded: tuple | None = None, prior: dict | None = None, mask: np.ndarray | None = None,
            reach: tuple | None = None) -> dict:
    """Best (score, dx, dy, scale, smear) of the settled text appearance inside a search window around its box.
    smear=True also tries motion-blurred templates (fast slides / whips smear the word over 1-2 frames, which a
    sharp template cannot match). The frame is padded so half-off-screen positions are found too. With a
    `prior` (the previous frame's match) candidates far from it in position / scale are penalised, so a small
    word is not swapped for a look-alike elsewhere in the frame; `score` stays the raw correlation. `mask` (the
    glyph pixels) keeps busy background inside the box - hair, a hand - from dominating the match. `reach`
    (frame fractions) limits the search to that far from the prior - the speed-up that makes native-fps
    tracking affordable."""
    H, W = gray.shape
    P, px, py = padded if padded is not None else _pad(gray)
    x, y, w, h = box_px
    if prior is not None and "dx" in prior:
        near = sorted((s for s in scales if abs(np.log(s / prior["scale"])) <= 0.4),
                      key=lambda s: abs(np.log(s / prior["scale"])))[:7]
        scales = sorted(near) or list(scales)
    if prior is not None and "dx" in prior and reach:
        cx, cy = px + x + w / 2 + prior["dx"] * W, py + y + h / 2 + prior["dy"] * H
        smax = max(scales)
        hw = tmpl.shape[1] * smax / 2 + reach[0] * W + (0.16 * W if smear else 0) + 2
        hh = tmpl.shape[0] * smax / 2 + reach[1] * H + (0.08 * H if smear else 0) + 2
        sx0, sx1 = max(0, int(cx - hw)), min(P.shape[1], int(cx + hw))
        sy0, sy1 = max(0, int(cy - hh)), min(P.shape[0], int(cy + hh))
    else:
        sx0, sy0 = max(0, int(px + x - 0.45 * W)), max(0, int(py + y - 0.25 * H))
        sx1, sy1 = min(P.shape[1], int(px + x + w + 0.45 * W)), min(P.shape[0], int(py + y + h + 0.25 * H))
    region = P[sy0:sy1, sx0:sx1]

    def match(t, s, sm, mk=None):
        tw, th = t.shape[1], t.shape[0]
        if tw < 8 or th < 6 or tw >= region.shape[1] or th >= region.shape[0]:
            return None
        res = np.nan_to_num(cv2.matchTemplate(region, t, cv2.TM_CCOEFF_NORMED, mask=mk), nan=-1.0,
                            posinf=-1.0, neginf=-1.0)
        eff = res
        if prior is not None and "dx" in prior:
            gx = (sx0 - px + np.arange(res.shape[1]) + tw / 2 - (x + w / 2)) / W - prior["dx"]
            gy = (sy0 - py + np.arange(res.shape[0]) + th / 2 - (y + h / 2)) / H - prior["dy"]
            eff = (res - 0.3 * np.sqrt(gx[None, :] ** 2 + gy[:, None] ** 2)
                   - 0.25 * abs(np.log(s / prior["scale"]))).astype(np.float32)
        _, mx, _, loc = cv2.minMaxLoc(eff)
        cx, cy = sx0 - px + loc[0] + tw / 2, sy0 - py + loc[1] + th / 2
        return {"score": float(res[loc[1], loc[0]]), "_eff": float(mx), "dx": (cx - (x + w / 2)) / W,
                "dy": (cy - (y + h / 2)) / H, "scale": float(s), "smear": sm, "_loc": (loc, tw, th)}

    best = {"score": -1.0, "_eff": -9.0}
    sized = {}
    for s in scales:
        tw, th = int(tmpl.shape[1] * s), int(tmpl.shape[0] * s)
        if tw < 8 or th < 6:
            continue
        mk = None if mask is None else cv2.resize(mask, (tw, th), interpolation=cv2.INTER_NEAREST)
        sized[s] = (cv2.resize(tmpl, (tw, th), interpolation=cv2.INTER_AREA), mk)
        m = match(sized[s][0], s, None, mk)
        if m and m["_eff"] > best["_eff"]:
            best = m
    if smear and best["score"] < 0.8 and sized:
        near = [best["scale"]] if best.get("scale") in sized else sorted(sized, key=lambda s: abs(s - 1.0))[:1]
        plain = best["_eff"]
        for s in near:
            for d, frac in _SMEAR:
                n = max(3, int(frac * (W if d == "h" else H)))
                t, mk = sized[s]
                if mk is not None:
                    mk = (_smear(mk, d, n) > 0.05).astype(np.float32)
                m = match(_smear(t, d, n), s, f"{d}{n / (W if d == 'h' else H):.2f}", mk)
                # a blurred template correlates with any smooth area a little, so it must beat the sharp one clearly
                if m and m["_eff"] > max(best["_eff"], plain + 0.08):
                    best = m
    best.pop("_eff", None)
    if "_loc" in best:
        (lx, ly), tw, th = best.pop("_loc")
        crop = region[ly:ly + th, lx:lx + tw]
        best["sharp"] = _sharp(cv2.resize(crop, (tmpl.shape[1], tmpl.shape[0])))
    return best


def _is_settled(m: dict) -> bool:
    return (m.get("score", -1) >= 0.6 and abs(m["scale"] - 1) < 0.06 and abs(m["dx"]) < 0.012
            and abs(m["dy"]) < 0.012)


def _continuous(m: dict, prev: dict, prev2: dict | None) -> bool:
    """Is m the same element one frame on? Fast moves (slides, whips, explodes) travel far per frame, so a step
    may exceed the base limit when it continues the previous frame's velocity in the same direction."""
    for k, base in (("dx", 0.08), ("dy", 0.06), ("scale", 0.2)):
        step = m[k] - prev[k]
        lim = base
        if prev2 is not None:
            v = prev[k] - prev2[k]
            if v * step > 0:
                lim = max(base, 2.5 * abs(v) + base / 2)
        if abs(step) > lim:
            return False
    return True


def _keeps_going(m: dict, prev: dict | None, prev2: dict | None) -> bool:
    """Does m continue the motion prev2 -> prev? No component with a clear velocity reverses, at least one
    carries on, and the step is not wildly larger (moves accelerate, latching onto something else jumps)."""
    if prev is None or prev2 is None or "dx" not in prev2:
        return False
    v = np.array([prev["dx"] - prev2["dx"], prev["dy"] - prev2["dy"], np.log(prev["scale"] / prev2["scale"])])
    st = np.array([m["dx"] - prev["dx"], m["dy"] - prev["dy"], np.log(m["scale"] / prev["scale"])])
    nv, ns = np.linalg.norm(v), np.linalg.norm(st)
    if nv < 0.004 or ns > 4 * nv + 0.06:
        return False
    clear = np.abs(v) > 0.008             # ~1.4 px at the lowest analysis width: below that is jitter
    return bool(np.all(v[clear] * st[clear] >= 0) and np.any(v[clear] * st[clear] > 0))


def _classify(track: list[dict], phase: str, fps: float, sharp_ref: float) -> dict:
    """track: per-frame _locate results ordered AWAY from the settled state (entrance: reversed time)."""
    if not track:
        return {"kind": "unknown"}
    n_settle = next((i for i, m in enumerate(track) if not _is_settled(m)), len(track))
    # follow the element away from its settled state while it stays a confident, CONTINUOUS match; once it is
    # gone the matcher latches onto background texture (weak score, jumps in place / scale) - stop there
    moving = []
    prev = track[n_settle - 1] if n_settle > 0 else None
    prev2 = track[n_settle - 2] if n_settle > 1 else None
    for m in track[n_settle:]:
        if m.get("score", -1) < 0.35:
            break
        if prev is not None and not _continuous(m, prev, prev2):
            break
        # motion blur lowers the match score; a weaker match (0.35-0.5) still counts when it CONTINUES the
        # established trajectory (same direction, similar speed), never as the first moving frame
        if m["score"] < 0.5 and not _keeps_going(m, prev, prev2):
            break
        # once the element has clearly moved away, a jump BACK toward the held state means the matcher has
        # latched onto something else (the element itself does not reverse mid-move)
        disp = np.hypot(m["dx"], m["dy"]) + 0.5 * abs(np.log(m["scale"]))
        peak = max((np.hypot(q["dx"], q["dy"]) + 0.5 * abs(np.log(q["scale"])) for q in moving), default=0.0)
        if peak > 0.03 and disp < 0.6 * peak:
            break
        moving.append(m)
        prev2, prev = prev, m
    dur = round(len(moving) / fps, 3)
    if not moving:
        return {"kind": "cut", "duration_s": round(1 / fps, 3)}
    far = moving[-1]                                         # most "un-settled" visible state
    sr = far["sharp"] / max(sharp_ref, 1e-6)
    ds = far["scale"] - 1
    over = any(m["scale"] > 1.03 for m in moving) and ds < 0      # popped past 100 % on the way
    blur = sr < 0.45
    smear = next((m["smear"] for m in reversed(moving) if m.get("smear")), None)
    pos = max(abs(far["dx"]), abs(far["dy"]))
    if abs(ds) >= 0.08 and not (pos >= 0.06 and pos >= 1.2 * abs(ds)):     # a big travel with some scale = a move
        if phase == "in":
            kind = ("blur_" if blur else "") + ("scale_down_in" if ds > 0 else ("pop_in" if over else "scale_up_in"))
        else:
            kind = ("explode_out" if ds > 0.12 else "scale_up_out") if ds > 0 else "shrink_out"
    elif abs(far["dx"]) >= 0.03 and abs(far["dx"]) >= abs(far["dy"]):
        side = "left" if far["dx"] < 0 else "right"
        kind = f"slide_from_{side}" if phase == "in" else f"slide_out_{side}"
    elif abs(far["dy"]) >= 0.015:
        if phase == "in":
            kind = "rise_from_below" if far["dy"] > 0 else "drop_from_above"
        else:
            kind = "drift_up_out" if far["dy"] < 0 else "drop_out"
    elif blur:
        kind = "blur_in" if phase == "in" else "blur_out"
    else:
        kind = "fade_in" if phase == "in" else "fade_out"
    out = {"kind": kind, "duration_s": dur, "from" if phase == "in" else "to": {
        "dx": round(far["dx"], 3), "dy": round(far["dy"], 3), "scale": round(far["scale"], 2),
        "sharpness": round(min(sr, 2.0), 2)}}
    if smear:
        out["smear"] = smear            # e.g. "h0.14": horizontal motion blur 14 % of frame width (smear slide)
    return out


HOLD_DRIFT = 0.035    # max total drift of a held element from its reference frame
HOLD_STEP = 0.012     # max per-frame drift of a held element (frame fraction); ease-out tails move more


def _held(m: dict, prev: dict, frames_apart: int = 1) -> bool:
    """Element still held on screen: confident, near 100 %, and at most a slow drift from the previous frame
    (anchor words often float or ride a slow push-in while they hold)."""
    lim = HOLD_STEP * frames_apart
    return (m.get("score", -1) >= 0.6 and abs(m["scale"] - 1) < 0.12 and abs(m["dx"] - prev["dx"]) < lim
            and abs(m["dy"] - prev["dy"]) < lim and abs(m["scale"] - prev["scale"]) <= 0.051)


def _settled_span(frames: list, tmpl: np.ndarray, bx: tuple, mid: int, max_gap: int = 2,
                  mask: np.ndarray | None = None, cuts: list[float] | None = None) -> tuple[int, int, dict]:
    """Indices of the first / last frame where the element is HELD (tracked from `mid` outwards) plus the matches.
    OCR samples at 4 fps and drops small or low-contrast words, so its start / end can be off by 0.3 s or more;
    a brief occlusion (a hand passing) of <= max_gap frames does not end the span. Strides never cross a cut
    (the next shot can have look-alike text in the same place)."""
    times = [f[0] for f in getattr(frames, "raw", frames)]
    cuts = cuts or []
    sc = [0.9, 0.95, 1.0, 1.05, 1.1]
    got = {mid: _locate(frames[mid][1], tmpl, bx, sc, mask=mask)}
    stride = 3

    def at(j, prev):
        if j not in got:
            near = [s for s in sc if abs(s - prev["scale"]) <= 0.051] or sc
            got[j] = _locate(frames[j][1], tmpl, bx, near, prior=prev, mask=mask, reach=(0.04 * stride, 0.04 * stride))
        return got[j]

    home = got[mid]

    def stays(m):              # cumulative drift from the reference frame: a hold floats, it does not travel
        return abs(m["dx"] - home["dx"]) <= HOLD_DRIFT and abs(m["dy"] - home["dy"]) <= HOLD_DRIFT

    def walk(step):
        cur = mid
        while 0 <= cur + step < len(frames):
            # long holds: skip ahead `stride` frames while the element stays put; frame by frame near the edge
            far = cur + step * stride
            lo_t, hi_t = sorted((times[cur], times[far])) if 0 <= far < len(frames) else (0, 0)
            if (0 <= far < len(frames) and not any(lo_t - 0.02 <= c <= hi_t + 0.02 for c in cuts)
                    and _held(at(far, got[cur]), got[cur], stride) and got[far]["score"] >= 0.7
                    and stays(got[far])):
                cur = far
                continue
            nxt = None
            for j in range(cur + step, cur + step * (2 + max_gap), step):
                if not 0 <= j < len(frames):
                    break
                if _held(at(j, got[cur]), got[cur], abs(j - cur)) and stays(got[j]):
                    nxt = j
                    break
            if nxt is None:
                break
            cur = nxt
        return cur
    return walk(-1), walk(1), got


class _Lazy:
    """Frames converted on first use (a long hold is walked in strides, so most frames are never needed)."""

    def __init__(self, raw: list, fn):
        self.raw, self.fn, self.cache = raw, fn, {}

    def __len__(self):
        return len(self.raw)

    def __getitem__(self, i):
        if i not in self.cache:
            self.cache[i] = (self.raw[i][0], self.fn(self.raw[i][1]))
        return self.cache[i]


def _swapped(frame: np.ndarray, ref_frame: np.ndarray, tmpl: np.ndarray, crop: tuple, sref: float,
             mask: np.ndarray | None) -> bool:
    """The element's box in `frame` holds other sharp content (same shot, unlike the element)."""
    x0, y0, x1, y1 = crop
    c = frame[y0:y1, x0:x1]
    if c.shape != tmpl.shape or c.size < 64:
        return False
    sim = float(np.nan_to_num(cv2.matchTemplate(c, tmpl, cv2.TM_CCOEFF_NORMED, mask=mask)[0, 0], nan=-1.0))

    def border(a):
        return np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    same_shot = float(np.nan_to_num(np.corrcoef(border(c), border(ref_frame[y0:y1, x0:x1]))[0, 1])) > 0.5
    return same_shot and sim < 0.35 and _sharp(c) >= 0.5 * sref


def _rebase(track: list[dict], a: dict) -> list[dict]:
    """Positions / scale relative to the anchor (the element's last held state)."""
    return [{**m, "dx": m["dx"] - a["dx"], "dy": m["dy"] - a["dy"], "scale": m["scale"] / a["scale"]}
            if "dx" in m else m for m in track]


def _crop_box(ev: dict, W: int, H: int):
    x, y, w, h = ev["box"]
    bx = (x * W, y * H, w * W, h * H)
    pad = int(0.06 * h * H) + 2
    return bx, (max(0, int(bx[0]) - pad), max(0, int(bx[1]) - pad), int(bx[0] + bx[2]) + pad,
                int(bx[1] + bx[3]) + pad)


def _template(frames: list, ev: dict, W: int, H: int, k: int = 5):
    """Index of the element's cleanest look: of k frames across its OCR span, the one most similar to the others
    (a frame with a hand or a passing word over the text is the odd one out)."""
    _, (x0, y0, x1, y1) = _crop_box(ev, W, H)
    span = ev["end"] - ev["start"]
    ts = np.linspace(ev["start"] + 0.1 * span, ev["end"] - 0.1 * span, k)
    times = [f[0] for f in getattr(frames, "raw", frames)]          # without converting every lazy frame
    idx = sorted({min(range(len(times)), key=lambda i: abs(times[i] - t)) for t in ts})
    crops = [frames[i][1][y0:y1, x0:x1].astype(np.float32) for i in idx]
    if not crops or crops[0].size < 64:
        return None

    def ncc(a, b):
        a, b = a - a.mean(), b - b.mean()
        return float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-6))
    score = [sum(ncc(c, d) for d in crops) for c in crops]
    return idx[int(np.argmax(score))]


def _cielab(bgr: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32) * np.float32([100 / 255, 1, 1]) - \
        np.float32([0, 128, 128])


def _ink_colours(ev: dict) -> list[np.ndarray] | None:
    """The element's text colours (fill + gradient stops) as Lab, or None when they are too close to the
    background to separate, or not chromatic (white / grey text)."""
    c = ev.get("colour") or {}
    hexes = [c.get("fill")] + [h for k in ("gradient_lr", "gradient_tb") for h in (c.get(k) or [])[:2]] + \
        [c.get("gradient_lr_mid"), c.get("gradient_tb_mid")]
    hexes = [h for h in hexes if isinstance(h, str) and h.startswith("#")]
    if not hexes or not c.get("background") or min(delta_e(h, c["background"]) for h in hexes) < 30:
        return None
    # white / grey stops are everywhere (walls, lights, shirts): only the chromatic stops are used, and white /
    # grey text gets no mass reading at all
    labs = [l for l in (_lab(_hex_to_bgr(h)) for h in hexes) if float(np.hypot(l[1], l[2])) >= 20]
    return labs or None


def _extent(lab: np.ndarray, cols: list, rect: tuple) -> dict | None:
    """Where the element's own colour sits inside rect (x0, y0, x1, y1): mass-weighted 5th / 95th percentile
    edges. A smeared slide or a half-transparent frame is unreadable for a template but its colour is there."""
    x0, y0, x1, y1 = rect
    sub = lab[y0:y1, x0:x1]
    d = np.min(np.stack([np.linalg.norm(sub - c, axis=-1) for c in cols]), axis=0)
    ink = np.clip(1 - d / 22.0, 0, 1)
    m = float(ink.sum())
    if m < 1:
        return {"mass": 0.0}

    def edges(p, off):
        c = np.cumsum(p) / p.sum()
        return off + float(np.searchsorted(c, 0.05)), off + float(np.searchsorted(c, 0.95))
    l, r = edges(ink.sum(0), x0)
    t, b = edges(ink.sum(1), y0)
    return {"mass": m, "l": l, "r": r, "t": t, "b": b}


def _mass_motion(labs: list, cols: list, rect: tuple, held: int, step: int, lead: int, fps: float, phase: str,
                 W: int, H: int) -> dict | None:
    """Entrance / exit read from the colour-mass edges, walking away from the held frame while >= 10 % of the
    held colour mass is visible. Returns None when nothing geometric is measurable."""
    ref = _extent(labs[held][1], cols, rect)
    if not ref or ref["mass"] < 20:
        return None
    seq, gone = [], False
    for i in range(held + step, held + step * (lead + 1), step):
        if not 0 <= i < len(labs):
            break
        e = _extent(labs[i][1], cols, rect)
        if e["mass"] < 0.1 * ref["mass"]:
            gone = True
            break
        seq.append(e)
    # text that really enters / leaves goes from present to GONE inside the window; colour that never
    # disappears is background (neon, lights, a shirt) and says nothing about the element
    if len(seq) < 2 or not gone:
        return None
    far = seq[-1]
    wd, hd = max(ref["r"] - ref["l"], 1.0), max(ref["b"] - ref["t"], 1.0)
    dl, dr = (far["l"] - ref["l"]) / W, (far["r"] - ref["r"]) / W
    dt, db = (far["t"] - ref["t"]) / H, (far["b"] - ref["b"]) / H
    sx, sy = (dl + dr) / 2, (dt + db) / 2
    grow = ((far["r"] - far["l"]) - wd) / wd
    if phase == "out" and (grow > 0.4 or (grow > 0.2 and sy < -0.02)):
        kind = "explode_out"
    elif abs(sx) >= 0.04 and abs(sx) * W > abs(sy) * H:
        side = "left" if sx < 0 else "right"
        kind = f"slide_from_{side}" if phase == "in" else f"slide_out_{side}"
    elif abs(sy) >= 0.02:
        kind = (("rise_from_below" if sy > 0 else "drop_from_above") if phase == "in"
                else ("drift_up_out" if sy < 0 else "drop_out"))
    elif abs(grow) >= 0.12:
        kind = (("scale_down_in" if grow > 0 else "scale_up_in") if phase == "in"
                else ("scale_up_out" if grow > 0 else "shrink_out"))
    else:
        return None
    return {"kind": kind, "duration_s": round(len(seq) / fps, 3), "method": "colour_mass",
            "from" if phase == "in" else "to": {"dx": round(sx, 3), "dy": round(sy, 3),
                                                 "width": round(1 + grow, 2), "height": round(
                                                     ((far["b"] - far["t"]) - hd) / hd + 1, 2)}}


def _glyph_mask(lab_crop: np.ndarray, proj_crop: np.ndarray, cols: list | None) -> np.ndarray | None:
    """Pixels of the text itself inside its box (by its measured colours, else by contrast to the box border),
    dilated a little so edges count. None when no sensible mask comes out."""
    if cols:
        d = np.min(np.stack([np.linalg.norm(lab_crop - c, axis=-1) for c in cols]), axis=0)
        m = (d < 16).astype(np.uint8)
    else:
        border = np.concatenate([proj_crop[0], proj_crop[-1], proj_crop[:, 0], proj_crop[:, -1]])
        dev = np.abs(proj_crop - np.median(border))
        dev8 = cv2.normalize(dev, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
        _, m = cv2.threshold(dev8, 0, 1, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    m = cv2.dilate(m, np.ones((3, 3), np.uint8))
    frac = float(m.mean())
    return m.astype(np.float32) if 0.04 <= frac <= 0.85 else None


def _near(a: list, b: list) -> bool:
    """Boxes of one lockup: the gap between them (both axes) is at most the taller box's height."""
    lim = max(a[3], b[3])
    gx = max(0.0, max(a[0], b[0]) - min(a[0] + a[2], b[0] + b[2]))
    gy = max(0.0, max(a[1], b[1]) - min(a[1] + a[3], b[1] + b[3]))
    return gx <= lim and gy <= lim


def group_exits(events: list[dict], fps: float, window: float = 0.3) -> int:
    """A lockup ("who / can / buy / from you") leaves as one: when a member's own exit reads as cut / fade (it
    was small, occluded or overlapped and the tracker lost it) but a neighbour that left at the same time or
    later was measured moving, the member takes that exit, marked from_group. Returns how many were filled."""
    n = 0
    for e in events:
        if (e.get("exit") or {}).get("kind") not in _GEOMETRIC_FREE or "visible" not in e:
            continue
        end = e["visible"][1]
        cands = [o for o in events if o is not e and "visible" in o and (o.get("exit") or {}).get("kind")
                 not in _GEOMETRIC_FREE and -1.0 / fps <= o["visible"][1] - end <= window
                 and abs(o["end"] - e["end"]) <= window + 0.25 and _near(e["box"], o["box"])]
        if cands:
            src = max(cands, key=lambda o: o["exit"].get("duration_s", 0))
            e["exit"] = {**src["exit"], "from_group": src["text"]}
            n += 1
    return n


def _overlap(a: list, b: list) -> float:
    """Intersection area over the smaller box."""
    ix = max(0.0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    return ix * iy / max(1e-9, min(a[2] * a[3], b[2] * b[3]))


def _small_move(m: dict) -> bool:
    g = m.get("from") or m.get("to") or {}
    sc = g.get("scale", g.get("width", 1.0))
    return abs(g.get("dx", 0)) < 0.06 and abs(g.get("dy", 0)) < 0.06 and abs(sc - 1) < 0.15


def word_swaps(events: list[dict], fps: float, window: float = 0.12) -> int:
    """Running captions swap words IN PLACE on a hard cut ("Please," -> "do"). Both readers can mistake the
    outgoing word for the incoming one moving a little; when an element appears (or leaves) exactly where
    another one leaves (or appears) and its measured move is small, it is a swap: kind cut, with swap_from /
    swap_to naming the other word. Large moves (one word pushing another out) are kept."""
    n = 0
    vis = [e for e in events if "visible" in e]
    for e in vis:
        for key, mine, theirs, tag in (("enter", 0, 1, "swap_from"), ("exit", 1, 0, "swap_to")):
            m = e.get(key) or {}
            if not m or m.get("kind") in ("cut", "unknown") or not _small_move(m) or m.get("from_group"):
                continue
            # neighbours that were too small / short to be motion-measured only have OCR times (4 fps: wider window)
            other = next((o for o in events if o is not e and _overlap(o["box"], e["box"]) >= 0.3
                          and abs((o["visible"][theirs] if "visible" in o else (o["start"], o["end"])[theirs])
                                  - e["visible"][mine]) <= (window if "visible" in o else 0.3)
                          and norm_text(o["text"]) != norm_text(e["text"])
                          # words of one lockup share the screen; a swapped pair never does
                          and min(o["end"], e["end"]) - max(o["start"], e["start"]) < 0.15), None)
            if other:
                e[key] = {"kind": "cut", "duration_s": round(1 / fps, 3), tag: other["text"]}
                n += 1
    return n


_GEOMETRIC_FREE = ("cut", "fade_in", "fade_out", "blur_in", "blur_out", "unknown")


def motion_profiles(path: Path, events: list[dict], min_height: float = 0.035, log=print,
                    cuts: list[float] | None = None) -> None:
    """Adds ev["enter"] / ev["exit"]: kind (blur_scale_down_in, slide_from_left, rise_from_below, pop_in,
    explode_out, drift_up_out, blur_out, fade_*, cut, ...), duration and smear, measured at the NATIVE frame rate
    around the element's real on-screen span (ev["visible"], refined from the OCR start / end).

    Two readers: (1) a template tracker on a colour projection that separates this element's text from its
    background (follows sharp and moderately smeared moves frame to frame from the last held state); (2) the
    colour-mass edges of the element's own fill colour, used when the tracker loses a heavily smeared or
    half-transparent move (the result then says method: colour_mass)."""
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    width = 360
    scales_in = [round(float(s), 2) for s in np.arange(0.6, 1.65, 0.05)]
    scales_out = [round(float(s), 2) for s in np.arange(0.6, 2.05, 0.05)]     # explode exits reach 130-200 %
    lead = int(round(0.5 * fps))
    done = 0
    for ev in events:
        if ev["height_frac"] < min_height or ev["end"] - ev["start"] < 0.3:
            continue
        # analysis width per element: templates ~110 px wide (wide hero words are tracked at lower resolution;
        # every threshold is a frame fraction, so results stay comparable and tracking cost stays flat)
        ew = int(np.clip(110 / max(ev["box"][2], 1e-3), 160, width))
        raw = _read_window(cap, fps, max(0.0, ev["start"] - 1.3), ev["end"] + 2.0, ew, colour=True)
        if not raw:
            continue
        H, W = raw[0][1].shape[:2]
        labs = _Lazy(raw, _cielab)
        mid = _template(_Lazy(raw, lambda f: cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)), ev, W, H)
        if mid is None:
            continue
        bx, (x0, y0, x1, y1) = _crop_box(ev, W, H)
        # project Lab onto the direction of greatest contrast inside the element's box (orange text on a white
        # shirt is low-contrast in grey but high-contrast along b*)
        px = labs[mid][1][y0:y1, x0:x1].reshape(-1, 3)
        v = np.linalg.svd(px - px.mean(0), full_matrices=False)[2][0].astype(np.float32)
        frames = _Lazy(raw, lambda f, v=v: (_cielab(f) @ v).astype(np.float32))
        tmpl = frames[mid][1][y0:y1, x0:x1].copy()
        sref = _sharp(tmpl)
        cols = _ink_colours(ev)
        mask = _glyph_mask(labs[mid][1][y0:y1, x0:x1], tmpl, cols)
        lo, hi, held = _settled_span(frames, tmpl, bx, mid, mask=mask, cuts=cuts)
        ev["visible"] = [round(frames[lo][0], 3), round(frames[hi][0], 3)]

        def track(idxs, anchor, scales):
            out, prior = [], anchor
            for i in idxs:
                if len(out) >= 2 and all(q.get("score", -1) < 0.4 for q in out[-2:]):
                    break                                    # element gone: no need to keep searching
                m = held[i] if i in held and _held(held[i], prior) else None
                m = m or _locate(frames[i][1], tmpl, bx, scales, smear=True, prior=prior, mask=mask,
                                 reach=(0.2, 0.12))
                out.append(m)
                if m.get("score", -1) >= 0.5:
                    prior = m
            return _rebase(out, anchor)
        tin = track(range(lo, max(-1, lo - lead - 1), -1), held[lo], scales_in)       # held -> appearing
        tout = track(range(hi, min(len(frames), hi + lead + 1)), held[hi], scales_out)  # held -> leaving
        ev["enter"] = _classify(tin, "in", fps, sref)
        ev["exit"] = _classify(tout, "out", fps, sref)
        # in-place swap (running captions: "color" -> "grading."): a SMALL, SHARP "move" whose neighbouring frame
        # holds other sharp content in the element's box was the previous / next word, not this one moving
        for key, j in (("enter", lo - 1), ("exit", hi + 1)):
            m = ev[key]
            if (m["kind"] not in ("cut", "unknown") and _small_move(m) and 0 <= j < len(frames)
                    and _swapped(frames[j][1], frames[mid][1], tmpl, (x0, y0, x1, y1), sref, mask)):
                ev[key] = {"kind": "cut", "duration_s": round(1 / fps, 3), "swap": True}
        if cols:
            rect = (max(0, int(bx[0] - 0.45 * W)), max(0, int(bx[1] - 0.25 * H)),
                    min(W, int(bx[0] + bx[2] + 0.45 * W)), min(H, int(bx[1] + bx[3] + 0.25 * H)))
            for key, idx, step, phase in (("enter", lo, -1, "in"), ("exit", hi, 1, "out")):
                if ev[key]["kind"] in _GEOMETRIC_FREE:
                    mm = _mass_motion(labs, cols, rect, idx, step, lead, fps, phase, W, H)
                    if mm:
                        ev[key] = mm
        done += 1
    cap.release()
    grouped = group_exits(events, fps)
    swaps = word_swaps(events, fps)
    for ev in events:
        for key, t in (("enter", (ev.get("visible") or [None])[0]), ("exit", (ev.get("visible") or [0, None])[1])):
            m = ev.get(key)
            if t is None or not m:
                continue
            d = m.get("duration_s", 0) or 0
            span = (t - d, t - 0.5 / fps) if key == "enter" else (t + 0.5 / fps, t + d)
            if m["kind"] != "cut" and not m.get("from_group") and any(span[0] < c < span[1] for c in cuts or []):
                # the measured "move" crosses a hard cut: frames of another shot, not motion of this element
                ev[key] = {"kind": "cut", "duration_s": round(1 / fps, 3), "at_cut": True}
            elif any(abs(c - t) <= 0.25 for c in cuts or []):
                m["at_cut"] = True       # the move ends / starts on a cut: it rides the shot transition
    if log:
        log(f"  motion: {done} element(s) classified ({grouped} exit(s) taken from their lockup, "
            f"{swaps} in-place word swap(s))")
