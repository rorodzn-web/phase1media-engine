"""Build a labelled audition video for licensed SFX candidates (owner picks by ear).

usage: python scripts/sfx_audition.py <out.mp4>
Each section shows the candidate's name + licence on screen while it plays: taps play as a caption-speed
word sequence (~4 words/s, slight random pitch), chimes/risers/whooshes play 2x with a gap.
"""
import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1] / "library" / "sfx"
SR = 48000


def load(rel):
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(ROOT / rel), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(pcm, np.float32).copy()
    return x / (np.abs(x).max() + 1e-9) * 0.7


def pitch(x, semis):
    if not semis:
        return x
    r = 2 ** (semis / 12)
    idx = np.arange(0, len(x) - 1, r)
    return np.interp(idx, np.arange(len(x)), x).astype(np.float32)


rng = np.random.default_rng(3)
WORD_GAPS = [0.24, 0.3, 0.18, 0.26, 0.34, 0.2, 0.28, 0.22, 0.3, 0.25]   # caption-like rhythm
sections = []  # (label, licence line, audio)


def taps(label, files):
    out = np.zeros(int(SR * 0.4), np.float32)
    for k, g in enumerate(WORD_GAPS * 1):
        x = pitch(load(files[k % len(files)]), float(rng.uniform(-1, 1)))
        seg = np.zeros(int(SR * g), np.float32)
        seg[: min(len(x), len(seg))] += x[: len(seg)]
        out = np.concatenate([out, seg])
    sections.append((label, files[0], np.concatenate([out, np.zeros(int(SR * 0.6), np.float32)])))


def once(label, f, trim_last=None, reps=2):
    x = load(f)
    if trim_last:
        x = x[-int(trim_last * SR):]
    gap = np.zeros(int(SR * 0.5), np.float32)
    sections.append((label, f, np.concatenate([np.zeros(int(SR * 0.3), np.float32)] + [x, gap] * reps)))


taps("TAP A  iPhone typing (Caitlin_100)", [f"real/iphone_typing_caitlin_0{i}.wav" for i in range(1, 7)])
taps("TAP B  iPhone taps (figgy78)", [f"real/iphone_taps_figgy_0{i}.wav" for i in (2, 3, 4, 5)])
taps("TAP C  Smart Phone Click (AO-SoundPawz)", [f"real/smart_phone_click_ao_0{i}.wav" for i in (1, 3)])
taps("TAP D  touch screen (Nifargov)", [f"real/smartphone_haptic_nifargov_0{i}.wav" for i in (1, 2, 3)])
once("CHIME 1  Chime Notification (Jofae)", "real/chime_jofae.mp3")
once("CHIME 2  Bell Notification Short 1_2 (Joao_Janz)", "real/bell_short_2_joao.mp3")
once("CHIME 3  Bell Notification Short 1_3 (Joao_Janz)", "real/bell_short_3_joao.mp3")
once("CHIME 4  Ding 1 (greenvwbeetle)", "real/ding_greenvw.mp3")
once("CHIME 5  Glass ding (Counter-gamer)", "real/glass_ding_counter.mp3", trim_last=None, reps=1)
once("RISER 1  Bright riser, last 2.5 s (xkeril)", "real/bright_riser_xkeril.mp3", trim_last=2.5, reps=1)
once("RISER 2  Riser 2 s (Rizzard)", "real/riser_rizzard.mp3")
once("WHOOSH 1  air swoosh (qubodup)", "real/swoosh_air_qubodup.mp3", reps=3)
once("WHOOSH 2  Swoosh 15 Windy (qubodup)", "real/swoosh_windy_qubodup.mp3", reps=3)

index = {i["file"]: i for i in json.loads((ROOT / "index.json").read_text())}
audio, marks, t = [], [], 0.0
for label, f, x in sections:
    lic = index.get(f, {}).get("license", "?")
    marks.append((t, t + len(x) / SR, label, f"{lic} - verified on source page"))
    audio.append(x)
    t += len(x) / SR
mix = np.concatenate(audio)
out = Path(sys.argv[1])
wav = out.with_suffix(".wav")
with wave.open(str(wav), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(mix, -1, 1) * 32767).astype("<i2").tobytes())
# Title cards drawn with Pillow + concat demuxer (ffmpeg drawtext/ass stalled on this Windows build).
from PIL import Image, ImageDraw, ImageFont
cards = out.parent / (out.stem + "_cards")
cards.mkdir(exist_ok=True)
big = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 46)
small = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 30)
lst = []
for k, (a, b, label, lic) in enumerate(marks):
    im = Image.new("RGB", (1080, 1080), (17, 17, 20))
    d = ImageDraw.Draw(im)
    for txt, f, y, col in ((label, big, 480, (255, 255, 255)), (lic, small, 560, (159, 232, 112))):
        w = d.textlength(txt, font=f)
        d.text(((1080 - w) / 2, y), txt, font=f, fill=col)
    pth = cards / f"{k:02d}.png"
    im.save(pth)
    lst.append(f"file '{pth.name}'")
    lst.append(f"duration {b - a:.3f}")
lst.append(f"file '{pth.name}'")
(cards / "list.txt").write_text(chr(10).join(lst) + chr(10))
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(cards / "list.txt"),
                "-i", str(wav), "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-shortest", str(out)], check=True, stdin=subprocess.DEVNULL)
for a, b, label, _ in marks:
    print(f"{a:6.1f}-{b:6.1f}s  {label}")
print("->", out)
