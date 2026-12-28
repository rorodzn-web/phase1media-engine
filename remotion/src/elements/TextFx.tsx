// Text animation library (owner, 2026-12-22): 64 text animations rebuilt frame by frame from five reference reels
// (set A = A01-A20, set B = B01-B20, set C = C01-C24), turned into a text mode any text element can use. The ids and their jobs are
// mirrored in p1m/graphics/textfx.py (tests/test_textfx.py checks both lists match).
//
//   props.textfx = {in?: id, hold?: id, out?: id, speed?: 1, accent?: '#hex', ink?: '#111111', tag?: 'text',
//                   swap?: 'text', seed?: int, in_speed?, hold_speed?, out_speed?: a slot's own speed}
//
// `in` plays from the element's start, `hold` starts when the in-animation has settled, `out` ends exactly at the
// element's end. Timings are the reference's (frames at 30 fps) divided by `speed`. Every value is a pure function of
// the element's local time (seeded randomness only), so renders are deterministic.
// Colours: the word keeps its own paint (colour / gradient / glow / shadow); `accent` is the second colour some
// animations use (crests, carets, highlight boxes, scramble strips), `ink` the dark colour (text on a highlight box).
import React, {useLayoutEffect, useMemo, useRef} from 'react';
import {measureText} from '@remotion/layout-utils';
import type {ElCtx} from './ElementView';
import {textPaint} from './style';

const FR = 30;
type Span = Record<string, any> & {text: string};
type CSS = React.CSSProperties;

// ------------------------------------------------------------------ eases (GSAP names, as tuned on the reference)
const c01 = (x: number) => (x < 0 ? 0 : x > 1 ? 1 : x);
const EZ: Record<string, (p: number) => number> = {
  none: (p) => p,
  'power1.in': (p) => p * p, 'power1.out': (p) => 1 - (1 - p) ** 2,
  'power1.inOut': (p) => (p < 0.5 ? 2 * p * p : 1 - (-2 * p + 2) ** 2 / 2),
  'power2.in': (p) => p ** 3, 'power2.out': (p) => 1 - (1 - p) ** 3,
  'power2.inOut': (p) => (p < 0.5 ? 4 * p ** 3 : 1 - (-2 * p + 2) ** 3 / 2),
  'power3.out': (p) => 1 - (1 - p) ** 4,
  'expo.out': (p) => (p >= 1 ? 1 : 1 - 2 ** (-10 * p)),
  'back.out': (p) => { const s = 1.1, q = p - 1; return 1 + (s + 1) * q ** 3 + s * q ** 2; },
  'sine.inOut': (p) => -(Math.cos(Math.PI * p) - 1) / 2, 'sine.out': (p) => Math.sin((p * Math.PI) / 2),
};
/** eased progress of a tween that starts at frame f0 and lasts d frames, at frame f */
const tw = (f: number, f0: number, d: number, e = 'none') => EZ[e](c01((f - f0) / Math.max(1e-6, d)));
const lerp = (a: number, b: number, k: number) => a + (b - a) * k;
/** GSAP-style keyframes: [to, frames, ease][] starting from `from` at frame f0 */
const keys = (f: number, f0: number, from: number, ks: [number, number, string][]) => {
  let v = from, at = f0;
  for (const [to, d, e] of ks) {
    if (f < at) return v;
    if (f < at + d) return lerp(v, to, tw(f, at, d, e));
    v = to; at += d;
  }
  return v;
};

// ------------------------------------------------------------------ seeded randomness
const rng = (seed: number) => () => {
  seed |= 0; seed = (seed + 0x6d2b79f5) | 0;
  let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
const hash = (a: number, b: number) => rng((a * 73856093) ^ (b * 19349663))();
const strSeed = (s: string) => { let h = 7; for (const ch of s) h = (Math.imul(h, 31) + ch.charCodeAt(0)) | 0; return h; };

// ------------------------------------------------------------------ colours
const rgba = (c: string | undefined | null): [number, number, number, number] => {
  if (!c) return [255, 255, 255, 1];
  const s = c.trim();
  if (s.startsWith('#')) {
    let h = s.slice(1);
    if (h.length <= 4) h = h.split('').map((x) => x + x).join('');
    const n = parseInt(h.slice(0, 6), 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255, h.length >= 8 ? parseInt(h.slice(6, 8), 16) / 255 : 1];
  }
  const m = s.match(/rgba?\(([^)]+)\)/);
  if (m) { const p = m[1].split(',').map((x) => parseFloat(x)); return [p[0], p[1], p[2], p[3] ?? 1]; }
  return [255, 255, 255, 1];
};
const mix = (a: string, b: string, k: number) => {
  const x = rgba(a), y = rgba(b);
  return `rgba(${x.slice(0, 3).map((v, i) => Math.round(lerp(v, y[i], k))).join(',')},${lerp(x[3], y[3], k).toFixed(3)})`;
};
const alpha = (c: string, a: number) => { const x = rgba(c); return `rgba(${x[0]},${x[1]},${x[2]},${(x[3] * a).toFixed(3)})`; };
const darken = (c: string, k: number) => mix(c, '#000000', k);
const gradColors = (g: any): string[] | null => (!g ? null : Array.isArray(g) ? g : g.colors ?? null);
/** one flat colour that stands for a span's paint (its colour, or the middle of its gradient) */
const flatOf = (s: Span): string => {
  const g = gradColors(s.gradient);
  return g?.length ? g[Math.floor((g.length - 1) / 2)] : s.color ?? '#FFFFFF';
};
const caseOf = (s: string, c?: string) => (c === 'upper' ? s.toUpperCase() : c === 'lower' ? s.toLowerCase() : s);

// ------------------------------------------------------------------ the catalogue (keep in step with textfx.py)
export type FxJob = 'in' | 'hold' | 'out';
type Info = {code: string; job: FxJob; frames: number};
export const TEXT_FX: Record<string, Info> = {
  typewriter: {code: 'A01', job: 'in', frames: 24}, mask_rise: {code: 'A02', job: 'in', frames: 21},
  scale_punch: {code: 'A03', job: 'in', frames: 18}, tracking_close: {code: 'A04', job: 'in', frames: 34},
  bounce_drop: {code: 'A05', job: 'in', frames: 42}, blur_focus: {code: 'A06', job: 'in', frames: 21},
  slot_roll: {code: 'A07', job: 'in', frames: 36}, highlight_swipe: {code: 'A08', job: 'hold', frames: 32},
  liquid_fill: {code: 'A09', job: 'hold', frames: 47}, outline_echo: {code: 'A10', job: 'hold', frames: 46},
  weight_shift: {code: 'A11', job: 'hold', frames: 43}, light_sweep: {code: 'A12', job: 'hold', frames: 40},
  letter_wave: {code: 'A13', job: 'hold', frames: 0}, hand_jitter: {code: 'A14', job: 'hold', frames: 0},
  diagonal_slice: {code: 'A15', job: 'out', frames: 61}, shutter_close: {code: 'A16', job: 'out', frames: 63},
  pixel_break: {code: 'A17', job: 'out', frames: 66}, gravity_fall: {code: 'A18', job: 'out', frames: 64},
  dust_away: {code: 'A19', job: 'out', frames: 96}, zoom_into: {code: 'A20', job: 'out', frames: 71},
  typewriter_fast: {code: 'B01', job: 'in', frames: 20}, fade_up: {code: 'B02', job: 'in', frames: 15},
  blur_in: {code: 'B03', job: 'in', frames: 24}, tracking_expand: {code: 'B04', job: 'in', frames: 26},
  marker_highlight: {code: 'B05', job: 'in', frames: 18}, word_stagger: {code: 'B06', job: 'in', frames: 27},
  count_up: {code: 'B07', job: 'in', frames: 31}, scramble: {code: 'B08', job: 'in', frames: 24},
  rgb_glitch: {code: 'B09', job: 'in', frames: 32}, letter_flip: {code: 'B10', job: 'in', frames: 16},
  sine_wave: {code: 'B11', job: 'hold', frames: 0}, split_reveal: {code: 'B12', job: 'in', frames: 23},
  extrude_3d: {code: 'B13', job: 'in', frames: 11}, liquid_fill_fast: {code: 'B14', job: 'in', frames: 26},
  decode_marker: {code: 'B15', job: 'in', frames: 31}, blur_bounce: {code: 'B16', job: 'in', frames: 27},
  zoom_shake: {code: 'B17', job: 'in', frames: 10}, strike_swap: {code: 'B18', job: 'hold', frames: 27},
  rise: {code: 'B19', job: 'in', frames: 17}, outline_extrude: {code: 'B20', job: 'in', frames: 17},
  pop_in: {code: 'C01', job: 'in', frames: 18}, mask_slide: {code: 'C02', job: 'in', frames: 30},
  spin_in: {code: 'C03', job: 'in', frames: 24}, color_sweep: {code: 'C04', job: 'hold', frames: 24},
  box_reveal: {code: 'C05', job: 'in', frames: 26}, neon_flicker: {code: 'C06', job: 'in', frames: 24},
  stretch: {code: 'C07', job: 'in', frames: 24}, circle_text: {code: 'C08', job: 'in', frames: 22},
  stroke_draw: {code: 'C09', job: 'in', frames: 30}, skew_slide: {code: 'C10', job: 'in', frames: 20},
  kinetic_stack: {code: 'C11', job: 'in', frames: 16}, letter_shuffle: {code: 'C12', job: 'in', frames: 30},
  pixel_reveal: {code: 'C13', job: 'in', frames: 22}, jelly: {code: 'C14', job: 'in', frames: 22},
  echo_trail: {code: 'C15', job: 'in', frames: 22}, word_cycle: {code: 'C16', job: 'hold', frames: 21},
  explode_in: {code: 'C17', job: 'in', frames: 18}, gradient_flow: {code: 'C18', job: 'hold', frames: 0},
  count_in: {code: 'C19', job: 'in', frames: 22}, split_line_open: {code: 'C20', job: 'in', frames: 22},
  ticker_tape: {code: 'C21', job: 'in', frames: 18}, brush_stroke: {code: 'C22', job: 'in', frames: 20},
  frame_draw: {code: 'C23', job: 'in', frames: 28}, parallax_layers: {code: 'C24', job: 'in', frames: 24},
};
const BY_CODE: Record<string, string> = Object.fromEntries(Object.entries(TEXT_FX).map(([k, v]) => [v.code, k]));
export const fxId = (x: string | undefined | null) => (!x ? null : TEXT_FX[x] ? x : BY_CODE[x.toUpperCase()] ?? null);

// ------------------------------------------------------------------ per-glyph and per-block state
type Paint = 'normal' | 'hidden' | {flat: string} | {stroke: string; w: number; fill?: string} | {band: {x: number; w: number}}
  | {grad: {colors: string[]; shift: number}};
