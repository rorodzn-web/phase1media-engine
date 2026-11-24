import {Composition, staticFile} from 'remotion';
import {TimelineComposition} from './TimelineComposition';
import type {Timeline} from './types';

// `p1m remotion-sync <project>` writes public/timeline.json and links proxies/audio into public/media/.
export const RemotionRoot: React.FC = () => (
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
);
