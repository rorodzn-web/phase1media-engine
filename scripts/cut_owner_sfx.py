"""Cut the owner's own sounds (Z:/Phase1Media-Editor/SOUNDS/MAIN) into library/sfx/owner/ (gitignored).

Owner-supplied audio is not committed (the engine repo is public); this script rebuilds the cuts and
library/sfx/owner/index.json on any PC that has the SOUNDS folder:
    python scripts/cut_owner_sfx.py [--src Z:/Phase1Media-Editor/SOUNDS/MAIN]
It also writes the HQ catalog's sound previews (catalog/previews/sounds/owner_*.m4a, gitignored), which
`p1m catalog --publish` uploads with the rest.
"""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "library" / "sfx" / "owner"
SR = 48000

# (slug, source file, start s, end s, fade_in s, fade_out s, peak dBFS, tags, description, use)
CUTS = [
    ("tap_deep_01", "Satisfying iPhone Keyboard Sound.mp3", 8.256, 8.336, 0.002, 0.030, -3.0,
     ["tap", "tap-deep", "phone-tap", "caption", "running-caption", "word"],
     "deep iPhone tap (the one at 00:08)", "running_caption_word"),
    ("tap_deep_02", "Satisfying iPhone Keyboard Sound.mp3", 0.150, 0.230, 0.002, 0.030, -3.0,
     ["tap", "tap-deep", "phone-tap", "caption", "running-caption", "word"],
     "deep iPhone tap (alternate, from 00:00.17)", "running_caption_word"),
    ("tap_deep_03", "Satisfying iPhone Keyboard Sound.mp3", 0.512, 0.592, 0.002, 0.030, -3.0,
     ["tap", "tap-deep", "phone-tap", "caption", "running-caption", "word"],
     "deep iPhone tap (alternate, from 00:00.53)", "running_caption_word"),
    ("page_swish", "Page 2 - Whoosh_ Swish Sounds.MP3", 2.360, 3.580, 0.080, 0.300, -7.0,
     ["swish", "page", "whoosh", "hero", "hero-word"],
     "page swish (the third swish in Page 2), faded in and out", "hero_word"),
    ("page_whoosh", "Page 2 - Whoosh_ Swish Sounds.MP3", 0.450, 1.600, 0.080, 0.250, -6.0,
     ["whoosh", "page", "swish", "hero", "hero-word"],
     "page whoosh (the first whoosh in Page 2), faded in and out", "hero_word"),
    ("woosh", "woosh_9.mp3", 0.000, 0.392, 0.004, 0.080, -7.0,
     ["whoosh", "woosh", "hero", "hero-word", "ui", "graphic", "listicle"],
     "short woosh", "hero_word,ui_enter"),
    ("finger_snap", "finger-snap-reverb-423222.mp3", 0.120, 1.600, 0.004, 0.600, -3.0,
     ["snap", "finger-snap", "transition", "music-start"],
     "finger snap with a short reverb tail", "music_start"),
]


def decode(path: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).astype(np.float64)


def write_wav(path: Path, x: np.ndarray) -> None:
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ac", "2", "-ar", str(SR), "-i", "-",
                    "-c:a", "pcm_s16le", str(path)], input=pcm, check=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="Z:/Phase1Media-Editor/SOUNDS/MAIN")
    src = Path(ap.parse_args().src)
    previews = ROOT / "catalog" / "previews" / "sounds"
    previews.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    cache: dict[str, np.ndarray] = {}
    entries = []
    for slug, fname, a, b, fi, fo, peak_db, tags, desc, use in CUTS:
        f = src / fname
        if not f.exists():
            print(f"missing {f}", file=sys.stderr)
            return 1
        x = cache.setdefault(fname, decode(f))[int(a * SR):int(b * SR)].copy()
        n_in, n_out = max(1, int(fi * SR)), max(1, int(fo * SR))
        x[:n_in] *= np.linspace(0, 1, n_in)[:, None] ** 2
        x[-n_out:] *= np.linspace(1, 0, n_out)[:, None] ** 2
        pk = np.abs(x).max()
        x *= 10 ** (peak_db / 20) / pk
        mono = np.abs(x).max(axis=1)
        win = int(0.005 * SR)
        env = np.convolve(mono ** 2, np.ones(win) / win, "same")
        peak_at = round(float(np.argmax(env)) / SR, 3)
        out = OUT / f"{slug}.wav"
        write_wav(out, x)
        entries.append({"file": f"owner/{slug}.wav", "tags": tags, "description": desc,
                        "license": "owner-supplied (Phase1Media's own sound files; not redistributed)",
                        "source": f"SOUNDS/MAIN/{fname} {a:.3f}-{b:.3f}s", "owner": True, "use": use.split(","),
                        "peak_at": peak_at, "duration": round(len(x) / SR, 3),
                        "sha256": hashlib.sha256(out.read_bytes()).hexdigest()})
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out), "-c:a", "aac", "-b:a", "192k", "-ar", str(SR),
                        str(previews / f"owner_{slug}.m4a")], check=True)
        print(f"{slug:12s} {len(x)/SR:5.3f}s peak@{peak_at:.3f}s -> {out.name}")
    (OUT / "index.json").write_text(json.dumps(entries, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
