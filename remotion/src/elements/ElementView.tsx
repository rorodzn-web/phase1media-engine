// Generic element renderer: one code path for every graphic primitive. Resolves, per frame:
//   keyframes -> motion tracking -> idle drift -> entrance/exit motion -> CSS transform (2D/3D) -> type component.
// Coordinates: x/y/width/height are fractions of the PARENT box (root box = output frame); a group's children live in
// the group's box, so compositions nest. Times: top-level elements use timeline seconds, children are relative.
import React, {createContext, useContext} from 'react';
import {useCurrentFrame, useVideoConfig} from 'remotion';
import {CameraMotionBlur} from '@remotion/motion-blur';
import {ease, lerp} from '../anim/easing';
import {IDENTITY, MotionState, stateClip, stateTransform, unitState} from '../anim/motion';
import {quadMatrix} from '../anim/quad';
import type {ElementT, Job, Keyframe} from '../types';
import {TextEl} from './Text';
import {ArcEl, BarEl, ChartEl, CounterEl, FxEl, IconEl, LineEl, ShapeEl} from './Graphics';
import {MediaEl} from './Media';
import {HologramEl} from './Hologram';
import {WordRays} from './WordRays';

export type Ctx = {job: Job | null; mediaBase: string};
export const CompCtx = createContext<Ctx>({job: null, mediaBase: ''});
export const useComp = () => useContext(CompCtx);
/** True inside an ancestor's CameraMotionBlur: that blur already renders this subtree at sub-frame times, so a nested
 *  blur would only multiply the samples (6 x 6 = 36 renders per frame) and exhaust Chrome's memory. */
const InMotionBlur = createContext(false);

/** Everything a type component needs about "now". */
export type ElCtx = {el: ElementT; t: number; dur: number; boxW: number; boxH: number; W: number; H: number;
  value: number | null; motion: MotionState; absStart: number};

const KF_PROPS = ['x', 'y', 'scale', 'rotation', 'rotate_x', 'rotate_y', 'opacity', 'value'] as const;

export const evalKeyframes = (el: ElementT, t: number) => {
  const out: Record<string, number | null> = {};
  for (const p of KF_PROPS) {
    const ks = el.keyframes.filter((k) => k[p as keyof Keyframe] !== null && k[p as keyof Keyframe] !== undefined)
      .sort((a, b) => a.t - b.t);
    if (!ks.length) { out[p] = null; continue; }
    const v = (k: Keyframe) => k[p as keyof Keyframe] as number;
    if (t <= ks[0].t) { out[p] = v(ks[0]); continue; }
    if (t >= ks[ks.length - 1].t) { out[p] = v(ks[ks.length - 1]); continue; }
    for (let i = 0; i < ks.length - 1; i++) {
      if (ks[i].t <= t && t <= ks[i + 1].t) {
        const f = ease(ks[i + 1].easing)((t - ks[i].t) / Math.max(1e-6, ks[i + 1].t - ks[i].t));
        out[p] = lerp(v(ks[i]), v(ks[i + 1]), f);
        break;
      }
    }
  }
  return out;
};

/** 3D context only where something inside actually uses 3D: Chrome drops backdrop-filter (glass) inside
 *  preserve-3d, so flat groups (notifications, labels) must stay flat. */
/** An element opens a shared 3D space for its children only when a CHILD moves in 3D (a camera rig holding tilted
 *  cards). A card that itself rotates in 3D renders its own face as one flat plane - otherwise the card background
 *  and its text sit coplanar in 3D and z-fight (text and icons vanish in patches). */
const childrenNeed3d = (el: ElementT): boolean => el.children.some(needs3d);
const needs3d = (el: ElementT): boolean =>
  !!el.perspective || !!el.rotate_x || !!el.rotate_y || el.keyframes.some((k) => k.rotate_x != null || k.rotate_y != null) ||
  el.children.some(needs3d);

