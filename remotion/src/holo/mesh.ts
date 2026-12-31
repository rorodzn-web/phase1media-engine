// A tiny mesh kit for the hologram graphics: rounded boxes, turned shapes, tubes and extruded outlines, all with
// analytic normals. No packages, no files: every hologram is built in memory once and drawn by raster.ts.
// Axes: x right, y up, z toward the viewer. Models live inside about -1..1.
export type V2 = [number, number];
export type V3 = [number, number, number];
/** m = material per vertex: 0 body glass, 1 bright (emissive) part, 2 dark clear glass. */
export type Mesh = {p: Float32Array; n: Float32Array; m: Uint8Array; f: Uint32Array};
type M34 = number[];
const {sin, cos, PI, hypot, abs, min, max, sign, round} = Math;
const CREASE = cos((38 * PI) / 180);
const mul = (a: M34, b: M34): M34 => {
  const o: number[] = [];
  for (let r = 0; r < 3; r++) for (let c = 0; c < 4; c++)
    o.push(a[r * 4] * b[c] + a[r * 4 + 1] * b[4 + c] + a[r * 4 + 2] * b[8 + c] + (c === 3 ? a[r * 4 + 3] : 0));
  return o;
};
const unit = (v: V3): V3 => { const l = hypot(...v) || 1; return [v[0] / l, v[1] / l, v[2] / l]; };
const cross = (a: V3, b: V3): V3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];

