// Media cards: image or video (owner-supplied footage only), rounded container, border, soft shadow, glow.
// props: src (engine-provided, relative to public/), kind 'image'|'video', start_from (source seconds),
//        fit 'cover'|'contain', position (CSS object-position, e.g. '50% 100%'), radius (px @1080), playback_rate,
//        mosaic {in, out, cols, seed}: pixel-block build (blocks appear in a seeded random order while a pixelation
//          filter resolves from coarse to sharp over `in` s) and the reverse disintegration over the last `out` s
// style: stroke, shadow, glow, glass, sheen,
//        scanlines {period (fraction of frame H), duty (visible part of a full row), line_duty (thin rows that
//          survive the fade), fade_bottom (fraction of the box fading to lines only)}
import React from 'react';
import {Img, OffthreadVideo, Sequence, random, staticFile, useVideoConfig} from 'remotion';
import type {ElCtx} from './ElementView';
import {boxPaint} from './style';

const clamp01 = (v: number) => Math.min(1, Math.max(0, v));

/** Visible-cell clip path + pixel block size for the mosaic build at local time t (null = fully built). */
export const mosaicState = (m: Record<string, any>, t: number, dur: number, w: number, h: number, id: string) => {
  const tin = m.in ?? 0.33, tout = m.out ?? 0.33;
  const pin = tin > 0 ? clamp01(t / tin) : 1;
  const pout = tout > 0 ? clamp01((dur - t) / tout) : 1;
  const building = pin <= pout;
  const ph = Math.min(pin, pout); // 0 = nothing, 1 = fully resolved
  if (ph >= 1) return null;
  const cols = Math.max(2, Math.round(m.cols ?? 12));
  const rows = Math.max(2, Math.round((cols * h) / Math.max(1, w)));
  const cw = w / cols, ch = h / rows;
  const seed = `${m.seed ?? id}-${building ? 'in' : 'out'}`;
  const rects: string[] = [];
  for (let r = 0; r < rows; r++) {
    for (let k = 0; k < cols; k++) {
      // a cell is visible once the phase passes its threshold (thresholds spread over the first 75 %)
      if (ph >= random(`${seed}-${r}-${k}`) * 0.75 + 0.001) {
        rects.push(`M${(k * cw).toFixed(1)} ${(r * ch).toFixed(1)}h${cw.toFixed(1)}v${ch.toFixed(1)}h${(-cw).toFixed(1)}z`);
      }
    }
  }
  const block = Math.round(Math.min(cw, ch) * 0.55 * Math.pow(1 - ph, 0.8));
  return {clip: rects.length ? `path('${rects.join(' ')}')` : 'inset(50% 50% 50% 50%)', block};
};

const scanMask = (sl: Record<string, any>, H: number): React.CSSProperties => {
  const per = Math.max(2, (sl.period ?? 0.0047) * H);
  const duty = sl.duty ?? 0.62, ld = sl.line_duty ?? 0.3, fade = sl.fade_bottom ?? 0.15;
  const rows = (d: number) =>
    `repeating-linear-gradient(to bottom, #000 0px, #000 ${(per * d).toFixed(2)}px, transparent ${(per * d).toFixed(2)}px, transparent ${per.toFixed(2)}px)`;
  const fadeG = `linear-gradient(to bottom, #000 ${((1 - fade) * 100).toFixed(1)}%, transparent 100%)`;
  // thin lines  ∪  (full rows ∩ vertical fade): the bottom fades to lines only
  const images = [rows(ld), rows(duty), fadeG].join(', ');
  return {maskImage: images, WebkitMaskImage: images, maskComposite: 'add, intersect, add',
    WebkitMaskComposite: 'source-over, source-in, source-over', maskRepeat: 'no-repeat', WebkitMaskRepeat: 'no-repeat',
    maskSize: '100% 100%', WebkitMaskSize: '100% 100%'} as React.CSSProperties;
};

export const MediaEl: React.FC<{c: ElCtx}> = ({c}) => {
  const {fps} = useVideoConfig();
  const p = c.el.props, s = c.el.style;
  if (!p.src) throw new Error(`media element ${c.el.id} has no src`);
  const k = c.W / 1080;
  const src = /^(https?:|data:)/.test(p.src) ? p.src : staticFile(p.src);
  const fit = (p.fit ?? 'cover') as React.CSSProperties['objectFit'];
  const media = (p.kind ?? 'image') === 'video'
    ? (
      <Sequence from={Math.round(c.absStart * fps)} layout="none">
        <OffthreadVideo src={src} muted startFrom={Math.round((p.start_from ?? 0) * fps)} playbackRate={p.playback_rate ?? 1}
          style={{width: '100%', height: '100%', objectFit: fit, objectPosition: p.position}} />
      </Sequence>)
    : <Img src={src} style={{width: '100%', height: '100%', objectFit: fit, objectPosition: p.position}} />;
  const ms = p.mosaic ? mosaicState(p.mosaic, c.t, c.dur, c.boxW, c.boxH, c.el.id) : null;
  const fid = `pix-${c.el.id.replace(/[^a-zA-Z0-9_-]/g, '_')}`;
  const pixel = ms && ms.block >= 3 ? ms.block : 0;
  const inner = (
    <div style={{position: 'absolute', inset: 0, borderRadius: (p.radius ?? 36) * k, overflow: 'hidden',
      ...boxPaint({shadow: s.shadow ?? {y: 24, blur: 60, color: 'rgba(0,0,0,0.45)'}, stroke: s.stroke,
        glow: s.glow, glass: s.glass}, c.W)}}>
      {media}
      {s.sheen ? <div style={{position: 'absolute', inset: 0, backgroundImage:
        'linear-gradient(135deg, rgba(255,255,255,0.22) 0%, rgba(255,255,255,0) 40%)'}} /> : null}
    </div>
  );
  if (!ms && !s.scanlines) return inner;
  return (
    <div style={{position: 'absolute', inset: 0, clipPath: ms?.clip, filter: pixel ? `url(#${fid})` : undefined}}>
      {pixel ? (
        <svg width={0} height={0} style={{position: 'absolute'}}>
          <defs>
            <filter id={fid} x="0" y="0" width="100%" height="100%" colorInterpolationFilters="sRGB">
              <feFlood x={pixel / 2} y={pixel / 2} width={1} height={1} />
              <feComposite width={pixel} height={pixel} />
              <feTile result="grid" />
              <feComposite in="SourceGraphic" in2="grid" operator="in" />
              <feMorphology operator="dilate" radius={pixel / 2} />
            </filter>
          </defs>
        </svg>) : null}
      <div style={{position: 'absolute', inset: 0, ...(s.scanlines ? scanMask(s.scanlines, c.H) : {})}}>{inner}</div>
    </div>
  );
};
