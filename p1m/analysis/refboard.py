"""Reference style boards (P5+): download a liked reel, extract every frame, measure it frame by frame, and
render a style board (same sections as the owner's Figma "Editing style training board") from a board.json
that Claude writes after looking at the frames.

    p1m ref-board fetch <url>        -> References/_temp/<id>/ (source.mp4, frames/, measure.json, sheets/, analysis/)
    p1m ref-board render <board dir> -> board.html + style_guide.md + style_tokens.json, after the final checks

Everything in measure.json is measured from pixels (per-frame camera transform, cut scores, grade stats); the
board's descriptions and rules are Claude's reading of those measurements plus the frames, and every rule must
cite frames as evidence (checked by `render`). Reference videos stay on this machine (see p1m-reference-analysis).
"""
from __future__ import annotations

import base64
import html
import json
import re
import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np

from ..util import P1MError, ffmpeg_base, require_tool, run, write_json

import os  # noqa: E402
REFS_ROOT = Path(os.environ.get("P1M_REFS") or Path(__file__).resolve().parents[3] / "References")  # PC: Z:\Phase1Media-Editor\References
TEMP_ROOT = REFS_ROOT / "_temp"
BOARDS_ROOT = REFS_ROOT / "style_boards"

SECTION_IDS = ["01", "02", "03", "04", "05", "06", "07", "08", "09", "10"]
SECTION_TITLES = {   # 01-06 mirror the Figma board (node 4:2); 07-10 are the extra passes the owner asked for
    "01": "How to do the captions",
    "02": "On-screen UI listicles",
    "03": "UI pop-ups, numbers & counters",
    "04": "Hook viewers with captions & UI",
    "05": "Text placement & stronger hooks",
    "06": "The complete inspiration board",
    "07": "Zooms & camera moves",
    "08": "Cuts & transitions",
    "09": "Colour grade",
    "10": "Sound & pacing",
}


# ------------------------------------------------------------------ fetch
def reel_id(url: str) -> str:
    m = re.search(r"instagram\.com/(?:[^/]+/)?(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)", url)
    if m:
        return m.group(1)
    m = re.search(r"(?:youtu\.be/|shorts/|v=)([A-Za-z0-9_-]{6,})", url) or re.search(r"/video/(\d+)", url)
    if m:
        return m.group(1)
    return re.sub(r"[^A-Za-z0-9_-]+", "_", url)[-40:]


def download(url: str, dest: Path, log=print) -> dict:
    """Best video + best audio, merged to source.mp4 (public posts only; no login/cookies are used)."""
    try:
        import yt_dlp
    except ImportError as e:  # pragma: no cover
        raise P1MError("yt-dlp is not installed: pip install yt-dlp (into the engine .venv)") from e
    dest.mkdir(parents=True, exist_ok=True)
    opts = {"quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True,
            "format": "bv*+ba/b", "merge_output_format": "mp4",
            "outtmpl": str(dest / "source.%(ext)s"),
            "ffmpeg_location": str(Path(require_tool("ffmpeg")).parent),
            "paths": {"temp": str(dest / ".dl")}}
    log(f"[ref-board] downloading {url}")
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(url, download=True)
    if info.get("_type") == "playlist" and info.get("entries"):
        info = info["entries"][0]
    src = dest / "source.mp4"
    if not src.exists():
        cands = sorted(dest.glob("source.*"))
        if not cands:
            raise P1MError("download finished but no video file was written")
        run(ffmpeg_base() + ["-i", str(cands[0]), "-c", "copy", str(src)])
    shutil.rmtree(dest / ".dl", ignore_errors=True)
    meta = {"url": url, "id": info.get("id"), "uploader": info.get("uploader") or info.get("channel"),
            "upload_date": info.get("upload_date"),
            "description": (info.get("description") or "")[:500]}
    write_json(dest / "info.json", meta)
    return meta


def probe(path: Path) -> dict:
    j = json.loads(subprocess.run(
        [require_tool("ffprobe"), "-v", "error", "-show_entries",
         "stream=codec_type,width,height,r_frame_rate,avg_frame_rate:format=duration", "-of", "json", str(path)],
        capture_output=True, text=True).stdout)
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    num, den = (int(x) for x in v["avg_frame_rate"].split("/"))
    return {"width": v["width"], "height": v["height"], "fps": round(num / den, 3) if den else 30.0,
            "duration": float(j["format"]["duration"]),
            "has_audio": any(s["codec_type"] == "audio" for s in j["streams"])}