type CS = {tx: number; ty: number; rot: number; sc: number; sx: number; sy: number; rx: number; op: number; blur: number;
  tint: {c: string; k: number} | null; weight: number | null; text: string | null; mask: null | 'rise' | 'window';
  my: number; origin: string; bright: number; persp: number;
  strip: {letters: string[]; pos: number; color: string} | null};
const CS0 = (): CS => ({tx: 0, ty: 0, rot: 0, sc: 1, sx: 1, sy: 1, rx: 0, op: 1, blur: 0, tint: null, weight: null,
  text: null, mask: null, my: 0, origin: '50% 50%', bright: 1, persp: 0, strip: null});
type BS = {tx: number; ty: number; sc: number; sx: number; sy: number; rot: number; skew: number; op: number; blur: number;
  track: number; origin: string; paint: Paint};
type G = {ch: string; s: Span; li: number; gi: number; ci: number; wi: number; space: boolean; x: number; w: number; fp: number;
  kern: number};
type Ln = {gs: G[]; w: number; h: number; top: number; fp: number};
type Geo = {lines: Ln[]; W: number; H: number; em: number; lh: number; nChars: number; nWords: number};
type Layer = (r: Render) => React.ReactNode;
type Deco = (ln: Ln, li: number) => React.ReactNode;
type Fx = {f: number; t: number; g: G[]; geo: Geo; cs: CS[]; bs: BS; under: Layer[]; over: Layer[]; free: Layer[];
  back: Layer[]; deco: Deco[]; accent: string; ink: string; paint: string; seed: number; tag?: string; swap?: any;
  suffix: Set<number>; px: number; align: string; alone: boolean};
type Render = {copy: (key: string, o?: {paint?: Paint; style?: CSS; char?: (g: G, s: CS) => Partial<CS>}) => React.ReactNode};

const each = (x: Fx, fn: (g: G, s: CS) => void) => x.g.forEach((g) => { if (!g.space) fn(g, x.cs[g.gi]); });
const firstSpan = (x: Fx): Span => x.g.find((g) => !g.space)?.s ?? ({text: ''} as Span);
const lineLeft = (x: Fx, ln: Ln) => (x.align === 'left' ? 0 : x.align === 'right' ? x.geo.W - ln.w : (x.geo.W - ln.w) / 2);
const isLight = (c: string) => { const [r, g, b] = rgba(c); return 0.299 * r + 0.587 * g + 0.114 * b > 200; };
/** white, unless the word itself is light (then the accent) */
const lightOr = (x: Fx) => (isLight(x.paint) ? x.accent : '#FFFFFF');
const swapList = (v: any): string[] => (Array.isArray(v) ? v : String(v ?? '').split('|')).map((w) => String(w).trim()).filter(Boolean);
const FLOW = ['#FF6A3D', '#FFC53D', '#B8F04A', '#3DE0C8', '#3DA8FF', '#8B6BFF', '#E86BFF'];
let _mc: CanvasRenderingContext2D | null = null;
/** baseline of a glyph inside a line box of height lnH, as the DOM places it (half-leading around ascent + descent) */
const baseOf = (s: Span, fp: number, lnH: number) => {
  if (!_mc && typeof document !== 'undefined') _mc = document.createElement('canvas').getContext('2d');
  if (!_mc) return lnH / 2 + 0.35 * fp;
  _mc.font = `${s.italic ? 'italic ' : ''}${s.weight ?? 400} ${fp}px "${s.font ?? 'Inter'}"`;
  const m = _mc.measureText('H');
  const asc = m.fontBoundingBoxAscent ?? fp * 0.8, desc = m.fontBoundingBoxDescent ?? fp * 0.2;
  return (lnH - (asc + desc)) / 2 + asc;
};
/** small spaced capitals under the word in the accent (a subtitle) */
const subtitle = (x: Fx, text: string, p: number) => {
  if (p <= 0) return;
  const s0 = firstSpan(x), em = x.geo.em;
  x.free.push(() => (
    <div key="subtitle" style={{position: 'absolute', left: '50%', top: x.geo.H / 2 + 0.52 * em, opacity: p, whiteSpace: 'pre',
      transform: `translate(-50%, ${((1 - p) * 0.1 * em).toFixed(1)}px)`, fontFamily: `"${s0.font ?? 'Inter'}"`, fontWeight: 700,
      fontSize: 0.16 * em, letterSpacing: '0.34em', lineHeight: 1.2, color: x.accent}}>{text.toUpperCase()}</div>));
};
/** stagger that never spreads a long word over more than `cap` frames */
const stag = (base: number, n: number, cap: number) => (n > 1 ? Math.min(base, cap / (n - 1)) : base);
const tintTo = (s: CS, c: string, k: number) => { if (k > 0.001) s.tint = {c, k: c01(k)}; };
const caret = (x: Fx, at: number, color: string, wEm: number, hEm: number, gapEm: number) => {
  // caret after `at` visible characters (counting across lines; it sits on the line of the next char)
  let k = 0, li = 0, xx = 0;
  for (const ln of x.geo.lines) {
    for (const g of ln.gs) { if (k === at) break; if (!g.space) k++; xx = g.x + g.w; li = g.li; }
    if (k === at) break;
  }
  const first = x.g.find((g) => !g.space);
  if (at === 0 && first) { li = first.li; xx = first.x - gapEm * 2 * first.fp; }
  x.deco.push((ln, i) => (i !== li ? null : (
    <div key={`caret${at}`} style={{position: 'absolute', left: xx + gapEm * ln.fp, top: (ln.h - hEm * ln.fp) / 2,
      width: Math.max(1.5, wEm * ln.fp), height: hEm * ln.fp, background: color}} />)));
};
const typeOn = (x: Fx, times: number[], blinkOn: number, blinkOff: number, color: string, wEm: number, gap: number) => {
  let shown = 0, ci = 0;
  each(x, (g, s) => { const t0 = times[ci++] ?? 0; if (x.f >= t0) shown++; else s.op = 0; });
  const last = times[times.length - 1] ?? 0;
  const blink = x.f > last + 2 ? (Math.floor(x.f - last) + blinkOn) % (blinkOn + blinkOff) < blinkOn : true;
  // with another animation to follow, the cursor goes once the word is typed: it must not outlive the word
  if (blink && (x.alone || x.f <= last + 2)) caret(x, shown, color, wEm, 0.74, gap);
};
// no vowels: random letters must never spell a word in a client's video
const POOL = 'BCDFGHJKLMNPQRSTVWXZ0123456789#%&';
const scramble = (x: Fx, lock: (ci: number) => number, salt: number, grey: string | null) => {
  let ci = 0;
  each(x, (g, s) => {
    const fl = lock(ci++);
    if (x.f < fl) { s.text = POOL[Math.floor(hash(g.ci + salt, Math.floor(x.f / 1.5)) * POOL.length)]; if (grey) tintTo(s, grey, 1); }
  });
};
/** a highlight box per line that wipes left to right; glyphs the box has passed turn to `textColor` */
const markerBox = (x: Fx, p: number, o: {fill: string; textColor: string; skew: number; border?: string; shadow?: string;
  pad: [number, number, number, number]}) => {
  x.deco.push((ln, li) => {
    if (p <= 0) return null;
    const fp = ln.fp;
    const [l, r, top, bot] = o.pad;
    const w = ln.w + (l + r) * fp;
    return (
      <div key={`box${li}`} style={{position: 'absolute', left: -l * fp, top: (ln.h - fp) / 2 + top * fp, width: w,
        height: fp * (1 - top) + bot * fp, background: o.fill, transform: o.skew ? `skewX(${o.skew}deg)` : undefined,
        border: o.border, boxShadow: o.shadow, boxSizing: 'border-box',
        clipPath: `inset(-20% ${(100 * (1 - p)).toFixed(2)}% -20% -4%)`}} />
    );
  });
  each(x, (g, s) => {
    const ln = x.geo.lines[g.li];
    const edge = p * (ln.w + 0.2 * ln.fp) - 0.1 * ln.fp;
    tintTo(s, o.textColor, c01((edge - g.x) / Math.max(1, g.w)));
  });
};
/** liquid surface polygon (block pixels) for a fill that rises from the bottom of the letters to above their top */
const liquid = (x: Fx, o: {hold: number; rise: number; amp: number; lambda: number; speed: number}) => {
  let p = c01((x.f - o.hold) / o.rise);
  p = EZ['power1.inOut'](p);
  const ln0 = x.geo.lines[0], lnN = x.geo.lines[x.geo.lines.length - 1];
  const capTop = ln0.top + (ln0.h - 0.72 * ln0.fp) / 2 - 0.06 * ln0.fp, bottom = lnN.top + (lnN.h + 0.72 * lnN.fp) / 2 + 0.03 * lnN.fp;
  const amp = o.amp * x.geo.em * (p > 0 && p < 1 ? 1 : 0);
  const level = lerp(bottom, capTop - 2 * o.amp * x.geo.em, p);
  const W = x.geo.W, pad = x.geo.em;
  const pts: string[] = [`${-pad}px ${x.geo.H + pad}px`];
  for (let xx = -pad; xx <= W + pad; xx += Math.max(4, W / 80))
    pts.push(`${xx.toFixed(1)}px ${(level + amp * Math.sin((xx / (o.lambda * x.geo.em)) * 2 * Math.PI + x.t * o.speed)).toFixed(2)}px`);
  pts.push(`${W + pad}px ${x.geo.H + pad}px`);
  return `polygon(${pts.join(', ')})`;
};

