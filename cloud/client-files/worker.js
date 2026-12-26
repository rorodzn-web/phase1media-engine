// p1m client files: a small Cloudflare Worker in front of the private R2 bucket that holds client uploads and
// finished videos. Separate from p1m-vault, which holds the studio's own projects.
//
// Nobody holds a key to the whole bucket. HQ signs short-lived passes (HMAC with the secret FILES_SECRET), each for
// one action on one file, and the browser, the editing machine and the video player only ever see those.
//
// Pass: base64url(JSON {o, k, e, m?}) + "." + base64url(HMAC-SHA256 of the first part)
//   o "get" read one file | "up" write one file | "manage" delete/copy under a folder | "brands" make brand folders
//     "brand" count, empty or forget one whole brand (HQ's owner, "Delete brand")
//   k the file's key (for "manage": a folder, ending in "/")   e expiry, unix seconds   m largest allowed size, bytes
//
// Layout: clients/<brand id>/<video id>/originals/<file> and .../finished/<file>
//   clients/_index.json            brand id -> name, readable in the Cloudflare dashboard
//   clients/<brand id>/_brand.txt  written when the brand is created, so its folder exists before the first upload
//
// Endpoints (all need ?pass=):
//   GET|HEAD /f/<key>[&download=name.mp4]   the file, with Range support
//   PUT      /f/<key>                       a whole file up to 95 MB
//   POST     /mpu/<key>?action=create       -> {uploadId}
//   PUT      /mpu/<key>?uploadId=&part=N    one part (5-95 MB, all but the last the same size) -> {partNumber, etag}
//   POST     /mpu/<key>?action=complete&uploadId=   body {parts} -> {key, size}
//   DELETE   /mpu/<key>?uploadId=           abort
//   POST     /manage                        body {delete:[keys]} | {deletePrefix} | {copy:{from,to}}
//   POST     /brands                        body {brands:[{id,name}]} -> {created, renamed}
//   POST     /brand                         body {action:"count"|"delete"|"forget"} -> {files} left in that brand
//   GET      /health                        {ok:true}, no pass

const enc = new TextEncoder();
const dec = new TextDecoder();
const MAX_BODY = 95 * 1024 * 1024;
const INDEX = 'clients/_index.json';
const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

const unb64 = (s) => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));

async function readPass(env, raw) {
  const [body, sig, extra] = (raw || '').split('.');
  if (!body || !sig || extra !== undefined) return null;
  try {
    const key = await crypto.subtle.importKey('raw', enc.encode(env.FILES_SECRET), {name: 'HMAC', hash: 'SHA-256'},
      false, ['verify']);
    if (!(await crypto.subtle.verify('HMAC', key, unb64(sig), enc.encode(body)))) return null;
    const p = JSON.parse(dec.decode(unb64(body)));
    return typeof p.k === 'string' && typeof p.e === 'number' && p.e > Date.now() / 1000 ? p : null;
  } catch {
    return null;
  }
}

/** A plain key inside clients/, or null. */
function cleanKey(key) {
  if (!key.startsWith('clients/') || key.length > 900) return null;
  // eslint-disable-next-line no-control-regex
  if (/[\\\x00-\x1f]/.test(key) || key.split('/').some((p) => p === '' || p === '.' || p === '..')) return null;
  return key;
}
function keyOf(url, prefix) {
  try {
    return cleanKey(decodeURIComponent(url.pathname.slice(prefix.length)));
  } catch {
    return null;
  }
}

/** Only media types are ever served back, so an uploaded file can't run as a web page. */
const safeType = (t) => (/^(video|audio|image)\/[a-z0-9.+-]+$/i.test(t || '') && !/svg/i.test(t)
  ? t : 'application/octet-stream');

function objHeaders(o, download) {
  const h = new Headers({'content-type': safeType(o.httpMetadata?.contentType), etag: o.httpEtag,
    'content-length': String(o.size), 'accept-ranges': 'bytes', 'cache-control': 'private, max-age=3600',
    'x-content-type-options': 'nosniff', 'content-security-policy': "default-src 'none'; media-src 'self'; sandbox"});
  if (download) {
    const plain = download.replace(/[^\w .()-]+/g, '_').slice(0, 150) || 'video.mp4';
    h.set('content-disposition', `attachment; filename="${plain}"; filename*=UTF-8''${
      encodeURIComponent(download.slice(0, 150)).replace(/['()*]/g, (c) => `%${c.charCodeAt(0).toString(16)}`)}`);
  }
  return h;
}

