// Easing library for the motion-graphics engine. Every curve is a pure function of normalised time, so preview and
// final renders are frame-identical (deterministic). Names are what the AI editor writes in the timeline.
import {Easing} from 'remotion';

export type EaseFn = (t: number) => number;

const clamp01 = (t: number) => Math.min(1, Math.max(0, t));

// cubic-bezier control points (CSS-compatible); designers' standard set
const BEZIER: Record<string, [number, number, number, number]> = {
  in_sine: [0.12, 0, 0.39, 0], out_sine: [0.61, 1, 0.88, 1], in_out_sine: [0.37, 0, 0.63, 1],
  in_quad: [0.11, 0, 0.5, 0], out_quad: [0.5, 1, 0.89, 1], in_out_quad: [0.45, 0, 0.55, 1],
  in_cubic: [0.32, 0, 0.67, 0], out_cubic: [0.33, 1, 0.68, 1], in_out_cubic: [0.65, 0, 0.35, 1],
  in_quart: [0.5, 0, 0.75, 0], out_quart: [0.25, 1, 0.5, 1], in_out_quart: [0.76, 0, 0.24, 1],
  in_quint: [0.64, 0, 0.78, 0], out_quint: [0.22, 1, 0.36, 1], in_out_quint: [0.83, 0, 0.17, 1],
  in_expo: [0.7, 0, 0.84, 0], out_expo: [0.16, 1, 0.3, 1], in_out_expo: [0.87, 0, 0.13, 1],
  in_circ: [0.55, 0, 1, 0.45], out_circ: [0, 0.55, 0.45, 1], in_out_circ: [0.85, 0, 0.15, 1],
  // anticipation (pulls back first) and overshoot (passes the target, settles)
  in_back: [0.36, 0, 0.66, -0.56], out_back: [0.34, 1.56, 0.64, 1], in_out_back: [0.68, -0.6, 0.32, 1.6],
  anticipate: [0.5, -0.45, 0.75, 0.2], overshoot: [0.2, 1.4, 0.4, 1],
  // editorial "luxury" curve: fast start, very long soft landing
  silk: [0.19, 1, 0.22, 1], snap: [0.9, 0, 0.1, 1],
};

/** Damped spring normalised to reach ~1 at t=1 (follow-through / overshoot controlled by damping). */
const springCurve = (damping: number, stiffness: number, mass: number): EaseFn => {
  const w0 = Math.sqrt(stiffness / mass);
  const zeta = damping / (2 * Math.sqrt(stiffness * mass));
  const T = 4.5 / Math.max(zeta * w0, 0.5); // time span mapped to t in [0,1]
  return (t: number) => {
    const x = clamp01(t) * T;
    if (zeta < 1) {
      const wd = w0 * Math.sqrt(1 - zeta * zeta);
      return 1 - Math.exp(-zeta * w0 * x) * (Math.cos(wd * x) + ((zeta * w0) / wd) * Math.sin(wd * x));
    }
    return 1 - Math.exp(-w0 * x) * (1 + w0 * x);
  };
};

const cache = new Map<string, EaseFn>();

export const ease = (name: string | undefined): EaseFn => {
  const key = (name ?? 'out_cubic').trim();
  const hit = cache.get(key);
  if (hit) return hit;
  let fn: EaseFn;
  const bz = key.match(/^bezier\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)$/);
  const sp = key.match(/^spring\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*\)$/);
  if (key === 'linear') fn = (t) => clamp01(t);
  else if (key === 'hold') fn = (t) => (t < 1 ? 0 : 1);
  else if (bz) {
    const e = Easing.bezier(+bz[1], +bz[2], +bz[3], +bz[4]);
    fn = (t) => e(clamp01(t));
  } else if (sp) fn = springCurve(+sp[1], +sp[2], +sp[3]);
  else if (key === 'spring') fn = springCurve(12, 170, 1);
  else if (key === 'spring_soft') fn = springCurve(18, 120, 1);
  else if (key === 'spring_bouncy') fn = springCurve(8, 200, 1);
  else if (BEZIER[key]) {
    const [a, b, c, d] = BEZIER[key];
    const e = Easing.bezier(a, b, c, d);
    fn = (t) => e(clamp01(t));
  } else throw new Error(`unknown easing '${key}'`);
  cache.set(key, fn);
  return fn;
};

export const EASING_NAMES = ['linear', 'hold', 'spring', 'spring_soft', 'spring_bouncy', ...Object.keys(BEZIER)];

/** Interpolate between keyframe values with per-segment easing. */
export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
