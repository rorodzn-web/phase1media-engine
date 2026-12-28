// P1MComposite: the Phase 2 compositor. Layer stack (bottom -> top):
//   plate (engine-rendered footage) -> background -> behind_subject -> subject (engine RGBA matte frames)
//   -> foreground -> captions -> overlay
// Everything is a pure function of the frame number (deterministic preview == final render).
import React from 'react';
import {AbsoluteFill, Img, OffthreadVideo, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {Captions} from './Captions';
import {CompCtx, ElementView} from './elements/ElementView';
import {useEngineFonts} from './fonts';
import type {ElementT, Job, Timeline} from './types';

export type CompositeProps = {timeline: Timeline | null; job: Job | null};

const inRanges = (f: number, r: [number, number][]) => r.some(([a, b]) => f >= a && f <= b);
const pad6 = (n: number) => String(n).padStart(6, '0');

const Layer: React.FC<{els: ElementT[]}> = ({els}) => {
  const {width, height} = useVideoConfig();
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      {[...els].sort((a, b) => a.z - b.z).map((e) => <ElementView key={e.id} el={e} base={0} boxW={width} boxH={height} />)}
    </AbsoluteFill>
  );
};

export const Composite: React.FC<CompositeProps> = ({timeline, job}) => {
  const frame = useCurrentFrame();
  const ready = useEngineFonts(job?.fonts ?? timeline?.fonts);
  if (!timeline || !job || !ready) return null;
  const g = timeline.graphics ?? [];
  const by = (l: ElementT['layer']) => g.filter((e) => e.layer === l);
  const subject = inRanges(frame, job.subjectFrames);
  return (
    <CompCtx.Provider value={{job, mediaBase: `jobs/${job.id}`}}>
      <AbsoluteFill style={{backgroundColor: timeline.output.background}}>
        <OffthreadVideo src={staticFile(job.plate)} muted style={{width: '100%', height: '100%'}} />
        <Layer els={by('background')} />
        <Layer els={by('behind_subject')} />
        {subject ? <Img src={staticFile(`${job.subjectDir}/${pad6(frame)}.png`)}
          style={{position: 'absolute', inset: 0, width: '100%', height: '100%'}} /> : null}
        <Layer els={by('foreground')} />
        {timeline.captions.enabled ? <Captions tl={{...timeline, fonts: job.fonts}} follow={job.tracks?.['__captions__'] as number[][] | undefined} /> : null}
        <Layer els={by('overlay')} />
      </AbsoluteFill>
    </CompCtx.Provider>
  );
};
