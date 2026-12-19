// Motion presets (entrances / exits) evaluated per frame. Each preset maps a progress p in [0,1] (already eased)
// to a visual state; exits run the same mapping backwards. Coordinated sequences come from `delay` + `stagger`
// (per word / char / line unit), never from one global pop.
import {ease} from './easing';
import type {Motion} from '../types';

export type MotionState = {
  opacity: number; tx: number; ty: number; scale: number; scaleX: number; scaleY: number; rotate: number;
  rotateX: number; rotateY: number; blur: number;
  clip: [number, number, number, number] | null; // inset % (top, right, bottom, left)
  progress: number; // 0..1 for draw / typewriter / grow / count
  selfY?: number; // extra translateY in % of the element's OWN height (reveal_up)
};

export const IDENTITY: MotionState = {opacity: 1, tx: 0, ty: 0, scale: 1, scaleX: 1, scaleY: 1, rotate: 0, rotateX: 0,
  rotateY: 0, blur: 0, clip: null, progress: 1};

/** State of a preset at visibility v (0 = hidden, 1 = fully in). W/H: frame size (px) for distances. */
export const presetState = (m: Motion, v: number, W: number, H: number, dir: 'in' | 'out'): MotionState => {
  const s: MotionState = {...IDENTITY, progress: v};
  const d = (m.distance ?? 0.04) * H;
  const hidden = 1 - v;
  switch (m.preset) {
    case 'none': break;
    case 'fade': s.opacity = v; break;
    case 'rise': s.opacity = v; s.ty = d * hidden; break;
    case 'drop': s.opacity = v; s.ty = -d * hidden; break;
    case 'slide_left': s.opacity = v; s.tx = (dir === 'in' ? 1 : -1) * d * hidden * 2; break;
    case 'slide_right': s.opacity = v; s.tx = (dir === 'in' ? -1 : 1) * d * hidden * 2; break;
    case 'scale': s.opacity = Math.min(1, v * 1.5); s.scale = 0.6 + 0.4 * v; break;
    case 'pop': s.opacity = Math.min(1, v * 3); s.scale = v; break; // pair with an overshooting easing
    case 'blur': s.opacity = v; break;
    case 'wipe_left': s.clip = [0, 100 * hidden, 0, 0]; break;
    case 'wipe_right': s.clip = [0, 0, 0, 100 * hidden]; break;
    case 'wipe_up': s.clip = [100 * hidden, 0, 0, 0]; break;
    case 'wipe_down': s.clip = [0, 0, 100 * hidden, 0]; break;
    case 'mask_reveal': s.clip = [50 * hidden, 50 * hidden, 50 * hidden, 50 * hidden]; break;
    case 'typewriter': s.progress = v; break;
    case 'draw': s.progress = v; break;
    case 'grow': s.progress = v; s.opacity = Math.min(1, v * 4); break;
    case 'stretch': s.opacity = Math.min(1, v * 2); s.scaleX = 1 + 0.6 * hidden; s.scaleY = 1 - 0.5 * hidden; break;
    case 'swing': s.opacity = v; s.rotate = (dir === 'in' ? -12 : 12) * hidden; s.ty = d * 0.5 * hidden; break;
    case 'flip': s.opacity = Math.min(1, v * 2); s.rotateX = 90 * hidden; break;
    case 'zoom_through': s.opacity = v; s.scale = dir === 'in' ? 1 + 1.5 * hidden : 1 + 1.5 * hidden; break;
    // the word climbs out of a fixed line: it starts one box height low and is cut off at the box's bottom edge
    case 'reveal_up': s.opacity = Math.pow(Math.max(0, v), 1.4); s.selfY = 100 * hidden; s.clip = [-30, -10, 100 * hidden, -10]; break;
    default: throw new Error(`unknown motion preset '${m.preset}'`);
  }
  if (m.blur) s.blur = m.blur * hidden * (W / 1080);
  else if (m.preset === 'blur') s.blur = 18 * hidden * (W / 1080);
  return s;
};

/** Visibility 0..1 of an enter (from t=0) or exit (ending at t=dur) at local time t for unit index i. */
export const enterProgress = (m: Motion | null | undefined, t: number, i = 0): number => {
  if (!m) return 1;
  const start = (m.delay ?? 0) + i * (m.stagger ?? 0);
  if (m.duration <= 0) return t >= start ? 1 : 0;
  return ease(m.easing)(Math.min(1, Math.max(0, (t - start) / m.duration)));
};

export const exitProgress = (m: Motion | null | undefined, t: number, dur: number, i = 0, n = 1): number => {
  if (!m) return 1;
  // last unit leaves last: reverse stagger so the block clears from the first word
  const start = dur - m.duration - (n - 1 - i) * (m.stagger ?? 0) - (m.delay ?? 0);
  if (t < start) return 1;
  if (m.duration <= 0) return 0;
  return 1 - ease(m.easing)(Math.min(1, (t - start) / m.duration));
};

export const combine = (a: MotionState, b: MotionState): MotionState => ({
  opacity: a.opacity * b.opacity, tx: a.tx + b.tx, ty: a.ty + b.ty, scale: a.scale * b.scale,
  scaleX: a.scaleX * b.scaleX, scaleY: a.scaleY * b.scaleY, rotate: a.rotate + b.rotate,
  rotateX: a.rotateX + b.rotateX, rotateY: a.rotateY + b.rotateY, blur: a.blur + b.blur,
  clip: a.clip ?? b.clip, progress: Math.min(a.progress, b.progress),
  ...(a.selfY || b.selfY ? {selfY: (a.selfY ?? 0) + (b.selfY ?? 0)} : {}),
});

/** Full enter x exit state for a unit. */
export const unitState = (enter: Motion | null | undefined, exit: Motion | null | undefined, t: number, dur: number,
  W: number, H: number, i = 0, n = 1): MotionState => {
  const pin = enterProgress(enter, t, i);
  const pout = exitProgress(exit, t, dur, i, n);
  const a = enter ? presetState(enter, pin, W, H, 'in') : IDENTITY;
  const b = exit ? presetState(exit, pout, W, H, 'out') : IDENTITY;
  return combine(a, b);
};

export const stateTransform = (s: MotionState) =>
  (s.selfY ? `translateY(${s.selfY}%) ` : '') +
  `translate(${s.tx}px, ${s.ty}px) rotate(${s.rotate}deg) rotateX(${s.rotateX}deg) rotateY(${s.rotateY}deg) ` +
  `scale(${s.scale * s.scaleX}, ${s.scale * s.scaleY})`;

export const stateClip = (s: MotionState) =>
  s.clip ? `inset(${s.clip[0]}% ${s.clip[1]}% ${s.clip[2]}% ${s.clip[3]}%)` : undefined;