const trackAt = (pts: [number, number, number][] | undefined, frame: number): [number, number] | null => {
  if (!pts || !pts.length) return null;
  if (frame <= pts[0][0]) return [pts[0][1], pts[0][2]];
  if (frame >= pts[pts.length - 1][0]) return [pts[pts.length - 1][1], pts[pts.length - 1][2]];
  let lo = 0, hi = pts.length - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (pts[m][0] <= frame) lo = m; else hi = m; }
  const f = (frame - pts[lo][0]) / Math.max(1, pts[hi][0] - pts[lo][0]);
  return [lerp(pts[lo][1], pts[hi][1], f), lerp(pts[lo][2], pts[hi][2], f)];
};

// ------------------------------------------------------------------ volumetric light rays (P4, owner ref: ProRays)
// style.rays = {origin: [x, y] (frame fractions; the light behind the element), origin_to?: [x, y] (light moves
// there over the element's life), length (extra scale of the last copy, e.g. 0.6), steps (copies, default 28),
// color, intensity, blur (px @1080 at the far end), decay, blend (default screen), delay (s before rays start),
// ramp (s to full strength)}. The element is drawn `steps` times, recoloured as light, each copy scaled further away
// from the light origin with falling opacity and rising blur -> a zoom blur of the glyphs = light streaming out of
// the letters. Copies reuse the element's own keyframes/motion, so rays follow every move automatically.
type RaysSpec = {origin?: [number, number]; origin_to?: [number, number]; length?: number; steps?: number;
  color?: string; intensity?: number; blur?: number; decay?: number; blend?: string; delay?: number; ramp?: number;
  knockout?: boolean};
const asLight = (el: ElementT, color: string): ElementT => {
  const {rays: _r, glow: _g, shadow: _s, ...style} = el.style as Record<string, any>;
  const props = el.type === 'text' && Array.isArray(el.props.spans)
    ? {...el.props, spans: el.props.spans.map((sp: any) => ({...sp, color, gradient: undefined, glow: undefined,
        shadow: undefined, texture: undefined}))}
    : el.props;
  return {...el, style: {...style, blend: undefined}, props,
    children: (el.children ?? []).map((ch) => asLight(ch, color))} as ElementT;
};
const RaysView: React.FC<{el: ElementT; base: number; boxW: number; boxH: number; spec: RaysSpec}> = ({el, base, boxW, boxH, spec}) => {
  const frame = useCurrentFrame();
  const {fps, width: W, height: H} = useVideoConfig();
  const t = frame / fps - (base + el.start), dur = el.end - el.start;
  if (t < 0 || t >= dur) return null;
  const n = Math.max(3, Math.round(spec.steps ?? 64));
  const o0 = spec.origin ?? [el.x, el.y + 0.06];
  const o1 = spec.origin_to ?? o0;
  const f = Math.max(0, Math.min(1, t / Math.max(0.01, dur)));
  const ox = lerp(o0[0], o1[0], f) * W, oy = lerp(o0[1], o1[1], f) * H;
  const ramp = Math.max(0, Math.min(1, (t - (spec.delay ?? 0)) / Math.max(0.01, spec.ramp ?? 0.35)));
  if (ramp <= 0) return null;
  const light = asLight(el, spec.color ?? '#FF9A2E');
  const L = spec.length ?? 1.6, I = (spec.intensity ?? 1) * ramp, B = spec.blur ?? 4, decay = spec.decay ?? 1.5;
  const k = W / 1080;
  // copies add up (plus-lighter = additive light) inside 3 distance tiers; each tier is blurred ONCE, more blur
  // further out so far copies merge into smooth streaks instead of separate lines. The tiers are screen-blended
  // onto the scene. (A filter per copy cost ~5 s/frame.)
  const tiers = [[0, 0.3, 1], [0.3, 0.65, 2.2], [0.65, 1.0001, 4.5]] as const;
  return (
    <>
      {tiers.map(([lo, hi, bm], ti) => (
        <div key={ti} style={{position: 'absolute', inset: 0, filter: `blur(${B * bm * k}px)`,
          mixBlendMode: (spec.blend ?? 'screen') as React.CSSProperties['mixBlendMode'], pointerEvents: 'none'}}>
          {Array.from({length: n}, (_, j) => j + 1).filter((i) => i / n > lo && i / n <= hi).map((i) => {
            const u = i / n;
            const sc = 1 + L * Math.pow(u, 1.25);
            const op = Math.max(0, I) * (7 / n) * Math.pow(1 - i / (n + 1), decay);
            return (
              <div key={i} style={{position: 'absolute', inset: 0, transformOrigin: `${ox}px ${oy}px`,
                transform: `scale(${sc})`, opacity: Math.min(1, op), mixBlendMode: 'plus-lighter'}}>
                <ElementBase el={light} base={base} boxW={boxW} boxH={boxH} />
              </div>
            );
          })}
          {/* knockout: the glyphs in black on top of the rays. Under screen, black is neutral, so the element's own
              pixels (e.g. a colorized_difference stack) are left exactly as they render - rays only around them. */}
          {spec.knockout && (spec.blend ?? 'screen') === 'screen'
            ? <ElementBase el={asLight(el, '#000000')} base={base} boxW={boxW} boxH={boxH} /> : null}
        </div>
      ))}
    </>
  );
};

