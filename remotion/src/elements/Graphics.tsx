// Graphic primitives. Sizes designed at 1080 px frame width scale with the output (k = W/1080).
import React from 'react';
import {evolvePath} from '@remotion/paths';
import {useCurrentFrame} from 'remotion';
import {ease, lerp} from '../anim/easing';
import type {ElCtx} from './ElementView';
import {boxPaint, gradientCss, textPaint} from './style';

const k = (c: ElCtx) => c.W / 1080;
let gid = 0;

/** Progress 0..1 of a value animation: keyframe `value` wins, else props.duration/delay/easing from enter. */
const valueProgress = (c: ElCtx): number => {
  if (c.value !== null) return c.value;
  const p = c.el.props;
  const delay = p.delay ?? c.el.enter?.delay ?? 0;
  const dur = p.duration ?? Math.max(0.6, (c.el.enter?.duration ?? 0.6) * 2);
  return ease(p.easing ?? 'out_expo')(Math.min(1, Math.max(0, (c.t - delay) / dur)));
};

// ------------------------------------------------------------------ shape
export const ShapeEl: React.FC<{c: ElCtx}> = ({c}) => {
  const p = c.el.props, s = c.el.style;
  const w = c.boxW, h = c.boxH;
  const kind = p.kind ?? 'rounded';
  let width = w;
  if (c.el.enter?.preset === 'grow') width = lerp(h, w, c.motion.progress); // pill grows out of a dot
  const radius = kind === 'circle' || kind === 'pill' || kind === 'ring' ? Math.min(width, h) / 2
    : kind === 'rect' ? 0 : (p.radius ?? 28) * k(c);
  const css: React.CSSProperties = {position: 'absolute', left: (w - width) / 2, top: 0, width, height: h, borderRadius: radius,
    ...boxPaint(kind === 'ring' ? {...s, fill: undefined, stroke: {width: s.stroke?.width ?? 6, color: s.stroke?.color ?? s.fill ?? '#fff'}} : s, c.W)};
  return <div style={css} />;
};

// ------------------------------------------------------------------ line / arrow / underline / strike / leader
export const LineEl: React.FC<{c: ElCtx}> = ({c}) => {
  const p = c.el.props, s = c.el.style;
  const pts: [number, number][] = p.points ?? [[0, 0], [1, 0]];
  const rel = c.el.width == null; // offsets in frame-width units from the element origin
  const X = (v: number) => (rel ? v * c.W : v * c.boxW), Y = (v: number) => (rel ? v * c.W : v * c.boxH);
  let d = `M ${X(pts[0][0])} ${Y(pts[0][1])}`;
  for (let i = 1; i < pts.length; i++) {
    if (p.curve && i < pts.length) {
      const [px, py] = pts[i - 1], [qx, qy] = pts[i];
      d += ` Q ${X(px)} ${Y(qy)} ${X(qx)} ${Y(qy)}`;
    } else d += ` L ${X(pts[i][0])} ${Y(pts[i][1])}`;
  }
  const prog = c.el.enter?.preset === 'draw' || c.el.exit?.preset === 'draw' ? c.motion.progress : 1;
  const ev = evolvePath(Math.max(0.0001, prog), d);
  const sw = (s.width ?? 6) * k(c);
  const color = s.color ?? '#FFFFFF';
  const glow = s.glow ? `drop-shadow(0 0 ${(s.glow.blur ?? 12) * k(c)}px ${s.glow.color ?? color})` : undefined;
  const id = `arrow${++gid}`;
  const last = pts[pts.length - 1];
  return (
    <svg style={{position: 'absolute', left: 0, top: 0, overflow: 'visible', filter: glow}} width={rel ? 1 : c.boxW} height={rel ? 1 : c.boxH}>
      {p.arrow ? (
        <defs><marker id={id} viewBox="0 0 10 10" refX="7" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
          <path d="M 0 0 L 10 5 L 0 10 z" fill={color} /></marker></defs>) : null}
      <path d={d} fill="none" stroke={color} strokeWidth={sw} strokeLinecap={s.cap ?? 'round'} strokeLinejoin="round"
        strokeDasharray={ev.strokeDasharray} strokeDashoffset={ev.strokeDashoffset}
        markerEnd={p.arrow && prog > 0.98 ? `url(#${id})` : undefined} />
      {p.dot_end && prog > 0.98 ? <circle cx={X(last[0])} cy={Y(last[1])} r={sw * 1.4} fill={color} /> : null}
    </svg>
  );
};

