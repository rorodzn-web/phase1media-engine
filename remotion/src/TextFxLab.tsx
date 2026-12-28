// Test card for the text animation library (props.textfx): every element of public/textfx-lab.json on a flat
// background, fonts loaded like the compositor. Written by `p1m textfx-lab`; also renders the HQ preview loops.
import React from 'react';
import {AbsoluteFill, Img, staticFile} from 'remotion';
import {useEngineFonts} from './fonts';
import {CompCtx} from './elements/ElementView';
import {ElementView} from './elements/ElementView';
import type {ElementT, FontEntry} from './types';

export type LabProps = {lab: {fonts: FontEntry[]; width: number; height: number; fps: number; frames: number;
  background: string; image?: string; graphics: ElementT[]} | null};

export const TextFxLab: React.FC<LabProps> = ({lab}) => {
  const ready = useEngineFonts(lab?.fonts);
  if (!lab || !ready) return null;
  return (
    <CompCtx.Provider value={{job: null, mediaBase: ''}}>
      <AbsoluteFill style={{background: lab.background}}>
        {lab.image ? <Img src={staticFile(lab.image)} style={{position: 'absolute', width: '100%', height: '100%'}} /> : null}
        {lab.graphics.map((g) => <ElementView key={g.id} el={g} base={0} boxW={lab.width} boxH={lab.height} />)}
      </AbsoluteFill>
    </CompCtx.Provider>
  );
};
