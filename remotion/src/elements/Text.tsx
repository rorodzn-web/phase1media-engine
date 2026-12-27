// Typography engine: text as a design element. props:
//   spans: [{text, font, weight, italic, size (fraction of frame width), color | gradient | texture, tracking (em),
//            case, dx, dy (fractions of frame width), rotate (deg), break (new line before), opacity, glow, shadow,
//            stroke, morph: {weight: [a,b], tracking: [a,b], duration, easing}}]
//   align: 'center' | 'left' | 'right', line_height (x font size), fit_width (fraction of the box: shrink to fit)
// style: defaults for every span (same keys). Animation units (enter/exit.unit): element | line | word | char.
import React from 'react';
import {measureText} from '@remotion/layout-utils';
import {ease, lerp} from '../anim/easing';
import {presetState, stateClip, stateTransform, unitState} from '../anim/motion';
import type {ElCtx} from './ElementView';
import {textPaint} from './style';
import {TextFxEl} from './TextFx';
import {EveryWordEl} from './EveryWord';

type Span = Record<string, any> & {text: string};

const caseOf = (s: string, c?: string) => (c === 'upper' ? s.toUpperCase() : c === 'lower' ? s.toLowerCase() : s);

// ------------------------------------------------------------------ word morph (P4, spring morph)
// props.morph_words = [{t (s from element start), text}], props.morph_duration (s), props.morph_easing (spring...).
// At each change the shared letters (longest common subsequence) spring from their old to their new position,
// departing letters drop + fade, arriving letters rise + pop with a small stagger. Styled by the first span.
const lcsPairs = (a: string, b: string): [number, number][] => {
  const n = a.length, m = b.length;
  const L = Array.from({length: n + 1}, () => new Array<number>(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--)
    L[i][j] = a[i] === b[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  const out: [number, number][] = [];
  let i = 0, j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) { out.push([i, j]); i++; j++; } else if (L[i + 1][j] >= L[i][j + 1]) i++; else j++;
  }
  return out;
};
const MorphText: React.FC<{c: ElCtx}> = ({c}) => {
  const {el, t, W} = c;
  const s: Span = {...(el.style ?? {}), ...((el.props.spans ?? [{}])[0] ?? {})};
  const words: {t: number; text: string}[] = el.props.morph_words ?? [];
  if (!words.length) return null;
  const md = el.props.morph_duration ?? 0.55;
  const spring = ease(el.props.morph_easing ?? 'spring');
  const fontPx = (s.size ?? 0.12) * W;
  const font = {fontFamily: s.font ?? 'Inter', fontSize: fontPx, fontWeight: String(s.weight ?? 800),
    letterSpacing: `${s.tracking ?? 0}em`};
  const layout = (txt: string) => {
    const total = measureText({text: txt, ...font}).width;
    return Array.from(txt).map((ch, i) => ({ch, x: measureText({text: txt.slice(0, i), ...font}).width - total / 2}));
  };
  let k = 0;
  while (k + 1 < words.length && t >= words[k + 1].t) k++;
  const cur = layout(caseOf(words[k].text, s.case));
  const changing = k > 0 && t - words[k].t < md * 1.6;
  const p = k > 0 ? Math.min(1.2, spring((t - words[k].t) / md)) : 1;     // spring may overshoot past 1
  const prev = k > 0 ? layout(caseOf(words[k - 1].text, s.case)) : [];
  const pairs = k > 0 ? lcsPairs(prev.map((g) => g.ch).join(''), cur.map((g) => g.ch).join('')) : [];
  const fromOld = new Map<number, number>(pairs.map(([i, j]) => [j, i]));
  const kept = new Set(pairs.map(([i]) => i));
  const glyph = (key: string, ch: string, x: number, y: number, sc: number, op: number) => (
    <span key={key} style={{position: 'absolute', left: '50%', top: 0, whiteSpace: 'pre', display: 'inline-block',
      fontFamily: `"${font.fontFamily}"`, fontSize: fontPx, fontWeight: s.weight ?? 800, letterSpacing: font.letterSpacing,
      fontStyle: s.italic ? 'italic' : 'normal', lineHeight: 1.2, opacity: Math.max(0, Math.min(1, op)),
      transform: `translate(${x}px, ${y}px) scale(${sc})`, transformOrigin: '0% 70%', ...textPaint(s, W, t)}}>{ch}</span>
  );
  const out: React.ReactNode[] = [];
  cur.forEach((g, j) => {
    const i = fromOld.get(j);
    if (!changing || k === 0) { out.push(glyph(`n${j}`, g.ch, g.x, 0, 1, 1)); return; }
    if (i !== undefined) out.push(glyph(`n${j}`, g.ch, lerp(prev[i].x, g.x, p), 0, 1, 1));
    else {
      const q = Math.max(0, Math.min(1.2, spring((t - words[k].t - j * 0.018) / md)));
      out.push(glyph(`n${j}`, g.ch, g.x, (1 - q) * fontPx * 0.45, 0.4 + 0.6 * q, Math.min(1, q * 1.6)));
    }
  });
  if (changing) prev.forEach((g, i) => {
    if (kept.has(i)) return;
    const q = Math.max(0, Math.min(1, (t - words[k].t) / (md * 0.6)));
    out.push(glyph(`o${i}`, g.ch, g.x, -q * fontPx * 0.35, 1 - 0.4 * q, 1 - q));
  });
  return <div style={{position: 'relative', width: '100%', height: fontPx * 1.2}}>{out}</div>;
};