// ------------------------------------------------------------------ arc (circular progress, neon arc)
const polar = (cx: number, cy: number, r: number, deg: number) => {
  const a = ((deg - 90) * Math.PI) / 180;
  return [cx + r * Math.cos(a), cy + r * Math.sin(a)];
};
const arcPath = (cx: number, cy: number, r: number, a0: number, a1: number) => {
  const [x0, y0] = polar(cx, cy, r, a0), [x1, y1] = polar(cx, cy, r, a1);
  return `M ${x0} ${y0} A ${r} ${r} 0 ${Math.abs(a1 - a0) > 180 ? 1 : 0} ${a1 > a0 ? 1 : 0} ${x1} ${y1}`;
};

export const ArcEl: React.FC<{c: ElCtx}> = ({c}) => {
  const p = c.el.props, s = c.el.style;
  const r = (p.radius ?? 0.32) * c.W, th = (p.thickness ?? 14) * k(c);
  const size = 2 * (r + th * 3);
  const cx = size / 2, cy = size / 2;
  const a0 = p.start ?? -110, sweep = p.sweep ?? 220;
  const [pf, pt] = p.progress ?? [0, 0.8];
  const prog = lerp(pf, pt, valueProgress(c)) * (c.el.enter?.preset === 'draw' ? c.motion.progress : 1);
  const a1 = a0 + sweep * Math.max(0.0005, prog);
  const color = s.color ?? '#FF4FD8';
  const id = `arcg${++gid}`;
  const glow = s.glow ? `drop-shadow(0 0 ${(s.glow.blur ?? 16) * k(c)}px ${s.glow.color ?? color}) drop-shadow(0 0 ${(s.glow.blur ?? 16) * 2.2 * k(c)}px ${s.glow.color ?? color})` : undefined;
  const [kx, ky] = polar(cx, cy, r, a1);
  const grad = s.gradient ? (Array.isArray(s.gradient) ? s.gradient : s.gradient.colors) as string[] : null;
  return (
    <svg width={size} height={size} style={{position: 'absolute', left: -size / 2, top: -size / 2, overflow: 'visible', filter: glow}}>
      {grad ? <defs><linearGradient id={id} x1="0" y1="0" x2="1" y2="0">{grad.map((g, i) =>
        <stop key={i} offset={`${(i / Math.max(1, grad.length - 1)) * 100}%`} stopColor={g} />)}</linearGradient></defs> : null}
      {p.track ? <path d={arcPath(cx, cy, r, a0, a0 + sweep)} fill="none" stroke={p.track} strokeWidth={th} strokeLinecap="round" /> : null}
      <path d={arcPath(cx, cy, r, a0, a1)} fill="none" stroke={grad ? `url(#${id})` : color} strokeWidth={th} strokeLinecap="round" />
      {p.knob !== false ? <circle cx={kx} cy={ky} r={th * 1.25} fill={p.knob_color ?? '#FFFFFF'} /> : null}
    </svg>
  );
};

// ------------------------------------------------------------------ counter
const fmt = (v: number, decimals: number, sep: string) => {
  const fixed = v.toFixed(decimals);
  const [i, d] = fixed.split('.');
  return i.replace(/\B(?=(\d{3})+(?!\d))/g, sep) + (d ? `.${d}` : '');
};

export const CounterEl: React.FC<{c: ElCtx}> = ({c}) => {
  const p = c.el.props, s = c.el.style;
  const raw = lerp(p.from ?? 0, p.to ?? 0, valueProgress(c));
  // rounding: 'ceil' = a real countdown timer (shows 00:30 for the whole first second), 'floor', or none (decimals)
  const v = p.rounding === 'ceil' ? Math.ceil(raw - 1e-6) : p.rounding === 'floor' ? Math.floor(raw + 1e-6)
    : p.rounding === 'round' ? Math.round(raw) : raw;
  const body = p.format === 'mm:ss'
    ? `${String(Math.floor(Math.max(0, v) / 60)).padStart(2, '0')}:${String(Math.floor(Math.max(0, v) % 60)).padStart(2, '0')}`
    : fmt(v, p.decimals ?? 0, p.separator ?? ',');
  const txt = `${p.prefix ?? ''}${body}${p.suffix ?? ''}`;
  return (
    <div style={{fontFamily: `"${s.font ?? 'Inter'}"`, fontWeight: s.weight ?? 700, fontStyle: s.italic ? 'italic' : 'normal',
      fontSize: (s.size ?? 0.08) * c.W, letterSpacing: `${s.tracking ?? -0.02}em`, whiteSpace: 'nowrap',
      fontVariantNumeric: 'tabular-nums', lineHeight: 1, ...textPaint(s, c.W, c.t)}}>{txt}</div>
  );
};

