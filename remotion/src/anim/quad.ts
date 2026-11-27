// Four-corner pin maths (pure; parity-tested against OpenCV in tests/test_premium_ui_effects.py).
/** CSS matrix3d mapping the box [0,w]x[0,h] onto quad q (TL, TR, BR, BL; px) - Heckbert square-to-quad. */
export const quadCoeffs = (q: [number, number][], w: number, h: number) => {
  const [[x0, y0], [x1, y1], [x2, y2], [x3, y3]] = q;
  const dx1 = x1 - x2, dx2 = x3 - x2, dx3 = x0 - x1 + x2 - x3;
  const dy1 = y1 - y2, dy2 = y3 - y2, dy3 = y0 - y1 + y2 - y3;
  let g = 0, hh = 0;
  if (Math.abs(dx3) > 1e-9 || Math.abs(dy3) > 1e-9) {
    const den = dx1 * dy2 - dx2 * dy1 || 1e-9;
    g = (dx3 * dy2 - dx2 * dy3) / den;
    hh = (dx1 * dy3 - dx3 * dy1) / den;
  }
  const a = (x1 - x0 + g * x1) / w, b = (x3 - x0 + hh * x3) / h, c = x0;
  const d = (y1 - y0 + g * y1) / w, e = (y3 - y0 + hh * y3) / h, f = y0;
  const gw = g / w, hw = hh / h;
  return [a, b, c, d, e, f, gw, hw]; // x' = (a x + b y + c) / (gw x + hw y + 1), y' = (d x + e y + f) / (...)
};

/** CSS matrix3d (column-major) of quadCoeffs, for transform-origin 0 0. */
export const quadMatrix = (q: [number, number][], w: number, h: number): string => {
  const [a, b, c, d, e, f, g, hh] = quadCoeffs(q, w, h);
  return `matrix3d(${a}, ${d}, 0, ${g}, ${b}, ${e}, 0, ${hh}, 0, 0, 1, 0, ${c}, ${f}, 0, 1)`;
};
