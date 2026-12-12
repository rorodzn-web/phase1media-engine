import React from 'react';
import {interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {pickFont, useEngineFonts} from './fonts';
import type {CaptionItem, CaptionStyle, FontEntry, Timeline, WordTypo} from './types';

// HTML preview of the caption track. The final burn-in is rendered by libass (p1m/captions/ass.py); this component
// draws the SAME resolved data that `p1m remotion-sync` exports: per-word typography (`item.typo`) and the engine's
// layout (`item.layout`: fit, per-line centres). Nothing about layout or roles is re-derived here.
// libass makes `Fontsize` the font's win line height (Poppins 1.762 em, Inter 1.43, DM Serif 1.371), so
// em px = font_size * width / line_em; fonts are registered with ascent/descent overrides equal to libass's so the
// browser's line boxes (and therefore vertical centring) match.
const DEFAULT_LINE_EM = 1.4;
const BLUR_IN_S = 0.24;
const BLUR_IN_PX = 6;

const pick = pickFont;

/** Typography for timelines synced before roles existed (single style + emphasis font). */
const legacyTypo = (item: CaptionItem, st: CaptionStyle): WordTypo[] => item.words.map((w) => ({
  text: st.uppercase ? w.text.toUpperCase() : w.text, family: w.emphasis && st.emphasis_font_family ? st.emphasis_font_family : st.font_family,
  weight: st.font_weight, italic: false, color: w.color ?? (w.emphasis ? st.emphasis_color : st.primary_color), gradient: null,
  scale: w.scale ?? (w.emphasis ? st.emphasis_scale : 1), outline: true, role: w.emphasis ? 'emphasis' : null}));

const Item: React.FC<{item: CaptionItem; style: CaptionStyle; t: number; fonts?: FontEntry[]}> = ({item, style, t, fonts}) => {
  const {width, height, fps} = useVideoConfig();
  const st = {...style, ...(item.style as Partial<CaptionStyle>)};
  const typo = item.typo ?? legacyTypo(item, st);
  const n = item.words.length;
  // index of the word being spoken (highlight / reveal step) - same step boundaries as the ASS events
  let active = -1;
  for (let i = 0; i < n; i++) if (t >= (i === 0 ? item.start : item.words[i].start)) active = i;
  // word mode: libass lays each word out on its own, so use that word's layout (fit, centre), not the page's
  const wl = st.mode === 'word' ? item.word_layouts?.[Math.max(active, 0)] : undefined;
  const lay = wl ?? item.layout;
  const fit = lay?.fit ?? 1;
  const lines = wl ? [{y: wl.lines?.[0]?.y ?? wl.y, words: [Math.max(active, 0)]}]
    : item.layout?.lines ?? [{y: item.layout?.y ?? item.position?.[1] ?? st.position_y, words: item.words.map((_, i) => i)}];
  const cx = (lay?.x ?? item.position?.[0] ?? 0.5) * width;
  const ageOf = (i: number) => t - (i === 0 ? item.start : item.words[i].start);
  const lineAge = t - item.start;
  const linePop = st.animation === 'pop' && st.mode !== 'reveal'
    ? interpolate(lineAge * fps, [0, 3, 5], [0.78, 1.07, 1], {extrapolateRight: 'clamp'}) : 1;
  const lineIn = st.animation === 'blur_in' && st.mode !== 'reveal' ? Math.min(1, lineAge / BLUR_IN_S)
    : st.animation === 'fade' && st.mode !== 'reveal' ? interpolate(lineAge * fps, [0, 3], [0, 1], {extrapolateRight: 'clamp'}) : 1;
  const outlinePx = st.outline_width * width;
  const shadowPx = st.shadow * width;
  const wordIdx = st.mode === 'word' ? [Math.max(active, 0)] : null;

  return (
    <>
      {lines.map((ln, li) => (
        <div key={li} style={{position: 'absolute', left: cx, top: ln.y * height, whiteSpace: 'nowrap', lineHeight: 'normal',
          transform: `translate(-50%,-50%) scale(${linePop})`, opacity: lineIn,
          filter: st.animation === 'blur_in' && st.mode !== 'reveal' ? `blur(${(1 - lineIn) * BLUR_IN_PX}px)` : undefined}}>
          {ln.words.filter((i) => !wordIdx || wordIdx.includes(i)).map((i, k, shown) => {
            const ty = typo[i];
            const f = pick(fonts, ty.family, ty.weight, ty.italic);
            const lineEm = f?.line_em ?? DEFAULT_LINE_EM;
            const isActive = (st.mode === 'highlight' || st.mode === 'word') && i === active;
            const em = (st.font_size * width / lineEm) * fit * ty.scale * (isActive ? 1.06 : 1);
            const visible = st.mode !== 'reveal' || i <= active;
            const appear = st.mode === 'reveal' ? Math.min(1, Math.max(0, ageOf(i)) / (st.animation === 'none' ? 1e-9 : st.animation === 'blur_in' ? BLUR_IN_S : 0.12)) : 1;
            const color = isActive && ty.role === null && !ty.gradient ? st.highlight_color : ty.color;
            const css: React.CSSProperties = {fontFamily: ty.family, fontWeight: ty.weight, fontStyle: ty.italic ? 'italic' : 'normal',
              fontSize: em, visibility: visible ? 'visible' : 'hidden', opacity: appear,
              filter: st.mode === 'reveal' && st.animation === 'blur_in' && appear < 1 ? `blur(${(1 - appear) * BLUR_IN_PX}px)` : undefined};
            if (ty.gradient) {
              // same span as libass's band clips: from ~0.74 em above the baseline to 0.04 em below it
              const asc = f?.ascent_em ?? lineEm * 0.78;
              const p0 = ((asc - 0.74) / lineEm) * 100, p1 = ((asc + 0.04) / lineEm) * 100;
              const stops = ty.gradient.map((c, j) => `${c} ${p0 + ((p1 - p0) * j) / (ty.gradient!.length - 1)}%`).join(', ');
              Object.assign(css, {backgroundImage: `linear-gradient(to bottom, ${stops})`, WebkitBackgroundClip: 'text',
                backgroundClip: 'text', color: 'transparent',
                filter: [css.filter, shadowPx ? `drop-shadow(${shadowPx}px ${shadowPx}px 0 rgba(0,0,0,.55))` : ''].filter(Boolean).join(' ') || undefined});
            } else {
              Object.assign(css, {color, textShadow: shadowPx ? `${shadowPx}px ${shadowPx}px 0 rgba(0,0,0,.55)` : 'none',
                WebkitTextStroke: ty.outline && outlinePx ? `${outlinePx}px ${st.outline_color}` : undefined, paintOrder: 'stroke fill'});
            }
            // the space after a word is drawn in that word's font and size, as libass does ("word " + next span)
            return <span key={i} style={css}>{ty.text}{k < shown.length - 1 ? ' ' : ''}</span>;
          })}
        </div>
      ))}
    </>
  );
};

/** Caption offset at a frame from the engine's follow track ([[frame, dx, dy], ...] sorted by frame). */
const followAt = (follow: number[][] | undefined, frame: number): [number, number] => {
  if (!follow || !follow.length) return [0, 0];
  let lo = 0, hi = follow.length - 1;
  if (frame <= follow[0][0]) return [follow[0][1], follow[0][2]];
  if (frame >= follow[hi][0]) return [follow[hi][1], follow[hi][2]];
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (follow[mid][0] <= frame) lo = mid; else hi = mid; }
  const a = follow[lo], b = follow[hi], f = (frame - a[0]) / Math.max(1, b[0] - a[0]);
  return [a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f];
};

// `follow` (captions.style.follow): the engine resolves the presenter's nose on screen per frame (through the same
// camera transform as the plate) and exports the caption offsets as job.tracks.__captions__.
export const Captions: React.FC<{tl: Timeline; follow?: number[][]}> = ({tl, follow}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  useEngineFonts(tl.fonts);
  const t = frame / fps;
  const item = tl.captions.items.find((i) => i.burn_in !== false && t >= i.start && t < i.end);
  if (!item) return null;
  const [dx, dy] = followAt(follow, frame);
  const body = <Item item={item} style={tl.captions.style} t={t} fonts={tl.fonts} />;
  return dx || dy
    ? <div style={{position: 'absolute', inset: 0, transform: `translate(${dx * width}px, ${dy * height}px)`}}>{body}</div>
    : body;
};