// ------------------------------------------------------------------ bar (stat bar with value)
export const BarEl: React.FC<{c: ElCtx}> = ({c}) => {
  const p = c.el.props, s = c.el.style;
  const [a, b] = p.value ?? [0, 0.7];
  const v = lerp(a, b, valueProgress(c));
  const h = c.boxH, w = c.boxW, rad = h / 2;
  const label = p.label_format ? String(p.label_format).replace('{v}', fmt(v * (p.max_value ?? 100), p.decimals ?? 0, ',')) : null;
  return (
    <div style={{position: 'absolute', inset: 0, borderRadius: rad, background: p.track ?? 'rgba(255,255,255,0.18)', overflow: 'visible'}}>
      <div style={{position: 'absolute', left: 0, top: 0, height: h, width: Math.max(h, w * v), borderRadius: rad,
        ...boxPaint({gradient: s.gradient ?? ['#FF5FCF', '#FF9BE6'], glow: s.glow, fill: s.fill}, c.W)}} />
      {label ? <div style={{position: 'absolute', left: Math.max(h, w * v) - h * 0.4, top: h / 2, transform: 'translate(-100%,-50%)',
        fontFamily: '"Inter"', fontWeight: 700, fontSize: h * 0.62, color: s.label_color ?? '#FFFFFF', whiteSpace: 'nowrap',
        fontVariantNumeric: 'tabular-nums'}}>{label}</div> : null}
    </div>
  );
};

// ------------------------------------------------------------------ chart (bars / line)
export const ChartEl: React.FC<{c: ElCtx}> = ({c}) => {
  const p = c.el.props, s = c.el.style;
  const vals: number[] = p.values ?? [];
  const max = p.max ?? Math.max(...vals, 1);
  const w = c.boxW, h = c.boxH, n = Math.max(1, vals.length);
  const gap = w * 0.06, bw = (w - gap * (n - 1)) / n;
  const stag = p.stagger ?? 0.08;
  const prog = (i: number) => ease(p.easing ?? 'out_back')(Math.min(1, Math.max(0, (c.t - (p.delay ?? 0) - i * stag) / (p.duration ?? 0.7))));
  if ((p.kind ?? 'bar') === 'line') {
    const pts = vals.map((v, i) => [i * (w / Math.max(1, n - 1)), h - (v / max) * h]);
    const d = pts.map((q, i) => `${i ? 'L' : 'M'} ${q[0]} ${q[1]}`).join(' ');
    const ev = evolvePath(Math.max(0.0001, prog(0)), d);
    return <svg width={w} height={h} style={{position: 'absolute', overflow: 'visible'}}>
      <path d={d} fill="none" stroke={s.color ?? '#FFFFFF'} strokeWidth={(s.width ?? 6) * k(c)} strokeLinecap="round"
        strokeLinejoin="round" strokeDasharray={ev.strokeDasharray} strokeDashoffset={ev.strokeDashoffset} /></svg>;
  }
  return (
    <div style={{position: 'absolute', inset: 0}}>
      {vals.map((v, i) => {
        const bh = (v / max) * h * prog(i);
        return <div key={i} style={{position: 'absolute', left: i * (bw + gap), bottom: 0, width: bw, height: bh, borderRadius: bw * 0.18,
          backgroundImage: gradientCss(s.gradient ?? ['#B9A2FF', '#6B45D8']), boxShadow: s.glow ? `0 0 ${20 * k(c)}px ${s.glow.color}` : undefined}}>
          {p.labels?.[i] ? <div style={{position: 'absolute', bottom: -h * 0.14, width: '100%', textAlign: 'center',
            fontFamily: '"Inter"', fontWeight: 600, fontSize: bw * 0.32, color: s.label_color ?? '#FFFFFF'}}>{p.labels[i]}</div> : null}
        </div>;
      })}
    </div>
  );
};

