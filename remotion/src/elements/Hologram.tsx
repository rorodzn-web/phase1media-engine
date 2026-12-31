// Hologram graphics of the Glass style (owner reel Dd76h-2RpSv, measured 2026-12-31). A `fx` element with
//   props.hologram = {kind, ...}. Always moving, never a still picture:
//   object {name, label?, tone?, yaw?, pitch?, spin?}  a 3D glass object that comes out of a blur, turns and flickers
//   route                                              a line drawn between two ringed dots (travel, "from A to B")
//   cash / confetti {n?}                               notes or paper bursting out behind the person
//   growth                                             a rising glass area chart across the picture
//   beam                                               a streak of light shooting past a word
//   pill {text, over?}                                 a frosted glass button that fills with colour (call to action)
import React, {useLayoutEffect, useMemo, useRef} from 'react';
import type {ElCtx} from './ElementView';
import {holoMesh} from '../holo/models';
import {RAMPS, draw} from '../holo/raster';

export type HoloSpec = {kind: 'object' | 'route' | 'cash' | 'confetti' | 'growth' | 'pill' | 'beam'; name?: string; label?: string; tone?: string;
  yaw?: number; pitch?: number; spin?: number; roll?: number; n?: number; text?: string; over?: string; color?: string; colors?: string[]; seed?: number};
