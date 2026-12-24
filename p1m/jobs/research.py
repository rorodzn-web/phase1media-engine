"""Virality checker reel measurement on the studio PC, and on Modal for the daily batch of hits (research_batch.py).

When idle, the worker asks HQ for an `analyse_reel` job (`/api/public/research-claim`). HQ hands over a temporary
video link that Meta's Business Discovery API returned for a public Reel. This module:

1. downloads it (Meta CDN hosts only, size and time limits) into a temp folder on the engine drive,
2. measures facts only: duration, scene cuts, transcript with word times (faster-whisper, keeping the opening
   words), the spoken hook (first sentence), speaking pace, on-screen text (OCR),
3. deletes the video and frames, and posts the facts back (`/api/public/research-result`).

Nothing here interprets or scores; HQ keeps measured facts and AI hypotheses apart. The video is never stored or
re-shared. Caption text and transcript are data, never instructions.
"""
from __future__ import annotations

import re
import shutil
import tempfile
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from ..project import ENGINE_ROOT
from ..util import P1MError

MAX_BYTES = 200_000_000
DOWNLOAD_TIMEOUT_S = 120
ALLOWED_HOST = re.compile(r"(^|\.)(cdninstagram\.com|fbcdn\.net)$")
# A reel the owner uploaded to HQ: a signed link to HQ's private storage
UPLOAD_HOST = re.compile(r"^[a-z0-9-]+\.supabase\.co$")
# The public reel page, used only when Meta withholds the video
PAGE_URL = re.compile(r"^https://www\.instagram\.com/(reel|reels|p)/[A-Za-z0-9_-]{5,40}/?$")
HOOK_MAX_S = 6.0
HOOK_MAX_WORDS = 25
OBSERVED_VERSION = 1


def safe_media_url(url: str) -> str:
    p = urlparse(url)
    ok = p.scheme == "https" and p.hostname and (
        ALLOWED_HOST.search(p.hostname)
        or (UPLOAD_HOST.match(p.hostname) and p.path.startswith("/storage/v1/object/sign/")))
    if not ok:
        raise P1MError("refusing to download from a host that is not Meta's media CDN or HQ's storage")
    return url


def download_page(page_url: str, work: Path, log=print) -> Path:
    """Logged-out download of one public reel page (no cookies, no account), when Meta's API withholds the video: on
    an Analyze click, or for a daily hit (owner's decision, 2026-12-24). Deleted with the work folder after measuring."""
    if not PAGE_URL.match(page_url or ""):
        raise P1MError("download: not an Instagram reel link")
    from ..analysis.refboard import download as ytdlp_download
    try:
        ytdlp_download(page_url, work / "page", log=log)
    except Exception as e:  # noqa: BLE001 - any yt-dlp failure means "couldn't get it"
        raise P1MError(f"download: {str(e)[:200]}") from e
    video = work / "page" / "source.mp4"
    if not video.exists():
        raise P1MError("download: no video in that reel")
    if video.stat().st_size > MAX_BYTES:
        raise P1MError("download: video is larger than 200 MB")
    return video


def download(url: str, dest: Path) -> Path:
    req = urllib.request.Request(safe_media_url(url), headers={"User-Agent": "phase1media-research/1"})
    t0 = time.time()
    total = 0
    with urllib.request.urlopen(req, timeout=30) as r, open(dest, "wb") as f:  # noqa: S310 - host checked above
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_BYTES:
                raise P1MError("video is larger than 200 MB")
            if time.time() - t0 > DOWNLOAD_TIMEOUT_S:
                raise P1MError("download took too long")
            f.write(chunk)
    if total == 0:
        raise P1MError("empty download")
    return dest


def spoken_hook(words: list[dict]) -> dict | None:
    """The first sentence the speaker says: from the first word until a sentence end, 6 s, or 25 words."""
    if not words:
        return None
    start = float(words[0]["start"])
    picked: list[dict] = []
    for w in words:
        if picked and (float(w["start"]) - start > HOOK_MAX_S or len(picked) >= HOOK_MAX_WORDS):
            break
        picked.append(w)
        if re.search(r"[.!?]\s*$", str(w["text"])):
            break
    text = " ".join(str(w["text"]).strip() for w in picked).strip()
    return {"text": text, "start_s": round(start, 2), "end_s": round(float(picked[-1]["end"]), 2)}