export const ElementView: React.FC<{el: ElementT; base: number; boxW: number; boxH: number}> = (p) => {
  const rays = (p.el.style as Record<string, any>)?.rays as RaysSpec | undefined;
  if ((p.el.props as Record<string, any>)?.everyword?.rays) return <><WordRays {...p} /><ElementBase {...p} /></>;
  if (!rays) return <ElementBase {...p} />;
  return <><RaysView {...p} spec={rays} /><ElementBase {...p} /></>;
};

const ElementBase: React.FC<{el: ElementT; base: number; boxW: number; boxH: number}> = ({el, base, boxW, boxH}) => {
  const frame = useCurrentFrame();
  const {fps, width: W, height: H} = useVideoConfig();
  const {job} = useComp();
  const inBlur = useContext(InMotionBlur);
  const t0 = base + el.start, t1 = base + el.end, now = frame / fps;
  if (now < t0 || now >= t1) return null;
  const t = now - t0, dur = t1 - t0;
  const kf = evalKeyframes(el, t);
  let x = kf.x ?? el.x, y = kf.y ?? el.y;
  const tr = el.track ? trackAt(job?.tracks?.[el.id], frame) : null;
  if (tr) { x = tr[0]; y = tr[1]; } // tracked positions are already in output-frame coordinates
  const idle = el.idle;
  let idleY = 0, idleX = 0, idleR = 0, idleS = 1;
  if (idle) {
    const per = idle.period ?? 4, ph = idle.phase ?? 0;
    idleY = (idle.float_y ?? 0) * H * Math.sin((2 * Math.PI * t) / per + ph);
    idleX = (idle.float_x ?? 0) * W * Math.sin((2 * Math.PI * t) / per + 1.3 + ph);
    idleR = (idle.rotate ?? 0) * Math.sin((2 * Math.PI * t) / per + 0.6 + ph);
    idleS = 1 + (idle.scale ?? 0) * Math.sin((2 * Math.PI * t) / per + 0.3 + ph);
  }
  // element-level motion (text with word/char/line units animates inside TextEl instead)
  const unitMotion = el.type === 'text' && ((el.enter && el.enter.unit !== 'element') || (el.exit && el.exit.unit !== 'element'));
  const ms = unitMotion ? IDENTITY : unitState(el.enter, el.exit, t, dur, W, H);
  const scale = (kf.scale ?? el.scale) * idleS;
  const rotation = (kf.rotation ?? el.rotation) + idleR;
  const rx = (kf.rotate_x ?? el.rotate_x), ry = (kf.rotate_y ?? el.rotate_y);
  const opacity = (kf.opacity ?? el.opacity) * ms.opacity;
  const px = tr ? x * W : x * boxW, py = tr ? y * H : y * boxH;
  const w = el.width != null ? el.width * boxW : undefined;
  const h = el.height != null ? el.height * boxH : undefined;
  const ctx: ElCtx = {el, t, dur, boxW: w ?? boxW, boxH: h ?? boxH, W, H, value: kf.value, motion: ms, absStart: t0};
  // quad pin: the box is warped onto four (tracked) corners; x/y/anchor/rotation do not apply
  if (el.quad && w != null && h != null) {
    const q: [number, number][] = [];
    for (let i = 0; i < 4; i++) {
      const p = trackAt(job?.tracks?.[`${el.id}#q${i}`], frame) ?? el.quad.corners?.[i] ?? null;
      if (!p) return null;
      q.push([p[0] * W, p[1] * H]);
    }
    const qf = [ms.blur > 0.01 ? `blur(${ms.blur}px)` : '', el.style.blur ? `blur(${el.style.blur * W / 1080}px)` : '']
      .filter(Boolean).join(' ');
    return (
      <div style={{position: 'absolute', left: 0, top: 0, width: w, height: h, transformOrigin: '0 0',
        transform: quadMatrix(q, w, h)}}>
        <div style={{position: 'absolute', inset: 0, opacity, filter: qf || undefined, clipPath: stateClip(ms),
          transform: stateTransform(ms), mixBlendMode: el.style.blend as React.CSSProperties['mixBlendMode']}}>
          <Body c={ctx} />
        </div>
      </div>
    );
  }
  const transform = `translate(${-el.anchor[0] * 100}%, ${-el.anchor[1] * 100}%) translate(${idleX}px, ${idleY}px) ` +
    `${stateTransform(ms)} rotate(${rotation}deg) rotateX(${rx}deg) rotateY(${ry}deg) scale(${scale})`;
  const filters = [ms.blur > 0.01 ? `blur(${ms.blur}px)` : '', el.style.blur ? `blur(${el.style.blur * W / 1080}px)` : '']
    .filter(Boolean).join(' ');
  const inner = (
    <div style={{position: 'absolute', left: px, top: py, width: w, height: h, transform,
      transformOrigin: `${el.anchor[0] * 100}% ${el.anchor[1] * 100}%`, opacity, filter: filters || undefined,
      clipPath: stateClip(ms), transformStyle: childrenNeed3d(el) ? 'preserve-3d' : undefined,
      mixBlendMode: el.style.blend as React.CSSProperties['mixBlendMode']}}>
      <Body c={ctx} />
    </div>
  );
  const persp = el.perspective
    ? <div style={{position: 'absolute', inset: 0, perspective: el.perspective * (W / 1080),
        perspectiveOrigin: `${px}px ${py}px`}}>{inner}</div>
    : inner;
  const mb = !inBlur && ((el.enter?.motion_blur && t < (el.enter.delay + el.enter.duration)) ||
    (el.exit?.motion_blur && t > dur - el.exit.duration));
  return mb
    ? <InMotionBlur.Provider value={true}><CameraMotionBlur shutterAngle={180} samples={6}>{persp}</CameraMotionBlur></InMotionBlur.Provider>
    : persp;
};

const Body: React.FC<{c: ElCtx}> = ({c}) => {
  switch (c.el.type) {
    case 'group':
      return (
        <div style={{position: 'absolute', inset: 0, transformStyle: childrenNeed3d(c.el) ? 'preserve-3d' : undefined}}>
          {[...c.el.children].sort((a, b) => a.z - b.z).map((ch) => (
            <ElementView key={ch.id} el={ch} base={c.absStart} boxW={c.boxW} boxH={c.boxH} />
          ))}
        </div>
      );
    case 'text': return <TextEl c={c} />;
    case 'shape': return <ShapeEl c={c} />;
    case 'line': return <LineEl c={c} />;
    case 'arc': return <ArcEl c={c} />;
    case 'counter': return <CounterEl c={c} />;
    case 'bar': return <BarEl c={c} />;
    case 'chart': return <ChartEl c={c} />;
    case 'media': return <MediaEl c={c} />;
    case 'icon': return <IconEl c={c} />;
    case 'fx': return c.el.props.hologram ? <HologramEl c={c} /> : <FxEl c={c} />;
    default: throw new Error(`unknown element type ${(c.el as ElementT).type}`);
  }
};