const RIM: Record<string, [number, number, number]> = {ice: [186, 168, 255], green: [214, 255, 190], red: [255, 190, 210], gold: [255, 232, 190]};
const GLOW: Record<string, string> = {ice: '#69BDFF', green: '#3DFF7A', red: '#FF4B4B', gold: '#FFB13D'};
const clamp = (v: number, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const ease = (v: number) => 1 - Math.pow(1 - clamp(v), 3);
const rnd = (i: number, s = 0) => { const x = Math.sin(i * 127.1 + s * 311.7 + 11.3) * 43758.5453; return x - Math.floor(x); };
/** Slow uneven brightness, like a projector: 0.86-1.06, with a short dip now and then. */
const flicker = (f: number, seed: number) => 0.97 + 0.05 * Math.sin(f * 0.9 + seed) + 0.04 * Math.sin(f * 2.3 + seed * 2) - (rnd(Math.floor(f / 2), seed) > 0.93 ? 0.14 : 0);

export const HologramEl: React.FC<{c: ElCtx}> = ({c}) => {
  const s = c.el.props.hologram as HoloSpec;
  switch (s.kind) {
    case 'route': return <Route c={c} s={s} />;
    case 'cash': case 'confetti': return <Burst c={c} s={s} />;
    case 'growth': return <Growth c={c} s={s} />;
    case 'pill': return <Pill c={c} s={s} />;
    case 'beam': return <Beam c={c} s={s} />;
    default: return <Obj c={c} s={s} />;
  }
};

const Obj: React.FC<{c: ElCtx; s: HoloSpec}> = ({c, s}) => {
  const {t, dur, boxW, W} = c, f = t * 30, left = (dur - t) * 30, k = W / 1080, tone = s.tone ?? 'ice', seed = s.seed ?? 1;
  const canvas = useRef<HTMLCanvasElement>(null), soft = useRef<HTMLCanvasElement>(null);
  const px = Math.max(64, Math.round(boxW * 1.5));
  const inn = clamp(f / 12), out = clamp(left / 6), spin = s.spin ?? 16;
  const yaw = (s.yaw ?? -24) + spin * Math.sin((2 * Math.PI * t) / 5.2) - 46 * Math.pow(1 - ease(f / 16), 2);
  const pitch = (s.pitch ?? 14) + 3 * Math.sin((2 * Math.PI * t) / 3.7 + 1);
  useLayoutEffect(() => {
    const cv = canvas.current!;
    cv.getContext('2d')!.putImageData(draw(holoMesh(s.name ?? 'star', s.label ?? ''), px, {yaw, pitch, roll: s.roll ?? 0, ramp: RAMPS[tone] ?? RAMPS.ice,
      rim: RIM[tone] ?? RIM.ice, sheen: 0.1 + ((t * 0.42) % 1.5)}), 0, 0);
    const g = soft.current!.getContext('2d')!, q = soft.current!.width; g.clearRect(0, 0, q, q); g.drawImage(cv, 0, 0, q, q);
  });
  const blur = 26 * k * Math.pow(1 - ease(inn), 1.4) + 14 * k * Math.pow(1 - out, 1.5);
  const op = ease(f / 7) * ease(left / 5) * flicker(f, seed), pitchPx = 5 * k, off = (f * 0.55 * k) % pitchPx;
  const lines = `repeating-linear-gradient(0deg, #000 0px, #000 ${pitchPx * 0.55}px, rgba(0,0,0,${0.62 + 0.2 * ease(f / 24)}) ${pitchPx * 0.55}px, rgba(0,0,0,${0.62 + 0.2 * ease(f / 24)}) ${pitchPx}px)`;
  const bob = 0.012 * boxW * Math.sin((2 * Math.PI * t) / 3.1), jump = rnd(Math.floor(f / 3), seed + 5) > 0.95 ? 5 * k : 0;
  const full: React.CSSProperties = {position: 'absolute', left: 0, top: 0, width: boxW, height: boxW};
  return (
    <div style={{position: 'absolute', left: 0, top: 0, width: boxW, height: boxW, opacity: clamp(op), transform: `translate(${jump}px, ${bob}px) scale(${0.94 + 0.06 * ease(f / 14) + 0.02 * t})`}}>
      <canvas ref={soft} width={96} height={96} style={{...full, filter: `blur(${26 * k}px) saturate(1.7) brightness(1.35)`, opacity: 0.62}} />
      <div style={{position: 'absolute', left: '50%', top: '96%', width: boxW * 0.62, height: boxW * 0.1, transform: 'translate(-50%, -50%)', background: `radial-gradient(closest-side, ${GLOW[tone] ?? GLOW.ice}99, transparent)`, mixBlendMode: 'screen', opacity: 0.55}} />
      <div style={{...full, WebkitMaskImage: lines, maskImage: lines, WebkitMaskPosition: `0 ${off}px`, maskPosition: `0 ${off}px`}}>
        <canvas ref={canvas} width={px} height={px} style={{...full, filter: blur > 0.3 ? `blur(${blur}px) brightness(${1.2 + 0.5 * (1 - inn)})` : 'brightness(1.2)'}} />
      </div>
    </div>
  );
};

const Route: React.FC<{c: ElCtx; s: HoloSpec}> = ({c, s}) => {
  const {t, dur, boxW: w, boxH: h, W} = c, k = W / 1080, f = t * 30, left = (dur - t) * 30;
  const u = 1 - Math.pow(1 - clamp((f - 3) / 22), 2.4), r = 0.072 * w, ink = s.color ?? '#2C3A86', x0 = r * 1.3, x1 = w - r * 1.3, y = h - r * 1.4;
  const d = `M ${x0} ${y} C ${x0 + w * 0.06} ${-h * 0.2}, ${x1 - w * 0.06} ${-h * 0.2}, ${x1} ${y}`;
  const dot = (x: number, a: number) => { const q = ease(a) * (1 + 0.16 * Math.sin(Math.PI * clamp(a))); return q <= 0 ? null : (
    <g transform={`translate(${x} ${y}) scale(${q})`}><circle r={r * 1.5} fill="#7F86FF" opacity={0.2 + 0.1 * Math.sin(f / 5)} filter="url(#rg)" /><circle r={r} fill="#8E97D6" fillOpacity={0.82} stroke={ink} strokeWidth={r * 0.3} /></g>); };
  return (
    <svg width={w} height={h} style={{position: 'absolute', overflow: 'visible', opacity: ease(left / 6)}}>
      <filter id="rg" x="-1" y="-1" width="3" height="3"><feGaussianBlur stdDeviation={10 * k} /></filter>
      <path d={d} fill="none" stroke="#8C7BFF" strokeWidth={16 * k} opacity={0.35} filter="url(#rg)" pathLength={1} strokeDasharray={`${u} 2`} />
      <path d={d} fill="none" stroke={ink} strokeWidth={9 * k} strokeLinecap="round" pathLength={1} strokeDasharray={`${u} 2`} />
      {dot(x0, f / 7)}{dot(x1, (f - 18) / 8)}
    </svg>);
};

const Beam: React.FC<{c: ElCtx; s: HoloSpec}> = ({c, s}) => {
  const {t, dur, boxW: w, boxH: h, W} = c, f = t * 30, u = ease(f / 9), left = (dur - t) * 30, col = s.color ?? '#3C86FF';
  return (
    <div style={{position: 'absolute', width: w, height: h, mixBlendMode: 'screen', opacity: ease(f / 4) * ease(left / 6) * flicker(f, 4), transformOrigin: '0 50%', transform: `scaleX(${u})`}}>
      <div style={{position: 'absolute', inset: 0, background: `linear-gradient(90deg, transparent, ${col}88 30%, ${col}55 70%, transparent)`, WebkitMaskImage: 'linear-gradient(transparent, #000 50%, transparent)', maskImage: 'linear-gradient(transparent, #000 50%, transparent)', filter: `blur(${10 * W / 1080}px)`}} />
      <div style={{position: 'absolute', left: 0, right: 0, top: '47%', height: '6%', background: `linear-gradient(90deg, transparent, #CFE4FF 35%, ${col} 75%, transparent)`, filter: `blur(${4 * W / 1080}px)`}} />
    </div>);
};

const NOTE_W = 128, NOTE_H = 58;
const Burst: React.FC<{c: ElCtx; s: HoloSpec}> = ({c, s}) => {
  const {t, dur, W, H, boxW, boxH} = c, ref = useRef<HTMLCanvasElement>(null), money = s.kind === 'cash', n = s.n ?? (money ? 54 : 90), k = W / 1080;
  const note = useMemo(() => { // our own plain banknote: frame, seal, dollar sign
    const cv = document.createElement('canvas'); cv.width = NOTE_W * 2; cv.height = NOTE_H * 2; const g = cv.getContext('2d')!; g.scale(2, 2);
    g.fillStyle = '#D5DCC6'; g.fillRect(0, 0, NOTE_W, NOTE_H); g.strokeStyle = '#7E9072'; g.lineWidth = 4; g.strokeRect(5, 5, NOTE_W - 10, NOTE_H - 10); g.lineWidth = 1; g.strokeRect(10, 10, NOTE_W - 20, NOTE_H - 20);
    g.fillStyle = '#A3B394'; g.beginPath(); g.ellipse(NOTE_W / 2, NOTE_H / 2, 15, 19, 0, 0, 7); g.fill(); g.fillStyle = '#5F7355'; g.font = 'bold 24px Arial'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('$', NOTE_W / 2, NOTE_H / 2 + 1);
    g.font = 'bold 13px Arial'; for (const [x, y] of [[21, 18], [NOTE_W - 21, NOTE_H - 17]]) g.fillText('$', x, y); return cv; }, []);
  useLayoutEffect(() => {
    const g = ref.current!.getContext('2d')!; g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, W, H);
    const fall = Math.max(0, t - (dur - 0.35)), cols = s.colors ?? ['#8FE3FF', '#FFFFFF', '#6AAEFF', '#B8FF4E'], sd = s.seed ?? 3;
    for (let i = 0; i < n; i++) {
      const z = 0.55 + 0.75 * rnd(i, sd), age = t - 0.12 * rnd(i, sd + 1); if (age <= 0) continue;
      const side = rnd(i, sd + 2) < 0.5 ? -1 : 1, out = 1 - Math.exp(-age * 3.6), wx = side * (0.12 + 0.5 * rnd(i, sd + 3)), top = -0.34 * rnd(i, sd + 4) - 0.02;
      const x = (c.el.x + (wx * out + 0.02 * Math.sin(age * 3 + i)) * z) * W, y = (c.el.y + (top * out + 0.075 * age * age + 0.035 * age + 1.8 * fall * fall) * 1.1) * H;
      const a = rnd(i, sd + 5) * 6.28 + age * (rnd(i, sd + 6) - 0.5) * 6, p = age * (2 + 4 * rnd(i, sd + 7)) + i, q = Math.cos(p), lit = 0.72 + 0.34 * Math.abs(q);
      g.save(); g.translate(x, y); g.rotate(a); g.transform(1, 0.22 * Math.sin(p), 0, Math.abs(q) < 0.12 ? 0.12 : q, 0, 0);
      const sc = k * z * (money ? 0.62 : 0.3), nearBlur = Math.abs(z - 0.95) * 5 * k + 5 * k * Math.exp(-age * 7);
      g.filter = `blur(${nearBlur.toFixed(1)}px) brightness(${lit.toFixed(2)})`; g.globalAlpha = clamp(age * 9) * clamp((dur - t) * 7);
      if (money) g.drawImage(note, -NOTE_W / 2 * sc, -NOTE_H / 2 * sc, NOTE_W * sc, NOTE_H * sc);
      else { g.fillStyle = cols[i % cols.length]; g.fillRect(-NOTE_W / 3 * sc, -NOTE_H / 2 * sc, NOTE_W / 1.5 * sc, NOTE_H * sc); }
      g.restore();
    }
  });
  return <canvas ref={ref} width={W} height={H} style={{position: 'absolute', left: boxW / 2 - c.el.x * W, top: boxH / 2 - c.el.y * H, width: W, height: H}} />;
};