// ------------------------------------------------------------------ the 40 animations
type Anim = (x: Fx) => void;
const A: Record<string, Anim> = {
  // ---------------- set A (in)
  typewriter: (x) => {
    const r = rng(x.seed + 1);
    const times: number[] = [];
    let t = 0;
    for (let i = 0; i < x.geo.nChars; i++) { times.push(t); t += 5 + Math.round(r() * 2); }
    typeOn(x, times, 8, 8, x.accent, 0.024, 0.034);
  },
  mask_rise: (x) => {
    const st = stag(3, x.geo.nChars, 12);
    let ci = 0;
    each(x, (g, s) => { s.mask = 'rise'; s.my = 112 * (1 - tw(x.f, 3 + st * ci++, 9, 'power3.out')); });
  },
  scale_punch: (x) => {
    const dim = '#8E8B99';
    const a = tw(x.f, 2, 6, 'expo.out'), b = tw(x.f, 8, 10, 'power2.out');
    x.bs.sc = x.f < 8 ? lerp(2.6, 1.04, a) : lerp(1.04, 1, b);
    x.bs.op = lerp(0.3, 1, a);
    each(x, (g, s) => tintTo(s, mix(dim, mix(x.accent, '#FFFFFF', 0.25), a), 1 - b));
  },
  tracking_close: (x) => {
    const a = tw(x.f, 0, 34, 'power2.out'), b = tw(x.f, 0, 34, 'power1.out');
    x.bs.track += lerp(1.145, 0, a);
    x.bs.op = lerp(0.45, 1, b);
    x.bs.blur = lerp(0.046, 0, b);
    each(x, (g, s) => tintTo(s, '#8E8B99', 1 - b));
  },
  bounce_drop: (x) => {
    const st = stag(4.3, x.geo.nChars, 20);
    let ci = 0;
    each(x, (g, s) => {
      const t0 = 7 + st * ci++;
      if (x.f < t0) { s.op = 0; return; }
      s.ty = keys(x.f, t0, -2.17, [[0.385, 3, 'power1.in'], [-0.315, 6, 'sine.inOut'], [0.091, 5, 'sine.inOut'],
        [-0.028, 4, 'sine.inOut'], [0, 4, 'sine.out']]);
    });
  },
  blur_focus: (x) => {
    x.bs.op = tw(x.f, 0, 8, 'power1.out');
    x.bs.blur = lerp(0.104, 0, tw(x.f, 0, 21, 'power2.out'));
  },
  slot_roll: (x) => {
    const r = rng(x.seed + 707);
    const L = 'BCDFGHKLMNPRSTVXZ';
    let ci = 0;
    const n = x.geo.nChars;
    each(x, (g, s) => {
      const k = n > 1 ? (ci * 3) / (n - 1) : 0;
      ci++;
      const cnt = Math.round(9 + 3 * k);
      const letters = Array.from({length: cnt}, () => L[Math.floor(r() * L.length)]);
      const up = g.ch === g.ch.toUpperCase();
      s.mask = 'window';
      s.strip = {letters: up ? letters : letters.map((c) => c.toLowerCase()), color: x.accent,
        pos: cnt * tw(x.f, 0, 12 + 7.7 * k, 'back.out')};
    });
  },
  // ---------------- set A (hold)
  highlight_swipe: (x) => markerBox(x, tw(x.f, 12, 20, 'power1.inOut'),
    {fill: x.accent, textColor: x.ink, skew: 0, pad: [0.064, 0.11, 0.0, 0.02]}),
  liquid_fill: (x) => {
    x.bs.paint = {stroke: alpha(x.paint, 0.55), w: 0.0065};
    const clip = liquid(x, {hold: 13, rise: 34, amp: 0.043, lambda: 0.75, speed: 7});
    x.over.push((r) => r.copy('fill', {style: {clipPath: clip}}));
  },
  outline_echo: (x) => {
    const p = c01((x.f - 12) / 34);
    const spread = 1 - (1 - p) ** 2 + Math.max(0, x.f - 46) / FR * 0.12;
    for (let k = 0; k < 10; k++) {
      const side = k % 2 ? 1 : -1, n = Math.floor(k / 2) + 1;
      const wob = Math.sin(x.t * 3 + n * 0.9) * 2;
      const dy = side * n * (0.157 + wob / 254) * spread * x.geo.em;
      x.under.push((r) => r.copy(`echo${k}`, {paint: {stroke: x.accent, w: 0.006},
        style: {transform: `translateY(${dy.toFixed(2)}px)`, opacity: Math.min(1, spread * 2)}}));
    }
  },
  weight_shift: (x) => {
    const st = stag(6, x.geo.nChars, 24);
    let ci = 0;
    each(x, (g, s) => {
      const p = tw(x.f, 9 + st * ci++, 16, 'power2.inOut');
      s.weight = Math.round(lerp(100, g.s.weight ?? 900, p));
      tintTo(s, x.accent, 1 - p);
    });
  },
  light_sweep: (x) => {
    const p = tw(x.f, 14, 26, 'power1.inOut');
    if (x.f < 14 || p >= 1) return;
    const dim = Math.sin(Math.PI * c01((x.f - 10) / 34));
    each(x, (g, s) => { s.bright = 1 - 0.42 * dim; });
    x.over.push((r) => r.copy('sweep', {char: () => ({bright: 1}), paint: {band: {x: lerp(-0.6, 1.6, p), w: 0.34}}}));
  },
  letter_wave: (x) => each(x, (g, s) => {
    const ph = 2 * Math.PI * x.t - g.ci * 1.15 + 0.6;
    s.ty += -0.125 * Math.sin(ph);
    s.rot += -9 * Math.cos(ph);
    tintTo(s, x.accent, (Math.sin(ph) + 1) / 2);
  }),
  hand_jitter: (x) => {
    const step = Math.floor(x.t * 15);
    each(x, (g, s) => {
      const r = rng(step * 131 + g.ci * 17 + 5 + x.seed);
      s.tx += (r() - 0.5) * 0.04; s.ty += (r() - 0.5) * 0.04; s.rot += (r() - 0.5) * 12;
    });
    const d = 0.026 * x.geo.em;
    x.under.push((r) => r.copy('jitter-shadow', {paint: {flat: darken(x.accent, 0.35)},
      style: {transform: `translate(${d}px, ${d}px)`}}));
  },
  // ---------------- set A (out)
  diagonal_slice: (x) => {
    const {W, H, em} = x.geo;
    const dy = 34, cut = 55;
    const line = tw(x.f, 8, 10, 'power2.out'), fade = 1 - tw(x.f, 28, 2);
    const move = tw(x.f, 29, 32, 'power2.in');
    x.bs.paint = 'hidden';
    const half = (key: string, clip: string, sx: number, sy: number) => x.over.push((r) => r.copy(key, {paint: 'normal',
      style: {clipPath: clip, transform: `translate(${(sx * 2.69 * em * move).toFixed(1)}px, ${(sy * 0.14 * em * move).toFixed(1)}px)`}}));
    half('top', `polygon(-50% -50%, 150% -50%, 150% ${cut - dy}%, -50% ${cut + dy}%)`, -1, -1);
    half('bot', `polygon(-50% ${cut + dy}%, 150% ${cut - dy}%, 150% 150%, -50% 150%)`, 1, 1);
    if (line > 0 && fade > 0) x.over.push(() => (
      <div key="slice-line" style={{position: 'absolute', left: -0.53 * em, width: W + 1.06 * em, top: H * cut / 100,
        height: Math.max(1.5, 0.0106 * em), background: x.accent, transform: 'rotate(-7.3deg)', opacity: fade,
        clipPath: `inset(0 ${(100 * (1 - line)).toFixed(1)}% 0 0)`}} />));
  },
  shutter_close: (x) => {
    const N = 30;
    x.bs.paint = 'hidden';
    for (let j = 0; j < N; j++) {
      const a = (j / N) * 100 - 0.12, b = 100 - ((j + 1) / N) * 100 - 0.12, mid = ((j + 0.5) / N) * 100;
      const p = tw(x.f, 29 + (j / N) * 26, 8, 'power2.in');
      if (p >= 1) continue;
      const l = lerp(a, mid, p), rr = lerp(b, 100 - mid, p);
      x.over.push((r) => r.copy(`slat${j}`, {paint: 'normal', style: {clipPath: `inset(-30% ${rr.toFixed(2)}% -30% ${l.toFixed(2)}%)`}}));
    }
  },
  pixel_break: (x) => {
    if (x.f < 12) return;
    x.bs.paint = 'hidden';
    x.over.push((r) => <CanvasFx key="pixel" x={x} mode="pixel" />);
  },
  gravity_fall: (x) => {
    const n = x.geo.nChars;
    const r = rng(x.seed + 18);
    const order = Array.from({length: n}, (_, i) => i);
    for (let i = n - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)); [order[i], order[j]] = [order[j], order[i]]; }
    const st = stag(7, n, 28);
    const plan = new Map<number, [number, number, number]>();
    order.forEach((ci, k) => plan.set(ci, [20 + k * st, (r() < 0.5 ? -1 : 1) * (20 + r() * 16), (r() - 0.3) * 0.19]));
    each(x, (g, s) => {
      const [f0, rot, dx] = plan.get(g.ci)!;
      const p = tw(x.f, f0, 23, 'power2.in');
      s.origin = '50% 80%';
      s.ty += 1.87 * p; s.tx += dx * p; s.rot += rot * p;
      s.op *= 1 - tw(x.f, f0 + 17, 6);
      tintTo(s, x.accent, tw(x.f, f0, 12));
    });
  },
  dust_away: (x) => {
    if (x.f < 24) return;
    x.bs.paint = 'hidden';
    x.over.push(() => <CanvasFx key="dust" x={x} mode="dust" />);
  },
  zoom_into: (x) => {
    const {lines, W} = x.geo;
    // zoom into the counter of an O if the word has one, otherwise the middle letter
    const vis = x.g.filter((g) => !g.space);
    const o = vis.find((g) => /[OoQ0]/.test(g.ch)) ?? vis.find((g) => /[DdBbPpAaRe]/.test(g.ch) && g.ci > 0) ?? vis[Math.floor(vis.length / 2)];
    if (!o) return;
    const ln = lines[o.li];
    const lineLeft = (W - ln.w) / 2;
    const ox = lineLeft + o.x + o.w * 0.5, oy = ln.top + ln.h * 0.56;
    const f = x.f;
    const lnS = 0.0022 * Math.min(f, 40) + 0.0141 * Math.max(0, f - 40) ** 1.62;
    const p = c01(Math.max(0, f - 40) / 31);
    x.bs.origin = `${ox}px ${oy}px`;
    x.bs.sc *= Math.exp(lnS);
    x.bs.tx += (Math.min(f, 38) / 38) * 0.056 + ((W / 2 - ox) * p) / x.geo.em;
    x.bs.op *= 1 - tw(f, 66, 5);
  },
  // ---------------- set B (in)
  typewriter_fast: (x) => typeOn(x, Array.from({length: x.geo.nChars}, (_, i) => 1 + i * 1.55), 8, 7, x.accent, 0.038, 0.038),
  fade_up: (x) => {
    const p = tw(x.f, 2, 13, 'power2.out');
    x.bs.op *= p; x.bs.ty += 0.108 * (1 - p);
    each(x, (g, s) => tintTo(s, '#BDBDBD', 1 - p));
  },
  blur_in: (x) => {
    const p = tw(x.f, 0, 24, 'power2.out');
    x.bs.op *= p; x.bs.blur += 0.123 * (1 - p); x.bs.track += 0.37 * (1 - p);
  },
  tracking_expand: (x) => {
    x.bs.op *= tw(x.f, 0, 4);
    x.bs.track += 0.45 * tw(x.f, 4, 22, 'power2.out');
  },
  marker_highlight: (x) => {
    each(x, (g, s) => { s.op *= tw(x.f, 2, 5); tintTo(s, '#BDBDBD', 1 - tw(x.f, 2, 5)); });
    if (x.f >= 1 && x.f < 4) caret(x, 0, x.ink, 0.037, 0.8, 0.0);
    markerBox(x, tw(x.f, 3, 15, 'power2.inOut'), {fill: x.accent, textColor: x.ink, skew: -6,
      border: `${Math.max(2, 0.037 * x.geo.em)}px solid ${x.ink}`, shadow: `${0.037 * x.geo.em}px ${0.037 * x.geo.em}px 0 ${x.ink}`,
      pad: [0.11, 0.11, 0.04, 0.02]});
  },
  word_stagger: (x) => {
    each(x, (g, s) => {
      const p = tw(x.f, g.wi * 4, 10, 'power2.out');
      s.op *= p; s.ty += 0.31 * (1 - p);
      tintTo(s, '#C9C9C9', 1 - p);
    });
    if (x.geo.nWords < 2) return;
    const last = x.geo.nWords - 1;
    const pill = tw(x.f, 17, 8, 'power1.out');
    each(x, (g, s) => { if (g.wi === last) tintTo(s, x.accent, tw(x.f, 19, 8, 'power1.out')); });
    x.deco.push((ln, li) => {
      const ws = ln.gs.filter((g) => g.wi === last && !g.space);
      if (!ws.length || pill <= 0) return null;
      const fp = ln.fp, l = ws[0].x - 0.12 * fp, rgt = ws[ws.length - 1].x + ws[ws.length - 1].w + 0.12 * fp;
      return <div key={`pill${li}`} style={{position: 'absolute', left: l, width: rgt - l, top: (ln.h - fp) / 2 - 0.02 * fp,
        height: fp * 1.18, borderRadius: 0.09 * fp, background: mix('#B9B9B9', x.ink, pill), opacity: pill}} />;
    });
  },
  count_up: (x) => {
    x.bs.op *= tw(x.f, 0, 4);
    each(x, (g, s) => { if (x.suffix.has(g.ci)) { s.op *= tw(x.f, 25, 6); tintTo(s, x.accent, 1); } });
  },
  scramble: (x) => {
    x.bs.op *= tw(x.f, 0, 4);
    const n = x.geo.nChars;
    scramble(x, (ci) => 4 + (n > 1 ? (ci * 19) / (n - 1) : 0), 31, '#D4D2D6');
  },
  rgb_glitch: (x) => {
    x.bs.op *= tw(x.f, 0, 4);
    const f = Math.floor(x.f);
    const bi = [13, 20, 25, 29].indexOf(f);
    const calm = f > 31;
    const em = x.geo.em;
    const r = rng(900 + bi + x.seed);
    if (!calm) {
      const gx = bi < 0 ? -0.037 * em : (r() - 0.5) * 0.133 * em;
      const go = bi < 0 ? 0.55 : 0.9;
      x.under.push((rr) => rr.copy('ghost', {paint: {flat: x.accent}, style: {transform: `translateX(${gx.toFixed(1)}px)`, opacity: go}}));
    }
    if (bi < 0) return;
    x.bs.paint = 'hidden';
    for (let k = 0; k < 3; k++) {
      const y0 = k * 33 + r() * 8, y1 = Math.max(0, 100 - (y0 + 26 + r() * 10)), dx = (r() - 0.5) * 0.266 * em;
      x.over.push((rr) => rr.copy(`slice${k}`, {paint: k === 1 ? {flat: x.accent} : 'normal',
        style: {clipPath: `inset(${y0.toFixed(1)}% -10% ${y1.toFixed(1)}% -10%)`, transform: `translateX(${dx.toFixed(1)}px)`}}));
    }
  },
  letter_flip: (x) => {
    const st = stag(3.4, x.geo.nChars, 14);
    let ci = 0;
    each(x, (g, s) => {
      const p = tw(x.f, st * ci++, 5, 'power2.out');
      s.rx = -90 * (1 - p); s.op *= p; s.origin = '50% 92%'; s.persp = 3;
    });
  },
  split_reveal: (x) => {
    x.bs.op *= tw(x.f, 0, 4);
    const em = x.geo.em;
    const open = tw(x.f, 3, 20, 'power2.out');
    const d = x.tag ? 0.39 * open : 0.39 * (1 - open);
    x.bs.paint = 'hidden';
    x.over.push((r) => r.copy('top', {paint: 'normal', style: {clipPath: 'inset(-30% -10% 50% -10%)', transform: `translateY(${-d * em}px)`}}));
    x.over.push((r) => r.copy('bot', {paint: 'normal', style: {clipPath: 'inset(50% -10% -30% -10%)', transform: `translateY(${d * em}px)`}}));
    if (!x.tag) return;
    const p = tw(x.f, 5, 10, 'power3.out');
    const s0 = x.g.find((g) => !g.space)?.s ?? ({} as Span);
    x.over.push(() => (
      <div key="tag" style={{position: 'absolute', left: '50%', top: '50%', transform: `translate(-50%, -50%) scaleX(${p})`,
        opacity: p, background: x.accent, color: x.ink, fontFamily: `"${s0.font ?? 'Inter'}"`, fontWeight: 800,
        fontSize: 0.2 * em, letterSpacing: '0.34em', padding: `${0.033 * em}px ${0.066 * em}px ${0.033 * em}px ${0.125 * em}px`,
        borderRadius: 0.026 * em, whiteSpace: 'pre', lineHeight: 1.2}}>{x.tag}</div>));
  },
  extrude_3d: (x) => {
    x.bs.op *= tw(x.f, 0, 4);
    const e = tw(x.f, 3, 8, 'power2.out');
    const d = 0.07 * x.geo.em * e;
    x.bs.tx -= 0.014 * e; x.bs.ty -= 0.014 * e;
    for (let k = 7; k >= 1; k--) {
      const o = (k * d) / 7;
      x.under.push((r) => r.copy(`ex${k}`, {paint: {flat: darken(x.paint, lerp(0.38, 0.78, k / 7))},
        style: {transform: `translate(${o.toFixed(2)}px, ${o.toFixed(2)}px)`}}));
    }
  },
  liquid_fill_fast: (x) => {
    x.bs.op *= tw(x.f, 0, 6);
    x.bs.paint = {stroke: x.paint, w: 0.0165};
    x.under.push((r) => r.copy('tint', {paint: {flat: alpha(x.paint, 0.14)}}));
    const clip = liquid(x, {hold: 16, rise: 8, amp: 0.021, lambda: 0.46, speed: 14});
    x.over.push((r) => r.copy('fill', {style: {clipPath: clip}}));
  },
  decode_marker: (x) => {
    x.bs.op *= tw(x.f, 0, 4);
    const n = x.geo.nChars;
    scramble(x, (ci) => 6 + (n > 1 ? (ci * 8) / (n - 1) : 0), 51, null);
    if (x.f >= 22 && x.f < 25) caret(x, 0, x.ink, 0.028, 0.86, 0.0);
    markerBox(x, tw(x.f, 23, 8, 'power2.inOut'), {fill: x.ink, textColor: x.accent, skew: -9, pad: [0.083, 0.04, 0.02, 0.06]});
  },
  blur_bounce: (x) => {
    const st = stag(2.2, x.geo.nChars, 12);
    const pat = [1, 1, 0, 0, 1, 0];
    let ci = 0;
    each(x, (g, s) => {
      const t0 = st * ci;
      if (pat[ci % pat.length]) tintTo(s, x.accent, 1);
      ci++;
      s.op *= tw(x.f, t0, 0.5);
      s.ty += keys(x.f, t0 + 0.5, -1.55, [[0.233, 7, 'power2.in'], [-0.109, 4, 'power2.out'], [0, 4, 'power1.inOut']]);
      s.blur += keys(x.f, t0 + 0.5, 0.054, [[0.016, 7, 'power2.in'], [0, 4, 'power2.out']]);
    });
  },
  zoom_shake: (x) => {
    const p = tw(x.f, 0, 6, 'power3.out');
    x.bs.sc *= lerp(3.2, 1, p); x.bs.blur += 0.105 * (1 - p);
    x.bs.tx += keys(x.f, 6, 0, [[-0.029, 1, 'none'], [0.023, 1, 'none'], [-0.017, 1, 'none'], [0, 1, 'none']]);
    x.bs.rot += keys(x.f, 6, 0, [[-1.5, 1, 'none'], [1.2, 1, 'none'], [-0.6, 1, 'none'], [0, 1, 'none']]);
  },
  rise: (x) => {
    const st = stag(1.6, x.geo.nChars, 10);
    let ci = 0;
    each(x, (g, s) => { s.mask = 'rise'; s.my = 110 * (1 - tw(x.f, 2 + st * ci++, 7, 'power3.out')); });
  },
  outline_extrude: (x) => {
    x.bs.op *= tw(x.f, 0, 5, 'power1.in');
    const em = x.geo.em;
    const fill = c01((x.f - 5) / 5);
    const e = tw(x.f, 10, 7, 'power1.out');
    x.bs.paint = {stroke: x.paint, w: 0.0145};
    x.over.push((r) => r.copy('fill', {style: {opacity: fill}}));
    for (let k = 4; k >= 1; k--) {
      const o = k * 0.021 * em * e;
      x.under.push((r) => r.copy(`ol${k}`, {paint: {stroke: darken(x.paint, lerp(0.22, 0.62, k / 4)), w: 0.013},
        style: {transform: `translate(${o.toFixed(2)}px, ${o.toFixed(2)}px)`, opacity: e}}));
    }
    x.bs.tx -= 0.016 * e; x.bs.ty -= 0.016 * e;
  },
  // ---------------- set B (hold)
  sine_wave: (x) => each(x, (g, s) => {
    const ph = 2 * Math.PI * (x.t / 0.95) - g.ci * 0.62;
    s.ty += -0.13 * Math.sin(ph); s.rot += 6 * Math.cos(ph);
    tintTo(s, x.accent, c01((Math.sin(ph + 0.4) + 0.05) * 2.6));
  }),
  strike_swap: (x) => {
    const line = tw(x.f, 5, 5, 'power2.out');
    each(x, (g, s) => tintTo(s, '#858385', tw(x.f, 5, 5)));
    x.deco.push((ln, li) => line <= 0 ? null : (
      <div key={`strike${li}`} style={{position: 'absolute', left: -0.05 * ln.fp, width: ln.w + 0.1 * ln.fp,
        top: ln.h * 0.54 - 0.02 * ln.fp, height: Math.max(2, 0.041 * ln.fp), background: x.accent,
        transform: `scaleX(${line})`, transformOrigin: '0 50%'}} />));
    if (!x.swap) return;
    const out = tw(x.f, 18, 6, 'power2.in');
    x.bs.origin = '50% 100%';
    x.bs.ty -= 0.46 * out; x.bs.sy *= 1 - out; x.bs.op *= 1 - out;
    const inn = tw(x.f, 20, 7, 'power2.out');
    if (inn <= 0) return;
    const s0 = x.g.find((g) => !g.space)?.s ?? ({} as Span);
    const fp = x.geo.lines[0]?.fp ?? x.geo.em;
    x.free.push(() => (
      <div key="swap" style={{position: 'absolute', left: '50%', top: 0, whiteSpace: 'pre', transformOrigin: '50% 0%',
        lineHeight: x.geo.lh, opacity: inn,
        transform: `translateX(-50%) translateY(${(0.51 * (1 - inn) * fp).toFixed(1)}px) scaleY(${inn})`}}>
        <span style={{fontFamily: `"${s0.font ?? 'Inter'}"`, fontWeight: s0.weight ?? 800, fontStyle: s0.italic ? 'italic' : 'normal',
          fontSize: fp, letterSpacing: `${s0.tracking ?? 0}em`, ...textPaint({...s0, gradient: undefined, texture: undefined, color: x.accent}, 1080 * x.px, x.t)}}>
          {caseOf(x.swap!, s0.case)}</span>
      </div>));
  },
  // ---------------- set C (three more owner reels, 2026-12-22): C01-C24
  pop_in: (x) => {
    const st = stag(2.6, x.geo.nChars, 14);
    let ci = 0;
    each(x, (g, s) => {
      const t0 = 1 + st * ci;
      if (ci % 2 === 1) tintTo(s, x.accent, 1);
      ci++;
      if (x.f < t0) { s.op = 0; return; }
      s.origin = '50% 70%';
      s.sc *= keys(x.f, t0, 0, [[1.22, 4, 'power2.out'], [0.94, 2, 'sine.inOut'], [1, 3, 'sine.out']]);
      s.rot += -14 * (1 - tw(x.f, t0, 6, 'power2.out'));
    });
  },
  mask_slide: (x) => {
    const p = tw(x.f, 2, 12, 'power3.out');
    const bar = tw(x.f, 0, 3, 'power2.out'), barOp = 1 - tw(x.f, 26, 4);
    const dx = (1 - p) * (x.geo.W + 0.1 * x.geo.em);
    x.bs.paint = 'hidden';
    x.over.push((r) => (
      <div key="mslide" style={{position: 'absolute', inset: 0, clipPath: 'inset(-50% -50% -50% 0)'}}>
        {r.copy('mslide-in', {paint: 'normal', style: {transform: `translateX(${(-dx).toFixed(1)}px)`}})}
      </div>));
    if (bar > 0 && barOp > 0) x.deco.push((ln, li) => (
      <div key={`mbar${li}`} style={{position: 'absolute', left: ln.w + 0.07 * ln.fp, top: (ln.h - 0.84 * ln.fp) / 2,
        width: Math.max(1.5 * x.px, 0.028 * ln.fp), height: 0.84 * ln.fp, background: x.paint, opacity: barOp,
        transform: `scaleY(${bar})`}} />));
  },
  spin_in: (x) => {
    const st = stag(2.2, x.geo.nChars, 14);
    const n = x.geo.nChars;
    let ci = 0;
    each(x, (g, s) => {
      const t0 = 1 + st * ci;
      const p = tw(x.f, t0, 10, 'power2.out');
      if (x.f < t0) s.op = 0;
      s.rot += -320 * (1 - p); s.sc *= lerp(0.15, 1, p);
      tintTo(s, x.accent, tw(x.f, 19 + (n > 1 ? (ci * 4) / (n - 1) : 0), 2));
      ci++;
    });
  },
  color_sweep: (x) => {
    const st = stag(2.4, x.geo.nChars, 16);
    let ci = 0;
    each(x, (g, s) => {
      const t0 = 2 + st * ci++;
      tintTo(s, x.accent, tw(x.f, t0, 3));
      s.ty += -0.09 * Math.sin(Math.PI * tw(x.f, t0, 6, 'sine.inOut'));
    });
  },
  box_reveal: (x) => {
    const grow = tw(x.f, 1, 8, 'power2.out'), wipe = tw(x.f, 15, 8, 'power2.inOut'), tail = 1 - tw(x.f, 23, 3);
    if (x.f < 15) each(x, (g, s) => { s.op = 0; });
    if (grow <= 0 || tail <= 0) return;
    x.over.push(() => (
      <React.Fragment key="boxrev">
        {x.geo.lines.map((ln, li) => {
          const fp = ln.fp, bw = ln.w + 0.16 * fp, l0 = lineLeft(x, ln) - 0.08 * fp, thin = Math.max(1.5 * x.px, 0.03 * fp);
          let left = l0 + (bw - Math.max(thin, bw * grow)) / 2, w = Math.max(thin, bw * grow);
          if (wipe > 0) { left = l0 + (bw - thin) * wipe; w = Math.max(thin, bw - (bw - thin) * wipe); }
          return <div key={li} style={{position: 'absolute', left, width: w, top: ln.top + (ln.h - 0.86 * fp) / 2,
            height: 0.86 * fp, background: x.paint, opacity: tail}} />;
        })}
      </React.Fragment>));
  },
  neon_flicker: (x) => {
    const ON = [3, 8, 13, 15, 16, 17, 19, 20, 21];
    const f = Math.floor(x.f);
    if (!(f >= 23 || ON.includes(f))) { x.bs.paint = {flat: alpha(x.paint, 0.2)}; return; }
    const gl = 0.07 * x.geo.em;
    x.under.push((r) => r.copy('neon-glow2', {style: {filter: `blur(${(gl * 2.6).toFixed(1)}px)`, opacity: 0.6}}));
    x.under.push((r) => r.copy('neon-glow', {style: {filter: `blur(${gl.toFixed(1)}px)`, opacity: 0.95}}));
  },
  stretch: (x) => {
    const st = stag(1.7, x.geo.nChars, 12);
    let ci = 0;
    each(x, (g, s) => {
      const t0 = 1 + st * ci++;
      if (x.f < t0) { s.op = 0; return; }
      s.origin = '50% 88%';
      s.sy *= keys(x.f, t0, 0.12, [[1.38, 4, 'power2.out'], [0.86, 3, 'sine.inOut'], [1.06, 3, 'sine.inOut'], [1, 3, 'sine.out']]);
      s.sx *= keys(x.f, t0, 1.9, [[0.84, 4, 'power2.out'], [1.08, 3, 'sine.inOut'], [0.97, 3, 'sine.inOut'], [1, 3, 'sine.out']]);
    });
  },
  circle_text: (x) => {
    const ln = x.geo.lines[0];
    if (!ln) return;
    const R = (ln.w * 1.08) / (2 * Math.PI);
    const left = lineLeft(x, ln), cx = x.geo.W / 2, cy = x.geo.H / 2;
    const spin = (x.t * 55 * Math.PI) / 180;
    const st = stag(1, x.geo.nChars, 18);
    let ci = 0;
    each(x, (g, s) => {
      if (g.li !== 0) { s.op = 0; return; }
      const a = ((g.x + g.w / 2) / ln.w) * 2 * Math.PI - Math.PI / 2 + spin;
      const nx = left + g.x + g.w / 2 - cx, ny = ln.top + ln.h / 2 - cy;
      s.tx += (R * Math.cos(a) - nx) / g.fp; s.ty += (R * Math.sin(a) - ny) / g.fp;
      s.rot += (a * 180) / Math.PI + 90;
      const p = tw(x.f, 1 + st * ci++, 4, 'power2.out');
      s.op *= p; s.sc *= lerp(0.4, 1, p);
    });
    const d = tw(x.f, 6, 8, 'back.out'), D = 0.52 * R;
    if (d > 0) x.over.push(() => <div key="ring-dot" style={{position: 'absolute', left: cx - D / 2, top: cy - D / 2,
      width: D, height: D, borderRadius: '50%', background: x.accent, transform: `scale(${d.toFixed(3)})`}} />);
  },
  stroke_draw: (x) => {
    const em = x.geo.em, st = stag(1.2, x.geo.nChars, 8);
    const fill = tw(x.f, 18, 10, 'power1.inOut');
    const sw = Math.max(1.2 * x.px, 0.016 * em);
    x.bs.paint = 'hidden';
    x.over.push(() => (
      <svg key="sdraw" width={x.geo.W} height={x.geo.H} style={{position: 'absolute', left: 0, top: 0, overflow: 'visible'}}>
        {x.geo.lines.map((ln) => {
          const left = lineLeft(x, ln);
          return ln.gs.filter((g) => !g.space).map((g) => {
            const D = 4.2 * g.fp, p = tw(x.f, st * g.ci, 16, 'power1.inOut');
            return <text key={`sd${g.gi}`} x={left + g.x} y={ln.top + baseOf(g.s, g.fp, ln.h)} fontFamily={g.s.font ?? 'Inter'}
              fontWeight={g.s.weight ?? 400} fontStyle={g.s.italic ? 'italic' : 'normal'} fontSize={g.fp} fill="none"
              stroke={x.paint} strokeWidth={sw} strokeDasharray={`${D} ${D}`} strokeDashoffset={D * (1 - p)}>{g.ch}</text>;
          });
        })}
      </svg>));
    if (fill > 0) x.over.push((r) => r.copy('sdraw-fill', {paint: 'normal', style: {opacity: fill}}));
  },
  skew_slide: (x) => {
    x.bs.op *= tw(x.f, 1, 2);
    x.bs.tx += keys(x.f, 1, x.geo.W / x.geo.em + 1.4, [[-0.09, 9, 'power3.out'], [0, 8, 'sine.inOut']]);
    x.bs.skew += -20 * (1 - tw(x.f, 6, 8, 'power2.out'));
  },
  kinetic_stack: (x) => {
    const s0 = firstSpan(x), fp = x.geo.lines[0]?.fp ?? x.geo.em, em = x.geo.em;
    const word = x.g.map((g) => g.ch).join('').trim();
    const row = Array.from({length: 11}, () => word).join(' ');
    x.bs.paint = 'hidden';
    x.free.push(() => (
      <div key="kstack" style={{position: 'absolute', left: '50%', top: '50%', width: 0, height: 0}}>
        {[-2, -1, 0, 1, 2].map((k, j) => {
          const dir = j % 2 ? 1 : -1;
          const p = tw(x.f, 1 + j * 1.5, 7, 'power2.out');
          const dx = dir * (x.t * 0.55 * em) - dir * (1 - p) * 1.5 * em + (j % 2) * 0.5 * x.geo.W;
          const paint: CSS = k === 0 ? {color: x.accent}
            : {color: 'transparent', WebkitTextStroke: `${Math.max(1, 0.012 * fp).toFixed(2)}px ${alpha(x.paint, 0.55)}`};
          return <div key={k} style={{position: 'absolute', left: 0, top: k * 0.98 * fp - (fp * x.geo.lh) / 2,
            transform: `translateX(-50%) translateX(${dx.toFixed(1)}px)`, whiteSpace: 'pre', fontFamily: `"${s0.font ?? 'Inter'}"`,
            fontWeight: s0.weight ?? 800, fontStyle: s0.italic ? 'italic' : 'normal', fontSize: fp, lineHeight: x.geo.lh,
            letterSpacing: `${s0.tracking ?? 0}em`, opacity: p, ...paint}}>{row}</div>;
        })}
      </div>));
  },
  letter_shuffle: (x) => {
    const r = rng(x.seed + 15);
    x.geo.lines.forEach((ln) => {
      const vis = ln.gs.filter((g) => !g.space), n = vis.length;
      if (n < 2) return;
      const perm = vis.map((_, i) => i);
      for (let i = n - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)); [perm[i], perm[j]] = [perm[j], perm[i]]; }
      // consonants first, then vowels: a word's own letters can spell another word, and some of those are rude
      const vowel = (i: number) => +/[aeiouy]/i.test(vis[i].ch);
      perm.sort((a, b) => vowel(a) - vowel(b));
      if (perm.every((v, i) => vis[v].ch === vis[i].ch)) [perm[0], perm[1]] = [perm[1], perm[0]];
      const st = stag(2.2, n, 12);
      vis.forEach((g, i) => {
        const s = x.cs[g.gi], from = vis[perm[i]];
        const p = tw(x.f, 8 + st * i, 11, 'power2.inOut');
        s.tx += ((from.x + (from.w - g.w) / 2 - g.x) * (1 - p)) / g.fp;
        s.ty += (i % 2 ? -1 : 1) * 0.42 * Math.sin(Math.PI * p);
      });
    });
    each(x, (g, s) => { s.op *= tw(x.f, 0, 6); tintTo(s, '#BDBDBD', 1 - tw(x.f, 0, 6)); });
  },
  pixel_reveal: (x) => {
    if (x.f >= 22) return;
    x.bs.paint = 'hidden';
    x.over.push(() => <CanvasFx key="pixrev" x={x} mode="reveal" />);
  },
  jelly: (x) => {
    x.bs.op *= tw(x.f, 0, 1);
    x.bs.sc *= lerp(0.42, 1, tw(x.f, 0, 4, 'power2.out'));
    const w = Math.exp(-x.f / 5.5) * Math.sin(x.f * 0.95);
    x.bs.sx *= 1 + 0.16 * w; x.bs.sy *= 1 - 0.16 * w;
  },
  echo_trail: (x) => {
    const em = x.geo.em;
    x.bs.tx += -(x.geo.W / em + 1) * (1 - tw(x.f, 0, 5, 'power3.out'));
    const conv = tw(x.f, 4, 16, 'power2.inOut'), fade = 1 - tw(x.f, 16, 6);
    if (x.f < 3 || fade <= 0) return;
    for (let k = 4; k >= 1; k--) {
      const dx = -k * 0.36 * em * (1 - conv);
      x.under.push((r) => r.copy(`trail${k}`, {paint: {stroke: x.accent, w: 0.008},
        style: {transform: `translateX(${dx.toFixed(1)}px)`, opacity: (0.85 - k * 0.15) * fade * tw(x.f, 3, 2)}}));
    }
  },
  word_cycle: (x) => {
    const words = swapList(x.swap);
    const last = x.geo.nWords - 1;
    const lw = x.g.filter((g) => g.wi === last && !g.space);
    if (!words.length || !lw.length) return;
    const ln = x.geo.lines[lw[0].li], s0 = lw[0].s, fp = lw[0].fp;
    const list = [lw.map((g) => g.ch).join(''), ...words.map((w) => caseOf(w, s0.case))];
    let pos = 0;
    for (let k = 1; k < list.length; k++) pos += tw(x.f, 6 + 11 * (k - 1), 4, 'power2.inOut');
    lw.forEach((g) => { x.cs[g.gi].op = 0; });
    const h = ln.h, left = lineLeft(x, ln) + lw[0].x;
    const paint = textPaint({...s0}, 1080 * x.px, x.t);
    x.free.push(() => (
      <div key="wcycle" style={{position: 'absolute', left, top: ln.top, height: h, clipPath: `inset(${(-0.04 * fp).toFixed(1)}px -3em ${(-0.04 * fp).toFixed(1)}px -0.3em)`}}>
        <div style={{transform: `translateY(${(-pos * h).toFixed(2)}px)`}}>
          {list.map((w, i) => <div key={i} style={{height: h, lineHeight: `${h}px`, whiteSpace: 'pre', fontFamily: `"${s0.font ?? 'Inter'}"`,
            fontWeight: s0.weight ?? 800, fontStyle: s0.italic ? 'italic' : 'normal', fontSize: fp,
            letterSpacing: `${s0.tracking ?? 0}em`, ...paint}}>{w}</div>)}
        </div>
      </div>));
  },
  explode_in: (x) => {
    const r = rng(x.seed + 77);
    each(x, (g, s) => {
      const dx = (r() - 0.5) * 5, dy = (r() - 0.5) * 2.6, rot = (r() - 0.5) * 200, d0 = r() * 4;
      const p = tw(x.f, d0, 13, 'power3.out');
      s.tx += dx * (1 - p); s.ty += dy * (1 - p); s.rot += rot * (1 - p);
      s.sc *= lerp(0.7, 1, p); s.blur += 0.05 * (1 - p); s.op *= tw(x.f, d0, 3);
    });
  },
  gradient_flow: (x) => {
    const own = gradColors(firstSpan(x).gradient);
    x.bs.paint = 'hidden';
    x.over.push((r) => r.copy('gflow', {paint: {grad: {colors: own && own.length > 1 ? own : FLOW, shift: x.t * 0.9}}}));
  },
  count_in: (x) => {
    const f = x.f;
    if (f < 15) {
      x.bs.op = 0;
      const k = Math.floor(f / 5), p = (f - 5 * k) / 5, s0 = firstSpan(x), fp = x.geo.lines[0]?.fp ?? x.geo.em;
      x.free.push(() => (
        <div key="countin" style={{position: 'absolute', left: '50%', top: '50%', transform: 'translate(-50%, -50%)',
          whiteSpace: 'pre', fontFamily: `"${s0.font ?? 'Inter'}"`, fontWeight: s0.weight ?? 800, fontSize: 1.1 * fp,
          lineHeight: 1, color: x.accent, opacity: lerp(1, 0.25, p)}}>{String(3 - k)}</div>));
      return;
    }
    x.bs.sc *= lerp(1.5, 1, tw(f, 15, 6, 'expo.out'));
  },
  split_line_open: (x) => {
    const em = x.geo.em, {W, H} = x.geo;
    const draw = tw(x.f, 0, 10, 'power2.out'), open = tw(x.f, 12, 9, 'power3.out');
    const gap = 0.5 * em * open;
    x.bs.sy *= Math.max(0.001, open);
    if (open <= 0) x.bs.op = 0;
    const th = Math.max(1.5 * x.px, 0.022 * em) * (x.f >= 10 && x.f < 12 ? 2 : 1), lw = W + 0.5 * em;
    const line = (key: string, dy: number) => <div key={key} style={{position: 'absolute', left: (W - lw) / 2, width: lw,
      top: H / 2 + dy - th / 2, height: th, background: x.paint, transform: `scaleX(${draw.toFixed(3)})`}} />;
    x.free.push(() => <React.Fragment key="slo">{line('slo-a', -gap)}{line('slo-b', gap)}</React.Fragment>);
  },
  ticker_tape: (x) => {
    const em = x.geo.em, {H} = x.geo, s0 = firstSpan(x);
    const reveal = tw(x.f, 0, 8, 'power2.out'), p = tw(x.f, 7, 9, 'power2.out');
    x.bs.op *= p; x.bs.sc *= lerp(0.72, 1, p); x.bs.blur += 0.04 * (1 - p);
    each(x, (g, s) => tintTo(s, '#9A9A9A', 1 - tw(x.f, 7, 10)));
    const label = (x.tag ?? x.g.map((g) => g.ch).join('').trim()).toUpperCase();
    const bandH = 0.27 * em, fs = 0.15 * em;
    x.back.push(() => (
      <div key="tape" style={{position: 'absolute', left: '50%', top: H / 2 + 0.5 * em, width: 1080 * x.px * 1.6, height: bandH,
        transform: 'translate(-50%, -50%) rotate(-8deg)', overflow: 'hidden',
        clipPath: `inset(-10% ${(100 * (1 - reveal)).toFixed(1)}% -10% 0)`, background: x.accent}}>
        <div style={{position: 'absolute', left: 0, top: 0, height: bandH, lineHeight: `${bandH}px`, whiteSpace: 'pre',
          fontFamily: `"${s0.font ?? 'Inter'}"`, fontWeight: 800, fontSize: fs, color: x.ink, letterSpacing: '0.04em',
          transform: `translateX(${(-x.t * 0.9 * em).toFixed(1)}px)`}}>{`${label}  •  `.repeat(60)}</div>
      </div>));
  },
  brush_stroke: (x) => {
    const em = x.geo.em, {W, H} = x.geo;
    const p = tw(x.f, 2, 12, 'power2.inOut');
    const x0 = -0.28 * em, x1 = W + 0.28 * em, y = H / 2 + 0.01 * em;
    const d = Array.from({length: 25}, (_, k) => `${k ? 'L' : 'M'}${lerp(x0, x1, k / 24).toFixed(1)} ` +
      `${(y + 0.045 * em * Math.sin(k * 0.7 + 1) - 0.06 * em * (k / 24)).toFixed(1)}`).join(' ');
    const L = (x1 - x0) * 1.05;
    if (x.f >= 2) x.under.push(() => (
      <svg key="brush" width={W} height={H} style={{position: 'absolute', left: 0, top: 0, overflow: 'visible'}}>
        <path d={d} fill="none" stroke={x.accent} strokeWidth={0.94 * em} strokeLinecap="round" strokeLinejoin="round"
          strokeDasharray={`${L} ${L}`} strokeDashoffset={L * (1 - p)} />
      </svg>));
    each(x, (g, s) => { s.mask = 'rise'; s.my = 110 * (1 - tw(x.f, 13, 7, 'power3.out')); tintTo(s, x.ink, 1); });
  },
  frame_draw: (x) => {
    const em = x.geo.em, {W, H} = x.geo;
    const x0 = -0.42 * em, x1 = W + 0.42 * em, y0 = H / 2 - 0.62 * em, y1 = H / 2 + 0.62 * em;
    const P = 2 * (x1 - x0 + y1 - y0);
    const d = tw(x.f, 0, 20, 'power1.inOut'), dots = tw(x.f, 21, 5, 'back.out'), p = tw(x.f, 9, 15, 'power2.out');
    const sw = Math.max(1.5 * x.px, 0.024 * em);
    x.bs.track += 0.42 * (1 - p); x.bs.op *= tw(x.f, 9, 6);
    each(x, (g, s) => tintTo(s, '#8E8E8E', 1 - p));
    x.free.push(() => (
      <svg key="frame" width={W} height={H} style={{position: 'absolute', left: 0, top: 0, overflow: 'visible'}}>
        <path d={`M${x0} ${y0} H${x1} V${y1} H${x0} Z`} fill="none" stroke={x.accent} strokeWidth={sw}
          strokeDasharray={`${P} ${P}`} strokeDashoffset={P * (1 - d)} />
        {dots > 0 ? [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].map(([a, b], i) => (
          <circle key={i} cx={a} cy={b} r={sw * 1.6 * dots} fill={x.accent} />)) : null}
      </svg>));
  },
  parallax_layers: (x) => {
    const em = x.geo.em;
    const a = tw(x.f, 0, 10, 'power1.out'), p = tw(x.f, 6, 12, 'power2.out');
    x.bs.op *= p; x.bs.sc *= lerp(0.94, 1, p);
    each(x, (g, s) => tintTo(s, '#8A8A8A', 1 - p));
    const dx = (-0.35 + x.t * 0.12) * em;
    x.back.push((r) => (
      <div key="plx" style={{position: 'absolute', inset: 0, transform: `translateX(${dx.toFixed(1)}px) scale(2.6)`, opacity: 0.55 * a}}>
        {r.copy('plx-copy', {paint: {stroke: alpha(x.paint, 0.35), w: 0.006}})}
      </div>));
    if (x.tag) subtitle(x, x.tag, tw(x.f, 14, 8, 'power2.out'));
  },
};

