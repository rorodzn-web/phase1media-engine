// P3 segment renderer: bundle once, open one browser, render several frame ranges of one composition to separate
// H.264 files (same settings as `remotion render` in p1m/render/composite.py: jpeg frames q95, crf, bt709, muted).
// Usage (cwd = remotion/): node scripts/render-segments.mjs <props.json> <segments.json>
//   segments.json: {"composition": "P1MComposite", "crf": 14, "concurrency": 4,
//                   "segments": [{"from": 0, "to": 95, "out": "/abs/seg.mp4"}, ...]}
import fs from 'node:fs';
import path from 'node:path';
import {bundle} from '@remotion/bundler';
import {openBrowser, renderMedia, selectComposition} from '@remotion/renderer';

const [, , propsPath, specPath] = process.argv;
if (!propsPath || !specPath) {
  console.error('usage: node scripts/render-segments.mjs <props.json> <segments.json>');
  process.exit(2);
}
const inputProps = JSON.parse(fs.readFileSync(propsPath, 'utf8'));
const spec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
const root = process.cwd();

const serveUrl = await bundle({entryPoint: path.join(root, 'src', 'index.ts'), publicDir: path.join(root, 'public')});
const browser = await openBrowser('chrome');
try {
  const composition = await selectComposition({serveUrl, id: spec.composition, inputProps, puppeteerInstance: browser});
  for (const s of spec.segments) {
    await renderMedia({
      composition, serveUrl, inputProps, puppeteerInstance: browser,
      codec: 'h264', crf: spec.crf, colorSpace: 'bt709', imageFormat: 'jpeg', jpegQuality: 95, muted: true,
      concurrency: spec.concurrency, frameRange: [s.from, s.to], outputLocation: s.out, overwrite: true,
      logLevel: 'error',
    });
    console.log(`segment ${s.from}-${s.to} done`);
  }
} finally {
  await browser.close({silent: true});
}