// ------------------------------------------------------------------ icons (generic, no trademarks)
const ICONS: Record<string, string> = {
  person: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zm-7 9a7 7 0 0 1 14 0',
  users: 'M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM2.5 20a6.5 6.5 0 0 1 13 0M17 11a3 3 0 1 0-1-5.8M16.5 14.2A5.5 5.5 0 0 1 21.5 20',
  home: 'M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z',
  bed: 'M3 18V8m0 6h18v4M21 18v-5a3 3 0 0 0-3-3h-7v4M7 12a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3',
  bath: 'M3 12h18v3a5 5 0 0 1-5 5H8a5 5 0 0 1-5-5zM6 12V5a2 2 0 0 1 4 0M7 20l-1 2M17 20l1 2',
  area: 'M4 4h16v16H4zM4 9h5V4M20 15h-5v5',
  pin: 'M12 22s7-6.2 7-12a7 7 0 1 0-14 0c0 5.8 7 12 7 12zm0-9a3 3 0 1 0 0-6 3 3 0 0 0 0 6',
  heart: 'M12 20s-7-4.4-9.2-8.6A5 5 0 0 1 12 6a5 5 0 0 1 9.2 5.4C19 15.6 12 20 12 20z',
  play: 'M8 5l11 7-11 7z', arrow_right: 'M4 12h15M13 6l6 6-6 6', check: 'M4 12l5 5L20 6',
  star: 'M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z',
  chart_up: 'M3 20h18M5 16l5-5 4 3 6-7M15 7h5v5', dollar: 'M12 2v20M17 6.5C16 5 14.3 4.5 12 4.5c-3 0-5 1.4-5 3.6 0 5 10 2.6 10 7.6 0 2.2-2 3.8-5 3.8-2.5 0-4.3-.8-5.3-2.3',
  key: 'M14 10a4 4 0 1 1-1.2-2.8L21 15v3h-3v-2h-2v-2h-2', calendar: 'M4 6h16v15H4zM4 10h16M8 3v5M16 3v5',
  camera: 'M3 8h4l2-3h6l2 3h4v12H3zM12 17a4 4 0 1 0 0-8 4 4 0 0 0 0 8',
  volume: 'M4 9h4l5-4v14l-5-4H4zM16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12',
  bookmark: 'M6 3h12v18l-6-4.5L6 21z', plus: 'M12 5v14M5 12h14',
  search: 'M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM15.5 15.5L21 21',
};
export const ICON_NAMES = Object.keys(ICONS);

export const IconEl: React.FC<{c: ElCtx}> = ({c}) => {
  const s = c.el.style;
  const name = c.el.props.name ?? 'home';
  if (!ICONS[name]) throw new Error(`unknown icon '${name}'`);
  const size = (s.size ?? 0.07) * c.W;
  const d = ICONS[name];
  const prog = c.el.enter?.preset === 'draw' ? c.motion.progress : 1;
  const ev = evolvePath(Math.max(0.0001, prog), d);
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} style={{position: 'absolute', left: -size / 2, top: -size / 2, overflow: 'visible',
      filter: s.glow ? `drop-shadow(0 0 ${(s.glow.blur ?? 10) * k(c)}px ${s.glow.color ?? '#fff'})` : undefined}}>
      <path d={d} fill={s.fill ?? 'none'} stroke={s.color ?? '#FFFFFF'} strokeWidth={s.stroke_width ?? 1.8} strokeLinecap="round"
        strokeLinejoin="round" strokeDasharray={ev.strokeDasharray} strokeDashoffset={ev.strokeDashoffset} />
    </svg>
  );
};

