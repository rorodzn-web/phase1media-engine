// Media cards: image or video (owner-supplied footage only), rounded container, border, soft shadow, glow.
// props: src (engine-provided, relative to public/), kind 'image'|'video', start_from (source seconds),
//        fit 'cover'|'contain', radius (px @1080), playback_rate; style: stroke, shadow, glow, glass
import React from 'react';
import {Img, OffthreadVideo, Sequence, staticFile, useVideoConfig} from 'remotion';
import type {ElCtx} from './ElementView';
import {boxPaint} from './style';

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
          style={{width: '100%', height: '100%', objectFit: fit}} />
      </Sequence>)
    : <Img src={src} style={{width: '100%', height: '100%', objectFit: fit}} />;
  return (
    <div style={{position: 'absolute', inset: 0, borderRadius: (p.radius ?? 36) * k, overflow: 'hidden',
      ...boxPaint({shadow: s.shadow ?? {y: 24, blur: 60, color: 'rgba(0,0,0,0.45)'}, stroke: s.stroke, glow: s.glow, glass: s.glass}, c.W)}}>
      {media}
      {s.sheen ? <div style={{position: 'absolute', inset: 0, backgroundImage:
        'linear-gradient(135deg, rgba(255,255,255,0.22) 0%, rgba(255,255,255,0) 40%)'}} /> : null}
    </div>
  );
};
