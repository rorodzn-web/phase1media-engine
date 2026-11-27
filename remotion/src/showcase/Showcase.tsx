// Creative Effects Showcase: one Studio composition per effect + the combined reel. Each composition is the same
// compositor (P1MComposite) fed by `p1m showcase`, which writes public/showcase/<id>.json (timeline + prepared job).
import React from 'react';
import {Composition, staticFile} from 'remotion';
import {Composite, CompositeProps} from '../Composite';

export const SHOWCASE_IDS = [
  'SC01-editorial-typography', 'SC02-text-behind-subject', 'SC03-gradient-typography', 'SC04-neon-arc',
  'SC05-follower-counter', 'SC06-floating-cards', 'SC07-perspective-parallax', 'SC08-tracked-property-info',
  'SC09-kinetic-typography', 'SC10-sound-synced-graphics', 'SC11-neon-pills', 'SC12-glass-notification',
  'SC13-hologram-ghost', 'SC14-countdown-screen', 'SC00-reel',
];

export const Showcase: React.FC = () => (
  <>
    {SHOWCASE_IDS.map((id) => (
      <Composition
        key={id}
        id={id}
        component={Composite}
        durationInFrames={30}
        fps={30}
        width={1080}
        height={1920}
        defaultProps={{timeline: null, job: null} as CompositeProps}
        calculateMetadata={async () => {
          const p: CompositeProps = await fetch(staticFile(`showcase/${id}.json`)).then((r) => {
            if (!r.ok) throw new Error(`run \`p1m showcase\` first (missing public/showcase/${id}.json)`);
            return r.json();
          });
          return {durationInFrames: p.job!.frames, fps: p.job!.fps, width: p.job!.width, height: p.job!.height, props: p};
        }}
      />
    ))}
  </>
);