const Growth: React.FC<{c: ElCtx; s: HoloSpec}> = ({c, s}) => {
  const {t, dur, boxW: w, boxH: h, W} = c, k = W / 1080, f = t * 30, left = (dur - t) * 30, u = 1 - Math.pow(1 - clamp(f / 24), 2.2), tone = GLOW[s.tone ?? 'ice'] ?? GLOW.ice;
  const at = (x: number) => 0.1 + 0.1 * x + 0.68 * Math.pow(x, 2.1) + 0.03 * Math.sin(x * 15) * (1 - x) + 0.004 * Math.sin(f / 4 + x * 9);
  const pts = Array.from({length: 61}, (_, i) => (i / 60) * u).map((x) => [x * w, h - at(x) * h] as const), line = pts.map((p) => p.join(',')).join(' L '), [ex, ey] = pts[60];
  return (
    <svg width={w} height={h} style={{position: 'absolute', overflow: 'visible', opacity: ease(f / 5) * ease(left / 6)}}>
      <defs><linearGradient id="gg" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor={tone} stopOpacity="0.62" /><stop offset="1" stopColor={tone} stopOpacity="0.1" /></linearGradient>
        <filter id="gb" x="-0.5" y="-0.5" width="2" height="2"><feGaussianBlur stdDeviation={12 * k} /></filter></defs>
      <path d={`M 0,${h} L ${line} L ${ex},${h} Z`} fill="url(#gg)" />
      {Array.from({length: 4}, (_, i) => <line key={i} x1={0} x2={w} y1={h * (0.2 + i * 0.2)} y2={h * (0.2 + i * 0.2)} stroke="#CFEBFF" strokeOpacity={0.16 * u} strokeWidth={2 * k} />)}
      <line x1={0} x2={w * ease(f / 9)} y1={h} y2={h} stroke="#DDF3FF" strokeOpacity={0.9} strokeWidth={4 * k} />
      <path d={`M ${line}`} fill="none" stroke={tone} strokeWidth={20 * k} filter="url(#gb)" opacity={0.8} />
      <path d={`M ${line}`} fill="none" stroke="#D4F3FF" strokeWidth={6.5 * k} strokeLinejoin="round" />
      <circle cx={ex} cy={ey} r={(11 + 2 * Math.sin(f / 3)) * k} fill="#fff" /><circle cx={ex} cy={ey} r={26 * k} fill={tone} opacity={0.4} filter="url(#gb)" />
    </svg>);
};

