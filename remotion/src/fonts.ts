// Font library loader shared by every composition. Loads each face from public/fonts (exported by the engine) and
// VERIFIES it before the first frame renders: a font that fails to load cancels the render instead of silently
// falling back to a system font (spec: fonts fully loaded and correctly rendered before export).
import {useEffect, useState} from 'react';
import {cancelRender, continueRender, delayRender, staticFile} from 'remotion';
import {loadFont} from '@remotion/fonts';
import type {FontEntry} from './types';

const loaded = new Map<string, Promise<void>>();

const loadOne = (f: FontEntry): Promise<void> => {
  const key = f.file;
  const hit = loaded.get(key);
  if (hit) return hit;
  const weight = f.weight_range ? `${f.weight_range[0]} ${f.weight_range[1]}` : String(f.weight);
  const p = loadFont({family: f.family, url: staticFile(f.file), weight, style: f.italic ? 'italic' : 'normal',
    ...(f.ascent_em ? {ascentOverride: `${f.ascent_em * 100}%`, descentOverride: `${(f.descent_em ?? 0) * 100}%`,
      lineGapOverride: '0%'} : {})}).then(() => {
    const w = f.weight_range ? Math.round((f.weight_range[0] + f.weight_range[1]) / 2) : f.weight;
    const spec = `${f.italic ? 'italic ' : ''}${w} 40px "${f.family}"`;
    if (!document.fonts.check(spec)) throw new Error(`font did not load: ${spec} (${f.file})`);
  });
  loaded.set(key, p);
  return p;
};

/** Load (and verify) all engine fonts before rendering. False until they are in: draw no text before that. Text
 *  measured with a stand-in font keeps that wrong width for the rest of the render (measureText remembers it). */
export const useEngineFonts = (fonts: FontEntry[] | undefined): boolean => {
  const [handle] = useState(() => delayRender('Loading + verifying fonts'));
  const [ready, setReady] = useState(false);
  useEffect(() => {
    Promise.all((fonts ?? []).map(loadOne))
      .then(() => setReady(true))
      .catch((err) => cancelRender(err));
  }, [fonts]);
  // released only once the text is on the page, so its own waits (images, masks) are already registered
  useEffect(() => {
    if (ready) continueRender(handle);
  }, [ready, handle]);
  return ready;
};

export const pickFont = (fonts: FontEntry[] | undefined, family: string, weight: number, italic: boolean) => {
  const c = (fonts ?? []).filter((f) => f.family.toLowerCase() === family.toLowerCase());
  if (!c.length) return null;
  const same = c.filter((f) => !!f.italic === italic);
  const pool = same.length ? same : c;
  const covers = pool.find((f) => f.weight_range && f.weight_range[0] <= weight && weight <= f.weight_range[1]);
  return covers ?? pool.reduce((a, b) => (Math.abs(b.weight - weight) < Math.abs(a.weight - weight) ? b : a));
};
