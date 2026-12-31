// "Every Word" caption words (owner reel DhVen0MRmFy, measured frame by frame 2026-12-27). A text element with
//   props.everyword = {text, size (em / frame width), weight?, font?, tracking?, color, light?, deep?, curve?,
//     from: 'bottom'|'left'|'right'|'top', out: 'whip_left'|'whip_right'|'genie'|'flicker'|'none',
//     target?: [x, y] (genie corner, frame fractions), rock?: [deg, deg], sweep?: [t, seconds],
//     fit?: ink width as a fraction of the frame (the size is then set to match it exactly),
//     glow?: {color, blur, from, to, seconds}, shadow?: number, dist?: number, cam?: [t, scale][], cam_at?: [x, y]}
// Glass (owner reel Dd76h-2RpSv) adds: quick = comes in over this many frames instead of the long slide, texture = 0-1 of
// drifting smoke inside the letters (for flat backdrops), and the exits whip_up, blink, shrink, fade and pass.
// el.x / el.y = the middle of the word's capitals. With light + deep the letters recolour what is BEHIND them
// (dark picture -> light tone, bright picture -> deep tone) through a backdrop filter; without them the word is
// solid `color`. Motion blur is drawn as sub-frame copies inside the letter mask, because an isolating blur
// (CameraMotionBlur) would cut the word off from the picture it recolours.
import React, {useLayoutEffect, useRef, useState} from 'react';
import {continueRender, delayRender} from 'remotion';
import type {ElCtx} from './ElementView';
import type {WordRaysSpec} from './WordRays';

const FR = 30;
export type EveryWordSpec = {text: string; size: number; weight?: number; font?: string; tracking?: number; color: string;
  light?: string; deep?: string; curve?: 'soft' | 'hard' | 'late'; fit?: number; from?: 'bottom' | 'left' | 'right' | 'top';
  out?: 'whip_left' | 'whip_right' | 'whip_up' | 'genie' | 'flicker' | 'blink' | 'shrink' | 'fade' | 'pass' | 'none'; quick?: number; texture?: number; target?: [number, number]; rock?: [number, number];
  sweep?: [number, number]; glow?: {color?: string; blur?: number; from?: number; to?: number; seconds?: number};
  shadow?: number; dist?: number; cam?: [number, number][]; cam_at?: [number, number]; rays?: WordRaysSpec};

/** Frames in which a word that leaves by blinking is off. */
export const wordGone = (s: EveryWordSpec, left: number): boolean => {
  const gone = Math.round(left);
  return (s.out === 'flicker' && gone === 2) || (s.out === 'blink' && (gone === 2 || gone === 4 || gone === 6));
};
/** How far (px) a word is from its resting place, d frames from t. */
export const wordShift = (s: EveryWordSpec, t: number, dur: number, W: number, d: number): [number, number] => {
  const k30 = t * FR, left = (dur - t) * FR, [ux, uy] = DIRS[s.from ?? 'bottom'];
  const a = (s.quick ? (s.dist ?? 0.5) * Math.pow(Math.max(0, 1 - Math.max(0, k30 + d) / s.quick), 1.5) : slideAt(k30 + d, s.dist, dur * FR)) * W;
  let w = s.out === 'whip_left' ? -whipAt(left - d) * W : s.out === 'whip_right' ? whipAt(left - d) * W : 0;
  if (s.out === 'pass') w += (s.dist ?? 0.6) * Math.pow(Math.max(0, 1 - Math.max(0, left - d) / 3.4), 1.5) * W; // one-word conveyor
  return [ux * a + w, uy * a - (s.out === 'whip_up' ? whipAt(left - d) * W : 0)];
};
const DIRS: Record<string, [number, number]> = {bottom: [0, 1], top: [0, -1], left: [-1, 0], right: [1, 0]};

// distance still to travel at frame k after the entrance, in frame widths (measured on "super", "news", "box?")
const SLIDE = [0.28, 0.2, 0.154, 0.124, 0.102, 0.085, 0.072, 0.061, 0.052, 0.043, 0.037, 0.031, 0.026, 0.0215, 0.0175,
  0.0145, 0.0115, 0.009, 0.0065, 0.0042, 0.002, 0];
