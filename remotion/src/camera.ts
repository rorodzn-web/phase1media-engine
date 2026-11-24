// TypeScript port of p1m/render/camera.py - keep the two in sync so Studio previews match final renders.
import type {CameraMove, Easing, Point, Timeline} from './types';

export const ease = (kind: Easing, x: number): number => {
  x = Math.min(Math.max(x, 0), 1);
  switch (kind) {
    case 'linear': return x;
    case 'ease_in': return x ** 3;
    case 'ease_out': return 1 - (1 - x) ** 3;
    case 'ease_in_out': return x < 0.5 ? 4 * x ** 3 : 1 - (-2 * x + 2) ** 3 / 2;
    case 'ease_out_back': { const c1 = 1.70158 * 0.6; const c3 = c1 + 1; return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2; }
    case 'spring': {
      const z = 0.55, w = 12, wd = w * Math.sqrt(1 - z * z);
      const s = (t: number) => 1 - Math.exp(-z * w * t) * (Math.cos(wd * t) + (z * w / wd) * Math.sin(wd * t));
      return s(x) / s(1);
    }
    case 'hold': return x < 1 ? 0 : 1;
  }
};

const rampSeconds = (m: CameraMove) =>
  m.ramp !== null ? Math.min(m.ramp, m.end - m.start)
    : (m.kind === 'punch_in' || m.kind === 'punch_out') ? Math.min(0.12, m.end - m.start) : m.end - m.start;

export const cameraAt = (tl: Timeline, t: number): {zoom: number; anchor: Point} => {
  const m = tl.camera.find((c) => c.start <= t && t < c.end);
  if (!m) return {zoom: 1, anchor: [0.5, 0.5]};
  if (m.kind === 'keyframes' && m.keys && m.keys.length) {
    const keys = [...m.keys].sort((a, b) => a.t - b.t);
    if (t <= keys[0].t) return {zoom: keys[0].scale, anchor: keys[0].anchor};
    for (let i = 0; i < keys.length - 1; i++) {
      const a = keys[i], b = keys[i + 1];
      if (a.t <= t && t <= b.t) {
        const p = ease(b.easing, (t - a.t) / Math.max(b.t - a.t, 1e-9));
        return {zoom: a.scale + (b.scale - a.scale) * p,
          anchor: [a.anchor[0] + (b.anchor[0] - a.anchor[0]) * p, a.anchor[1] + (b.anchor[1] - a.anchor[1]) * p]};
      }
    }
    const last = keys[keys.length - 1];
    return {zoom: last.scale, anchor: last.anchor};
  }
  const r = rampSeconds(m);
  const p = r <= 0 ? 1 : ease(m.easing, (t - m.start) / r);
  return {zoom: m.from_scale + (m.to_scale - m.from_scale) * p, anchor: m.anchor};
};

const clamp = (v: number, lo: number, hi: number) => (hi < lo ? lo : Math.min(Math.max(v, lo), hi));

/** Returns [k, tx, ty]: output = k * src + t  (same maths as affine_for in camera.py, cover + contain). */
export const affine = (sw: number, sh: number, ow: number, oh: number, focus: Point, zoom: number, anchor: Point,
  mode: 'cover' | 'contain' = 'cover') => {
  const cover = mode === 'cover';
  const b = cover ? Math.max(ow / sw, oh / sh) : Math.min(ow / sw, oh / sh);
  const cx = ow / 2, cy = oh / 2;
  const p0x = cover ? clamp(focus[0] * sw, ow / (2 * b), sw - ow / (2 * b)) : sw / 2;
  const p0y = cover ? clamp(focus[1] * sh, oh / (2 * b), sh - oh / (2 * b)) : sh / 2;
  const ax = anchor[0] * ow, ay = anchor[1] * oh;
  const sax = p0x + (ax - cx) / b, say = p0y + (ay - cy) / b;
  const k = b * zoom;
  let px = sax + (cx - ax) / k, py = say + (cy - ay) / k;
  if (cover || zoom >= 1) {
    const hw = ow / (2 * k), hh = oh / (2 * k);
    if (hw * 2 <= sw) px = clamp(px, hw, sw - hw);
    if (hh * 2 <= sh) py = clamp(py, hh, sh - hh);
  }
  return [k, cx - k * px, cy - k * py] as const;
};