// ------------------------------------------------------------------ fx
export const FxEl: React.FC<{c: ElCtx}> = ({c}) => {
  const frame = useCurrentFrame();
  const p = c.el.props, s = c.el.style;
  const w = c.boxW, h = c.boxH;
  switch (p.kind) {
    case 'light_sweep': {
      const f = ease(p.easing ?? 'in_out_cubic')(Math.min(1, Math.max(0, (c.t - (p.delay ?? 0)) / (p.duration ?? 0.9))));
      const band = (p.band ?? 0.18) * 100;
      const pos = -band + f * (100 + 2 * band);
      return <div style={{position: 'absolute', inset: 0, mixBlendMode: 'screen', pointerEvents: 'none',
        backgroundImage: `linear-gradient(${p.angle ?? 105}deg, transparent ${pos - band}%, ${s.color ?? 'rgba(255,255,255,0.85)'} ${pos}%, transparent ${pos + band}%)`}} />;
    }
    case 'glow': {
      const pulse = p.pulse ? 1 + 0.08 * Math.sin(c.t * Math.PI * 2 / (p.period ?? 2.4)) : 1;
      const r = (p.radius ?? 0.35) * c.W * pulse;
      return <div style={{position: 'absolute', left: -r, top: -r, width: 2 * r, height: 2 * r, borderRadius: '50%',
        backgroundImage: `radial-gradient(circle, ${s.color ?? 'rgba(255,90,220,0.55)'} 0%, transparent 70%)`, mixBlendMode: 'screen'}} />;
    }
    case 'gradient_wash': {
      const a = (p.angle ?? 160) + (p.rotate_speed ?? 0) * c.t;
      return <div style={{position: 'absolute', inset: 0, opacity: p.opacity ?? 0.35, mixBlendMode: (s.blend ?? 'soft-light') as React.CSSProperties['mixBlendMode'],
        backgroundImage: gradientCss({colors: s.colors ?? ['#8768B0', '#FF5FCF', '#A8FEFC'], angle: a})}} />;
    }
    case 'vignette':
      return <div style={{position: 'absolute', inset: 0, backgroundImage: `radial-gradient(ellipse at center, transparent ${(p.inner ?? 0.55) * 100}%, rgba(0,0,0,${p.strength ?? 0.55}) 100%)`}} />;
    case 'grain': {
      const ox = (frame * 37) % 160, oy = (frame * 61) % 160; // deterministic per frame
      return <div style={{position: 'absolute', inset: 0, opacity: p.opacity ?? 0.12, mixBlendMode: 'overlay',
        backgroundImage: "url(\"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='160' height='160'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='2' stitchTiles='stitch'/></filter><rect width='100%' height='100%' filter='url(%23n)'/></svg>\")",
        backgroundPosition: `${ox}px ${oy}px`}} />;
    }
    case 'flash': {
      const at = p.at ?? 0.1, len = p.duration ?? 0.25;
      const x = (c.t - at) / len;
      const o = x < 0 ? 0 : x < 0.25 ? x / 0.25 : Math.max(0, 1 - (x - 0.25) / 0.75);
      return <div style={{position: 'absolute', inset: 0, backgroundColor: s.color ?? '#FFFFFF', opacity: o * (p.peak ?? 0.85), mixBlendMode: 'screen'}} />;
    }
    case 'depth_blur': {
      // simulated depth of field: blur what is behind this element's box, strongest away from the focus band
      const b = (p.blur ?? 12) * k(c);
      return <div style={{position: 'absolute', left: 0, top: 0, width: w, height: h, backdropFilter: `blur(${b}px)`,
        WebkitMaskImage: `linear-gradient(${p.angle ?? 180}deg, black 0%, transparent ${(p.focus ?? 0.5) * 100 - 15}%, transparent ${(p.focus ?? 0.5) * 100 + 15}%, black 100%)`}} />;
    }
    case 'anamorphic_flare': return <AnamorphicFlare c={c} />;
    default: throw new Error(`unknown fx kind '${p.kind}'`);
  }
};

