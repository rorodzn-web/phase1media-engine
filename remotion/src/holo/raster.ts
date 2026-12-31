// Draws a hologram mesh into RGBA pixels on the CPU: the same picture on every machine (PC, Modal, cloud), no WebGL.
// Front surface = glass lit by a studio (key light, window strip, rim), surfaces behind it shine through as faint
// edges, creases and outlines get a thin bright line, and the colour channels are pulled apart a little at the rim.
import type {Mesh} from './mesh';

export type Look = {yaw: number; pitch: number; roll?: number; ramp: [number, number, number][]; rim: [number, number, number]; split?: number; sheen?: number};
export const RAMPS: Record<string, Look['ramp']> = {
  ice: [[14, 62, 98], [62, 164, 214], [150, 230, 252], [246, 255, 255]],
  green: [[8, 66, 36], [36, 170, 80], [128, 250, 146], [244, 255, 242]],
  red: [[84, 10, 18], [206, 40, 50], [255, 136, 132], [255, 244, 240]],
  gold: [[64, 34, 4], [186, 112, 14], [255, 206, 92], [255, 251, 232]],
};
const smooth = (a: number, b: number, x: number) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

export const draw = (mesh: Mesh, S: number, L: Look): ImageData => {
  const {p, n, m, f} = mesh, nv = m.length, rad = Math.PI / 180;
  const [a, b, c] = [L.pitch * rad, L.yaw * rad, (L.roll ?? 0) * rad], ca = Math.cos(a), sa = Math.sin(a), cb = Math.cos(b), sb = Math.sin(b), cc = Math.cos(c), sc = Math.sin(c);
  const R = [cc * cb, -sc * ca + cc * sb * sa, sc * sa + cc * sb * ca, sc * cb, cc * ca + sc * sb * sa, -cc * sa + sc * sb * ca, -sb, cb * sa, cb * ca];
  const X = new Float32Array(nv), Y = new Float32Array(nv), Z = new Float32Array(nv), N = new Float32Array(nv * 3);
  const D = 4.2, foc = D * S * 0.44;
  for (let i = 0; i < nv; i++) {
    const x = p[i * 3], y = p[i * 3 + 1], z = p[i * 3 + 2], u = n[i * 3], v = n[i * 3 + 1], w = n[i * 3 + 2];
    const vz = R[6] * x + R[7] * y + R[8] * z, k = foc / (D - vz);
    X[i] = S / 2 + (R[0] * x + R[1] * y + R[2] * z) * k; Y[i] = S / 2 - (R[3] * x + R[4] * y + R[5] * z) * k; Z[i] = vz;
    N[i * 3] = R[0] * u + R[1] * v + R[2] * w; N[i * 3 + 1] = R[3] * u + R[4] * v + R[5] * w; N[i * 3 + 2] = R[6] * u + R[7] * v + R[8] * w;
  }
  const zb = new Float32Array(S * S).fill(-9), G = new Float32Array(S * S * 3), mt = new Uint8Array(S * S), thru = new Float32Array(S * S);
  for (let t = 0; t < f.length; t += 3) {
    const i = f[t], j = f[t + 1], k = f[t + 2], x0 = X[i], y0 = Y[i], x1 = X[j], y1 = Y[j], x2 = X[k], y2 = Y[k];
    const ar = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0);
    if (Math.abs(ar) < 1e-6) continue;
    const xa = Math.max(0, Math.ceil(Math.min(x0, x1, x2))), xb = Math.min(S - 1, Math.floor(Math.max(x0, x1, x2)));
    const ya = Math.max(0, Math.ceil(Math.min(y0, y1, y2))), yb = Math.min(S - 1, Math.floor(Math.max(y0, y1, y2)));
    const inv = 1 / ar, d1 = (y2 - y0) * inv, e1 = -(x2 - x0) * inv, d2 = -(y1 - y0) * inv, e2 = (x1 - x0) * inv;
    const nz0 = N[i * 3 + 2], nz1 = N[j * 3 + 2], nz2 = N[k * 3 + 2], front = nz0 + nz1 + nz2 > 0;
    for (let y = ya; y <= yb; y++) {
      let u = (xa - x0) * d1 + (y - y0) * e1, v = (xa - x0) * d2 + (y - y0) * e2;
      for (let x = xa; x <= xb; x++, u += d1, v += d2) {
        const w = 1 - u - v;
        if (u < -1e-5 || v < -1e-5 || w < -1e-5) continue;
        const q = y * S + x, nz = w * nz0 + u * nz1 + v * nz2, g = 1 - Math.abs(nz);
        thru[q] += g * g * g * 0.5 + 0.03;
        if (!front) continue;
        const z = w * Z[i] + u * Z[j] + v * Z[k];
        if (z <= zb[q]) continue;
        zb[q] = z; mt[q] = m[i];
        G[q * 3] = w * N[i * 3] + u * N[j * 3] + v * N[k * 3]; G[q * 3 + 1] = w * N[i * 3 + 1] + u * N[j * 3 + 1] + v * N[k * 3 + 1]; G[q * 3 + 2] = nz;
      }
    }
  }
  const out = new ImageData(S, S), o = out.data, col = new Float32Array(S * S * 4), ln = Math.max(1, Math.round(S / 640));
  for (let y = ln; y < S - ln; y++) for (let x = ln; x < S - ln; x++) {
    const q = y * S + x;
    if (zb[q] < -8) continue;
    let nx = G[q * 3], ny = G[q * 3 + 1], nz = G[q * 3 + 2]; const l = Math.hypot(nx, ny, nz) || 1; nx /= l; ny /= l; nz /= l;
    // edges: where the surface or its direction jumps to the next pixel
    let e = 0;
    for (const r of [q + ln, q - ln, q + ln * S, q - ln * S]) {
      if (zb[r] < -8) { e = Math.max(e, 0.75); continue; }
      const r3 = r * 3; e = Math.max(e, smooth(0.035, 0.12, zb[q] - zb[r]) * 0.9, smooth(0.12, 0.6, 1 - (nx * G[r3] + ny * G[r3 + 1] + nz * G[r3 + 2])) * 0.8);
    }
    const rx = 2 * nz * nx, ry = 2 * nz * ny, rz = 2 * nz * nz - 1, fr = Math.pow(1 - Math.max(0, nz), 2.6);
    let I = 0.08 + 0.26 * smooth(-0.5, 0.95, ny) + 0.62 * smooth(0.52, 0.8, rx * -0.5 + ry * 0.72 + rz * 0.42) // soft box, upper left
      + 0.4 * Math.exp(-Math.pow((rx - 0.62) / 0.13, 2)) * smooth(-0.7, 0.3, ry) + 0.16 * Math.exp(-Math.pow((ry + 0.55) / 0.2, 2)); // strips
    const px = x / S, py = y / S, sw = px + py * 0.45 - (L.sheen ?? 0.62); // light gliding over flat glass
    I += 0.2 * (1 - py) + 0.34 * Math.exp(-sw * sw * 130) + 0.16 * Math.exp(-(sw - 0.16) * (sw - 0.16) * 900);
    const mat = mt[q];
    if (mat === 1) I = 0.55 + 0.55 * I; else if (mat === 2) I = I * 0.55;
    I = Math.min(1, 0.07 + I * 1.06 + 0.55 * fr + 0.7 * e + 0.16 * Math.min(2, thru[q]));
    const s = I * 3, k = Math.min(2, s | 0), t = s - k, A = L.ramp[k], B = L.ramp[k + 1], w = fr * 0.35;
    for (let h = 0; h < 3; h++) col[q * 4 + h] = (A[h] + (B[h] - A[h]) * t) * (1 - w) + L.rim[h] * w;
    col[q * 4 + 3] = Math.min(0.97, (mat === 2 ? 0.3 : 0.5) + 0.5 * I);
  }
  const sh = Math.round((L.split ?? 0.0022) * S);
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) {
    const q = (y * S + x) * 4, r = (y * S + Math.max(0, x - sh)) * 4, b2 = (y * S + Math.min(S - 1, x + sh)) * 4;
    const al = Math.max(col[q + 3], col[r + 3] * 0.6, col[b2 + 3] * 0.6);
    if (al <= 0) continue;
    o[q] = (col[r] * col[r + 3]) / al; o[q + 1] = (col[q + 1] * col[q + 3]) / al; o[q + 2] = (col[b2 + 2] * col[b2 + 3]) / al; o[q + 3] = al * 255;
  }
  return out;
};
