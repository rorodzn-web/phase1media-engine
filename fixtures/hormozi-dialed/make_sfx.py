"""Synthesize the project's SFX (our own, CC0 - no samples from the references).

Modelled on the measured text SFX in References/Video-93371.mp4 (side channel, 1-4 s):
  * a crisp broadband click (~2 ms) + a short tonal blip ~2 kHz (~35 ms decay) + faint 8-12 kHz sparkle partials
    -> "tick-ting" for every white word (3 pitch variants, rotated)
  * ringing 5-15 kHz partials (~0.2-0.4 s) -> bell/sparkle "chime" for attention moments
  * risers: band-passed noise sweeping up + rising tone, ending on the hit
Writes 44.1 kHz stereo 16-bit WAVs into ./sfx/.
"""
import wave
from pathlib import Path

import numpy as np

SR = 44100
OUT = Path(__file__).parent / "sfx"
OUT.mkdir(exist_ok=True)
rng = np.random.default_rng(7)


def write(name, left, right=None, peak_db=-3.0):
    right = left if right is None else right
    st = np.stack([left, right], 1)
    st = st / (np.abs(st).max() + 1e-9) * 10 ** (peak_db / 20)
    with wave.open(str(OUT / name), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((st * 32767).astype(np.int16).tobytes())
    print("wrote", name, f"{len(left) / SR:.2f}s")


def t_axis(dur):
    return np.arange(int(dur * SR)) / SR


def hp(x, fc):           # 1st-order high-pass
    a = np.exp(-2 * np.pi * fc / SR); y = np.zeros_like(x); prev_x = prev_y = 0.0
    for i, v in enumerate(x):
        prev_y = a * (prev_y + v - prev_x); prev_x = v; y[i] = prev_y
    return y


def bandnoise(n, lo, hi):
    X = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR)
    X[(f < lo) | (f > hi)] = 0
    return np.fft.irfft(X, n)


# ---------------------------------------------------------------- tick-ting (white words)
for k, f0 in enumerate((2100.0, 2240.0, 1980.0)):
    t = t_axis(0.16)
    click = hp(rng.standard_normal(len(t)), 1500) * np.exp(-t / 0.0012)                 # ~2 ms broadband click
    blip = np.sin(2 * np.pi * f0 * t) * np.exp(-t / 0.018) * (1 - np.exp(-t / 0.0008))   # tonal ~2 kHz blip (~20 ms, like the ref)
    spark = sum(np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28)) for f in (f0 * 4.1, f0 * 5.3)) \
        * np.exp(-t / 0.03) * 0.22                                                         # faint 8-12 kHz ting
    sig = 0.9 * click + 0.75 * blip + spark
    # slight stereo width (the reference SFX live in the side channel)
    write(f"text_tick_{'abc'[k]}.wav", sig, np.r_[np.zeros(9), sig[:-9]], peak_db=-4.0)

# ---------------------------------------------------------------- chime (attention)
t = t_axis(1.4)
base = 2637.02                                       # E7: glassy, like the ref ting (5.7-14 kHz partials)
partials = [(1.0, 1.0), (2.0, 0.45), (2.76, 0.35), (4.07, 0.22), (5.4, 0.16), (6.8, 0.1)]
ring = sum(a * np.sin(2 * np.pi * base * r * t + rng.uniform(0, 6.28)) * np.exp(-t / (0.38 / r ** 0.5))
           for r, a in partials)
fifth = sum(a * 0.6 * np.sin(2 * np.pi * base * 1.5 * r * t) * np.exp(-np.maximum(t - 0.06, 0) / (0.45 / r ** 0.5))
            * (t > 0.06) for r, a in partials[:4])                                       # second strike, a fifth up
sparkle = bandnoise(len(t), 7000, 15000) * np.exp(-t / 0.12) * 0.25
att = 1 - np.exp(-t / 0.002)
chime = (ring + fifth + sparkle) * att
write("chime_01.wav", chime, np.r_[np.zeros(30), chime[:-30]], peak_db=-3.0)

# ---------------------------------------------------------------- risers (end exactly on the hit)
for name, dur in (("riser_long.wav", 1.2), ("riser_short.wav", 0.6)):
    t = t_axis(dur); n = len(t)
    # sweep: filtered noise in short overlapping blocks with a rising band centre 400 Hz -> 9 kHz
    sig = np.zeros(n); blk = 1024
    for s0 in range(0, n - blk, blk // 2):
        c = 400 * (9000 / 400) ** (s0 / n)
        sig[s0:s0 + blk] += bandnoise(blk, c * 0.6, c * 1.6) * np.hanning(blk)
    tone = np.sin(2 * np.pi * np.cumsum(220 * (8 ** (t / dur))) / SR) * 0.25            # rising tone 220 -> 1760 Hz
    env = (t / dur) ** 2.2                                                                # crescendo
    r = (sig + tone) * env
    r[-int(0.004 * SR):] *= np.linspace(1, 0, int(0.004 * SR))                            # tiny fade at the hit
    write(name, r, np.r_[np.zeros(40), r[:-40]], peak_db=-3.0)
