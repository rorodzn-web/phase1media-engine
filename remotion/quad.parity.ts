// Prints quadCoeffs for fixed cases (tests/test_premium_ui_effects.py compares them with cv2.getPerspectiveTransform).
import {quadCoeffs} from './src/anim/quad';

const cases: [[number, number][], number, number][] = [
  [[[100, 200], [500, 220], [520, 480], [90, 450]], 400, 260],
  [[[0, 0], [300, 0], [300, 200], [0, 200]], 300, 200],
  [[[54, 1190], [389, 1210], [395, 1500], [60, 1470]], 389, 250],
];
console.log(JSON.stringify(cases.map(([q, w, h]) => quadCoeffs(q, w, h))));
