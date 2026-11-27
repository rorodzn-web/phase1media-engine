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
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from ..util import P1MError, ffmpeg_base, require_tool, run, write_json

_OCR = None


def _ocr():
    global _OCR
    if _OCR is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError as e:  # pragma: no cover
            raise P1MError("RapidOCR is not installed: pip install rapidocr_onnxruntime --no-deps "
                           "pyclipper Shapely six tqdm PyYAML (keep opencv-python-headless)") from e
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
def ocr_frames(frames: list[tuple[float, Path]], min_conf: float = 0.6, log=print) -> list[dict]:
    dets = []
    ocr = _ocr()
    for i, (t, f) in enumerate(frames):
        im = cv2.imread(str(f))
        h, w = im.shape[:2]
        res, _ = ocr(im)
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
    motion_profiles(path, events, log=log)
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


def _mv(m: dict | None) -> str:
    if not m:
        return ""
    return m["kind"] + (f" {m['duration_s']:.2f}s" if m.get("duration_s") and m["kind"] != "cut" else "")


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


def _read_window(cap, fps: float, t0: float, t1: float, width: int) -> list[tuple[float, np.ndarray]]:
    i0 = max(0, int(round(t0 * fps)))
    cap.set(cv2.CAP_PROP_POS_FRAMES, i0)
    out = []
    for i in range(i0, int(round(t1 * fps)) + 1):
        ok, fr = cap.read()
        if not ok:
            break
        out.append((i / fps, _gray(fr, width)))
    return out


def _sharp(img: np.ndarray) -> float:
    return float(cv2.Laplacian(img, cv2.CV_32F).var())


def _locate(gray: np.ndarray, tmpl: np.ndarray, box_px: tuple, scales) -> dict:
    """Best (score, dx, dy, scale) of the settled text appearance inside a search window around its box."""
    H, W = gray.shape
    x, y, w, h = box_px
    sx0, sy0 = max(0, int(x - 0.35 * W)), max(0, int(y - 0.25 * H))
    sx1, sy1 = min(W, int(x + w + 0.35 * W)), min(H, int(y + h + 0.25 * H))
    region = gray[sy0:sy1, sx0:sx1]
    best = {"score": -1.0}
    for s in scales:
        tw, th = int(tmpl.shape[1] * s), int(tmpl.shape[0] * s)
        if tw < 8 or th < 6 or tw >= region.shape[1] or th >= region.shape[0]:
            continue
        t = cv2.resize(tmpl, (tw, th), interpolation=cv2.INTER_AREA)
        res = cv2.matchTemplate(region, t, cv2.TM_CCOEFF_NORMED)
        _, mx, _, loc = cv2.minMaxLoc(res)
        if mx > best["score"]:
            cx, cy = sx0 + loc[0] + tw / 2, sy0 + loc[1] + th / 2
            crop = region[loc[1]:loc[1] + th, loc[0]:loc[0] + tw]
            best = {"score": float(mx), "dx": (cx - (x + w / 2)) / W, "dy": (cy - (y + h / 2)) / H, "scale": s,
                    "sharp": _sharp(cv2.resize(crop, (tmpl.shape[1], tmpl.shape[0])))}
    return best


def _classify(track: list[dict], phase: str, fps: float, sharp_ref: float) -> dict:
    """track: per-frame _locate results ordered AWAY from the settled state (entrance: reversed time)."""
    if not track:
        return {"kind": "unknown"}
    def is_settled(m):
        return (m.get("score", -1) >= 0.6 and abs(m["scale"] - 1) < 0.06 and abs(m["dx"]) < 0.012
                and abs(m["dy"]) < 0.012)
    n_settle = next((i for i, m in enumerate(track) if not is_settled(m)), len(track))
    # follow the element away from its settled state while it stays a confident, CONTINUOUS match; once it is
    # gone the matcher latches onto background texture (weak score, jumps in place / scale) - stop there
    moving, prev = [], track[n_settle - 1] if n_settle > 0 else None
    for m in track[n_settle:]:
        if m.get("score", -1) < 0.5:
            break
        if prev is not None and (abs(m["scale"] - prev["scale"]) > 0.2 or abs(m["dx"] - prev["dx"]) > 0.08
                                 or abs(m["dy"] - prev["dy"]) > 0.06):
            break
        moving.append(m)
        prev = m
    dur = round(len(moving) / fps, 3)
    if not moving:
        return {"kind": "cut", "duration_s": round(1 / fps, 3)}
    far = moving[-1]                                         # most "un-settled" visible state
    sr = far["sharp"] / max(sharp_ref, 1e-6)
    ds = far["scale"] - 1
    over = any(m["scale"] > 1.03 for m in moving) and ds < 0      # popped past 100 % on the way
    blur = sr < 0.45
    if abs(ds) >= 0.08:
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
    return {"kind": kind, "duration_s": dur, "from" if phase == "in" else "to": {
        "dx": round(far["dx"], 3), "dy": round(far["dy"], 3), "scale": round(far["scale"], 2),
        "sharpness": round(min(sr, 2.0), 2)}}


def motion_profiles(path: Path, events: list[dict], min_height: float = 0.035, log=print) -> None:
    """Adds ev["enter"] / ev["exit"]: kind (blur_scale_down_in, slide_from_left, rise_from_below, pop_in,
    explode_out, drift_up_out, blur_out, fade_*, cut, ...) and duration, measured at the NATIVE frame rate
    around each entrance / exit against the element's settled appearance."""
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    width = 360
    scales = [round(s, 2) for s in np.arange(0.6, 1.65, 0.05)]
    done = 0
    for ev in events:
        if ev["height_frac"] < min_height or ev["end"] - ev["start"] < 0.3:
            continue
        mid = (ev["start"] + ev["end"]) / 2
        ref = _read_window(cap, fps, mid, mid, width)
        if not ref:
            continue
        g = ref[0][1]
        H, W = g.shape
        x, y, w, h = ev["box"]
        bx = (x * W, y * H, w * W, h * H)
        pad = int(0.06 * h * H) + 2
        x0, y0 = max(0, int(bx[0]) - pad), max(0, int(bx[1]) - pad)
        tmpl = g[y0:int(bx[1] + bx[3]) + pad, x0:int(bx[0] + bx[2]) + pad]
        if tmpl.size < 64:
            continue
        sref = _sharp(tmpl)
        win_in = _read_window(cap, fps, ev["start"] - 0.35, ev["start"] + 0.6, width)
        win_out = _read_window(cap, fps, ev["end"] - 0.6, ev["end"] + 0.35, width)
        tin = [_locate(f, tmpl, bx, scales) for _, f in reversed(win_in)]   # settled -> appearing
        tout = [_locate(f, tmpl, bx, scales) for _, f in win_out]            # settled -> leaving
        ev["enter"] = _classify(tin, "in", fps, sref)
        ev["exit"] = _classify(tout, "out", fps, sref)
        done += 1
    cap.release()
    if log:
        log(f"  motion: {done} element(s) classified")