const DRIFT = 0.0018; // frame widths per frame once the slide has settled: words never stop
/** Travel left at frame k of a word that lives `life` frames. The fast part is always the same; the tail stretches so
 *  the word comes to rest around 80% of its life, then drifts on: words never stand still. */
export const slideAt = (k0: number, dist = SLIDE[0], life = 27): number => {
  const rest = Math.max(17, life * 0.8);
  const k = k0 <= 6 ? k0 : 6 + (k0 - 6) * (15 / (rest - 6));
  const g = dist / SLIDE[0];
  if (k <= 0) return g * (SLIDE[0] - k * 0.11);
  const n = SLIDE.length - 1;
  if (k >= n) return -Math.min(14, k - n) * DRIFT;
  const i = Math.floor(k);
  return g * (SLIDE[i] + (SLIDE[i + 1] - SLIDE[i]) * (k - i));
};
/** Sideways exit: the distance almost doubles every frame over the last 7 frames. `left` = frames until the end. */
export const whipAt = (left: number): number => (left >= 9 ? 0 : 0.0115 * Math.pow(1.9, 7 - left) * Math.min(1, 9 - left));
/** Suck-in exit: every point runs this far (frame widths) toward the corner over the last 3 frames. */
export const genieAt = (left: number): number => (left > 3.5 ? 0 : 0.157 * (3.9 - left));

export const hex = (c: string): [number, number, number] => {
  const s = c.replace('#', '');
  return [0, 2, 4].map((i) => parseInt(s.slice(i, i + 2), 16) / 255) as [number, number, number];
};
// how far the tone has moved from light (0) to deep (1) at backdrop brightness 0, 1/8 ... 1 (measured on the reel:
// "soft" = its blue words, "hard" = its pink words, "late" = its green words)
const TONE = {soft: [0, 0, 0.13, 0.36, 0.54, 0.67, 0.8, 0.92, 1], hard: [0, 0.03, 0.5, 0.85, 1, 1, 1, 1, 1],
  late: [0, 0, 0, 0, 0, 0, 0.05, 0.35, 1]};
const table = (a: number, b: number, c: 'soft' | 'hard' | 'late') => TONE[c].map((t) => (a + (b - a) * t).toFixed(4)).join(' ');

