// Moving light behind a caption word (props.everyword.rays): the word's own letters throw soft rays away from a light
// that travels behind them. Not a flare: no streak, no hot spot, only the glyphs blurred outward from the light.
// Fitted frame by frame on "real estate" at the start of the Glass reel: the light starts below the words (rays go up and
// outward) and rises just past their line in two thirds of a second, so the rays swing down until they lie flat. strength 1 = the reel's.
import React, {useLayoutEffect, useRef} from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import type {ElementT} from '../types';
import {hex, useInk, wordGone, wordShift, type EveryWordSpec} from './EveryWord';

export type WordRaysSpec = {from: [number, number]; to: [number, number]; start?: number; seconds?: number; strength?: number;
  length?: number; decay?: number; ramp?: number; color?: string};
const Q = 270, N = 56; // work size (soft light needs no more) and samples per ray

export const WordRays: React.FC<{el: ElementT; base: number; boxW: number; boxH: number}> = ({el, base, boxW, boxH}) => {
  const frame = useCurrentFrame(), {fps, width: W, height: H} = useVideoConfig(), ref = useRef<HTMLCanvasElement>(null);
  const s = el.props.everyword as EveryWordSpec & {rays: WordRaysSpec}, r = s.rays;
  const t = frame / fps - (base + el.start), dur = el.end - el.start;
  const tracking = s.tracking ?? -0.07, font = s.font ?? 'P1M Everyword', weight = s.weight ?? 800;
  const ink = useInk(s.text, font, weight, tracking);
  const start = r.start ?? 0.1, ramp = Math.min(1, Math.max(0, t / (r.ramp ?? 0.22)));
  const left = (dur - t) * 30, leave = s.out === 'blink' || s.out === 'flicker' ? 1 : Math.min(1, Math.max(0, left / 6));
  const on = !!ink && t >= 0 && t < dur && ramp > 0 && !wordGone(s, left);
  useLayoutEffect(() => {
    if (!on || !ink) return;
    const q = Q / W, h = Math.round(H * q), cv = ref.current!, em = (s.fit ? s.fit / ink.w : s.size) * Q;
    const m = document.createElement('canvas'); m.width = Q; m.height = h;
    const g = m.getContext('2d', {willReadFrequently: true})!;
    const [dx, dy] = wordShift(s, t, dur, W, 0);
    g.font = `${weight} ${em}px "${font}"`; (g as any).letterSpacing = `${tracking * em}px`; g.fillStyle = '#fff';
    g.fillText(s.text, el.x * boxW * q - ink.mid * em + dx * q, el.y * boxH * q + em * 0.35 + dy * q);
    const src = g.getImageData(0, 0, Q, h).data, a = new Float32Array(Q * h);
    let x0 = Q, x1 = 0, y0 = h, y1 = 0;
    for (let i = 0; i < a.length; i++) if ((a[i] = src[i * 4 + 3] / 255) > 0) {
      const x = i % Q, y = (i / Q) | 0; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
    }
    const u = Math.min(1, Math.max(0, (t - start) / (r.seconds ?? 0.67))), e = u * u * (3 - 2 * u);
    const ox = (r.from[0] + (r.to[0] - r.from[0]) * e) * Q, oy = (r.from[1] + (r.to[1] - r.from[1]) * e) * h;
    const inv: number[] = [], wt: number[] = []; let sum = 0;
    for (let i = 1; i <= N; i++) { inv.push(1 / (1 + (r.length ?? 2.4) * Math.pow(i / N, 1.25))); wt.push(Math.pow(1 - i / (N + 1), r.decay ?? 0.6)); sum += wt[i - 1]; }
    const c = hex(r.color ?? s.light ?? s.color), top = Math.max(...c), k = (0.79 * (r.strength ?? 1) * ramp * (1 + 0.75 * (1 - e)) * leave * (1 - 0.2 * Math.min(1, Math.max(0, (t - start - 0.57) / 0.25)))) / sum;
    const out = cv.getContext('2d')!, im = out.createImageData(Q, h);
    for (let y = 0; y < h; y++) for (let x = 0; x < Q; x++) {
      let v = 0;
      for (let i = 0; i < N; i++) { // walk back toward the light and gather the letters met on the way
        const X = ox + (x - ox) * inv[i], Y = oy + (y - oy) * inv[i];
        if (X < x0 - 1 || X > x1 + 1 || Y < y0 - 1 || Y > y1 + 1) continue;
        const xi = Math.floor(X), yi = Math.floor(Y);
        if (xi < 0 || yi < 0 || xi >= Q - 1 || yi >= h - 1) continue;
        const fx = X - xi, fy = Y - yi, p = yi * Q + xi;
        v += wt[i] * ((a[p] * (1 - fx) + a[p + 1] * fx) * (1 - fy) + (a[p + Q] * (1 - fx) + a[p + Q + 1] * fx) * fy);
      }
      const o = (y * Q + x) * 4, l = Math.min(1, v * k) * 255, d = ((x * 12.9898 + y * 78.233) % 1) - 0.5; // dither: no bands in the soft end
      for (let j = 0; j < 3; j++) im.data[o + j] = (c[j] / top) * l + (l > 0.5 ? d : 0);
      im.data[o + 3] = 255;
    }
    cv.width = Q; cv.height = h; out.putImageData(im, 0, 0);
  });
  if (!on) return null;
  return <canvas ref={ref} style={{position: 'absolute', left: 0, top: 0, width: W, height: H, mixBlendMode: 'screen',
    filter: `blur(${(9 * W) / 1080}px)`, pointerEvents: 'none'}} />;
};
