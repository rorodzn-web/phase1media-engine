// node test.mjs   runs worker.js on an in-memory bucket (uses ../vault's miniflare) and checks access and transfers
import {createRequire} from 'node:module';
import {createHmac} from 'node:crypto';
import {fileURLToPath, pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
const req = createRequire(fileURLToPath(new URL('../vault/package.json', import.meta.url)));
const {Miniflare} = await import(pathToFileURL(req.resolve('miniflare')).href);

const SECRET = 'test-secret', ORIGIN = 'https://hq.example';
const A = '11111111-1111-4111-8111-111111111111', Z = '22222222-2222-4222-8222-222222222222';
const V = '33333333-3333-4333-8333-333333333333', V2 = '44444444-4444-4444-8444-444444444444';
const key = `clients/${A}/${V}/originals/line-01-x-clip.mov`;
const sign = (p, secret = SECRET) => {
  const b = Buffer.from(JSON.stringify({e: Math.floor(Date.now() / 1000) + 60, ...p})).toString('base64url');
  return `${b}.${createHmac('sha256', secret).update(b).digest('base64url')}`;
};
const mf = new Miniflare({scriptPath: fileURLToPath(new URL('worker.js', import.meta.url)), modules: true, port: 0,
  r2Buckets: ['BUCKET'], bindings: {FILES_SECRET: SECRET, ALLOWED_ORIGINS: ORIGIN}});
const base = String(await mf.ready).replace(/\/$/, '');
const call = (path, pass, init = {}) =>
  fetch(`${base}${path}${path.includes('?') ? '&' : '?'}pass=${encodeURIComponent(pass ?? '')}`, init);
let n = 0;
const ok = (c, what) => { assert.ok(c, what); n++; };
const is = async (r, status, what) => { const x = await r; assert.equal(x.status, status, what); n++; return x; };

// upload in parts, then read it back
const up = sign({o: 'up', k: key, m: 20e6});
const data = Buffer.alloc(12 * 1024 * 1024 + 123, 0).map((_, i) => (i * 31) % 251);
const size = 5 * 1024 * 1024;
const {uploadId} = await (await is(call(`/mpu/${key}?action=create&type=video/quicktime`, up, {method: 'POST'}), 200)).json();
const parts = [];
for (let i = 0; i * size < data.length; i++)
  parts.push(await (await is(call(`/mpu/${key}?uploadId=${encodeURIComponent(uploadId)}&part=${i + 1}`, up,
    {method: 'PUT', body: data.subarray(i * size, (i + 1) * size)}), 200)).json());
const done = await (await is(call(`/mpu/${key}?action=complete&uploadId=${encodeURIComponent(uploadId)}`, up,
  {method: 'POST', body: JSON.stringify({parts})}), 200)).json();
ok(done.size === data.length, 'size after parts');
const get = sign({o: 'get', k: key});
const whole = await is(call(`/f/${key}`, get, {headers: {origin: ORIGIN}}), 200);
ok(Buffer.from(await whole.arrayBuffer()).equals(data), 'bytes match');
ok(whole.headers.get('content-type') === 'video/quicktime' && whole.headers.get('access-control-allow-origin') === ORIGIN, 'headers');
const part = await is(call(`/f/${key}`, get, {headers: {range: 'bytes=100-199'}}), 206);
ok(Buffer.from(await part.arrayBuffer()).equals(data.subarray(100, 200)), 'range');
ok(part.headers.get('content-range') === `bytes 100-199/${data.length}`, 'content-range');
const tail = await is(call(`/f/${key}`, get, {headers: {range: 'bytes=-50'}}), 206);
ok(Buffer.from(await tail.arrayBuffer()).equals(data.subarray(-50)), 'suffix range');
await is(call(`/f/${key}`, get, {headers: {range: `bytes=${data.length}-`}}), 416);
const dl = await is(call(`/f/${key}?download=${encodeURIComponent('Ünï "x".mp4')}`, get, {method: 'HEAD'}), 200);
ok(/^attachment; filename="[\w .()-]+"; filename\*=UTF-8''/.test(dl.headers.get('content-disposition')), 'download name');

// what must be refused
const other = key.replace(A, Z);
await is(call(`/f/${key}`, ''), 403, 'no pass');
await is(call(`/f/${key}`, sign({o: 'get', k: key}, 'wrong')), 403, 'wrong secret');
await is(call(`/f/${key}`, sign({o: 'get', k: key, e: 1})), 403, 'expired');
await is(call(`/f/${other}`, get), 403, "another brand's file");
await is(call(`/f/${key}`, get, {method: 'PUT', body: 'x'}), 403, 'writing with a read pass');
await is(call(`/f/${key}`, up), 403, 'reading with an upload pass');
await is(call(`/mpu/${other}?action=create`, up, {method: 'POST'}), 403, 'uploading elsewhere');
await is(call(`/f/${encodeURIComponent(`clients/${A}/../${Z}/x`)}`, sign({o: 'get', k: `clients/${A}/../${Z}/x`})), 403, 'dots');
await is(call('/f/projects/x', sign({o: 'get', k: 'projects/x'})), 403, 'outside clients/');
const tampered = `${Buffer.from(JSON.stringify({o: 'get', k: other, e: 9e9})).toString('base64url')}.${get.split('.')[1]}`;
await is(call(`/f/${other}`, tampered), 403, 'edited pass');
ok(!(await call(`/f/${key}`, get, {headers: {origin: 'https://evil.example'}})).headers.get('access-control-allow-origin'), 'other sites');
await is(call(`/f/${key}`, sign({o: 'up', k: key, m: 3}), {method: 'PUT', body: 'abcd'}), 413, 'over the size');
const small = sign({o: 'up', k: `${key}2`, m: 6e6});
const s = (await (await call(`/mpu/${key}2?action=create`, small, {method: 'POST'})).json()).uploadId;
const sp = [];
for (const i of [1, 2]) sp.push(await (await call(`/mpu/${key}2?uploadId=${encodeURIComponent(s)}&part=${i}`, small,
  {method: 'PUT', body: data.subarray(0, size)})).json());
await is(call(`/mpu/${key}2?action=complete&uploadId=${encodeURIComponent(s)}`, small, {method: 'POST', body: JSON.stringify({parts: sp})}), 413, 'over the size in parts');
await is(call(`/f/${key}2`, sign({o: 'get', k: `${key}2`})), 404, 'the oversized file is gone');
const html = sign({o: 'up', k: `${key}3`});
await is(call(`/f/${key}3`, html, {method: 'PUT', body: '<script>', headers: {'content-type': 'text/html'}}), 200);
ok((await call(`/f/${key}3`, sign({o: 'get', k: `${key}3`}))).headers.get('content-type') === 'application/octet-stream', 'no web pages');

// folders
const post = (path, pass, body) => call(path, pass, {method: 'POST', body: JSON.stringify(body)});
const brands = sign({o: 'brands', k: 'clients/'});
assert.deepEqual(await (await is(post('/brands', brands, {brands: [{id: A, name: 'One'}, {id: Z, name: 'Two'}]}), 200)).json(), {created: 2, renamed: 0});
assert.deepEqual(await (await post('/brands', brands, {brands: [{id: A, name: 'One B'}, {id: Z, name: 'Two'}]})).json(), {created: 0, renamed: 1});
const bucket = await mf.getR2Bucket('BUCKET');
ok((await (await bucket.get(`clients/${A}/_brand.txt`)).text()) === 'One B\n', 'brand folder');
await is(post('/brands', get, {brands: []}), 403);
const manage = sign({o: 'manage', k: `clients/${A}/`});
const copy = key.replace(V, V2);
await is(post('/manage', manage, {copy: {from: key, to: copy}}), 200);
ok((await bucket.head(copy)).size === data.length, 'copied');
await is(post('/manage', manage, {copy: {from: key, to: other}}), 403, 'copy to another brand');
await is(post('/manage', manage, {delete: [other]}), 403, "delete another brand's file");
await is(post('/manage', manage, {deletePrefix: `clients/${A}/`}), 403, 'delete a whole brand');
await is(post('/manage', manage, {deletePrefix: `clients/${A}/${V2}/`}), 200);
ok(!(await bucket.head(copy)) && (await bucket.head(key)), 'only that video was deleted');
await is(post('/manage', manage, {delete: [key]}), 200);
ok(!(await bucket.head(key)), 'deleted');

// a whole brand, with its own pass
const brand = sign({o: 'brand', k: `clients/${A}/`});
for (let i = 0; i < 1005; i++) await bucket.put(`clients/${A}/${V}/originals/f${i}.mov`, 'x');
await bucket.put(other, 'x');
await is(post('/brand', manage, {action: 'delete'}), 403, 'emptying a brand with a manage pass');
await is(post('/brand', brands, {action: 'delete'}), 403, 'emptying a brand with a brands pass');
for (const k of ['clients/', `clients/${A}`, 'clients/x/', `clients/${A}/${V}/`, `clients/${A}/../`])
  await is(post('/brand', sign({o: 'brand', k}), {action: 'delete'}), 403, `brand pass for ${k}`);
await is(post('/manage', brand, {delete: [other]}), 403, 'a brand pass elsewhere');
await is(post('/brand', brand, {action: 'x'}), 400);
const before = (await (await is(post('/brand', brand, {action: 'count'}), 200)).json()).files;
ok(before >= 1005, 'counts past one page');
await is(post('/brand', brand, {action: 'forget'}), 409, 'forgetting a brand that has files');
assert.deepEqual(await (await is(post('/brand', brand, {action: 'delete'}), 200)).json(), {files: 0});
ok(await bucket.head(other), "the other brand's file is still there");
ok(await bucket.head(`clients/${A}/_brand.txt`), 'the folder stays until the brand is deleted');
await is(post('/brand', brand, {action: 'forget'}), 200);
ok(!(await bucket.head(`clients/${A}/_brand.txt`)), 'folder forgotten');
assert.deepEqual(Object.keys(await (await bucket.get('clients/_index.json')).json()), [Z]);
await is(post('/brand', brand, {action: 'forget'}), 200, 'twice is fine');
await is(fetch(`${base}/health`), 200);
console.log(`ok: ${n} checks`);
await mf.dispose();