const Pill: React.FC<{c: ElCtx; s: HoloSpec}> = ({c, s}) => {
  const {t, dur, boxW: w, boxH: h, W} = c, k = W / 1080, f = t * 30, left = (dur - t) * 30, a = ease(f / 8), fill = ease((f - 7) / 12), col = s.color ?? '#0D66B8';
  const wob = 5 * Math.exp(-f / 7) * Math.sin(f / 1.7), fs = Math.min(h * 0.66, (w * 1.75) / Math.max(4, (s.text ?? '').length)), fo = Math.min(fs * 1.3, (w * 1.72) / Math.max(5, (s.over ?? '').length));
  const type = {fontFamily: '"P1M Everyword"', fontWeight: 600, letterSpacing: '-0.05em', whiteSpace: 'pre' as const};
  const split = s.over ? 0.06 * fo * (0.8 + 0.3 * Math.sin(f / 7)) + 14 * k * Math.exp(-f / 5) : 0;
  return (
    <div style={{position: 'absolute', width: w, height: h, opacity: a * ease(left / 5), transform: `scale(${0.9 + 0.1 * a + 0.006 * t}, ${0.9 + 0.1 * a + wob / 100})`}}>
      {s.over ? <div style={{position: 'absolute', left: 0, right: 0, bottom: h * 0.94, textAlign: 'center', isolation: 'isolate', height: fo * 1.08}}>
        {([['#FF0000', -split], ['#00FF00', 0], ['#0000FF', split]] as const).map(([cl, dx]) => <span key={cl} style={{...type, position: 'absolute', left: '50%', top: 0, fontSize: fo, lineHeight: 1, color: cl, mixBlendMode: 'screen', transform: `translateX(calc(-50% + ${dx}px))`}}>{s.over}</span>)}
      </div> : null}
      <div style={{position: 'absolute', inset: 0, borderRadius: h, backdropFilter: `blur(${14 * k}px) brightness(1.15)`, background: 'linear-gradient(120deg, rgba(226,232,250,.42), rgba(160,180,226,.30))', boxShadow: `inset 0 ${2 * k}px ${3 * k}px rgba(255,255,255,.75), inset 0 ${-2 * k}px ${5 * k}px rgba(255,255,255,.35), 0 ${8 * k}px ${26 * k}px rgba(8,24,60,.28)`}} />
      <div style={{position: 'absolute', inset: 0, borderRadius: h, opacity: fill, background: `linear-gradient(105deg, ${col}, color-mix(in srgb, ${col}, #3FC1D8 ${28 + 22 * Math.sin(t * 1.4)}%))`, boxShadow: `inset 0 ${2 * k}px ${4 * k}px rgba(255,255,255,.35)`}} />
      <div style={{...type, position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: fs, lineHeight: 1, color: '#fff', opacity: ease((f - 3) / 8), filter: `blur(${6 * k * (1 - ease((f - 3) / 8))}px)`}}>{s.text}</div>
    </div>);
};
