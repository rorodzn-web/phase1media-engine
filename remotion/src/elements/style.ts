// Paint helpers shared by text and shapes: solid / gradient fills, textures, strokes, glows, soft shadows, glass.
import type React from 'react';

export type Grad = {colors: string[]; angle?: number; stops?: number[]; kind?: 'linear' | 'radial'} | string[];

export const gradientCss = (g: Grad | undefined | null): string | undefined => {
  if (!g) return undefined;
  const o = Array.isArray(g) ? {colors: g} : g;
  const stops = o.colors.map((c, i) => `${c}${o.stops ? ` ${o.stops[i] * 100}%` : ''}`).join(', ');
  return o.kind === 'radial' ? `radial-gradient(circle, ${stops})` : `linear-gradient(${o.angle ?? 180}deg, ${stops})`;
};

const NOISE = "url(\"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='160' height='160'>" +
  "<filter id='n'><feTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2' stitchTiles='stitch'/>" +
  "<feColorMatrix values='0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 0.35 0'/></filter>" +
  "<rect width='100%' height='100%' filter='url(%23n)'/></svg>\")";

/** Texture layers (top-most first) for background-clip:text fills. t = element-local seconds (for animated ones). */
export const textureLayers = (texture: string | undefined, t: number): {images: string[]; sizes: string[]; positions: string[]} => {
  switch (texture) {
    case 'shine': {
      const p = ((t * 0.45) % 1.6) * 100 - 30; // highlight band sweeping across every ~3.5 s
      return {images: ['linear-gradient(110deg, transparent 42%, rgba(255,255,255,0.75) 50%, transparent 58%)'],
        sizes: ['250% 100%'], positions: [`${100 - p}% 0`]};
    }
    case 'noise': return {images: [NOISE], sizes: ['160px 160px'], positions: ['0 0']};
    case 'foil': {
      const a = 100 + 40 * Math.sin(t * 1.2);
      return {images: [`linear-gradient(${a}deg, rgba(255,120,200,0.35), rgba(120,220,255,0.35), rgba(255,240,150,0.35))`],
        sizes: ['100% 100%'], positions: ['0 0']};
    }
    default: return {images: [], sizes: [], positions: []};
  }
};

export const METAL: Grad = {colors: ['#FFFFFF', '#C9C9CF', '#8E8E96', '#E7E7EC', '#9A9AA2'], angle: 180,
  stops: [0, 0.35, 0.5, 0.62, 1]};

/** CSS for a text run's paint. `W` = frame width (px) for scaling strokes/glows designed at 1080 px. */
export const textPaint = (s: Record<string, any>, W: number, t: number): React.CSSProperties => {
  const k = W / 1080;
  const css: React.CSSProperties = {};
  const grad = s.gradient ?? (s.texture === 'metal' ? METAL : undefined);
  const tex = textureLayers(s.texture, t);
  const filters: string[] = [];
  if (grad || tex.images.length) {
    const g = gradientCss(grad) ?? `linear-gradient(${s.color ?? '#FFFFFF'}, ${s.color ?? '#FFFFFF'})`;
    css.backgroundImage = [...tex.images, g].join(', ');
    css.backgroundSize = [...tex.sizes, '100% 100%'].join(', ');
    css.backgroundPosition = [...tex.positions, '0 0'].join(', ');
    css.WebkitBackgroundClip = 'text';
    css.backgroundClip = 'text';
    css.color = 'transparent';
    // text-shadow would paint over a clipped background: use drop-shadow filters instead
    if (s.glow) filters.push(`drop-shadow(0 0 ${(s.glow.blur ?? 18) * k}px ${s.glow.color ?? '#FFFFFF'})`);
    if (s.shadow) filters.push(`drop-shadow(${(s.shadow.x ?? 0) * k}px ${(s.shadow.y ?? 4) * k}px ${(s.shadow.blur ?? 12) * k}px ${s.shadow.color ?? 'rgba(0,0,0,0.45)'})`);
  } else {
    css.color = s.color ?? '#FFFFFF';
    const shadows: string[] = [];
    if (s.glow) {
      const b = (s.glow.blur ?? 18) * k;
      shadows.push(`0 0 ${b}px ${s.glow.color ?? '#FFFFFF'}`, `0 0 ${b * 2.2}px ${s.glow.color ?? '#FFFFFF'}`);
    }
    if (s.shadow) shadows.push(`${(s.shadow.x ?? 0) * k}px ${(s.shadow.y ?? 4) * k}px ${(s.shadow.blur ?? 12) * k}px ${s.shadow.color ?? 'rgba(0,0,0,0.45)'}`);
    if (shadows.length) css.textShadow = shadows.join(', ');
  }
  if (s.stroke) {
    css.WebkitTextStroke = `${(s.stroke.width ?? 2) * k}px ${s.stroke.color ?? '#000'}`;
    css.paintOrder = 'stroke fill';
  }
  if (filters.length) css.filter = filters.join(' ');
  return css;
};

/** Box paint for shapes / cards: fill, gradient, border, soft shadow, glow, glass (backdrop blur). */
export const boxPaint = (s: Record<string, any>, W: number): React.CSSProperties => {
  const k = W / 1080;
  const css: React.CSSProperties = {};
  const g = gradientCss(s.gradient);
  if (g) css.backgroundImage = g;
  if (s.fill) css.backgroundColor = s.fill;
  if (s.stroke) css.border = `${(s.stroke.width ?? 2) * k}px solid ${s.stroke.color ?? '#FFFFFF'}`;
  const shadows: string[] = [];
  if (s.shadow) shadows.push(`${(s.shadow.x ?? 0) * k}px ${(s.shadow.y ?? 18) * k}px ${(s.shadow.blur ?? 48) * k}px ${s.shadow.color ?? 'rgba(0,0,0,0.35)'}`);
  if (s.glow) shadows.push(`0 0 ${(s.glow.blur ?? 30) * k}px ${s.glow.color ?? '#FFFFFF'}`, `0 0 ${(s.glow.blur ?? 30) * 2 * k}px ${s.glow.color ?? '#FFFFFF'}`);
  if (s.inner_glow) shadows.push(`inset 0 0 ${(s.inner_glow.blur ?? 20) * k}px ${s.inner_glow.color ?? 'rgba(255,255,255,0.4)'}`);
  if (shadows.length) css.boxShadow = shadows.join(', ');
  if (s.glass) {
    const gl = s.glass === true ? {} : s.glass;
    css.backdropFilter = `blur(${(gl.blur ?? 24) * k}px) saturate(${gl.saturate ?? 1.4})`;
    css.backgroundColor = css.backgroundColor ?? (gl.tint ?? 'rgba(255,255,255,0.14)');
    css.border = css.border ?? `${1.5 * k}px solid rgba(255,255,255,0.35)`;
  }
  return css;
};
