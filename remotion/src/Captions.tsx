import React, {useEffect, useState} from 'react';
import {cancelRender, continueRender, delayRender, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {loadFont} from '@remotion/fonts';
import type {CaptionItem, CaptionStyle, FontEntry, Timeline} from './types';

// HTML preview of the caption track. The final burn-in is rendered by libass from the same data
// (p1m/captions/ass.py). libass makes `Fontsize` the font's line height ((OS/2 winAscent + winDescent) / upm,
// e.g. Poppins 1.762, Anton 1.733), not the CSS em: so em px = font_size * width / line_em(family).
const DEFAULT_LINE_EM = 1.4;

const lineEm = (fonts: FontEntry[] | undefined, family: string, weight: number) => {
  const c = (fonts ?? []).filter((f) => f.family.toLowerCase() === family.toLowerCase());
  if (!c.length) return DEFAULT_LINE_EM;
  return c.reduce((a, b) => (Math.abs(b.weight - weight) < Math.abs(a.weight - weight) ? b : a)).line_em;
};

/** Register the engine's font library (public/fonts, written by `p1m remotion-sync`) before the first frame. */
export const useEngineFonts = (fonts: FontEntry[] | undefined) => {
  const [handle] = useState(() => delayRender('Loading caption fonts'));
  useEffect(() => {
    Promise.all((fonts ?? []).map((f) => loadFont({family: f.family, url: staticFile(f.file), weight: String(f.weight)})))
      .then(() => continueRender(handle))
      .catch((err) => cancelRender(err));
  }, [fonts, handle]);
};

const Item: React.FC<{item: CaptionItem; style: CaptionStyle; t: number; fonts?: FontEntry[]}> = ({item, style, t, fonts}) => {
  const {width, height, fps} = useVideoConfig();
  const st = {...style, ...(item.style as Partial<CaptionStyle>)};
  const fit = item.layout?.fit ?? 1;
  const linePx = st.font_size * width; // libass Fontsize
  const fontPx = linePx / lineEm(fonts, st.font_family, st.font_weight);
  const emphFamily = st.emphasis_font_family ?? st.font_family;
  const emphPx = linePx / lineEm(fonts, emphFamily, st.font_weight);
  const age = (t - item.start) * fps;
  const pop = st.animation === 'pop' ? interpolate(age, [0, 3, 5], [0.78, 1.07, 1], {extrapolateRight: 'clamp'}) : 1;
  const opacity = st.animation === 'fade' ? interpolate(age, [0, 3], [0, 1], {extrapolateRight: 'clamp'}) : 1;
  const active = item.words.findIndex((w, i) => t >= w.start && (i === item.words.length - 1 || t < item.words[i + 1].start));
  const words = st.mode === 'word' ? item.words.filter((_, i) => i === Math.max(active, 0)) : item.words;
  const [cx, cy] = item.layout ? [item.layout.x, item.layout.y] : item.position ?? [0.5, st.position_y];
  return (
    <div style={{position: 'absolute', left: cx * width, top: cy * height, transform: `translate(-50%,-50%) scale(${pop})`,
      opacity, whiteSpace: 'nowrap', fontFamily: st.font_family, fontWeight: st.font_weight, fontSize: fontPx * fit,
      textTransform: st.uppercase ? 'uppercase' : 'none', WebkitTextStroke: `${st.outline_width * width}px ${st.outline_color}`,
      paintOrder: 'stroke fill', textShadow: st.shadow ? `0 ${st.shadow * width}px ${st.shadow * width}px rgba(0,0,0,.55)` : 'none',
      background: st.background ? st.background.color : undefined, padding: st.background ? st.background.padding : 0}}>
      {words.map((w, i) => {
        const idx = st.mode === 'word' ? active : i;
        const isActive = st.mode !== 'phrase' && idx === active;
        const sung = st.mode === 'karaoke' && t >= w.start;
        const color = w.emphasis ? (w.color ?? st.emphasis_color) : isActive || sung ? st.highlight_color : (w.color ?? st.primary_color);
        const scale = (w.scale ?? (w.emphasis ? st.emphasis_scale : 1)) * (isActive ? 1.06 : 1);
        const emph = w.emphasis && st.emphasis_font_family;
        // scale via font-size (like libass \fscx/\fscy, which reflows the line) rather than a CSS transform
        return (
          <React.Fragment key={i}>
            {i > 0 ? ' ' : null}
            <span style={{color, fontFamily: emph ? st.emphasis_font_family! : undefined,
              fontSize: (emph ? emphPx : fontPx) * fit * scale}}>{w.text}</span>
          </React.Fragment>
        );
      })}
    </div>
  );
};

export const Captions: React.FC<{tl: Timeline}> = ({tl}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  useEngineFonts(tl.fonts);
  const t = frame / fps;
  const item = tl.captions.items.find((i) => t >= i.start && t < i.end);
  return item ? <Item item={item} style={tl.captions.style} t={t} fonts={tl.fonts} /> : null;
};