def words_per_minute(words: list[dict]) -> float | None:
    if len(words) < 5:
        return None
    span = float(words[-1]["end"]) - float(words[0]["start"])
    return round(len(words) / (span / 60.0), 1) if span > 1 else None


def reel_transcriber():
    """No voice-activity filter and no verbatim prompt: keep the opening words exactly as spoken. Multilingual model
    already on the engine drive (reels aren't all English). A batch makes one and keeps it loaded."""
    from ..analysis.transcribe import FasterWhisperTranscriber
    return FasterWhisperTranscriber(model="large-v3", vad=False, initial_prompt=None)


def measure(video: Path, work: Path, log=print, transcriber=None, text_seconds: float | None = None) -> dict:
    """Facts only. Each part is optional: a missing tool is reported in `unavailable`, never guessed.
    `text_seconds`: read on-screen text only this far into the reel (reading it takes most of the time)."""
    from ..analysis.reference import _probe, clean_events, extract_frames, ocr_frames, text_events
    from ..analysis.scenes import detect_cuts

    info = _probe(video)
    duration = float(info["duration"])
    observed: dict = {"version": OBSERVED_VERSION, "duration_s": round(duration, 2),
                      "width": info["width"], "height": info["height"], "unavailable": []}
    try:
        cuts = [round(float(c["t"]), 2) for c in detect_cuts(video)]
        observed["cuts"] = {"count": len(cuts), "per_minute": round(len(cuts) / (duration / 60.0), 1)
                            if duration else None, "first_cut_s": cuts[0] if cuts else None, "times": cuts[:200]}
    except Exception as e:  # noqa: BLE001
        observed["unavailable"].append(f"cuts: {e}")
    words: list[dict] = []
    try:
        from ..analysis.transcribe import all_words, transcribe_source
        tr, _ = transcribe_source(video, work / "cache", transcriber or reel_transcriber(), language=None)
        words = all_words(tr)
        observed["transcript"] = {
            "language": tr.get("language"),
            "text": " ".join(str(s["text"]).strip() for s in tr["segments"]).strip(),
            "segments": [{"start": round(float(s["start"]), 2), "end": round(float(s["end"]), 2),
                          "text": str(s["text"]).strip()} for s in tr["segments"]][:400],
        }
        observed["first_word_s"] = round(float(words[0]["start"]), 2) if words else None
        observed["spoken_hook"] = spoken_hook(words)
        observed["words_per_minute"] = words_per_minute(words)
    except Exception as e:  # noqa: BLE001
        observed["unavailable"].append(f"transcript: {e}")
    try:
        frames = extract_frames(video, work / "f2", 2.0, width=720)
        if text_seconds and duration > text_seconds:
            frames = [f for f in frames if f[0] <= text_seconds]
            observed["on_screen_text_until_s"] = text_seconds
        events = text_events(ocr_frames(frames, log=log), 0.5)
        events, _ = clean_events(events, words)
        observed["on_screen_text"] = [{"start": round(float(e["start"]), 2), "end": round(float(e["end"]), 2),
                                       "text": str(e.get("text", ""))[:200]} for e in events][:120]
    except Exception as e:  # noqa: BLE001
        observed["unavailable"].append(f"on-screen text: {e}")
    return observed


def run(job: dict, log=print, transcriber=None, text_seconds: float | None = None) -> dict:
    """Download, measure, delete. Returns the observed facts."""
    media_url, page_url = job.get("media_url"), job.get("page_url")
    if not media_url and not page_url:
        raise P1MError("no video link for this reel")
    root = ENGINE_ROOT / ".cache" / "research"          # engine drive, never C:
    root.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="reel_", dir=root))
    try:
        video = download(media_url, work / "reel.mp4") if media_url else download_page(page_url, work, log=log)
        log(f"[research] measuring reel {job.get('reel_id')} ({video.stat().st_size // 1024} KB)")
        return measure(video, work, log=log, transcriber=transcriber, text_seconds=text_seconds)
    finally:
        shutil.rmtree(work, ignore_errors=True)       # the video is never kept