// ------------------------------------------------------------------ anamorphic flare (P4, owner ref "With Thanksgiving")
// Full-frame light: a soft horizontal band that grows outward from a hot spot, a thin core streak, a bloom and a
// starburst of tapered rays; the hot spot drifts by `drift` (W) over the element and the band breathes.
type Ray = {a: number; len: number; w: number; o: number; d: number};
const rgbaOf = (hex: string, a: number) => {
  const h = hex.replace('#', '');
  const n = (i: number) => parseInt(h.slice(i, i + 2), 16);
  return `rgba(${n(0)},${n(2)},${n(4)},${Math.max(0, Math.min(1, a)).toFixed(3)})`;
};
const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
const AnamorphicFlare: React.FC<{c: ElCtx}> = ({c}) => {
  const p = c.el.props;
  const {W, H, t, dur} = c;
  const color: string = p.color ?? '#FF3B22', core: string = p.core ?? '#FFA24A', hot: string = p.hot ?? '#FFE2B8';
  const I = p.intensity ?? 1;
  const grow = ease('out_cubic')(clamp01(t / (p.grow ?? 0.9)));
  const hx = ((p.x ?? 0.7) + (p.drift ?? 0) * clamp01(t / Math.max(0.01, dur))) * W, hy = (p.y ?? 0.24) * H;
  const bandH = (p.band_height ?? 0.05) * H;
  const breathe = 1 - 0.12 * (0.5 + 0.5 * Math.sin((2 * Math.PI * t) / (p.breathe_period ?? 1.1))) * clamp01(t / (p.grow ?? 0.9));
  const a = (p.alpha ?? 0.75) * I * breathe;
  const rx = Math.max(1, grow * Math.max(hx, W - hx) * (p.reach ?? 1.7)); // band stays strong to the far edge (ref)
  const layer = (rxx: number, ryy: number, stops: string) =>
    `radial-gradient(ellipse ${rxx.toFixed(1)}px ${ryy.toFixed(1)}px at ${hx.toFixed(1)}px ${hy.toFixed(1)}px, ${stops})`;
  const band = [
    // core streak (thin, hot)
    layer(rx * 0.75, Math.max(2, bandH * 0.08), `${rgbaOf(hot, 0.7 * I * grow)} 0%, ${rgbaOf(core, 0.45 * I)} 40%, transparent 100%`),
    // thin anamorphic streak lines (texture inside the band, reference close-up)
    ...((p.streaks ?? []) as {dy: number; h: number; rx: number; o: number}[]).map((s) =>
      `radial-gradient(ellipse ${(rx * s.rx).toFixed(1)}px ${Math.max(1.5, bandH * s.h).toFixed(1)}px at ${hx.toFixed(1)}px ${(hy + s.dy * bandH).toFixed(1)}px, ${rgbaOf(color, a * s.o)} 0%, ${rgbaOf(color, a * s.o * 0.5)} 50%, transparent 100%)`),
    // main band (red, orange at the hot spot), gaussian-like vertical falloff (no flat slab)
    layer(rx, bandH * 0.7, `${rgbaOf(core, a * 0.7)} 0%, ${rgbaOf(color, a * 0.62)} 18%, ${rgbaOf(color, a * 0.42)} 42%, ${rgbaOf(color, a * 0.18)} 68%, ${rgbaOf(color, a * 0.05)} 88%, transparent 100%`),
    // wide haze
    layer(rx * 1.1, bandH * 1.5, `${rgbaOf(color, a * 0.45)} 0%, ${rgbaOf(color, a * 0.18)} 60%, transparent 100%`),
  ].join(', ');
  const sd = p.star_delay ?? 0.35;
  const bloomK = ease('out_back')(clamp01((t - sd * 0.6) / 0.3));
  const bloomR = (p.bloom ?? 0.075) * W * bloomK;
  const rays: Ray[] = p.rays ?? [];
  const k = W / 1080;
  return (
    <div style={{position: 'absolute', inset: 0, pointerEvents: 'none'}}>
      <div style={{position: 'absolute', inset: 0, backgroundImage: band}} />
      {bloomR > 0.5 ? <div style={{position: 'absolute', left: hx - bloomR, top: hy - bloomR, width: 2 * bloomR, height: 2 * bloomR,
        borderRadius: '50%', backgroundImage: `radial-gradient(circle, ${rgbaOf(core, 0.6 * I)} 0%, ${rgbaOf(color, 0.4 * I)} 35%, ${rgbaOf(color, 0.15 * I)} 65%, transparent 100%)`}} /> : null}
      <svg width={W} height={H} style={{position: 'absolute', left: 0, top: 0, overflow: 'visible', filter: `blur(${(p.ray_blur ?? 1.2) * k}px)`}}>
        <defs>
          {rays.map((r, i) => {
            const rad = (r.a * Math.PI) / 180;
            const L = r.len * W;
            return <linearGradient key={i} id={`fl${c.el.id}_${i}`} gradientUnits="userSpaceOnUse" x1={hx} y1={hy}
              x2={hx + Math.cos(rad) * L} y2={hy - Math.sin(rad) * L}>
              <stop offset="0%" stopColor={rgbaOf(core, 0.9)} /><stop offset="25%" stopColor={rgbaOf(color, 0.95)} />
              <stop offset="100%" stopColor={rgbaOf(color, 0)} /></linearGradient>;
          })}
        </defs>
        {rays.map((r, i) => {
          const rp = ease('out_cubic')(clamp01((t - sd - r.d) / 0.32));
          if (rp <= 0) return null;
          const rad = (r.a * Math.PI) / 180;
          const L = r.len * W * rp;
          return <line key={i} x1={hx} y1={hy} x2={hx + Math.cos(rad) * L} y2={hy - Math.sin(rad) * L}
            stroke={`url(#fl${c.el.id}_${i})`} strokeWidth={r.w * k} strokeLinecap="round" opacity={r.o * I * breathe} />;
        })}
      </svg>
    </div>
  );
};