// ------------------------------------------------------------------ canvas effects (pixel break, dust)
const CanvasFx: React.FC<{x: Fx; mode: 'pixel' | 'dust' | 'reveal'}> = ({x, mode}) => {
  const ref = useRef<HTMLCanvasElement>(null);
  const {W: bw, H: bh, em} = x.geo;
  const pad = Math.round(mode === 'dust' ? em * 1.6 : em * 0.4);
  const cw = Math.ceil(bw + 2 * pad), ch = Math.ceil(bh + 2 * pad);
  const sig = x.g.map((g) => g.ch + g.x.toFixed(1)).join('|') + `${cw}x${ch}`;
  // the word drawn once, exactly where the DOM draws it
  const off = useMemo(() => {
    const c = document.createElement('canvas');
    c.width = cw; c.height = ch;
    const g = c.getContext('2d')!;
    for (const ln of x.geo.lines) {
      const left = pad + (bw - ln.w) / 2;
      for (const gl of ln.gs) {
        if (gl.space) continue;
        const s = gl.s;
        g.font = `${s.italic ? 'italic ' : ''}${x.cs[gl.gi].weight ?? s.weight ?? 400} ${gl.fp}px "${s.font ?? 'Inter'}"`;
        const m = g.measureText(gl.ch);
        const asc = m.fontBoundingBoxAscent ?? gl.fp * 0.8, desc = m.fontBoundingBoxDescent ?? gl.fp * 0.2;
        const base = pad + ln.top + (ln.h - (asc + desc)) / 2 + asc;
        g.fillStyle = flatOf(s);
        g.fillText(gl.ch, left + gl.x, base);
      }
    }
    return c;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sig]);
  const dots = useMemo(() => {
    if (mode !== 'dust') return null;
    const d = off.getContext('2d')!.getImageData(0, 0, cw, ch).data;
    const step = Math.max(2, Math.round(em / 143));
    const pts: [number, number, string][] = [];
    let x0 = cw, x1 = 0;
    for (let y = 0; y < ch; y += step) for (let xx = 0; xx < cw; xx += step) {
      const i = (y * cw + xx) * 4;
      if (d[i + 3] > 120) { pts.push([xx, y, `rgb(${d[i]},${d[i + 1]},${d[i + 2]})`]); x0 = Math.min(x0, xx); x1 = Math.max(x1, xx); }
    }
    return {pts, x0, x1, step};
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [off]);
  useLayoutEffect(() => {
    const cv = ref.current;
    if (!cv) return;
    const g = cv.getContext('2d')!;
    g.clearRect(0, 0, cw, ch);
    const f = x.f, k = em / 279;
    if (mode === 'pixel') {
      const src = off.getContext('2d')!.getImageData(0, 0, cw, ch).data;
      const b = Math.max(2, Math.round((2 + Math.min(1, (f - 12) / 36) ** 1.5 * 46) * k));
      const dis = c01((f - 44) / 22);
      const ox = Math.floor((cw / 2) % b), oy = Math.floor((ch / 2) % b);
      for (let y = oy - b; y < ch; y += b) for (let xx = ox - b; xx < cw; xx += b) {
        let sum = 0, n = 0, r = 0, gg = 0, bb = 0;
        const st2 = Math.max(1, Math.floor(b / 6));
        for (let yy = Math.max(0, y); yy < Math.min(ch, y + b); yy += st2)
          for (let x2 = Math.max(0, xx); x2 < Math.min(cw, xx + b); x2 += st2) {
            const i = (yy * cw + x2) * 4, a = src[i + 3];
            sum += a; n++; r += src[i] * a; gg += src[i + 1] * a; bb += src[i + 2] * a;
          }
        if (!n) continue;
        const a = sum / n / 255;
        if (a < 0.03) continue;
        if (hash(Math.round(xx / (8 * k)) + 1000, Math.round(y / (8 * k)) + 7) < dis * 1.02) continue;
        g.fillStyle = `rgba(${Math.round(r / sum)},${Math.round(gg / sum)},${Math.round(bb / sum)},${Math.min(1, a).toFixed(3)})`;
        g.fillRect(xx, y, b, b);
      }
    } else if (mode === 'reveal') {
      // C13: the word assembles from blocks that flash the accent before showing the letters
      const src = off.getContext('2d')!.getImageData(0, 0, cw, ch).data;
      const b = Math.max(3, Math.round(0.12 * em));
      for (let y = 0; y < ch; y += b) for (let xx = 0; xx < cw; xx += b) {
        let ink = false;
        for (let yy = y; yy < Math.min(ch, y + b) && !ink; yy += 2)
          for (let x2 = xx; x2 < Math.min(cw, xx + b); x2 += 2) if (src[(yy * cw + x2) * 4 + 3] > 60) { ink = true; break; }
        if (!ink) continue;
        const ta = 2 + hash(xx / b + 300, y / b + 11) * 15;
        if (f < ta) continue;
        if (f < ta + 3) { g.fillStyle = x.accent; g.fillRect(xx, y, b, b); }
        else g.drawImage(off, xx, y, b, b, xx, y, b, b);
      }
    } else if (dots) {
      const {pts, x0, x1} = dots;
      const kk = em / 286;
      const front = x0 - 20 * kk + ((f - 24) / 40) * (x1 - x0 + 60 * kk);
      g.save(); g.beginPath(); g.rect(front, 0, cw, ch); g.clip(); g.drawImage(off, 0, 0); g.restore();
      const sz = Math.max(1, 1.6 * kk);
      for (let i = 0; i < pts.length; i++) {
        const [px, py, col] = pts[i];
        const r1 = hash(i, 1), r2 = hash(i, 2), r3 = hash(i, 3);
        const rel = (px - x0) / Math.max(1, x1 - x0);
        const dt = (f - (24 + rel * 40 + r1 * 5 - 2.5)) / FR;
        if (px >= front || dt < 0) continue;
        const a = 1 - dt / (0.55 + r3 * 0.5);
        if (a <= 0) continue;
        g.globalAlpha = a;
        g.fillStyle = col;
        g.fillRect(px + dt * (70 + r2 * 220) * kk, py - dt * (20 + r3 * 110) * kk + Math.sin(dt * 6 + i) * 4 * dt * kk, sz, sz);
      }
      g.globalAlpha = 1;
    }
  });
  return <canvas ref={ref} width={cw} height={ch} style={{position: 'absolute', left: -pad, top: -pad, width: cw, height: ch}} />;
};

// ------------------------------------------------------------------ count-up text
const countText = (txt: string, f: number) => {
  const m = txt.match(/(\d[\d,]*(?:\.\d+)?)/);
  if (!m || m.index === undefined) return null;
  const raw = m[1], target = parseFloat(raw.replace(/,/g, ''));
  const dec = (raw.split('.')[1] ?? '').length;
  const v = target * EZ['expo.out'](c01(f / 31));
  const s = v.toLocaleString('en-US', {minimumFractionDigits: dec, maximumFractionDigits: dec, useGrouping: raw.includes(',') || target >= 10000});
  return {text: txt.slice(0, m.index) + s + txt.slice(m.index + raw.length), suffixFrom: m.index + s.length};
};

// ------------------------------------------------------------------ the element
export const TextFxEl: React.FC<{c: ElCtx}> = ({c}) => {
  const {el, t, dur, W} = c;
  const cfg = el.props.textfx ?? {};
  const speed = Math.max(0.1, cfg.speed ?? 1);
  const spd = {in: Math.max(0.1, cfg.in_speed ?? speed), hold: Math.max(0.1, cfg.hold_speed ?? speed),
    out: Math.max(0.1, cfg.out_speed ?? speed)};
  const ids = {in: fxId(cfg.in), hold: fxId(cfg.hold), out: fxId(cfg.out)};
  const inLen = ids.in ? TEXT_FX[ids.in].frames / FR / spd.in : 0;
  const outLen = ids.out ? TEXT_FX[ids.out].frames / FR / spd.out : 0;
  const base = el.style ?? {};
  let spans: Span[] = (el.props.spans ?? [{text: el.props.text ?? ''}]).map((s: Span) => ({...base, ...s}));
  // count-up rewrites the number before layout
  const fIn = t * spd.in * FR;
  let suffixStart = -1;
  if (ids.in === 'count_up') {
    let off = 0;
    spans = spans.map((s) => {
      const tx = caseOf(s.text, s.case);
      const r = suffixStart < 0 ? countText(tx, fIn) : null;
      if (r) { suffixStart = off + r.suffixFrom; off += r.text.length; return {...s, text: r.text, case: undefined}; }
      off += tx.length;
      return s;
    });
  }
  // ---- layout (real fonts, as TextEl measures them)
  const lh = el.props.line_height ?? 0.95;
  const fpx = (s: Span) => (s.size ?? 0.06) * W;
  const rawLines: Span[][] = [];
  for (const s of spans) { if (!rawLines.length || s.break) rawLines.push([]); rawLines[rawLines.length - 1].push(s); }
  const font = (s: Span, fp: number) => ({fontFamily: s.font ?? 'Inter', fontSize: fp, fontWeight: String(s.weight ?? 400),
    letterSpacing: `${s.tracking ?? 0}em`});
  let fit = 1;
  if (el.props.fit_width) {
    const ws = rawLines.map((ln) => ln.reduce((a, s) => a + measureText({text: caseOf(s.text, s.case), ...font(s, fpx(s))}).width, 0));
    fit = Math.min(1, (el.props.fit_width * c.boxW) / Math.max(1, ...ws));
  }
  const gs: G[] = [];
  const lines: Ln[] = [];
  let gi = 0, ci = 0, wi = 0, inWord = false, topY = 0;
  rawLines.forEach((ln, li) => {
    const L: Ln = {gs: [], w: 0, h: 0, top: 0, fp: 0};
    let x = 0;
    for (const s of ln) {
      const fp = fpx(s) * fit;
      const txt = caseOf(s.text, s.case);
      let prefix = '';
      const start = x;
      for (const ch of Array.from(txt)) {
        const space = !ch.trim().length;
        if (space && inWord) { wi++; inWord = false; }
        if (!space) inWord = true;
        const before = prefix ? measureText({text: prefix, ...font(s, fp)}).width : 0;
        prefix += ch;
        const after = measureText({text: prefix, ...font(s, fp)}).width;
        // each letter is its own box, so the font's letter-pair spacing is added by hand (kern): the letters then sit
        // where normal text puts them, and boxes, outlines and canvases built from g.x line up with them
        const own = measureText({text: ch, ...font(s, fp)}).width;
        const g: G = {ch, s, li, gi: gi++, ci: space ? -1 : ci++, wi, space, x: start + after - own, w: own, fp,
          kern: after - own - before};
        L.gs.push(g); gs.push(g);
      }
      x = start + (prefix ? measureText({text: prefix, ...font(s, fp)}).width : 0);
      L.fp = Math.max(L.fp, fp);
    }
    if (inWord) { wi++; inWord = false; }
    L.w = x; L.h = L.fp * lh; L.top = topY; topY += L.h;
    lines.push(L);
  });
  const em = lines[0]?.fp ?? 40;
  const geo: Geo = {lines, W: Math.max(1, ...lines.map((l) => l.w)), H: topY, em, lh, nChars: ci, nWords: wi};
  const first = gs.find((g) => !g.space)?.s ?? spans[0] ?? ({text: ''} as Span);
  const paintCol = flatOf(first);
  const fx: Fx = {f: 0, t: 0, g: gs, geo, cs: gs.map(CS0), under: [], over: [], free: [], back: [], deco: [],
    bs: {tx: 0, ty: 0, sc: 1, sx: 1, sy: 1, rot: 0, skew: 0, op: 1, blur: 0, track: 0, origin: '50% 50%', paint: 'normal'},
    accent: cfg.accent ?? (paintCol.toUpperCase().startsWith('#FFF') || paintCol.toUpperCase().startsWith('#F2') ? '#C1AFFB' : '#FFFFFF'),
    ink: cfg.ink ?? '#111111', paint: paintCol, seed: cfg.seed ?? strSeed(el.id), tag: cfg.tag, swap: cfg.swap,
    suffix: new Set<number>(), px: W / 1080, align: el.props.align ?? 'center',
    alone: !ids.hold && !ids.out};
  if (suffixStart >= 0) gs.forEach((g, i) => { if (i >= suffixStart && !g.space) fx.suffix.add(g.ci); });
  // ---- run the slots (each with its own local clock)
  const run = (id: string | null, local: number, sp: number) => {
    if (!id || local < 0) return;
    fx.t = local * sp; fx.f = fx.t * FR;
    A[id](fx);
  };
  run(ids.in, t, spd.in);
  run(ids.hold, t - inLen, spd.hold);
  if (ids.out) run(ids.out, t - Math.max(0, dur - outLen), spd.out);
  // the in-animation always wins the first frames: a hold that has not started yet does nothing
  // ---- render
  const charNode = (g: G, s: CS, paint: Paint, key: string, extra?: Partial<CS>): React.ReactNode => {
    const st = extra ? {...s, ...extra} : s;
    const sp = g.s;
    const fp = g.fp;
    const last = g === lines[g.li].gs[lines[g.li].gs.length - 1];
    const css: CSS = {display: 'inline-block', position: 'relative', whiteSpace: 'pre', fontFamily: `"${sp.font ?? 'Inter'}"`,
      fontWeight: st.weight ?? sp.weight ?? 400, fontStyle: sp.italic ? 'italic' : 'normal', fontSize: fp,
      letterSpacing: `${(sp.tracking ?? 0) + (last ? 0 : fx.bs.track)}em`, lineHeight: lh,
      opacity: (sp.opacity ?? 1) * st.op};
    const marginLeft = Math.abs(g.kern) > 0.01 ? g.kern : undefined;
    if (g.space) return <span key={key} style={{...css, marginLeft}}>{g.ch}</span>;
    const p = textPaint(sp, W, t);
    const ln = lines[g.li];
    const tintK = st.tint?.k ?? 0;
    let overlay: React.ReactNode = null;
    if (paint === 'normal') {
      Object.assign(css, p);
      if (p.backgroundImage && !sp.texture) { css.backgroundSize = `${ln.w}px 100%`; css.backgroundPosition = `${-g.x}px 0`; }
      if (tintK > 0) {
        if (p.backgroundImage) overlay = <span style={{position: 'absolute', left: 0, top: 0, color: st.tint!.c, opacity: tintK,
          WebkitTextFillColor: st.tint!.c}}>{st.text ?? g.ch}</span>;
        else css.color = mix(String(p.color ?? flatOf(sp)), st.tint!.c, tintK);
      }
    } else if (paint === 'hidden') css.visibility = 'hidden';
    else if ('flat' in paint) css.color = paint.flat;
    else if ('stroke' in paint) {
      css.color = paint.fill ?? 'transparent';
      css.WebkitTextStroke = `${Math.max(1.2 * fx.px, paint.w * fp)}px ${paint.stroke}`;
    } else if ('band' in paint) {
      const bw = paint.band.w * ln.w, bx = paint.band.x * ln.w - bw / 2;
      Object.assign(css, {color: 'transparent', backgroundImage:
        'linear-gradient(90deg, rgba(255,255,255,0) 0%, #FFFFFF 42%, #FFFFFF 58%, rgba(255,255,255,0) 100%)',
        backgroundSize: `${bw}px 100%`, backgroundRepeat: 'no-repeat', backgroundPosition: `${bx - g.x}px 0`,
        WebkitBackgroundClip: 'text', backgroundClip: 'text'} as CSS);
    } else if ('grad' in paint) {
      const cols = paint.grad.colors, period = 2.4 * ln.w;
      Object.assign(css, {color: 'transparent', WebkitTextFillColor: 'transparent',
        backgroundImage: `linear-gradient(90deg, ${[...cols, cols[0]].join(', ')})`, backgroundSize: `${period}px 100%`,
        backgroundRepeat: 'repeat-x', backgroundPosition: `${(-g.x - paint.grad.shift * ln.w).toFixed(1)}px 0`,
        WebkitBackgroundClip: 'text', backgroundClip: 'text'} as CSS);
    }
    const filters = [css.filter as string | undefined, st.blur > 0 ? `blur(${(st.blur * fp).toFixed(2)}px)` : '',
      st.bright !== 1 ? `brightness(${st.bright.toFixed(3)})` : ''].filter(Boolean);
    css.filter = filters.length ? filters.join(' ') : undefined;
    css.transformOrigin = st.origin;
    css.transform = `${st.persp ? `perspective(${st.persp * fp}px) ` : ''}translate(${(st.tx * fp).toFixed(2)}px, ${(st.ty * fp).toFixed(2)}px) ` +
      `rotate(${st.rot.toFixed(2)}deg) rotateX(${st.rx.toFixed(2)}deg) scale(${st.sc}) scale(${st.sx}, ${st.sy})`;
    const body: React.ReactNode = st.text ?? g.ch;
    if (st.text) { css.width = g.w; css.textAlign = 'center'; css.letterSpacing = 0; }
    if (st.mask === 'window' && st.strip) {
      // a slot window as tall as the capitals (reference: 0.76 em); letters stacked at that pitch
      const H = lh * fp, h = 1.1 * fp, top = (H - h) / 2, win = (H - 0.84 * fp) / 2;
      const n = st.strip.letters.length;
      const pos = Math.min(n + 0.3, st.strip.pos);
      const cell = (extra: CSS): CSS => ({...css, ...extra, height: h, lineHeight: `${h}px`, transform: undefined, filter: undefined});
      return (
        <span key={key} style={{display: 'inline-block', position: 'relative', marginLeft, fontSize: fp, letterSpacing: css.letterSpacing,
          lineHeight: lh, clipPath: `inset(${win.toFixed(1)}px -0.6em ${win.toFixed(1)}px -0.6em)`}}>
          <span style={{...css, visibility: 'hidden'}}>{g.ch}</span>
          <span style={{position: 'absolute', left: 0, right: 0, top, display: 'flex', flexDirection: 'column', alignItems: 'center',
            transform: `translateY(${(-pos * h).toFixed(2)}px)`}}>
            {st.strip.letters.map((L, i) => (
              <span key={i} style={cell({color: st.strip!.color, backgroundImage: 'none', WebkitTextFillColor: st.strip!.color,
                textShadow: 'none'})}>{L}</span>))}
            <span style={cell({})}>{g.ch}</span>
          </span>
        </span>
      );
    }
    if (st.mask === 'rise') {
      const inner = {...css, transform: `translateY(${st.my.toFixed(2)}%) ${css.transform}`};
      return (
        <span key={key} style={{display: 'inline-block', position: 'relative', marginLeft, fontSize: fp, lineHeight: lh,
          clipPath: 'inset(-1em -0.6em 0 -0.6em)'}}>
          <span style={inner}>{body}{overlay}</span>
        </span>
      );
    }
    return <span key={key} style={{...css, marginLeft}}>{body}{overlay}</span>;
  };
  const align = el.props.align ?? 'center';
  const linesNode = (key: string, paint: Paint, extra?: (g: G, s: CS) => Partial<CS>, withDeco = false) => (
    <div key={key} style={{display: 'flex', flexDirection: 'column', whiteSpace: 'pre',
      alignItems: align === 'center' ? 'center' : align === 'left' ? 'flex-start' : 'flex-end'}}>
      {lines.map((ln, li) => (
        <div key={li} style={{display: 'flex', alignItems: 'baseline', lineHeight: lh, position: 'relative', height: ln.h}}>
          {withDeco ? fx.deco.map((d) => d(ln, li)) : null}
          {ln.gs.map((g) => charNode(g, fx.cs[g.gi], paint, `${key}-${g.gi}`, extra?.(g, fx.cs[g.gi])))}
        </div>
      ))}
    </div>
  );
  const R: Render = {copy: (key, o = {}) => (
    <div key={key} style={{position: 'absolute', inset: 0, pointerEvents: 'none', ...(o.style ?? {})}}>
      {linesNode(key, o.paint ?? 'normal', o.char)}
    </div>)};
  const b = fx.bs;
  return (
    <div style={{position: 'relative', display: 'inline-block'}}>
      {fx.back.map((l) => l(R))}
      <div style={{position: 'relative', transformOrigin: b.origin, opacity: c01(b.op),
        transform: `translate(${(b.tx * em).toFixed(2)}px, ${(b.ty * em).toFixed(2)}px) rotate(${b.rot}deg) skewX(${b.skew}deg) ` +
          `scale(${b.sc}) scaleX(${b.sx}) scaleY(${b.sy})`,
        filter: b.blur > 0 ? `blur(${(b.blur * em).toFixed(2)}px)` : undefined}}>
        {fx.under.map((l) => l(R))}
        {linesNode('base', b.paint, undefined, true)}
        {fx.over.map((l) => l(R))}
      </div>
      {fx.free.map((l) => l(R))}
    </div>
  );
};
