// P3 segment renderer: bundle once, open one browser, render several frame ranges of one composition to separate
// H.264 files (same settings as `remotion render` in p1m/render/composite.py: jpeg frames q95, crf, bt709, muted).
// Usage (cwd = remotion/): node scripts/render-segments.mjs <props.json> <segments.json>
//   segments.json: {"composition": "P1MComposite", "crf": 14, "concurrency": 4,
//                   "segments": [{"from": 0, "to": 95, "out": "/abs/seg.mp4"}, ...]}
//
// Disk safety (2026-11-27): the bundler copies the whole public dir into the bundle (on Windows it cannot symlink
// it) - with cached plates/subject frames that is many GB, and it went to the OS temp dir on C:. Now:
//   * the bundle is written under <engine>/.tmp (same drive as the engine) and ALWAYS removed afterwards;
//   * the bundle's public dir is a staging folder of directory junctions to only what this job needs (fonts,
//     other top-level assets, jobs/<job id>, jobs/<plate dir>); the bundler forwards junctions, it never copies
//     their contents.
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
const pub = path.join(root, 'public');
const tmpRoot = path.join(root, '..', '.tmp');
const tag = `${process.pid}-${Date.now()}`;
const staging = path.join(tmpRoot, `pub-${tag}`);
const outDir = path.join(tmpRoot, `bundle-${tag}`);

const link = (target, at) => {
  const st = fs.statSync(target);
  if (st.isDirectory()) fs.symlinkSync(target, at, 'junction');
  else fs.copyFileSync(target, at); // small top-level files only
};

// Remove a tree WITHOUT following links: unlink every link first, then delete what is left (real files we made).
const removeSafely = (dir) => {
  if (!fs.existsSync(dir)) return;
  const walk = (d) => {
    for (const e of fs.readdirSync(d, {withFileTypes: true})) {
      const p = path.join(d, e.name);
      if (e.isSymbolicLink()) {
        try { fs.unlinkSync(p); } catch { fs.rmdirSync(p); }
      } else if (e.isDirectory()) walk(p);
    }
  };
  walk(dir);
  fs.rmSync(dir, {recursive: true, force: true});
};

const job = inputProps.job ?? {};
const need = new Set([job.id, String(job.plate ?? '').split('/')[1], String(job.subjectDir ?? '').split('/')[1]]
  .filter(Boolean));

let browser = null;
try {
  fs.mkdirSync(path.join(staging, 'jobs'), {recursive: true});
  for (const e of fs.readdirSync(pub, {withFileTypes: true})) {
    if (e.name === 'jobs') continue;
    link(path.join(pub, e.name), path.join(staging, e.name));
  }
  for (const name of need) {
    const target = path.join(pub, 'jobs', name);
    if (fs.existsSync(target)) link(target, path.join(staging, 'jobs', name));
  }
  const serveUrl = await bundle({entryPoint: path.join(root, 'src', 'index.ts'), publicDir: staging, outDir});
  browser = await openBrowser('chrome');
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
  if (browser) await browser.close({silent: true});
  removeSafely(outDir);
  removeSafely(staging);
}