export const TextEl: React.FC<{c: ElCtx}> = ({c}) => {
  if (Array.isArray(c.el.props.morph_words) && c.el.props.morph_words.length) return <MorphText c={c} />;
  if (c.el.props.everyword) return <EveryWordEl c={c} />;
  if (c.el.props.textfx) return <TextFxEl c={c} />;
  const {el, t, dur, W, H} = c;
  const base = el.style ?? {};
  const spans: Span[] = (el.props.spans ?? [{text: el.props.text ?? ''}]).map((s: Span) => ({...base, ...s}));
  const unit = el.enter?.unit !== 'element' ? el.enter?.unit : el.exit?.unit !== 'element' ? el.exit?.unit : 'element';
  // lines
  const lines: Span[][] = [];
  for (const s of spans) {
    if (!lines.length || s.break) lines.push([]);
    lines[lines.length - 1].push(s);
  }
  // fit to width (measured with the real, loaded fonts)
  const fontPx = (s: Span) => (s.size ?? 0.06) * W;
  let fit = 1;
  if (el.props.fit_width) {
    const widths = lines.map((ln) => ln.reduce((acc, s) => acc + measureText({text: caseOf(s.text, s.case),
      fontFamily: s.font ?? 'Inter', fontSize: fontPx(s), fontWeight: String(s.weight ?? 400),
      letterSpacing: `${(s.tracking ?? 0)}em`}).width + (s.dx ?? 0) * 0, 0));
    const maxW = Math.max(...widths, 1);
    fit = Math.min(1, (el.props.fit_width * c.boxW) / maxW);
  }
  // unit list for staggering
  type U = {text: string; span: Span; line: number};
  const units: U[][] = lines.map((ln, li) => ln.flatMap((s) => {
    const txt = caseOf(s.text, s.case);
    if (unit === 'char') return Array.from(txt).map((ch) => ({text: ch, span: s, line: li}));
    if (unit === 'word') return txt.split(/(\s+)/).filter((p) => p.length).map((p) => ({text: p, span: s, line: li}));
    return [{text: txt, span: s, line: li}];
  }));
  const animated = units.flat().filter((u) => u.text.trim().length);
  const nUnits = unit === 'line' ? lines.length : animated.length;
  let idx = 0;
  const align = el.props.align ?? 'center';
  const lh = el.props.line_height ?? 0.95;
  return (
    <div style={{display: 'flex', flexDirection: 'column', alignItems: align === 'center' ? 'center' : align === 'left' ? 'flex-start' : 'flex-end',
      whiteSpace: 'pre', transformStyle: 'preserve-3d'}}>
      {units.map((ln, li) => (
        <div key={li} style={{display: 'flex', alignItems: 'baseline', lineHeight: lh, position: 'relative'}}>
          {ln.map((u, k) => {
            const s = u.span;
            const blank = !u.text.trim().length;
            const ui = unit === 'line' ? li : blank ? idx : idx++;
            const st = unit === 'element' || blank ? null : unitState(el.enter, el.exit, t, dur, W, H, ui, Math.max(1, nUnits));
            // typewriter: hide chars beyond the progress
            let hidden = false;
            if (el.enter?.preset === 'typewriter' && unit === 'char' && !blank) {
              const p = (t - el.enter.delay) / Math.max(0.001, el.enter.duration);
              hidden = ui / Math.max(1, nUnits) >= p;
            }
            // morph: animate variable-font weight / tracking over time
            let weight = s.weight ?? 400, tracking = s.tracking ?? 0;
            if (s.morph) {
              const mp = ease(s.morph.easing ?? 'in_out_cubic')(Math.min(1, Math.max(0, t / (s.morph.duration ?? 1))));
              if (s.morph.weight) weight = lerp(s.morph.weight[0], s.morph.weight[1], mp);
              if (s.morph.tracking) tracking = lerp(s.morph.tracking[0], s.morph.tracking[1], mp);
            }
            const css: React.CSSProperties = {
              fontFamily: `"${s.font ?? 'Inter'}"`, fontWeight: weight, fontStyle: s.italic ? 'italic' : 'normal',
              fontSize: fontPx(s) * fit, letterSpacing: `${tracking}em`, opacity: (s.opacity ?? 1) * (st?.opacity ?? 1) * (hidden ? 0 : 1),
              display: 'inline-block', position: 'relative',
              transform: `translate(${(s.dx ?? 0) * W}px, ${(s.dy ?? 0) * W}px) rotate(${s.rotate ?? 0}deg) ${st ? stateTransform(st) : ''}`,
              clipPath: st ? stateClip(st) : undefined,
              ...textPaint(s, W, t),
            };
            if (st && st.blur > 0.01) css.filter = [css.filter, `blur(${st.blur}px)`].filter(Boolean).join(' ');
            return <span key={k} style={css}>{u.text}</span>;
          })}
        </div>
      ))}
    </div>
  );
};

export const _presetState = presetState; // re-export for tests / registry previews