def frame_times(path: Path) -> list[float]:
    out = subprocess.run([require_tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "frame=pts_time,best_effort_timestamp_time", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout
    ts = []
    for line in out.splitlines():
        vals = [x for x in line.split(",") if x and x != "N/A"]
        if vals:
            ts.append(float(vals[0]))
    return ts


def extract_every_frame(path: Path, out: Path) -> list[Path]:
    """Every decoded frame at full resolution (passthrough: no frames dropped or duplicated)."""
    out.mkdir(parents=True, exist_ok=True)
    run(ffmpeg_base() + ["-i", str(path), "-fps_mode", "passthrough", "-q:v", "2", str(out / "%05d.jpg")])
    return sorted(out.glob("*.jpg"))


# ------------------------------------------------------------------ per-frame measurement
_ORB = None


def _transform(prev: np.ndarray, cur: np.ndarray) -> dict | None:
    """Similarity transform prev -> cur (scale, rotation, dx, dy in frame fractions) from ORB matches."""
    global _ORB
    if _ORB is None:
        _ORB = cv2.ORB_create(1500)
    k1, d1 = _ORB.detectAndCompute(prev, None)
    k2, d2 = _ORB.detectAndCompute(cur, None)
    if d1 is None or d2 is None or len(k1) < 25 or len(k2) < 25:
        return None
    matches = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(d1, d2)
    if len(matches) < 20:
        return None
    p1 = np.float32([k1[m.queryIdx].pt for m in matches])
    p2 = np.float32([k2[m.trainIdx].pt for m in matches])
    M, inl = cv2.estimateAffinePartial2D(p1, p2, method=cv2.RANSAC, ransacReprojThreshold=2.0)
    if M is None or inl is None or inl.sum() < 15:
        return None
    s = float(np.hypot(M[0, 0], M[1, 0]))
    h, w = prev.shape[:2]
    # translation of the frame centre, normalised
    c = np.array([w / 2, h / 2, 1.0])
    cx, cy = M @ c
    return {"scale": round(s, 4), "rot": round(float(np.degrees(np.arctan2(M[1, 0], M[0, 0]))), 3),
            "dx": round(float((cx - w / 2) / w), 4), "dy": round(float((cy - h / 2) / h), 4),
            "inliers": int(inl.sum()), "inlier_frac": round(float(inl.mean()), 3)}


def measure_frames(files: list[Path], times: list[float], width: int = 360, log=print) -> list[dict]:
    rows, prev_g, prev_hist = [], None, None
    for i, f in enumerate(files):
        im = cv2.imread(str(f))
        h0, w0 = im.shape[:2]
        sm = cv2.resize(im, (width, int(h0 * width / w0)), interpolation=cv2.INTER_AREA)
        g = cv2.cvtColor(sm, cv2.COLOR_BGR2GRAY)
        lab = cv2.cvtColor(sm, cv2.COLOR_BGR2LAB).astype(np.float32)
        hsv = cv2.cvtColor(sm, cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([hsv], [0, 1], None, [30, 16], [0, 180, 0, 256])
        cv2.normalize(hist, hist)
        L = lab[..., 0] * 100 / 255
        row = {"i": i + 1, "t": round(times[i] if i < len(times) else i / 30.0, 4),
               "luma": round(float(L.mean()), 2), "contrast": round(float(L.std()), 2),
               "black": round(float(np.percentile(L, 1)), 1), "white": round(float(np.percentile(L, 99)), 1),
               "sat": round(float(hsv[..., 1].mean() / 255), 3),
               "a": round(float(lab[..., 1].mean() - 128), 2), "b": round(float(lab[..., 2].mean() - 128), 2),
               "sharp": round(float(cv2.Laplacian(g, cv2.CV_64F).var()), 1)}
        if prev_g is not None:
            row["hist_diff"] = round(float(cv2.compareHist(prev_hist, hist, cv2.HISTCMP_BHATTACHARYYA)), 4)
            row["pix_diff"] = round(float(np.abs(g.astype(np.int16) - prev_g.astype(np.int16)).mean()), 2)
            row["xf"] = _transform(prev_g, g)
        rows.append(row)
        prev_g, prev_hist = g, hist
        if log and (i + 1) % 150 == 0:
            log(f"  [measure] {i + 1}/{len(files)} frames")
    return rows


def find_cuts(rows: list[dict]) -> list[dict]:
    """Hard cuts = histogram jump far above the local level with no reliable frame-to-frame transform.
    Each cut also records whether the next shot is the same set-up re-framed (jump-cut zoom)."""
    d = np.array([r.get("hist_diff", 0.0) for r in rows])
    cuts = []
    for k in range(1, len(rows)):
        lo, hi = max(1, k - 15), min(len(rows), k + 16)
        local = np.median(d[lo:hi])
        xf = rows[k].get("xf")
        tracked = xf is not None and xf["inlier_frac"] > 0.35 and abs(xf["scale"] - 1) < 0.06
        if d[k] > max(0.22, local * 3 + 0.08) and not tracked:
            cuts.append({"frame": rows[k]["i"], "t": rows[k]["t"], "score": round(float(d[k]), 3)})
    # merge cuts closer than 3 frames (flash / dissolve frames)
    merged = []
    for c in cuts:
        if merged and c["frame"] - merged[-1]["frame"] <= 2:
            merged[-1]["span"] = c["frame"] - merged[-1]["frame"] + 1
            continue
        merged.append(c)
    return merged


def classify_transitions(rows: list[dict], cuts: list[dict], files: list[Path], width: int = 360) -> None:
    """Label each cut: hard / flash (bright frame) / dip (dark frame) / blur (soft frames around the cut) /
    whip (big translation into the cut) / zoom-cut (same set-up, re-framed: scale between the shots)."""
    by_i = {r["i"]: r for r in rows}
    med_sharp = float(np.median([r["sharp"] for r in rows]))
    for c in cuts:
        k = c["frame"]
        a, b = by_i.get(k - 1), by_i.get(k)
        kinds = []
        lum = [by_i[j]["luma"] for j in range(k - 2, k + 3) if j in by_i]
        if lum and max(lum) > 85 and max(lum) - min(lum) > 25:
            kinds.append("flash")
        if lum and min(lum) < 8:
            kinds.append("dip_black")
        sh = [by_i[j]["sharp"] for j in range(k - 2, k + 2) if j in by_i]
        if sh and min(sh) < 0.25 * med_sharp:
            kinds.append("blur")
        mv = [by_i[j].get("xf") for j in range(k - 3, k) if j in by_i]
        if any(x and (abs(x["dx"]) > 0.06 or abs(x["dy"]) > 0.06) for x in mv):
            kinds.append("whip")
        # same set-up re-framed?
        if a and b:
            ga = cv2.cvtColor(cv2.resize(cv2.imread(str(files[k - 2])), (width, int(width * 16 / 9))),
                              cv2.COLOR_BGR2GRAY)
            gb = cv2.cvtColor(cv2.resize(cv2.imread(str(files[k - 1])), (width, int(width * 16 / 9))),
                              cv2.COLOR_BGR2GRAY)
            xf = _transform(ga, gb)
            if xf and xf["inlier_frac"] > 0.2 and xf["inliers"] > 25:
                c["across"] = xf
                if abs(xf["scale"] - 1) > 0.04:
                    kinds.append("zoom_in_cut" if xf["scale"] > 1 else "zoom_out_cut")
                else:
                    kinds.append("jump_cut")
        c["kind"] = kinds or ["hard"]


def camera_moves(rows: list[dict], cuts: list[dict], min_change: float = 0.03) -> list[dict]:
    """Per shot: cumulative scale / pan / roll from the frame-to-frame transforms, and discrete moves.
    A move = a run of frames scaling the same way faster than 0.4 %/frame (gaps <= 2 frames merged), kept when the
    total change is >= 3 %. Each move reports start/end frame, duration, total scale, peak speed and roll.
    Frames with unreliable transforms (inliers < 25 %, e.g. heavy blur or a full-frame text slam) count as 1.0."""
    bounds = [1] + [c["frame"] for c in cuts] + [rows[-1]["i"] + 1]
    shots = []
    for s, e in zip(bounds[:-1], bounds[1:]):
        seg = [r for r in rows if s <= r["i"] < e]
        steps = []
        for r in seg[1:]:
            xf = r.get("xf")
            ok = xf and xf["inlier_frac"] > 0.25 and 0.8 < xf["scale"] < 1.25
            steps.append({"i": r["i"], "t": r["t"], "ls": float(np.log(xf["scale"])) if ok else 0.0,
                          "rot": xf["rot"] if ok else 0.0, "dx": xf["dx"] if ok else 0.0, "dy": xf["dy"] if ok else 0.0})
        ev, k = [], 0
        while k < len(steps):
            sgn = np.sign(steps[k]["ls"])
            if abs(steps[k]["ls"]) < 0.004:
                k += 1
                continue
            j, gap = k, 0
            while j + 1 < len(steps) and gap <= 2:
                nxt = steps[j + 1]["ls"]
                if np.sign(nxt) == sgn and abs(nxt) >= 0.004:
                    j, gap = j + 1, 0
                elif gap < 2 and j + 2 < len(steps) and np.sign(steps[j + 2]["ls"]) == sgn and abs(steps[j + 2]["ls"]) >= 0.004:
                    j, gap = j + 2, 0
                else:
                    break
            run = steps[k:j + 1]
            total = float(np.exp(sum(x["ls"] for x in run)))
            if abs(total - 1) >= min_change:
                ev.append({"kind": "zoom_in" if total > 1 else "zoom_out", "start_frame": run[0]["i"] - 1,
                           "end_frame": run[-1]["i"], "t": round(run[0]["t"], 3),
                           "frames": len(run) + 1, "dur_s": round(run[-1]["t"] - run[0]["t"] + 1 / 30, 3),
                           "scale_change": round(total, 3),
                           "peak_pct_per_frame": round(100 * max(abs(np.exp(x["ls"]) - 1) for x in run), 1),
                           "roll_deg": round(sum(x["rot"] for x in run), 2)})
            k = j + 1
        sc = float(np.exp(sum(x["ls"] for x in steps)))
        dxs = [x["dx"] for x in steps]
        jitter = float(np.std(np.diff(dxs))) if len(dxs) > 4 else 0.0
        shot = {"start_frame": s, "end_frame": e - 1, "t0": seg[0]["t"], "t1": seg[-1]["t"],
                "frames": len(seg), "zoom_total": round(sc, 3), "pan_x": round(sum(dxs), 3),
                "pan_y": round(sum(x["dy"] for x in steps), 3), "roll_total": round(sum(x["rot"] for x in steps), 2),
                "jitter": round(jitter, 4), "events": ev,
                "grade": {kk: round(float(np.median([r[kk] for r in seg])), 2)
                          for kk in ("luma", "contrast", "black", "white", "sat", "a", "b")}}
        if jitter > 0.004:
            shot["shake"] = True
        shots.append(shot)
    return shots


def recompute_camera(d: Path) -> dict:
    """Re-derive shots / moves from an existing measure.json (no re-measuring)."""
    m = json.loads((d / "measure.json").read_text(encoding="utf-8"))
    m["shots"] = camera_moves(m["per_frame"], m["cuts"])
    write_json(d / "measure.json", m)
    (d / "measure.md").write_text(summary_md(m), encoding="utf-8")
    return m


def dominant_colours(files: list[Path], k: int = 8) -> list[dict]:
    """k-means over pixels from ~12 frames spread across the reel (grade palette, not text colours)."""
    pick = files[:: max(1, len(files) // 12)][:12]
    px = []
    for f in pick:
        im = cv2.resize(cv2.imread(str(f)), (90, 160), interpolation=cv2.INTER_AREA)
        px.append(im.reshape(-1, 3))
    data = np.float32(np.vstack(px))
    _, lab, cen = cv2.kmeans(data, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5), 3,
                             cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(lab.ravel(), minlength=k)
    out = [{"hex": "#{:02X}{:02X}{:02X}".format(int(c[2]), int(c[1]), int(c[0])),
            "share": round(float(n / counts.sum()), 3)} for c, n in zip(cen, counts)]
    return sorted(out, key=lambda x: -x["share"])


def every_frame_sheets(files: list[Path], times: list[float], out: Path, cols: int = 10, rows: int = 6,
                       thumb_w: int = 144) -> list[Path]:
    """Contact sheets of EVERY frame, labelled with frame number and time."""
    out.mkdir(parents=True, exist_ok=True)
    per, sheets = cols * rows, []
    for k in range(0, len(files), per):
        tiles = []
        for j, f in enumerate(files[k:k + per]):
            n = k + j
            im = cv2.imread(str(f))
            im = cv2.resize(im, (thumb_w, int(im.shape[0] * thumb_w / im.shape[1])), interpolation=cv2.INTER_AREA)
            cv2.rectangle(im, (0, 0), (thumb_w, 15), (0, 0, 0), -1)
            t = times[n] if n < len(times) else n / 30
            cv2.putText(im, f"#{n + 1} {t:.2f}s", (2, 11), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (0, 255, 255), 1,
                        cv2.LINE_AA)
            tiles.append(im)
        while len(tiles) < per:
            tiles.append(np.zeros_like(tiles[0]))
        grid = np.vstack([np.hstack(tiles[r * cols:(r + 1) * cols]) for r in range(rows)])
        p = out / f"frames_{k // per + 1:02d}.jpg"
        cv2.imwrite(str(p), grid, [cv2.IMWRITE_JPEG_QUALITY, 85])
        sheets.append(p)
    return sheets


def summary_md(m: dict) -> str:
    L = [f"# Frame-by-frame measurement: {m['id']}", "",
         f"{m['probe']['width']}x{m['probe']['height']}, {m['probe']['fps']} fps, {m['probe']['duration']:.2f} s, "
         f"{m['frames']} frames. Source: {m['url']}", "",
         f"## Cuts ({len(m['cuts'])}; {m['shots_per_10s']} shots / 10 s)"]
    for c in m["cuts"]:
        L.append(f"- #{c['frame']} {c['t']:.2f}s  {', '.join(c['kind'])}  (score {c['score']})"
                 + (f"  across-cut scale {c['across']['scale']}" if c.get("across") else ""))
    L += ["", "## Shots: camera and grade"]
    for s in m["shots"]:
        g = s["grade"]
        ev = "; ".join(f"{e['kind']} x{e['scale_change']} #{e['start_frame']}-{e['end_frame']} ({e['t']:.2f}s, "
                       f"{e['frames']} f, peak {e['peak_pct_per_frame']}%/f, roll {e['roll_deg']}°)" for e in s["events"])
        L.append(f"- #{s['start_frame']}-{s['end_frame']} ({s['t0']:.2f}-{s['t1']:.2f}s): zoom x{s['zoom_total']}"
                 f" pan ({s['pan_x']}, {s['pan_y']}) roll {s['roll_total']}° {'SHAKE' if s.get('shake') else ''}"
                 f" | {ev or 'no punch'} | L {g['luma']} C {g['contrast']} black {g['black']} white {g['white']}"
                 f" sat {g['sat']} a {g['a']} b {g['b']}")
    L += ["", "## Grade palette (k-means of the footage)",
          ", ".join(f"{c['hex']} {c['share']:.0%}" for c in m["palette"])]
    return "\n".join(L) + "\n"


def fetch_and_measure(url: str, temp_root: Path = TEMP_ROOT, analyze: bool = True, log=print) -> Path:
    rid = reel_id(url)
    d = temp_root / rid
    src = d / "source.mp4"
    if not src.exists():
        download(url, d, log=log)
    meta = json.loads((d / "info.json").read_text(encoding="utf-8")) if (d / "info.json").exists() else {"url": url}
    info = probe(src)
    log(f"[ref-board] {rid}: {info['width']}x{info['height']} {info['fps']} fps {info['duration']:.2f}s")
    fdir = d / "frames"
    files = sorted(fdir.glob("*.jpg")) if fdir.exists() else []
    if not files:
        files = extract_every_frame(src, fdir)
    times = frame_times(src)
    log(f"  extracted {len(files)} frames -> {fdir}")
    rows = measure_frames(files, times, log=log)
    cuts = find_cuts(rows)
    classify_transitions(rows, cuts, files)
    shots = camera_moves(rows, cuts)
    m = {"id": rid, "url": url, "uploader": meta.get("uploader"), "probe": info, "frames": len(files),
         "frames_dir": str(fdir), "cuts": cuts, "shots_per_10s": round(10 * (len(cuts) + 1) / info["duration"], 2),
         "shots": shots, "palette": dominant_colours(files), "per_frame": rows}
    sheets = every_frame_sheets(files, times, d / "sheets")
    m["sheets"] = [str(p) for p in sheets]
    write_json(d / "measure.json", m)
    (d / "measure.md").write_text(summary_md(m), encoding="utf-8")
    log(f"  cuts {len(cuts)}, shots {len(shots)}, {len(sheets)} every-frame sheets -> {d / 'measure.md'}")
    if analyze:
        from .reference import analyze_reference
        analyze_reference(src, d / "analysis", log=log)
    return d


# ------------------------------------------------------------------ board render + final check
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _lab_of_hex(h: str) -> np.ndarray:
    bgr = np.uint8([[[int(h[5:7], 16), int(h[3:5], 16), int(h[1:3], 16)]]])
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)[0, 0] * np.float32([100 / 255, 1, 1]) \
        - np.float32([0, 128, 128])


def check_board(board: dict, frames_dir: Path, n_frames: int) -> list[str]:
    """The final check: every section present; each has a breakdown frame, 3 principles, references and a core
    rule (or says why it doesn't apply); every frame cited exists; every rule cites evidence; colours sampled
    from a frame actually match it (ΔE <= 14); timestamps inside the video."""
    errs = []
    secs = {s.get("id"): s for s in board.get("sections", [])}
    for sid in SECTION_IDS:
        s = secs.get(sid)
        if not s:
            errs.append(f"section {sid} ({SECTION_TITLES[sid]}) is missing")
            continue
        if s.get("status") == "not_in_reference":
            if not s.get("why_not"):
                errs.append(f"section {sid}: marked not_in_reference without why_not")
            if not s.get("rule"):
                errs.append(f"section {sid}: needs a rule even when absent (e.g. 'don't add X in this style')")
            continue
        if s.get("groups"):
            if len(s["groups"]) < 2 or any(not g.get("frames") for g in s["groups"]):
                errs.append(f"section {sid}: library needs >= 2 groups, each with frames")
            if not s.get("rule"):
                errs.append(f"section {sid}: no core rule")
            continue
        if not s.get("breakdown", {}).get("frame"):
            errs.append(f"section {sid}: no breakdown frame")
        if len(s.get("principles", [])) != 3:
            errs.append(f"section {sid}: needs exactly 3 principle cards (like the Figma board)")
        if not s.get("reference"):
            errs.append(f"section {sid}: no reference frames")
        if not s.get("rule"):
            errs.append(f"section {sid}: no core rule")
        ann = s.get("breakdown", {}).get("annotate", {})
        for k in ("what", "why", "how"):
            if not ann.get(k):
                errs.append(f"section {sid}: annotate.{k} is empty")
    cited = []
    for s in board.get("sections", []):
        if s.get("breakdown", {}).get("frame"):
            cited.append((s["id"], s["breakdown"]["frame"]))
        cited += [(s["id"], r["frame"]) for r in s.get("reference", [])]
        cited += [(s["id"], f) for g in s.get("groups", []) for f in g["frames"]]
    for h in board.get("hook_timeline", []):
        if h.get("frame"):
            cited.append(("hook_timeline", h["frame"]))
    if board.get("placement", {}).get("frame"):
        cited.append(("placement", board["placement"]["frame"]))
    for r in board.get("rules", []):
        if not r.get("evidence"):
            errs.append(f"rule '{r.get('rule', '')[:50]}' cites no evidence frames")
        cited += [("rules", f) for f in r.get("evidence", [])]
    for where, f in cited:
        if not (1 <= int(f) <= n_frames) or not (frames_dir / f"{int(f):05d}.jpg").exists():
            errs.append(f"{where}: frame #{f} does not exist")
    for c in board.get("palette", []) + board.get("gradients", []):
        for key in ("hex", "from", "to"):
            if key in c and not HEX.match(c[key]):
                errs.append(f"colour {c.get('name')}: bad hex {c[key]}")
        smp = c.get("sample")   # [frame, x_frac, y_frac] where `hex` was read
        if smp and "hex" in c:
            p = frames_dir / f"{int(smp[0]):05d}.jpg"
            if p.exists():
                im = cv2.imread(str(p))
                h, w = im.shape[:2]
                x, y = int(smp[1] * w), int(smp[2] * h)
                patch = im[max(0, y - 2):y + 3, max(0, x - 2):x + 3].reshape(-1, 3).mean(0)
                got = "#{:02X}{:02X}{:02X}".format(int(patch[2]), int(patch[1]), int(patch[0]))
                de = float(np.linalg.norm(_lab_of_hex(got) - _lab_of_hex(c["hex"])))
                if de > 14:
                    errs.append(f"colour {c.get('name')} {c['hex']}: frame #{smp[0]} at ({smp[1]},{smp[2]}) "
                                f"reads {got} (dE {de:.0f})")
    return errs


def _thumb_uri(frames_dir: Path, f: int, width: int, cache: dict) -> str:
    key = (f, width)
    if key not in cache:
        im = cv2.imread(str(frames_dir / f"{int(f):05d}.jpg"))
        im = cv2.resize(im, (width, int(im.shape[0] * width / im.shape[1])), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 82])
        cache[key] = "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()
    return cache[key]


def _e(s) -> str:
    return html.escape(str(s or ""))


def _fmt_t(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:05.2f}"


def render_board(board_path: Path, out_dir: Path | None = None, log=print) -> dict:
    board_path = Path(board_path)
    board = json.loads(board_path.read_text(encoding="utf-8"))
    tmp = Path(board["meta"]["temp_dir"])
    m = json.loads((tmp / "measure.json").read_text(encoding="utf-8"))
    frames_dir = Path(m["frames_dir"])
    times = {r["i"]: r["t"] for r in m["per_frame"]}
    errs = check_board(board, frames_dir, m["frames"])
    out_dir = Path(out_dir or board_path.parent)
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {"ok": not errs, "errors": errs}
    write_json(out_dir / "check.json", report)
    if errs:
        for e in errs:
            log(f"  CHECK FAILED: {e}")
        return report
    # keep the cited frames next to the board (the temp folder can be deleted later)
    keep = out_dir / "frames"
    keep.mkdir(exist_ok=True)
    cited = set()
    for s in board["sections"]:
        if s.get("breakdown", {}).get("frame"):
            cited.add(int(s["breakdown"]["frame"]))
        cited |= {int(r["frame"]) for r in s.get("reference", [])}
        cited |= {int(f) for g in s.get("groups", []) for f in g["frames"]}
    for r in board.get("rules", []):
        cited |= {int(f) for f in r.get("evidence", [])}
    cited |= {int(h["frame"]) for h in board.get("hook_timeline", []) if h.get("frame")}
    if board.get("placement", {}).get("frame"):
        cited.add(int(board["placement"]["frame"]))
    for extra in ("placement_frame", "hero_frame"):
        if board.get("meta", {}).get(extra):
            cited.add(int(board["meta"][extra]))
    for f in sorted(cited):
        shutil.copy2(frames_dir / f"{f:05d}.jpg", keep / f"{f:05d}.jpg")
    frag = board_html(board, m, frames_dir, times)
    (out_dir / "board.artifact.html").write_text(frag, encoding="utf-8")       # publish this one
    (out_dir / "board.html").write_text(   # open locally in any browser
        "<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' "
        "content='width=device-width,initial-scale=1'></head><body>" + frag + "</body></html>", encoding="utf-8")
    (out_dir / "style_guide.md").write_text(style_guide_md(board, m, times), encoding="utf-8")
    write_json(out_dir / "style_tokens.json", board.get("tokens", {}))
    log(f"  -> {out_dir / 'board.html'} ({len(cited)} frames), style_guide.md, style_tokens.json")
    return report


def style_guide_md(board: dict, m: dict, times: dict) -> str:
    meta = board["meta"]
    L = [f"# Style guide: {meta['title']}", "",
         f"Reference: {meta.get('source_url')} ({m['probe']['width']}x{m['probe']['height']}, "
         f"{m['probe']['fps']} fps, {m['probe']['duration']:.1f} s, {m['frames']} frames analysed). "
         f"Board version {meta.get('version')}.", "", meta.get("summary", ""), "",
         "Use this file to rebuild the style 1:1 on new footage. Techniques only: never copy the creator's "
         "branding, logos, handles or exact copy. Every rule cites frames (frame number @ time) from the board.", ""]
    for s in board["sections"]:
        L.append(f"## {s['id']} · {SECTION_TITLES.get(s['id'], s.get('title'))}")
        if s.get("status") == "not_in_reference":
            L += [f"*Not used in this reel.* {s['why_not']}", "", f"**Rule:** {s['rule']}", ""]
            continue
        if s.get("groups"):
            for g in s["groups"]:
                L.append(f"- **{g['title']}:** " + ", ".join(f"#{f}" for f in g["frames"]) + f" ({g.get('note', '')})")
            for k, v in (s.get("notes") or {}).items():
                L.append(f"- **{k}:** {v}")
            L += ["", f"**Core rule:** {s['rule']}", ""]
            continue
        for p in s["principles"]:
            L.append(f"- **{p['heading']}:** {p['body']}")
        refs = ", ".join(f"#{r['frame']} @ {times.get(int(r['frame']), 0):.2f}s ({r.get('label', '')})"
                         for r in s.get("reference", []))
        L += ["", f"Frames: {refs}", "", f"**Core rule:** {s['rule']}", ""]
    if board.get("rules"):
        L += ["## Rulebook (do this, in this order of priority)"]
        for r in board["rules"]:
            ev = ", ".join(f"#{f}" for f in r["evidence"])
            L.append(f"- [{r.get('confidence', 'observed')}] {r['rule']} ({ev})")
        L.append("")
    if board.get("tokens"):
        L += ["## Tokens", "```json", json.dumps(board["tokens"], indent=2), "```", ""]
    if board.get("engine"):
        L += ["## How to rebuild it in the engine"] + [f"- {x}" for x in board["engine"]] + [""]
    if board.get("open_questions"):
        L += ["## Open questions / not measurable"] + [f"- {x}" for x in board["open_questions"]] + [""]
    return "\n".join(L)


CSS = """
:root{--peach:#FFF1EC;--peachink:#2A2420;--bg:#EEF0F3;--card:#FFFFFF;--ink:#161B26;--muted:#5D6677;--soft:#F3F4F7;--line:#E3E6EB;--accent:#C2432A;
--dark:#15171C;--dark2:#1E2128;--darkink:#F2F4F7;--darkmuted:#9AA3B2;--chip:#0E1014}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0D0F13;--card:#171A20;--ink:#ECEFF4;
--muted:#9AA3B2;--soft:#1F232B;--line:#2A2F38;--accent:#FF7A5C;--dark:#0A0B0E;--dark2:#14161B;--chip:#050607;
--peach:#2A1C17;--peachink:#F3E6E0;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#0D0F13;--card:#171A20;--ink:#ECEFF4;--muted:#9AA3B2;--soft:#1F232B;--line:#2A2F38;
--accent:#FF7A5C;--dark:#0A0B0E;--dark2:#14161B;--chip:#050607;--peach:#2A1C17;--peachink:#F3E6E0;color-scheme:dark}
*{box-sizing:border-box}html,body{margin:0}body{background:var(--bg);color:var(--ink);
font:15px/1.5 Inter,system-ui,-apple-system,Segoe UI,Roboto,sans-serif;padding-block:32px 64px;
padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
a{color:var(--accent);word-break:break-all}.grid3>div,.place>div{min-width:0}
.wrap{max-width:1180px;margin:0 auto}
h1{font-size:34px;line-height:1.15;margin:6px 0 8px;letter-spacing:-.02em}h2{font-size:26px;margin:4px 0 6px;letter-spacing:-.015em}
h3{font-size:18px;margin:0 0 12px}h4{font-size:16px;margin:0 0 6px}
.eyebrow{font-size:12px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--accent)}
.muted{color:var(--muted)}.small{font-size:13px}
.head{display:grid;grid-template-columns:1fr 300px;gap:24px;align-items:start;margin-bottom:28px}
.meta{display:flex;flex-wrap:wrap;gap:8px 18px;font-size:12px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;margin-top:12px}
.passes{background:var(--peach);border-radius:14px;padding:16px 18px;font-size:13px;color:var(--peachink)}
.card{background:var(--card);border-radius:18px;padding:28px;margin:0 0 24px;border:1px solid var(--line)}
.grid3{display:grid;grid-template-columns:240px 1fr 384px;gap:32px;margin-top:22px}
.shot{position:relative;border-radius:10px;overflow:hidden;background:#000;aspect-ratio:9/16}
.shot img{width:100%;height:100%;object-fit:cover;display:block}
.shot .tag{position:absolute;left:6px;top:6px;background:rgba(0,0,0,.66);color:#fff;font-size:11px;
font-weight:600;padding:2px 6px;border-radius:6px}
.shot .cap{position:absolute;left:0;right:0;bottom:0;padding:18px 7px 6px;font-size:11px;line-height:1.3;color:#fff;
background:linear-gradient(transparent,rgba(0,0,0,.82))}
.note{background:var(--soft);border-radius:12px;padding:16px 18px;margin-bottom:14px}
.note p{margin:0;font-size:13px;color:var(--muted);white-space:pre-line}
.refs{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.ann{font-size:12.5px;color:var(--muted);margin-top:14px}.ann b{color:var(--ink)}
.source{background:var(--soft);border-radius:12px;padding:16px 20px;margin-top:22px;font-size:14px}
.source b{font-weight:700}
.absent{border:1px dashed var(--line);border-radius:12px;padding:18px;margin-top:18px;color:var(--muted)}
.panel{background:var(--dark);color:var(--darkink);border-radius:18px;padding:24px;margin-bottom:24px}
.panel h3{color:var(--darkink)}.panel .muted{color:var(--darkmuted)}
.sw{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:10px}
.sw div{border-radius:10px;overflow:hidden;background:var(--dark2);font-size:12px}
.sw i{display:block;height:48px}.sw span{display:block;padding:6px 8px}
.tl{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:12px 0}
.tl div{border-radius:10px;padding:10px;font-size:12.5px;background:var(--dark2)}
.tl b{display:block;font-size:13px;margin-bottom:4px}
.rules li{margin:0 0 8px}.conf{font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.05em;
padding:1px 6px;border-radius:5px;background:var(--soft);color:var(--muted);margin-right:6px}
.lib{display:grid;grid-template-columns:repeat(8,1fr);gap:8px;margin:8px 0 18px}
.place{display:grid;grid-template-columns:260px 1fr;gap:24px;align-items:start}
table{border-collapse:collapse;width:100%;font-size:13px}td,th{border-bottom:1px solid var(--line);padding:7px 6px;text-align:left;vertical-align:top}
.panel td,.panel th{border-color:#2C3038}
.zones{position:absolute;inset:0}.zones i{position:absolute;border:1.5px solid #FF7A5C;background:rgba(255,122,92,.16);border-radius:3px}
.zones .safe{border:1.5px dashed #6CE0A0;background:none}
@media (max-width:980px){.grid3{grid-template-columns:1fr 1fr}.grid3>div:last-child{grid-column:1/-1}
.head{grid-template-columns:1fr}.lib{grid-template-columns:repeat(4,1fr)}.place{grid-template-columns:1fr}}
@media (max-width:620px){body{padding-block:20px 48px}.card{padding:18px}.grid3{grid-template-columns:1fr}
.tl{grid-template-columns:1fr 1fr}h1{font-size:27px}.lib{grid-template-columns:repeat(3,1fr)}}
"""


def board_html(board: dict, m: dict, frames_dir: Path, times: dict) -> str:
    cache: dict = {}
    meta = board["meta"]

    def shot(f, label="", cap="", w=360, zones=None):
        t = times.get(int(f), 0)
        z = ""
        if zones:
            z = '<div class="zones">' + "".join(
                f'<i class="{zz.get("cls", "")}" style="left:{zz["x"] * 100:.1f}%;top:{zz["y"] * 100:.1f}%;'
                f'width:{zz["w"] * 100:.1f}%;height:{zz["h"] * 100:.1f}%"></i>' for zz in zones) + "</div>"
        return (f'<figure class="shot" style="margin:0"><img loading="lazy" alt="frame {int(f)}" '
                f'src="{_thumb_uri(frames_dir, f, w, cache)}">{z}<span class="tag">#{int(f)} · {_fmt_t(t)}</span>'
                + (f'<figcaption class="cap">{_e(cap or label)}</figcaption>' if (cap or label) else "")
                + "</figure>")

    H = [f"<title>{_e(meta.get('short_title', 'Reel Style Board'))}</title>"
         '<meta name="claude:viewport-fit-sides" content="cover">'
         f"<style>{CSS}</style><div class='wrap'>"]
    H.append(f"""<div class="head"><div><div class="eyebrow">Editing style · reference &amp; rules</div>
<h1>{_e(meta['title'])}</h1><div class="muted">{_e(meta.get('summary'))}</div>
<div class="meta"><span>Style / creator [{_e(meta.get('style_name'))}]</span><span>Format [9:16 vertical,
{m['probe']['width']}×{m['probe']['height']}, {m['probe']['fps']:g} fps]</span><span>Length [{m['probe']['duration']:.1f} s ·
{m['frames']} frames analysed]</span><span>Version [{_e(meta.get('version'))}]</span></div></div>
<div class="passes"><b>Built in 3 passes</b><br>01 Collect every frame + timestamps ({m['frames']} frames, measured)<br>
02 Explain what happens and why (frame-cited)<br>03 Summarise rules + exceptions → style_guide.md<br>
<span class="small">Source: <a href="{_e(meta.get('source_url'))}">{_e(meta.get('source_url'))}</a></span></div></div>""")

    for s in board["sections"]:
        sid = s["id"]
        H.append(f'<section class="card" id="s{sid}"><div class="eyebrow">Step {sid}</div>'
                 f'<h2>{_e(s.get("title") or SECTION_TITLES.get(sid))}</h2><div class="muted">{_e(s.get("description"))}</div>')
        if s.get("status") == "not_in_reference":
            H.append(f'<div class="absent"><b>Not used in this reel.</b> {_e(s["why_not"])}'
                     + ("<div class='refs' style='margin-top:14px;grid-template-columns:repeat(6,1fr)'>"
                        + "".join(shot(r["frame"], r.get("label", ""), w=200) for r in s.get("reference", []))
                        + "</div>" if s.get("reference") else "") + "</div>")
            H.append(f'<div class="source"><b>Core rule</b> [{_e(s["rule"])}]</div></section>')
            continue
        if s.get("groups"):
            for g in s["groups"]:
                H.append(f'<h3 style="margin-top:22px">{_e(g["title"])} <span class="muted small">[{_e(g.get("note", ""))}]</span></h3>'
                         '<div class="lib">' + "".join(shot(f, w=200) for f in g["frames"]) + "</div>")
            if s.get("notes"):
                H.append('<div class="note"><h4>Library notes</h4><p>' + "<br>".join(
                    f"<b>{_e(k.upper())}:</b> {_e(v)}" for k, v in s["notes"].items()) + "</p></div>")
            H.append(f'<div class="source"><b>Core rule</b> [{_e(s["rule"])}]</div></section>')
            continue
        b = s["breakdown"]
        ann = b.get("annotate", {})
        H.append('<div class="grid3"><div><h3>The breakdown</h3>' + shot(b["frame"], cap=b.get("caption", ""), w=480)
                 + f'<h4 style="margin-top:16px">Annotated example</h4><div class="ann"><b>WHAT:</b> {_e(ann.get("what"))}<br>'
                 f'<b>WHY:</b> {_e(ann.get("why"))}<br><b>HOW:</b> {_e(ann.get("how"))}</div></div>')
        H.append('<div><h3>The principles</h3>' + "".join(
            f'<div class="note"><h4>{_e(p["heading"])}</h4><p>{_e(p["body"])}</p></div>' for p in s["principles"])
            + "</div>")
        H.append('<div><h3>The full reference board</h3><div class="refs">'
                 + "".join(shot(r["frame"], r.get("label", ""), w=240) for r in s.get("reference", [])[:9])
                 + f'</div><p class="muted" style="margin-top:14px">{_e(s.get("reference_note") or "Look for the repeated pattern, not just the most striking example.")}</p></div></div>')
        H.append(f'<div class="source"><b>Source &amp; takeaway</b><br>VIDEO / URL [{_e(meta.get("source_url"))}] • '
                 f'TIMESTAMP [{_e(s.get("timestamp", "whole video"))}] • CORE RULE [{_e(s["rule"])}]</div></section>')

    # side panels (the Figma board's right/left columns)
    if board.get("hook_timeline"):
        H.append('<section class="panel"><h3>Hook timeline (first 5 s) · this reel</h3><div class="tl">'
                 + "".join(f'<div><b>{_e(h["beat"])} · {_e(h["window"])}</b>{_e(h["what"])}</div>'
                           for h in board["hook_timeline"]) + "</div>"
                 + ('<div class="refs" style="grid-template-columns:repeat(4,1fr)">' + "".join(
                     shot(h["frame"], w=200) for h in board["hook_timeline"] if h.get("frame")) + "</div>")
                 + "</section>")
    if board.get("placement"):
        p = board["placement"]
        H.append('<section class="panel"><h3>9:16 caption placement guide · measured</h3><div class="place"><div>'
                 + shot(p["frame"], w=360, zones=p.get("zones")) + f'</div><div><p class="muted">{_e(p.get("note"))}</p>'
                 + "<table><tr><th>Zone</th><th>Used for</th><th>Measured</th></tr>" + "".join(
                     f"<tr><td>{_e(r['zone'])}</td><td>{_e(r['use'])}</td><td>{_e(r['measured'])}</td></tr>"
                     for r in p.get("table", [])) + "</table></div></div></section>")
    if board.get("palette") or board.get("gradients"):
        H.append('<section class="panel"><h3>Colour palette · sampled from frames</h3><div class="sw">' + "".join(
            f'<div><i style="background:{c["hex"]}"></i><span><b>{_e(c["name"])}</b><br>{c["hex"]}'
            + (f' · #{c["sample"][0]}' if c.get("sample") else "") + "</span></div>" for c in board.get("palette", []))
            + "</div>")
        if board.get("gradients"):
            H.append('<h3 style="margin-top:20px">Gradient presets</h3><div class="sw">' + "".join(
                f'<div><i style="background:linear-gradient(90deg,{g["from"]},{g["to"]})"></i><span><b>{_e(g["name"])}</b>'
                f'<br>{g["from"]} → {g["to"]}</span></div>' for g in board["gradients"]) + "</div>")
        H.append("</section>")
    if board.get("type_system"):
        H.append('<section class="panel"><h3>Hook typography &amp; anatomy</h3><table><tr><th>Role</th><th>Treatment</th>'
                 '<th>Font (inferred)</th><th>Frames</th></tr>' + "".join(
                     f"<tr><td>{_e(r['role'])}</td><td>{_e(r['treatment'])}</td><td>{_e(r.get('font'))}</td>"
                     f"<td>{', '.join('#' + str(x) for x in r.get('frames', []))}</td></tr>" for r in board["type_system"])
                 + "</table></section>")
    if board.get("rules"):
        H.append('<section class="card"><div class="eyebrow">Final check</div><h2>The rulebook</h2>'
                 '<div class="muted">Every rule cites the frames it came from. measured = read from pixels / timing data; '
                 'observed = seen in the frames; inferred = best guess (fonts).</div><ol class="rules" style="margin-top:16px">'
                 + "".join(f'<li><span class="conf">{_e(r.get("confidence", "observed"))}</span>{_e(r["rule"])} '
                           f'<span class="muted small">({", ".join("#" + str(f) for f in r["evidence"])})</span></li>'
                           for r in board["rules"]) + "</ol>"
                 + (f'<h3 style="margin-top:20px">Open questions</h3><ul class="muted">'
                    + "".join(f"<li>{_e(q)}</li>" for q in board.get("open_questions", [])) + "</ul>"
                    if board.get("open_questions") else "") + "</section>")
    H.append(f'<p class="muted small">Generated by p1m ref-board from {m["frames"]} frames. Techniques only: '
             "don't reuse the creator's branding, logos, handles or exact copy.</p></div>")
    return "".join(H)
