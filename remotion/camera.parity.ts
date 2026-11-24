// Parity check between camera.ts and camera.py (run: npx tsx camera.parity.ts). Prints JSON for the pytest.
import {affine, ease} from './src/camera';
const easings = ['linear', 'ease_in', 'ease_out', 'ease_in_out', 'ease_out_back', 'spring', 'hold'] as const;
const out: Record<string, unknown> = {};
for (const e of easings) out[e] = [0, 0.1, 0.33, 0.5, 0.77, 0.99, 1].map((x) => ease(e, x));
out.affine = [
  affine(1920, 1080, 1080, 1920, [0.5, 0.5], 1.0, [0.5, 0.4]),
  affine(1920, 1080, 1080, 1920, [0.3, 0.5], 1.3, [0.5, 0.36]),
  affine(3840, 2160, 1080, 1350, [0.6, 0.4], 1.7, [0.1, 0.9]),
  affine(1920, 1080, 1080, 1920, [0.5, 0.5], 1.0, [0.5, 0.5], 'contain'),
  affine(1920, 1080, 1080, 1920, [0.5, 0.5], 1.4, [0.3, 0.45], 'contain'),
  affine(1920, 1080, 1080, 1920, [0.5, 0.5], 0.8, [0.5, 0.5], 'contain'),
];
console.log(JSON.stringify(out));