/** {offset, length} for one Range header, null for none, false when it can't be met. */
function parseRange(header, size) {
  const m = /^bytes=(\d*)-(\d*)$/.exec(header || '');
  if (!m || (m[1] === '' && m[2] === '')) return null;
  const offset = m[1] === '' ? Math.max(0, size - Number(m[2])) : Number(m[1]);
  const end = m[1] === '' || m[2] === '' ? size - 1 : Math.min(Number(m[2]), size - 1);
  return offset >= size || end < offset ? false : {offset, length: end - offset + 1};
}

async function listAll(B, prefix) {
  const keys = [];
  let cursor;
  do {
    const r = await B.list({prefix, cursor, limit: 1000});
    keys.push(...r.objects.map((o) => o.key));
    cursor = r.truncated ? r.cursor : undefined;
  } while (cursor);
  return keys;
}
async function removeAll(B, keys) {
  for (let i = 0; i < keys.length; i += 1000) await B.delete(keys.slice(i, i + 1000));
}

async function handle(request, env, url, json) {
  if (url.pathname === '/health') return json({ok: true});
  if (!env.FILES_SECRET) return json({error: 'FILES_SECRET is not set on the Worker'}, 500);
  const pass = await readPass(env, url.searchParams.get('pass'));
  if (!pass) return json({error: 'This link has expired or is not valid.'}, 403);
  const B = env.BUCKET;
  const method = request.method;

  if (url.pathname.startsWith('/f/')) {
    const key = keyOf(url, '/f/');
    if (!key || key !== pass.k) return json({error: 'This link is for another file.'}, 403);
    if ((method === 'GET' || method === 'HEAD') && pass.o === 'get') {
      const head = await B.head(key);
      if (!head) return json({error: 'not found'}, 404);
      const h = objHeaders(head, url.searchParams.get('download'));
      if (method === 'HEAD') return new Response(null, {headers: h});
      const range = parseRange(request.headers.get('range'), head.size);
      if (range === false) return new Response(null, {status: 416, headers: {'content-range': `bytes */${head.size}`}});
      const o = await B.get(key, range ? {range} : {});
      if (!o) return json({error: 'not found'}, 404);
      if (!range) return new Response(o.body, {headers: h});
      h.set('content-range', `bytes ${range.offset}-${range.offset + range.length - 1}/${head.size}`);
      h.set('content-length', String(range.length));
      return new Response(o.body, {status: 206, headers: h});
    }
    if (method === 'PUT' && pass.o === 'up') {
      const size = Number(request.headers.get('content-length') || NaN);
      if (!Number.isFinite(size)) return json({error: 'content-length required'}, 411);
      if (size > Math.min(MAX_BODY, pass.m ?? MAX_BODY)) return json({error: 'too large'}, 413);
      const o = await B.put(key, request.body, {httpMetadata: {contentType: safeType(request.headers.get('content-type'))}});
      return json({key: o.key, size: o.size});
    }
    return json({error: 'not allowed'}, 403);
  }

  if (url.pathname.startsWith('/mpu/')) {
    const key = keyOf(url, '/mpu/');
    if (!key || key !== pass.k || pass.o !== 'up') return json({error: 'not allowed'}, 403);
    const action = url.searchParams.get('action');
    const uploadId = url.searchParams.get('uploadId');
    if (method === 'POST' && action === 'create') {
      const m = await B.createMultipartUpload(key, {
        httpMetadata: {contentType: safeType(url.searchParams.get('type'))}});
      return json({uploadId: m.uploadId});
    }
    if (!uploadId) return json({error: 'uploadId required'}, 400);
    const m = B.resumeMultipartUpload(key, uploadId);
    if (method === 'PUT') {
      const n = Number(url.searchParams.get('part'));
      const size = Number(request.headers.get('content-length') || NaN);
      if (!Number.isInteger(n) || n < 1 || n > 10000) return json({error: 'bad part number'}, 400);
      if (!Number.isFinite(size)) return json({error: 'content-length required'}, 411);
      if (size > MAX_BODY || size * (n - 1) > (pass.m ?? Infinity)) return json({error: 'too large'}, 413);
      const p = await m.uploadPart(n, request.body);
      return json({partNumber: p.partNumber, etag: p.etag});
    }
    if (method === 'POST' && action === 'complete') {
      const {parts} = await request.json();
      const o = await m.complete(parts);
      if (pass.m !== undefined && o.size > pass.m) {
        await B.delete(key);
        return json({error: 'too large'}, 413);
      }
      return json({key: o.key, size: o.size});
    }
    if (method === 'DELETE') {
      await m.abort();
      return json({aborted: true});
    }
    return json({error: 'bad request'}, 400);
  }

  if (url.pathname === '/manage' && method === 'POST') {
    if (pass.o !== 'manage' || !/^clients\/.*\/$|^clients\/$/.test(pass.k)) return json({error: 'not allowed'}, 403);
    const inside = (k) => typeof k === 'string' && !!cleanKey(k) && k.startsWith(pass.k);
    const body = await request.json();
    if (Array.isArray(body.delete)) {
      if (!body.delete.every(inside)) return json({error: 'outside this folder'}, 403);
      await removeAll(B, body.delete);
      return json({deleted: body.delete.length});
    }
    if (typeof body.deletePrefix === 'string') {
      // One video's folder at a time, never a whole brand.
      const m = /^clients\/([^/]+)\/([^/]+)\/$/.exec(body.deletePrefix);
      if (!m || !ID.test(m[1]) || !ID.test(m[2]) || !body.deletePrefix.startsWith(pass.k))
        return json({error: 'outside this folder'}, 403);
      const keys = await listAll(B, body.deletePrefix);
      await removeAll(B, keys);
      return json({deleted: keys.length});
    }
    if (body.copy) {
      const {from, to} = body.copy;
      if (!inside(from) || !inside(to)) return json({error: 'outside this folder'}, 403);
      const o = await B.get(from);
      if (!o) return json({error: 'not found'}, 404);
      const c = await B.put(to, o.body, {httpMetadata: o.httpMetadata});
      return json({key: c.key, size: c.size});
    }
    return json({error: 'bad request'}, 400);
  }

  if (url.pathname === '/brands' && method === 'POST') {
    if (pass.o !== 'brands') return json({error: 'not allowed'}, 403);
    const {brands} = await request.json();
    if (!Array.isArray(brands) || !brands.every((b) => ID.test(b?.id) && typeof b.name === 'string'))
      return json({error: 'bad request'}, 400);
    const stored = await B.get(INDEX);
    const index = stored ? await stored.json() : {};
    let created = 0, renamed = 0;
    for (const {id, name} of brands) {
      if (index[id] === name) continue;
      if (index[id] === undefined) created++; else renamed++;
      await B.put(`clients/${id}/_brand.txt`, `${name}\n`, {httpMetadata: {contentType: 'text/plain'}});
      index[id] = name;
    }
    if (created || renamed)
      await B.put(INDEX, JSON.stringify(index, null, 2), {httpMetadata: {contentType: 'application/json'}});
    return json({created, renamed});
  }

  if (url.pathname === '/brand' && method === 'POST') {
    // A pass of its own, for exactly one brand's folder: a "manage" pass can never empty a brand.
    const id = /^clients\/([^/]+)\/$/.exec(pass.k)?.[1];
    if (pass.o !== 'brand' || !id || !ID.test(id)) return json({error: 'not allowed'}, 403);
    const {action} = await request.json();
    const note = `clients/${id}/_brand.txt`;
    const files = async () => (await listAll(B, `clients/${id}/`)).filter((k) => k !== note);
    if (action === 'count') return json({files: (await files()).length});
    if (action === 'delete') {
      await removeAll(B, await files());
      return json({files: (await files()).length});
    }
    if (action === 'forget') {
      const left = (await files()).length;
      if (left) return json({error: 'this brand still has files', files: left}, 409);
      const stored = await B.get(INDEX);
      const index = stored ? await stored.json() : {};
      if (index[id] !== undefined) {
        delete index[id];
        await B.put(INDEX, JSON.stringify(index, null, 2), {httpMetadata: {contentType: 'application/json'}});
      }
      await B.delete(note);
      return json({files: 0});
    }
    return json({error: 'bad request'}, 400);
  }
  return json({error: 'not found'}, 404);
}

export default {
  async fetch(request, env) {
    const origin = request.headers.get('origin');
    const cors = origin && (env.ALLOWED_ORIGINS || '').split(/\s+/).includes(origin)
      ? {'access-control-allow-origin': origin, vary: 'Origin'} : {vary: 'Origin'};
    if (request.method === 'OPTIONS')
      return new Response(null, {status: 204, headers: {...cors,
        'access-control-allow-methods': 'GET, HEAD, PUT, POST, DELETE',
        'access-control-allow-headers': 'content-type, range', 'access-control-max-age': '86400'}});
    const json = (body, status = 200) => new Response(JSON.stringify(body),
      {status, headers: {'content-type': 'application/json', 'cache-control': 'no-store'}});
    let res;
    try {
      res = await handle(request, env, new URL(request.url), json);
    } catch (e) {
      // R2 says why (e.g. an upload that no longer exists); never echo the request, which holds the pass.
      console.error('client-files', request.method, e?.message);
      res = json({error: 'storage error'}, 500);
    }
    for (const [k, v] of Object.entries(cors)) res.headers.set(k, v);
    return res;
  },
};
