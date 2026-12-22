import {Composition, staticFile} from 'remotion';
import {Composite, CompositeProps} from './Composite';
import {TimelineComposition} from './TimelineComposition';
import type {Timeline} from './types';
import {Showcase} from './showcase/Showcase';
import {LabProps, TextFxLab} from './TextFxLab';

// P1MTimeline : quick Studio preview of a timeline (`p1m remotion-sync`, proxies, no masks)
// P1MComposite: the Phase 2 compositor used for renders (`p1m render` with graphics); props from the engine
// Showcase-*  : effect showcase compositions (`p1m showcase` writes public/showcase/<id>.json)
export const RemotionRoot: React.FC = () => (
  <>
    <Composition
      id="P1MTimeline"
      component={TimelineComposition}
      durationInFrames={30}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={{timeline: null as Timeline | null}}
      calculateMetadata={async ({props}) => {
        const timeline: Timeline = props.timeline ?? (await fetch(staticFile('timeline.json')).then((r) => r.json()));
        const fps = timeline.output.fps;
        const total = timeline.clips.reduce((s, c) => s + (c.src_out - c.src_in), 0);
        const frames = Math.max(1, Math.round(total * fps));
        return {durationInFrames: frames, fps, width: timeline.output.width, height: timeline.output.height,
          props: {timeline}};
      }}
    />
    <Composition
      id="P1MComposite"
      component={Composite}
      durationInFrames={30}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={{timeline: null, job: null} as CompositeProps}
      calculateMetadata={async ({props}) => {
        let p = props;
        if (!p.job) p = await fetch(staticFile('jobs/latest.json')).then((r) => r.json());
        if (!p.job) throw new Error('P1MComposite needs props from the engine (p1m render)');
        return {durationInFrames: p.job.frames, fps: p.job.fps, width: p.job.width, height: p.job.height, props: p};
      }}
    />
    <Composition
      id="TextFxLab"
      component={TextFxLab}
      durationInFrames={30}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={{lab: null} as LabProps}
      calculateMetadata={async ({props}) => {
        const lab = props.lab ?? (await fetch(staticFile('textfx-lab.json')).then((r) => r.json()));
        return {durationInFrames: lab.frames, fps: lab.fps, width: lab.width, height: lab.height, props: {lab}};
      }}
    />
    <Showcase />
  </>
);
