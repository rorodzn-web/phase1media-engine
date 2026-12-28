"""No sound ends with a hard cut (owner, 2026-12-27)."""
import numpy as np

from p1m.render.audio import SR, smooth_end


def _tone(sec, shape=lambda t: np.ones_like(t)):
    t = np.arange(int(sec * SR)) / SR
    return (np.sin(2 * np.pi * 440 * t) * shape(t))[:, None].repeat(2, 1).astype(np.float32)


def _last(x, ms=2):
    return float(np.abs(x[-int(ms / 1000 * SR):]).max())


def test_a_hard_stop_fades_and_the_start_is_untouched():
    x = _tone(0.6)
    y = smooth_end(x)
    assert _last(x) > 0.9 and _last(y) < 0.01
    assert np.array_equal(y[: int(0.4 * SR)], x[: int(0.4 * SR)]) and _last(x) > 0.9      # the input isn't changed


def test_a_sound_that_dies_away_is_left_alone():
    x = _tone(0.6, lambda t: np.exp(-14 * t))
    assert smooth_end(x) is x


def test_a_hard_stop_before_trailing_silence_is_found():
    x = np.vstack([_tone(0.5), np.zeros((SR // 5, 2), np.float32)])
    y = smooth_end(x)
    assert np.abs(y[int(0.498 * SR): int(0.5 * SR)]).max() < 0.02


def test_cut_by_the_end_of_the_video():
    x = _tone(1.2)[: int(0.5 * SR)]
    y = smooth_end(x, cut=True)
    assert _last(y) < 0.01 and np.abs(y[int(0.3 * SR): int(0.32 * SR)]).max() < 0.9


def test_short_and_silent_sounds():
    assert len(smooth_end(np.zeros((0, 2), np.float32))) == 0
    z = np.zeros((100, 2), np.float32)
    assert smooth_end(z) is z
    assert _last(smooth_end(_tone(0.05)), 1) < 0.02
