"""Word timings for the three script takes, in TIMELINE time (owner 2026-12-09: "Use the clips that most
accurately match this script").

The project transcript merged IMG_5842's two takes (take 1 stops at "...the gift of", "redo"), so every take is
re-transcribed on its own (large-v3, exact take range). Whisper starts run early (here up to 0.5 s on the first word
after a silence), so each start is snapped to the first 20 ms window of the audio envelope above -40 dBFS.

  python -I words.py   -> words.json
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from p1m.env.gpu import ensure_cuda_dlls  # noqa: E402

B = Path(__file__).parent
F = ROOT / "footage_src" / "raw_6clips"
# (source id, file, src_in, src_out): cut points set on the audio envelope (see make.py)
TAKES = [("img_5842", "IMG_5842.MOV", 8.95, 17.25),
         ("img_5843", "IMG_5843.MOV", 6.25, 13.00),
         ("img_5849", "IMG_5849.MOV", 0.80, 9.45)]
SR = 16000


def pcm(path, a, b):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a}", "-to", f"{b}", "-i", str(path), "-ac", "1", "-ar",
                          str(SR), "-f", "s16le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def main():
    ensure_cuda_dlls()
    from faster_whisper import WhisperModel
    m = WhisperModel("large-v3", device="cuda", compute_type="float16")
    out, t0 = [], 0.0
    for src, f, a, b in TAKES:
        x = pcm(F / f, a, b)
        n = int(0.02 * SR)
        env = np.array([20 * np.log10(np.sqrt((x[i:i + n] ** 2).mean()) + 1e-9) for i in range(0, len(x) - n, n)])
        segs, _ = m.transcribe(x, word_timestamps=True, vad_filter=False, condition_on_previous_text=False,
                               language="en")
        for s in segs:
            for w in s.words:
                ws, we = w.start, w.end
                k0, k1 = int(ws / 0.02), max(int(ws / 0.02) + 1, int(we / 0.02))
                hot = [k for k in range(k0, min(k1, len(env))) if env[k] > -40]
                snapped = hot[0] * 0.02 if hot else ws
                out.append({"text": w.word.strip(), "src": src, "start": round(t0 + snapped, 3),
                            "end": round(t0 + we, 3), "whisper_start": round(t0 + ws, 3), "p": round(w.probability, 2)})
        t0 += b - a
    (B / "words.json").write_text(json.dumps({"duration": round(t0, 3), "words": out}, indent=1), encoding="utf-8")
    for i, w in enumerate(out):
        print(f"{i:2d} {w['text']:14s} {w['start']:6.2f} (whisper {w['whisper_start']:6.2f}) p{w['p']}")
    print("duration", round(t0, 3))


# Hand-checked on the 20 ms envelope (2026-12-09) where whisper put two word starts on the same onset:
FIX = {0: 0.68, 1: 0.88, 49: 15.32, 50: 15.46, 60: 18.02, 61: 18.16, 73: 22.58, 74: 22.78}


def apply_fix():
    d = json.loads((B / "words.json").read_text(encoding="utf-8"))
    for i, t in FIX.items():
        d["words"][i]["start"] = t
    (B / "words.json").write_text(json.dumps(d, indent=1), encoding="utf-8")
    print("fixed", FIX)


if __name__ == "__main__":
    main()
    apply_fix()
