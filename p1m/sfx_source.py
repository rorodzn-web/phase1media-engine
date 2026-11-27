"""Licensed real-SFX sourcing (integration plan P1).

Real recordings instead of synthesis, each with a verified commercial-use licence:
  search (Openverse /v1/audio, license=cc0,by)  ->  verify the licence on the item's OWN landing page
  ->  download + sha256  ->  per-asset manifest (library/sfx/real/manifest/<slug>.json)  ->  library/sfx/index.json
  entry (tags, licence, attribution)  ->  usable by tag from timeline SFX cues  ->  CREDITS.md for CC BY items.

Policy (adapted from earshot's real-sound rules, see docs/INTEGRATION_PLAN.md section 6): allowed CC0 / PDM /
CC BY 2.0-4.0; rejected NC, ND, SA, Sampling+, "personal use", unknown. The aggregator's licence field is never
trusted on its own - the landing page must show the same licence. Few targeted requests (Openverse ToS: no scraping).
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .util import P1MError

API = "https://api.openverse.org/v1/audio/"
UA = {"User-Agent": "p1m-sfx-source/0.1 (open-licence audio search; low volume)"}
ALLOWED = {"cc0", "pdm", "by"}
LICENCE_URL_PATTERNS = {  # evidence we accept on the landing page, per licence code
    "cc0": [r"creativecommons\.org/publicdomain/zero/1\.0", r"Creative Commons 0", r"\bCC0\b"],
    "pdm": [r"creativecommons\.org/publicdomain/mark/1\.0", r"Public Domain Mark"],
    "by": [r"creativecommons\.org/licenses/by/[234]\.0", r"Attribution [234]\.0"],
}
FORBIDDEN_ON_PAGE = [r"creativecommons\.org/licenses/by-nc", r"creativecommons\.org/licenses/by-nd",
                     r"creativecommons\.org/licenses/by-sa", r"creativecommons\.org/licenses/sampling",
                     r"Attribution Noncommercial", r"NonCommercial"]
_last_call = [0.0]


def _get(url: str, timeout: float = 30.0) -> bytes:
    gap = time.time() - _last_call[0]
    if gap < 1.2:                      # polite pacing (anon limit 100/min; we use a handful)
        time.sleep(1.2 - gap)
    _last_call[0] = time.time()
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def _norm(x: dict) -> dict:
    return {"id": x["id"], "title": x.get("title") or "", "creator": x.get("creator") or "",
            "creator_url": x.get("creator_url"), "license": (x.get("license") or "").lower(),
            "license_version": x.get("license_version"), "license_url": x.get("license_url"),
            "attribution": x.get("attribution"), "provider": x.get("provider"), "source": x.get("source"),
            "landing_url": x.get("foreign_landing_url"), "url": x.get("url"), "filetype": x.get("filetype"),
            "filesize": x.get("filesize"), "duration": (x.get("duration") or 0) / 1000.0, "tags":
            [t.get("name") for t in (x.get("tags") or []) if isinstance(t, dict)][:12]}


def search(query: str, licences: tuple[str, ...] = ("cc0", "by"), page_size: int = 12) -> list[dict]:
    if not set(licences) <= ALLOWED:
        raise P1MError(f"licences must be a subset of {sorted(ALLOWED)}")
    q = urllib.parse.urlencode({"q": query, "license": ",".join(licences), "page_size": page_size})
    data = json.loads(_get(f"{API}?{q}"))
    return [_norm(x) for x in data.get("results", [])]


def get(openverse_id: str) -> dict:
    if not re.fullmatch(r"[0-9a-f-]{36}", openverse_id):
        raise P1MError("expected an Openverse audio id (uuid)")
    return _norm(json.loads(_get(f"{API}{openverse_id}/")))


def check_licence_page(html: str, licence: str) -> dict:
    """Pure function (tested): does the landing page itself show the claimed licence and nothing forbidden?"""
    lic = licence.lower()
    if lic not in ALLOWED:
        return {"ok": False, "reason": f"licence '{licence}' not allowed", "evidence": None}
    for pat in FORBIDDEN_ON_PAGE:
        m = re.search(pat, html, re.I)
        if m:
            return {"ok": False, "reason": f"page shows a forbidden licence ({m.group(0)})", "evidence": m.group(0)}
    for pat in LICENCE_URL_PATTERNS[lic]:
        m = re.search(pat, html, re.I)
        if m:
            return {"ok": True, "reason": "licence confirmed on landing page", "evidence": m.group(0)}
    return {"ok": False, "reason": "landing page does not show the claimed licence", "evidence": None}


def verify(item: dict) -> dict:
    if not item.get("landing_url"):
        return {"ok": False, "reason": "no landing page", "evidence": None}
    html = _get(item["landing_url"]).decode("utf-8", "replace")
    return check_licence_page(html, item["license"])


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:48] or "sfx"


def fetch(item: dict, root: Path, slug: str, tags: list[str], description: str = "") -> dict:
    """Verify, download, hash, write manifest + index entry. Refuses anything not verified."""
    v = verify(item)
    if not v["ok"]:
        raise P1MError(f"{item.get('title')!r}: {v['reason']} - not downloaded")
    if not item.get("url"):
        raise P1MError(f"{item.get('title')!r}: no download url")
    real = root / "real"
    (real / "manifest").mkdir(parents=True, exist_ok=True)
    ext = Path(urllib.parse.urlparse(item["url"]).path).suffix or f".{item.get('filetype') or 'mp3'}"
    dest = real / f"{slug}{ext}"
    blob = _get(item["url"], timeout=60)
    dest.write_bytes(blob)
    sha = hashlib.sha256(blob).hexdigest()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    lic_label = "CC0-1.0" if item["license"] == "cc0" else ("PDM" if item["license"] == "pdm"
                                                              else f"CC-BY-{item.get('license_version') or '4.0'}")
    manifest = {"slug": slug, "file": f"real/{dest.name}", "title": item["title"], "creator": item["creator"],
                "creator_url": item.get("creator_url"), "provider": item["provider"], "openverse_id": item["id"],
                "page_url": item["landing_url"], "download_url": item["url"], "licence": lic_label,
                "licence_url": item.get("license_url"), "attribution": item.get("attribution"),
                "licence_seen": v["evidence"], "licence_confirmed": True, "checked_at": now,
                "bytes": len(blob), "sha256": sha, "tags": tags, "description": description}
    (real / "manifest" / f"{slug}.json").write_text(json.dumps(manifest, indent=2))
    _index_upsert(root, {"file": manifest["file"], "tags": tags, "description": description or item["title"],
                         "license": lic_label, "source": item["landing_url"], "creator": item["creator"],
                         "attribution": item.get("attribution"), "sha256": sha,
                         "manifest": f"real/manifest/{slug}.json"})
    return manifest


def _index_upsert(root: Path, entry: dict) -> None:
    idx = root / "index.json"
    items = json.loads(idx.read_text()) if idx.exists() else []
    items = [i for i in items if i["file"] != entry["file"]] + [entry]
    idx.write_text(json.dumps(items, indent=2))


def credits(root: Path) -> str:
    """CREDITS.md text for every licensed (non self-generated) sound; CC BY items get their required credit."""
    items = json.loads((root / "index.json").read_text())
    lines = ["# Sound credits", "", "Real recordings used by Phase1Media (licences verified on each item's page).", ""]
    for i in items:
        if i.get("source") == "self-generated":
            continue
        req = " - **attribution required**" if i["license"].startswith("CC-BY") else ""
        lines.append(f"- `{i['file']}` - {i.get('attribution') or i.get('creator')} - {i['license']} - {i['source']}{req}")
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ slicing single hits out of performances
def load_mono(path: Path, sr: int = 48000) -> np.ndarray:
    import subprocess
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(pcm, np.float32).copy()


def find_hits(x: np.ndarray, sr: int = 48000, min_gap: float = 0.07, rel_db: float = -26.0) -> list[int]:
    """Onsets of discrete hits (key taps, clicks): HF-weighted energy flux peaks above a relative floor."""
    hop = int(sr * 0.002)
    d = np.diff(x, prepend=x[0])                                   # crude pre-emphasis: taps are transient/bright
    e = np.sqrt(np.convolve(d ** 2, np.ones(hop) / hop, mode="same"))[::hop] + 1e-9
    db = 20 * np.log10(e / e.max())
    flux = np.maximum(0, np.diff(db, prepend=db[0]))
    peaks, last = [], -1e9
    for i in range(1, len(db) - 1):
        if db[i] > rel_db and flux[i] > 6 and (i - last) * hop / sr >= min_gap:
            peaks.append(max(0, i * hop - int(0.002 * sr)))
            last = i
    return peaks


def slice_hits(path: Path, out_dir: Path, slug: str, n: int = 6, length: float = 0.12, sr: int = 48000) -> list[Path]:
    """Cut the n cleanest isolated hits (best peak-to-tail ratio) into short WAVs with a fast fade-out."""
    import wave
    x = load_mono(path, sr)
    hits = find_hits(x, sr)
    L = int(length * sr)
    scored = []
    for h in hits:
        seg = x[h:h + L]
        if len(seg) < L:
            continue
        head, tail = np.abs(seg[: L // 4]).max(), np.abs(seg[L // 2:]).max() + 1e-9
        scored.append((head / tail, h))
    out = []
    for k, (_, h) in enumerate(sorted(scored, reverse=True)[:n]):
        seg = x[h:h + L].copy()
        fade = int(0.03 * sr)
        seg[-fade:] *= np.linspace(1, 0, fade)
        seg = seg / (np.abs(seg).max() + 1e-9) * 10 ** (-3 / 20)
        p = out_dir / f"{slug}_{k + 1:02d}.wav"
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes((seg * 32767).astype("<i2").tobytes())
        out.append(p)
    return out


def soften(x: np.ndarray, sr: int = 48000, *, lowpass_hz: float = 5000.0, highpass_hz: float = 120.0,
           fade_start: float | None = None, fade_end: float | None = None, fade_floor: float = 0.0,
           reverb_s: float = 1.4, wet: float = 0.45, dry: float = 0.75, seed: int = 7) -> np.ndarray:
    """Tame a harsh build (riser/whoosh): band-limit it (4th-order Butterworth), ease it out with a cosine fade
    ending at `fade_end` (the hit) instead of slamming into it, and add a soft synthetic-room reverb tail
    (decaying, low-passed, decorrelated stereo noise IR). x: (n, ch) float. Returns (n + tail, ch), peak -3 dBFS."""
    from scipy.signal import butter, fftconvolve, sosfilt
    x = np.asarray(x, np.float32)
    if x.ndim == 1:
        x = x[:, None]
    x = x.mean(axis=1, keepdims=True).repeat(2, axis=1) if x.shape[1] == 1 else x[:, :2]
    sos = butter(4, [highpass_hz, lowpass_hz], btype="bandpass", fs=sr, output="sos")
    y = sosfilt(sos, x, axis=0).astype(np.float32)
    n = len(y)
    fe = n / sr if fade_end is None else fade_end
    fs = max(0.0, fe - 0.5) if fade_start is None else fade_start
    t = np.arange(n) / sr
    k = np.clip((t - fs) / max(fe - fs, 1e-3), 0, 1)
    env = fade_floor + (1 - fade_floor) * 0.5 * (1 + np.cos(np.pi * k))
    env[t > fe] = fade_floor
    y *= env[:, None].astype(np.float32)
    tail = int(reverb_s * sr)
    rng = np.random.default_rng(seed)
    ti = np.arange(tail) / sr
    decay = np.exp(-ti / (reverb_s / 6.9))  # ~-60 dB at reverb_s
    ir = rng.standard_normal((tail, 2)) * decay[:, None]
    ir = sosfilt(butter(2, 4000.0, fs=sr, output="sos"), ir, axis=0)
    ir[: int(0.012 * sr)] = 0  # 12 ms pre-delay keeps the dry transient clean
    ir /= np.sqrt((ir ** 2).sum(axis=0, keepdims=True)) + 1e-9
    padded = np.vstack([y, np.zeros((tail, 2), np.float32)])
    w = np.stack([fftconvolve(padded[:, c], ir[:, c])[: len(padded)] for c in range(2)], axis=1)
    out = dry * padded + wet * w * (np.abs(padded).max() / (np.abs(w).max() + 1e-9))
    end_fade = int(min(0.3, reverb_s / 3) * sr)
    out[-end_fade:] *= np.linspace(1, 0, end_fade)[:, None]
    return (out / (np.abs(out).max() + 1e-9) * 10 ** (-3 / 20)).astype(np.float32)


def write_wav16(path: Path, x: np.ndarray, sr: int = 48000) -> Path:
    import wave
    x = np.asarray(x, np.float32)
    x = x[:, None] if x.ndim == 1 else x
    with wave.open(str(path), "wb") as w:
        w.setnchannels(x.shape[1]); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return path