export class Build {
  private P: number[] = []; private N: number[] = []; private M: number[] = []; private F: number[] = [];
  private t: M34 = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0];
  mat = 0;
  /** Draws `fn` moved to (x, y, z), turned by rx, ry, rz degrees and scaled. */
  at(p: V3, r: V3, s: number, fn: () => void): this {
    const [a, b, c] = r.map((d) => (d * PI) / 180), keep = this.t;
    const X = [1, 0, 0, 0, 0, cos(a), -sin(a), 0, 0, sin(a), cos(a), 0], Y = [cos(b), 0, sin(b), 0, 0, 1, 0, 0, -sin(b), 0, cos(b), 0];
    const Z = [cos(c), -sin(c), 0, 0, sin(c), cos(c), 0, 0, 0, 0, 1, 0], S = [s, 0, 0, 0, 0, s, 0, 0, 0, 0, s, 0];
    this.t = mul(mul(keep, [1, 0, 0, p[0], 0, 1, 0, p[1], 0, 0, 1, p[2]]), mul(Z, mul(Y, mul(X, S))));
    fn();
    this.t = keep;
    return this;
  }
  as(mat: number, fn: () => void): this { const k = this.mat; this.mat = mat; fn(); this.mat = k; return this; }
  v(p: V3, n: V3): number {
    const t = this.t;
    for (let r = 0; r < 3; r++) this.P.push(t[r * 4] * p[0] + t[r * 4 + 1] * p[1] + t[r * 4 + 2] * p[2] + t[r * 4 + 3]);
    this.N.push(...unit([0, 1, 2].map((r) => t[r * 4] * n[0] + t[r * 4 + 1] * n[1] + t[r * 4 + 2] * n[2]) as V3));
    this.M.push(this.mat);
    return this.M.length - 1;
  }
  quad(a: number, b: number, c: number, d: number) { this.F.push(a, b, c, a, c, d); }
  tri(a: number, b: number, c: number) { this.F.push(a, b, c); }

  box(w: number, h: number, d: number, r = 0.05, seg = 4): this {
    const H: V3 = [w / 2, h / 2, d / 2]; r = min(r, ...H);
    const line = (half: number) => {
      const o: number[] = [];
      for (let i = 0; i <= seg; i++) o.push(-half + r - r * Math.tan((PI / 4) * (1 - i / seg)));
      return [...o, ...o.map((v) => -v).reverse()];
    };
    for (let ax = 0; ax < 3; ax++) for (const s of [-1, 1]) {
      const u = (ax + 1) % 3, w2 = (ax + 2) % 3, U = line(H[u]), V = line(H[w2]), id: number[][] = [];
      U.forEach((a, i) => { id.push([]); V.forEach((b) => {
        const q: V3 = [0, 0, 0]; q[ax] = s * H[ax]; q[u] = a; q[w2] = b;
        const inn = q.map((v, k) => sign(v) * min(abs(v), H[k] - r)) as V3, n = unit([q[0] - inn[0], q[1] - inn[1], q[2] - inn[2]]);
        id[i].push(this.v([inn[0] + n[0] * r, inn[1] + n[1] * r, inn[2] + n[2] * r], n));
      }); });
      for (let i = 0; i + 1 < U.length; i++) for (let j = 0; j + 1 < V.length; j++) this.quad(id[i][j], id[i + 1][j], id[i + 1][j + 1], id[i][j + 1]);
    }
    return this;
  }
  /** Turned shape: profile of [radius, height] points around the y axis, edges sharper than 38 degrees stay sharp. */
  lathe(prof: V2[], seg = 48, a0 = 0, a1 = 360): this {
    const sn = prof.slice(1).map((b, i) => { const a = prof[i], l = hypot(b[0] - a[0], b[1] - a[1]) || 1; return [(b[1] - a[1]) / l, -(b[0] - a[0]) / l] as V2; });
    const area = prof.reduce((s, a, i) => { const b = prof[(i + 1) % prof.length]; return s + a[0] * b[1] - b[0] * a[1]; }, 0);
    const o = area >= 0 ? 1 : -1;
    const nn = (i: number, j: number): V2 => { // normal at point j seen from segment i
      const k = j === i ? i - 1 : i + 1, a = sn[i], b = sn[k];
      if (!b || a[0] * b[0] + a[1] * b[1] < CREASE) return a;
      const l = hypot(a[0] + b[0], a[1] + b[1]); return [(a[0] + b[0]) / l, (a[1] + b[1]) / l];
    };
    for (let i = 0; i + 1 < prof.length; i++) {
      const A = nn(i, i), B = nn(i, i + 1); let pa = -1, pb = -1;
      for (let k = 0; k <= seg; k++) {
        const th = ((a0 + ((a1 - a0) * k) / seg) * PI) / 180, c = cos(th), s = sin(th);
        const a = this.v([prof[i][0] * c, prof[i][1], prof[i][0] * s], [A[0] * c * o, A[1] * o, A[0] * s * o]);
        const b = this.v([prof[i + 1][0] * c, prof[i + 1][1], prof[i + 1][0] * s], [B[0] * c * o, B[1] * o, B[0] * s * o]);
        if (k) this.quad(pa, pb, b, a);
        pa = a; pb = b;
      }
    }
    return this;
  }
  ball(r: number, sy = 1, seg = 36): this { return this.lathe(range(20).map((i) => { const a = -PI / 2 + (PI * i) / 19; return [r * cos(a), r * sy * sin(a)] as V2; }), seg); }
  /** Cylinder along y with soft edges. */
  cyl(r: number, h: number, b = 0.03, seg = 40): this {
    const q = [0, 1, 2, 3].map((i) => (PI / 2) * (i / 3)), y = h / 2;
    return this.lathe([[0, -y], ...q.map((a) => [r - b + b * sin(a), -y + b - b * cos(a)] as V2), ...q.map((a) => [r - b + b * cos(a), y - b + b * sin(a)] as V2), [0, y]], seg);
  }
  ring(R: number, r: number, seg = 56, tilt = 0): this {
    return this.at([0, 0, 0], [90 + tilt, 0, 0], 1, () => { this.lathe(range(15).map((i) => { const a = -(2 * PI * i) / 14; return [R + r * cos(a), -r * sin(a)] as V2; }), seg); });
  }
  /** Round tube along a path with round ends. */
  tube(path: V3[], r: number, closed = false, seg = 12): this {
    const n = path.length, dir = path.map((_, i) => { const a = path[closed ? (i + n - 1) % n : max(0, i - 1)], b = path[closed ? (i + 1) % n : min(n - 1, i + 1)]; return unit([b[0] - a[0], b[1] - a[1], b[2] - a[2]]); });
    let u: V3 = unit(cross(dir[0], abs(dir[0][2]) < 0.9 ? [0, 0, 1] : [0, 1, 0]));
    const rows: number[][] = [];
    path.forEach((p, i) => {
      const d = dir[i], k = u[0] * d[0] + u[1] * d[1] + u[2] * d[2]; u = unit([u[0] - k * d[0], u[1] - k * d[1], u[2] - k * d[2]]);
      const w = cross(d, u);
      rows.push(range(seg + 1).map((j) => { const a = (2 * PI * j) / seg, N: V3 = [0, 1, 2].map((q) => u[q] * cos(a) + w[q] * sin(a)) as V3; return this.v([p[0] + N[0] * r, p[1] + N[1] * r, p[2] + N[2] * r], N); }));
    });
    if (closed) rows.push(rows[0]);
    for (let i = 0; i + 1 < rows.length; i++) for (let j = 0; j < seg; j++) this.quad(rows[i][j], rows[i + 1][j], rows[i + 1][j + 1], rows[i][j + 1]);
    if (!closed) for (const p of [path[0], path[n - 1]]) this.at(p, [0, 0, 0], 1, () => { this.ball(r, 1, 14); });
    return this;
  }
  /** Outline (and holes) pushed out along z, front and back edges rounded by `b`. */
  slab(outer: V2[], depth: number, b = 0.05, holes: V2[][] = []): this {
    const ori = (p: V2[], ccw: boolean) => { const a = p.reduce((s, q, i) => { const w = p[(i + 1) % p.length]; return s + q[0] * w[1] - w[0] * q[1]; }, 0); return a > 0 === ccw ? p : [...p].reverse(); };
    const loops = [ori(outer, true), ...holes.map((h) => ori(h, false))], z = depth / 2; b = min(b, z);
    const inset: V2[][] = [];
    for (const L of loops) {
      const n = L.length, en = L.map((p, i) => { const q = L[(i + 1) % n], l = hypot(q[0] - p[0], q[1] - p[1]) || 1; return [(q[1] - p[1]) / l, -(q[0] - p[0]) / l] as V2; });
      const mit = L.map((_, i) => { const a = en[(i + n - 1) % n], c = en[i], d = 1 + a[0] * c[0] + a[1] * c[1], k = 1 / max(0.35, d); return [(a[0] + c[0]) * k, (a[1] + c[1]) * k] as V2; });
      inset.push(L.map((p, i) => [p[0] - mit[i][0] * b, p[1] - mit[i][1] * b]));
      const arc = [0, 1, 2, 3, 4].map((i) => (PI / 2) * (i / 4));
      const ring: [number, number, number, number][] = [...arc.map((a) => [b - b * sin(a), z - b + b * cos(a), sin(a), cos(a)] as [number, number, number, number]),
        ...arc.map((a) => [b - b * cos(a), -z + b - b * sin(a), cos(a), -sin(a)] as [number, number, number, number])];
      for (let i = 0; i < n; i++) {
        const j = (i + 1) % n, e = en[i], pr = en[(i + n - 1) % n], nx = en[j];
        const N = (o: V2): V2 => { if (e[0] * o[0] + e[1] * o[1] < CREASE) return e; const l = hypot(e[0] + o[0], e[1] + o[1]); return [(e[0] + o[0]) / l, (e[1] + o[1]) / l]; };
        const A = N(pr), B = N(nx); let pa = -1, pb = -1;
        ring.forEach(([ins, zz, out, nz], k) => {
          const a = this.v([L[i][0] - mit[i][0] * ins, L[i][1] - mit[i][1] * ins, zz], [A[0] * out, A[1] * out, nz]);
          const c = this.v([L[j][0] - mit[j][0] * ins, L[j][1] - mit[j][1] * ins, zz], [B[0] * out, B[1] * out, nz]);
          if (k) this.quad(pa, pb, c, a);
          pa = a; pb = c;
        });
      }
    }
    const [pts, tris] = triangulate(inset);
    for (const s of [1, -1]) { const id = pts.map((p) => this.v([p[0], p[1], s * z], [0, 0, s])); tris.forEach(([a, c, d]) => this.tri(id[a], id[c], id[d])); }
    return this;
  }
  /** Finished mesh, centred and scaled so it fits a ball of radius 1. */
  done(): Mesh {
    const p = this.P, c: number[] = [];
    for (let k = 0; k < 3; k++) { let a = 1e9, b = -1e9; for (let i = k; i < p.length; i += 3) { a = min(a, p[i]); b = max(b, p[i]); } c.push((a + b) / 2); }
    let R = 0; for (let i = 0; i < p.length; i += 3) R = max(R, hypot(p[i] - c[0], p[i + 1] - c[1], p[i + 2] - c[2]));
    return {p: Float32Array.from(p, (v, i) => (v - c[i % 3]) / R), n: Float32Array.from(this.N), m: Uint8Array.from(this.M), f: Uint32Array.from(this.F)};
  }
}

