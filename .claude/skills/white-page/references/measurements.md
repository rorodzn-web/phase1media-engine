# White Page: measurements from DgvrvehgLng

1080x1920, 23.976 fps, 2,393 frames, all extracted and measured (2026-12-16). "Measured" = read from pixels,
"fitted" = the curve or font setting that best reproduces the pixels, "observed" = seen by eye.

## Captions (about 150 pages measured)
- Font: Helvetica Bold (fitted: letter shapes + widths). Emphasis: Palatino Linotype Bold Italic (best of ~1,500 installed
  fonts by shape; next was Book Antiqua).
- Size by character count (fitted): <=7 0.115 W, 8-10 0.101 W, 11-14 0.089 W, 15+ 0.080 W. Emphasis: 1.12x those.
- Baseline 0.6677 H full frame, 0.5557 H in the split screen (measured, constant).
- Entrance order (measured): pop, left, top, right, pop, below, repeat. In the split screen "top" is replaced by "below".
- Travel (fitted): sideways 160 px, up/down 80 px, pop from 0.6x. 0.2 s, overshoot 4-8 px / 5 %. Opaque by frame 3.
- Emphasis: from ~1.4x with ~20 px blur, sharp by frame 3-4. Seen on: AI, minimum, actually, specifically, later, money.
- No exit animation; during pauses the caption stays up.

## Pages (9)
| Time | Label | Lines | Payoff slam |
|---|---|---|---|
| 3.6-5.2 | 1 word | 2 equal lines | no |
| 8.5-10.5 | below the number | 1 number | no |
| 16.9-18.1 | - | 2 equal lines | no |
| 20.6-22.5 | 3 words | small line + 1 word | yes |
| 25.2-26.4 | 2 words | 2 equal lines | no |
| 30.4-31.8 | - | 2 equal lines | no |
| 35.1-36.4 | 2 words | 1 word | yes |
| 38.6-40.2 | 2 words | small line + 1 word | yes |
| 86.8-87.8 | 1 word | 1 word | yes |
- Page colour: centre #FDFEF9, sides #F3F4EF, top #F0F1EC, corners #E2E3DE.
- Wipe: bottom to top, edge at 0.97 / 0.33 / 0.06 / 0 of the height on consecutive frames = ease-out cubic, 0.14 s;
  edge feathered over ~60 px.
- Type block centred at 0.459 H on every page. Label capitals 42-43 px, gap to the headline ~50 px, between lines ~30 px.
- Headline (fitted): Inter 800, spacing -0.04 em. Equal lines 213 px, payoff 244 px, small line up to 118 px, all limited
  to 0.868 W. Ink #050903.
- Label (fitted): Inter 600, 58 px, spacing 0.36 em closing to 0.165 em over ~0.35 s, #53544F.
- Words: rise one line height from behind a fixed lower edge, 5 frames, ~9 px blur, each on its own onset.
- Payoff: 1.45x / 1.25x / 1.09x / 1.0x on consecutive frames, ~22 px blur, 0.18 s.
- Type keeps growing ~2.2 % per second. Exit: last 3 frames, opacity ~0.95 / 0.6 / 0.2, scale to ~1.1x, blur.

## Camera and opening
- Hard scale jumps at 2.50 s (1.3x), 5.42 (1.25), 7.80 (0.72), 10.55 (1.25), 15.43 (1.17), 28.24 (0.73), 33.70 (1.12),
  41.67 (0.86), 84.67 (1.23), 89.30 (1.24). No smooth zooms.
- Frames 4-7 (0.125-0.29 s) are a desaturated negative of the footage.

## Split screen (43-62, 63-82, 92-99 s): measured, NOT built
- Speaker card: x 0.041-0.959 W, top at 0.631 H, runs off the bottom, radius ~0.03 W; the head breaks out ~75 px above.
- Background: dark gradient, olive left (#3A3526), charcoal middle (#232323), slate right (#262D2E).
- One white or slate interface card above (x 0.075-0.90 W, y 0.17-0.46 H), tilted a few degrees in 3D and drifting slowly;
  swaps sideways with blur, ~0.2 s. Captions sit between it and the speaker at the split baseline.
- In and out: the full frame fades to the background while the card slides up, ~0.2 s.

## Check against the original
`projects/white-page-1to1` rebuilds the first 26 s with the reel's words at the reel's times. Settled captions land within
about 1-5 px and page type within about 1-12 px of the reel (draft render, 540 px wide, so part of that is rounding).