/** Ink box of a word at 1 em with the real font, or null until that font is ready (the render waits for it). */
let pen: CanvasRenderingContext2D | null = null;
export const useInk = (text: string, font: string, weight: number, tracking: number): {w: number; mid: number} | null => {
  const ready = () => typeof document !== 'undefined' &&
    Array.from(document.fonts as unknown as Iterable<FontFace>).some((f) => f.family.replace(/"/g, '') === font && f.status === 'loaded' && +f.weight.split(' ')[0] <= weight && weight <= +(f.weight.split(' ')[1] ?? f.weight));
  const [ok, setOk] = useState(ready);
  useLayoutEffect(() => {
    if (ok) return;
    const h = delayRender(`Every Word font ${font} ${weight}`);
    const id = setInterval(() => { if (ready()) { clearInterval(id); setOk(true); continueRender(h); } }, 20);
    return () => { clearInterval(id); continueRender(h); };
  }, [ok]);
  if (!ok) return null;
  pen = pen ?? document.createElement('canvas').getContext('2d')!;
  pen.font = `${weight} 1000px "${font}"`;
  (pen as any).letterSpacing = `${tracking * 1000}px`;
  pen.textAlign = 'left';
  const m = pen.measureText(text);
  return {w: (m.actualBoundingBoxLeft + m.actualBoundingBoxRight) / 1000, mid: (m.actualBoundingBoxRight - m.actualBoundingBoxLeft) / 2000};
};

export const EveryWordEl: React.FC<{c: ElCtx}> = ({c}) => {
  const {el, t, dur, W, H, boxW, boxH} = c;
  const s = el.props.everyword as EveryWordSpec;
  const k = W / 1080, k30 = t * FR, left = (dur - t) * FR;
  const tracking = s.tracking ?? -0.07, font = s.font ?? 'P1M Everyword', weight = s.weight ?? 800;
  const ink = useInk(s.text, font, weight, tracking);
  if (!ink || wordGone(s, left)) return null;
  const em = s.fit ? (s.fit * W) / ink.w : s.size * W;
  const cx = el.x * boxW, base = el.y * boxH + em * 0.35;
  const id = `ew-${el.id.replace(/[^a-zA-Z0-9_-]/g, '_')}`;
  const at = (d: number): [number, number] => wordShift(s, t, dur, W, d); // offset d frames from now
  // sub-frame copies over a wide shutter, added up (normal stacking would keep one copy
  // solid); a little over an even average, so the streaks keep the body they have in the reel
  const open = (s.out?.startsWith('whip') && left < 8) || (s.quick && k30 < s.quick) ? 0.85 : 0.55; // half the shutter, in frames
  const [a0, a1] = [at(-open), at(open)];
  const smear = Math.hypot(a1[0] - a0[0], a1[1] - a0[1]);
  const n = smear < 1.5 * k ? 1 : Math.min(40, Math.max(6, Math.ceil(smear / (6 * k))));
  const rot = s.rock ? s.rock[0] + (s.rock[1] - s.rock[0]) * Math.min(1, t / Math.max(0.01, dur)) : 0;
  const txt = {fontFamily: `"${font}"`, fontWeight: weight, fontSize: em, letterSpacing: `${tracking}em`, whiteSpace: 'pre' as const};
  const word = (key: React.Key, dx: number, dy: number, op: number) => (
    <text key={key} x={cx - ink.mid * em} y={base} opacity={op} style={op < 1 ? {...txt, mixBlendMode: 'plus-lighter'} : txt}
      transform={`translate(${dx} ${dy}) rotate(${rot} ${cx} ${base - em * 0.35})`}>{s.text}</text>
  );
  const pull = s.out === 'genie' ? genieAt(left) * W : 0;
  let glyphs: React.ReactNode;
  if (pull > 0) glyphs = <Genie id={id} pull={pull} s={s} W={W} H={H} em={em} cx={cx} base={base} w={ink.w * em + em * 0.1} off={at(0)}>{word('g', at(0)[0], at(0)[1], 1)}</Genie>;
  else glyphs = Array.from({length: n}, (_, i) => {
    const [dx, dy] = n === 1 ? at(0) : at(open * (-1 + (2 * i + 1) / n));
    return word(i, dx, dy, Math.min(1, (s.light ? 1.9 : 1.35) / n));
  });
  let zoom = 1;
  if (s.cam?.length) {
    const ks = s.cam;
    zoom = t <= ks[0][0] ? ks[0][1] : ks[ks.length - 1][1];
    for (let i = 0; i < ks.length - 1; i++) if (ks[i][0] <= t && t < ks[i + 1][0])
      zoom = ks[i][1] + (ks[i + 1][1] - ks[i][1]) * ((t - ks[i][0]) / (ks[i + 1][0] - ks[i][0]));
  }
  const ca = s.cam_at ?? (s.out === 'shrink' ? [0.5, 0.45] : [0.5, 0.5]);
  let veil = 1;
  if ((s.out === 'shrink' || s.out === 'fade') && left < 7) { // leaves by going soft; shrink also falls back into the picture
    const u = 1 - Math.max(0, left) / 7;
    veil = 1 - u * u * 0.94;
    if (s.out === 'shrink') zoom *= 1 - 0.34 * u * u;
  }
  const cam = zoom === 1 ? undefined : `translate(${ca[0] * W} ${ca[1] * H}) scale(${zoom}) translate(${-ca[0] * W} ${-ca[1] * H})`;
  const full: React.CSSProperties = {position: 'absolute', left: 0, top: 0, width: W, height: H};
  const mapped = !!(s.light && s.deep);
  const L = hex(s.light ?? s.color), D = hex(s.deep ?? s.color);
  const sh = s.shadow ?? 0.22;
  const g = s.glow;
  const gl = g ? (g.from ?? 1) + ((g.to ?? 0) - (g.from ?? 1)) * Math.min(1, t / (g.seconds ?? 0.4)) : 0;
  const sw = s.sweep ? (t - s.sweep[0]) / s.sweep[1] : -1;
  const bandX = (-0.25 + 1.5 * sw) * W;
  const mask: React.CSSProperties = {WebkitMask: `url(#${id}-m)`, mask: `url(#${id}-m)`};
  return (
    <div style={{position: 'absolute', left: -cx, top: -el.y * boxH, width: W, height: H, pointerEvents: 'none', opacity: veil < 1 && !mapped ? veil : undefined}}>
      <svg width={W} height={H} style={{...full, overflow: 'hidden', opacity: mapped && veil < 1 ? veil : undefined}}>
        <defs>
          <mask id={`${id}-m`} maskUnits="userSpaceOnUse" x={0} y={0} width={W} height={H}><g transform={cam} fill="#fff" style={{isolation: 'isolate'}}>{glyphs}</g></mask>
          <filter id={`${id}-sh`} filterUnits="userSpaceOnUse" x={0} y={0} width={W} height={H}><feGaussianBlur stdDeviation={9 * k} /></filter>
          {g ? <filter id={`${id}-gl`} filterUnits="userSpaceOnUse" x={0} y={0} width={W} height={H}><feGaussianBlur stdDeviation={(g.blur ?? 22) * k} /></filter> : null}
          {mapped ? (
            <filter id={`${id}-f`} colorInterpolationFilters="sRGB" x="0" y="0" width="1" height="1">
              <feColorMatrix type="matrix" values="0.299 0.587 0.114 0 0  0.299 0.587 0.114 0 0  0.299 0.587 0.114 0 0  0 0 0 1 0" />
              <feComponentTransfer>
                <feFuncR type="table" tableValues={table(L[0], D[0], s.curve ?? 'soft')} />
                <feFuncG type="table" tableValues={table(L[1], D[1], s.curve ?? 'soft')} />
                <feFuncB type="table" tableValues={table(L[2], D[2], s.curve ?? 'soft')} />
              </feComponentTransfer>
            </filter>
          ) : null}
          {sw > 0 && sw < 1 ? (
            <linearGradient id={`${id}-sw`} x1="0" x2="1" y1="0" y2="0.35">
              <stop offset="0" stopColor="#fff" stopOpacity="0" /><stop offset="0.35" stopColor="#fff" stopOpacity="0.95" />
              <stop offset="0.65" stopColor="#fff" stopOpacity="0.95" />
              <stop offset="1" stopColor="#fff" stopOpacity="0" />
            </linearGradient>
          ) : null}
        </defs>
        {sh > 0 ? <g transform={cam} opacity={sh} filter={`url(#${id}-sh)`}><g transform={`translate(${5 * k} ${7 * k})`} fill="#000" style={{isolation: 'isolate'}}>{glyphs}</g></g> : null}
        {g && gl > 0.01 ? <g transform={cam} opacity={gl} filter={`url(#${id}-gl)`} fill={g.color ?? '#fff'}>{glyphs}{glyphs}</g> : null}
        {!mapped ? <g transform={cam} fill={s.color} style={{isolation: 'isolate'}}>{glyphs}</g> : null}
      </svg>
      {mapped ? <div style={{...full, backdropFilter: `url(#${id}-f)`, WebkitBackdropFilter: `url(#${id}-f)`, ...mask, opacity: veil < 1 ? veil : undefined}} /> : null}
      {mapped && s.texture ? <Smoke id={id} t={t + el.start} s={s} L={L} D={D} W={W} H={H} box={[cx - ink.w * em * 0.6, base - em, ink.w * em * 1.2, em * 1.4]} opacity={s.texture * veil} /> : null}
      {sw > 0 && sw < 1 ? (
        <svg width={W} height={H} style={full}><g mask={`url(#${id}-m)`}>
          <rect x={bandX - 0.2 * W} y={0} width={0.4 * W} height={H} fill={`url(#${id}-sw)`} /></g></svg>
      ) : null}
    </div>
  );
};

/** Slow smoke in the word's own two tones, seen through the letters: keeps the glass alive over a flat backdrop. */
const Smoke: React.FC<{id: string; t: number; s: EveryWordSpec; L: number[]; D: number[]; W: number; H: number; box: number[]; opacity: number}> = ({id, t, s, L, D, W, H, box, opacity}) => {
  const seed = [...s.text].reduce((a, c) => a + c.charCodeAt(0), 0) % 97, ref = useRef<HTMLCanvasElement>(null), q = 72, n = Math.max(24, Math.round((q * box[3]) / box[2]));
  useLayoutEffect(() => {
    const g = ref.current!.getContext('2d')!, im = g.createImageData(q, n);
    const h = (x: number, y: number) => { const v = Math.sin(x * 127.1 + y * 311.7 + seed * 17.3) * 43758.5453; return v - Math.floor(v); };
    const no = (x: number, y: number) => { const i = Math.floor(x), j = Math.floor(y), u = x - i, v = y - j, a = u * u * (3 - 2 * u), b = v * v * (3 - 2 * v); return (h(i, j) * (1 - a) + h(i + 1, j) * a) * (1 - b) + (h(i, j + 1) * (1 - a) + h(i + 1, j + 1) * a) * b; };
    for (let y = 0; y < n; y++) for (let x = 0; x < q; x++) {
      const X = (x / q) * 5 + t * 0.35, Y = (y / q) * 5, k = 0.6 * no(X, Y) + 0.28 * no(X * 2.3 + 7, Y * 2.3) + 0.12 * no(X * 5.1, Y * 5.1 + 3), m = Math.min(1, Math.max(0, (k - 0.55) * 3.4 + 0.08)), o = (y * q + x) * 4;
      for (let c = 0; c < 3; c++) im.data[o + c] = 255 * (L[c] + (D[c] - L[c]) * m);
      im.data[o + 3] = 255;
    }
    g.putImageData(im, 0, 0);
  });
  return <div style={{position: 'absolute', left: 0, top: 0, width: W, height: H, opacity, WebkitMask: `url(#${id}-m)`, mask: `url(#${id}-m)`}}>
    <canvas ref={ref} width={q} height={n} style={{position: 'absolute', left: 0, top: box[1] - 0.2 * box[3], width: W, height: box[3] * 1.4, imageRendering: 'auto'}} /></div>;
};

/** The word cut into small tiles, each tile moved `pull` px toward the corner (tiles that arrive collapse into it). */
const Genie: React.FC<{id: string; pull: number; s: EveryWordSpec; W: number; H: number; em: number; cx: number; base: number;
  w: number; off: [number, number]; children: React.ReactNode}> = (p) => {
  const {id, pull, s, W, H, em, cx, base, off, w} = p;
  const tx = (s.target?.[0] ?? 0.866) * W, ty = (s.target?.[1] ?? 0.624) * H;
  const x0 = cx + off[0] - w / 2, y0 = base + off[1] - em * 0.85, h = em * 1.15;
  const map = (x: number, y: number): [number, number] => {
    const d = Math.hypot(x - tx, y - ty), f = d <= pull ? 0 : (d - pull) / d;
    return [tx + (x - tx) * f, ty + (y - ty) * f];
  };
  const nx = Math.max(8, Math.ceil(w / (W * 0.04))), ny = Math.max(4, Math.ceil(h / (W * 0.04)));
  const tw = w / nx, th = h / ny, out: React.ReactNode[] = [];
  for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) {
    const ax = x0 + i * tw, ay = y0 + j * th;
    const A = map(ax, ay), B = map(ax + tw, ay), C = map(ax, ay + th), E = map(ax + tw, ay + th);
    // affine fit of the tile's four warped corners
    const m = [(B[0] - A[0] + E[0] - C[0]) / 2 / tw, (B[1] - A[1] + E[1] - C[1]) / 2 / tw,
      (C[0] - A[0] + E[0] - B[0]) / 2 / th, (C[1] - A[1] + E[1] - B[1]) / 2 / th];
    if (Math.abs(m[0] * m[3] - m[1] * m[2]) < 1e-4) continue;
    const mx = (A[0] + B[0] + C[0] + E[0]) / 4, my = (A[1] + B[1] + C[1] + E[1]) / 4, qx = ax + tw / 2, qy = ay + th / 2;
    out.push(
      <g key={`${i}-${j}`} transform={`matrix(${m.join(' ')} ${mx - m[0] * qx - m[2] * qy} ${my - m[1] * qx - m[3] * qy})`}>
        <clipPath id={`${id}-c${i}-${j}`}><rect x={ax - 3} y={ay - 3} width={tw + 6} height={th + 6} /></clipPath>
        <g clipPath={`url(#${id}-c${i}-${j})`}>{p.children}</g>
      </g>);
  }
  return <>{out}</>;
};