export const range = (n: number) => Array.from({length: n}, (_, i) => i);
export const circle = (r: number, n = 48, cx = 0, cy = 0, ry = r): V2[] => range(n).map((i) => [cx + r * cos((2 * PI * i) / n), cy + ry * sin((2 * PI * i) / n)]);
export const rrect = (w: number, h: number, r: number, cx = 0, cy = 0): V2[] =>
  ([[1, 1, 0], [-1, 1, 90], [-1, -1, 180], [1, -1, 270]] as V3[]).flatMap(([sx, sy, a]) => range(6).map((i) => { const t = ((a + i * 18) * PI) / 180; return [cx + sx * (w / 2 - r) + r * cos(t), cy + sy * (h / 2 - r) + r * sin(t)] as V2; }));
/** Smooth closed or open curve through points (Catmull-Rom), `c` marks sharp corners by index. */
export const curve = (pts: V2[], per = 8, closed = true, sharp: number[] = []): V2[] => {
  const n = pts.length, o: V2[] = [], g = (i: number) => (closed ? pts[(i + n) % n] : pts[max(0, min(n - 1, i))]);
  const s = (i: number) => sharp.includes(((i % n) + n) % n);
  for (let i = 0; i < (closed ? n : n - 1); i++) {
    const p1 = g(i), p2 = g(i + 1), p0 = s(i) ? p1 : g(i - 1), p3 = s(i + 1) ? p2 : g(i + 2);
    for (let k = 0; k < per; k++) { const t = k / per, f = (a: number, b: number, c: number, d: number) => 0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t * t * t); o.push([f(p0[0], p1[0], p2[0], p3[0]), f(p0[1], p1[1], p2[1], p3[1])]); }
  }
  if (!closed) o.push(pts[n - 1]);
  return o;
};
export const star = (n: number, R: number, r: number, a0 = 90): V2[] => range(n * 2).map((i) => { const a = ((a0 + (i * 180) / n) * PI) / 180, q = i % 2 ? r : R; return [q * cos(a), q * sin(a)]; });
export const lift = (p: V2[], z = 0): V3[] => p.map(([x, y]) => [x, y, z]);

