import React from 'react';
import {AbsoluteFill, Audio, OffthreadVideo, Sequence, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {affine, cameraAt} from './camera';
import {Captions} from './Captions';
import type {Timeline} from './types';

const db = (g: number) => Math.pow(10, g / 20);
const media = (p: string) => (/^(https?:|\/|[A-Za-z]:)/.test(p) ? p : staticFile(p));

const ClipLayer: React.FC<{tl: Timeline; index: number; startFrame: number}> = ({tl, index, startFrame}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const clip = tl.clips[index];
  const src = tl.sources[clip.source];
  const sw = src.width ?? 1920, sh = src.height ?? 1080;
  const t = (startFrame + frame) / fps; // timeline time
  const {zoom, anchor} = cameraAt(tl, t);
  const [k, tx, ty] = affine(sw, sh, width, height, clip.reframe.focus, zoom, anchor, clip.reframe.mode);
  return (
    <AbsoluteFill style={{overflow: 'hidden', backgroundColor: tl.output.background}}>
      <div style={{position: 'absolute', width: sw, height: sh, transformOrigin: '0 0',
        transform: `matrix(${k},0,0,${k},${tx},${ty})`}}>
        <OffthreadVideo src={media(src.proxy ?? src.path)} startFrom={Math.round(clip.src_in * fps)}
          style={{width: sw, height: sh}} />
      </div>
    </AbsoluteFill>
  );
};

export const TimelineComposition: React.FC<{timeline: Timeline | null}> = ({timeline}) => {
  const {fps} = useVideoConfig();
  if (!timeline) return null;
  let t = 0;
  const clips = timeline.clips.map((c, i) => {
    const from = Math.round(t * fps);
    t += c.src_out - c.src_in;
    const to = Math.round(t * fps);
    return (
      <Sequence key={c.id} from={from} durationInFrames={to - from} name={`clip ${c.id}`}>
        <ClipLayer tl={timeline} index={i} startFrame={from} />
      </Sequence>
    );
  });
  return (
    <AbsoluteFill style={{backgroundColor: timeline.output.background}}>
      {clips}
      {/* graphics_under / subject layers arrive in Phase 2 (masking) */}
      {timeline.captions.enabled ? <Captions tl={timeline} /> : null}
      {timeline.audio.music.map((m) => (
        <Sequence key={m.id} from={Math.round(m.start * fps)}
          durationInFrames={m.duration ? Math.round(m.duration * fps) : undefined}>
          <Audio src={media(m.path)} startFrom={Math.round(m.src_in * fps)} volume={db(m.gain_db)} />
        </Sequence>
      ))}
      {timeline.audio.sfx.map((s) => (
        <Sequence key={s.id} from={Math.round(s.at * fps)}>
          <Audio src={media(s.path)} volume={db(s.gain_db)} />
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};