/** Ear clipping with holes bridged into the outline. Outlines here are small, so the simple version is enough. */
const triangulate = (loops: V2[][]): [V2[], number[][]] => {
  const pts: V2[] = loops.flat(); let base = loops[0].length;
  let ring = range(base);
  const ar = (a: V2, b: V2, c: V2) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
  const cuts = (a: V2, b: V2, c: V2, d: V2) => ar(a, b, c) * ar(a, b, d) < -1e-12 && ar(c, d, a) * ar(c, d, b) < -1e-12;
  const hs = loops.slice(1).map((L) => { const o = range(L.length).map((i) => i + base); base += L.length; return o; })
    .sort((a, b) => max(...b.map((i) => pts[i][0])) - max(...a.map((i) => pts[i][0])));
  for (const h of hs) {
    let best = [1e9, 0, 0];
    const edges = [ring, ...hs].flatMap((r) => r.map((a, i) => [a, r[(i + 1) % r.length]]));
    ring.forEach((a, i) => h.forEach((b, j) => {
      const d = hypot(pts[a][0] - pts[b][0], pts[a][1] - pts[b][1]);
      if (d < best[0] && !edges.some(([c, e]) => c !== a && c !== b && e !== a && e !== b && cuts(pts[a], pts[b], pts[c], pts[e]))) best = [d, i, j];
    }));
    const [, i, j] = best;
    ring = [...ring.slice(0, i + 1), ...h.slice(j), ...h.slice(0, j + 1), ...ring.slice(i)];
  }
  const out: number[][] = [];
  let guard = 0;
  while (ring.length > 3 && guard++ < 5000) {
    let cut = false;
    for (let i = 0; i < ring.length; i++) {
      const n = ring.length, a = ring[(i + n - 1) % n], b = ring[i], c = ring[(i + 1) % n], A = pts[a], B = pts[b], C = pts[c];
      if (ar(A, B, C) <= 1e-12) continue;
      if (ring.some((q) => { const Q = pts[q]; return q !== a && q !== b && q !== c && !(Q[0] === A[0] && Q[1] === A[1]) && !(Q[0] === C[0] && Q[1] === C[1]) && ar(A, B, Q) >= 0 && ar(B, C, Q) >= 0 && ar(C, A, Q) >= 0; })) continue;
      out.push([a, b, c]); ring.splice(i, 1); cut = true; break;
    }
    if (!cut) { // only slivers are left: drop the flattest corner
      let k = 0, m = 1e9; ring.forEach((_, i) => { const n = ring.length, s = abs(ar(pts[ring[(i + n - 1) % n]], pts[ring[i]], pts[ring[(i + 1) % n]])); if (s < m) { m = s; k = i; } });
      ring.splice(k, 1);
    }
  }
  if (ring.length === 3) out.push([ring[0], ring[1], ring[2]]);
  return [pts, out];
};
void round;
