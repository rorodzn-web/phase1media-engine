// p1m vault: a tiny Cloudflare Worker in front of the Phase1Media R2 bucket.
//
// Why: cloud Claude sessions can only hold a secret that the network proxy adds to requests as a header (a bearer
// token); R2's S3 API needs a key that signs every request, which a cloud session cannot keep. This Worker checks a
// bearer token (the Worker secret VAULT_TOKEN) and talks to the bucket through its binding, so every machine (the
// PC, cloud sessions, Lovable jobs) uses one HTTPS endpoint and one token.
//
// Endpoints (all need `Authorization: Bearer <VAULT_TOKEN>`):
//   GET  /o/<key>                     object (supports Range), 404 if missing
//   HEAD /o/<key>                     size / etag / x-sha256
//   PUT  /o/<key>                     upload (body <= 95 MB; larger files use multipart). x-sha256 header is stored
//   POST /mpu/<key>?action=create     -> {uploadId}
//   PUT  /mpu/<key>?uploadId=..&part=N  body = part (5-95 MB, all but the last the same size) -> {partNumber, etag}
//   POST /mpu/<key>?action=complete&uploadId=..   body {parts:[{partNumber, etag}], sha256?} -> {key, size}
//   DELETE /mpu/<key>?uploadId=..     abort a multipart upload
//   GET  /list?prefix=..&cursor=..    -> {objects:[{key,size,etag,uploaded,sha256}], cursor, truncated}
//   GET  /health                      -> {ok:true} (no auth; says nothing about the bucket)
// There is deliberately no DELETE for objects: sync never removes anything (old files cost cents; mistakes cost
// footage). Remove objects in the Cloudflare dashboard if you ever need to.

const enc = new TextEncoder();

function same(a, b) {
  // constant-time comparison of two strings
  const x = enc.encode(a), y = enc.encode(b);
  let d = x.length ^ y.length;
  for (let i = 0; i < Math.max(x.length, y.length); i++) d |= (x[i] ?? 0) ^ (y[i] ?? 0);
  return d === 0;
}

const json = (body, status = 200) =>
  new Response(JSON.stringify(body), {status, headers: {'content-type': 'application/json'}});

function keyOf(url, prefix) {
  const raw = url.pathname.slice(prefix.length);
  const key = decodeURIComponent(raw);
  if (!key || key.startsWith('/') || key.split('/').some((p) => p === '..' || p === '.')) return null;
  return key;
}

function objHeaders(obj) {
  const h = new Headers();
  obj.writeHttpMetadata(h);
  h.set('etag', obj.httpEtag);
  h.set('content-length', String(obj.size));
  h.set('accept-ranges', 'bytes');
  if (obj.customMetadata?.sha256) h.set('x-sha256', obj.customMetadata.sha256);
  return h;
}

function parseRange(header, size) {
  const m = /^bytes=(\d*)-(\d*)$/.exec(header || '');
  if (!m) return null;
  if (m[1] === '' && m[2] !== '') return {suffix: Number(m[2])};
  const offset = Number(m[1]);
  const end = m[2] === '' ? undefined : Number(m[2]);
  return end === undefined ? {offset} : {offset, length: end - offset + 1};
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === '/health') return json({ok: true});
    if (!env.VAULT_TOKEN) return json({error: 'VAULT_TOKEN secret is not set on the Worker'}, 500);
    const auth = request.headers.get('authorization') || '';
    if (!auth.startsWith('Bearer ') || !same(auth.slice(7), env.VAULT_TOKEN)) return json({error: 'unauthorized'}, 401);
    const B = env.BUCKET;

    if (url.pathname === '/list' && request.method === 'GET') {
      const res = await B.list({prefix: url.searchParams.get('prefix') || undefined,
        cursor: url.searchParams.get('cursor') || undefined, limit: 1000, include: ['customMetadata']});
      return json({objects: res.objects.map((o) => ({key: o.key, size: o.size, etag: o.etag,
        uploaded: o.uploaded.toISOString(), sha256: o.customMetadata?.sha256 || null})),
        cursor: res.truncated ? res.cursor : null, truncated: res.truncated});
    }

    if (url.pathname.startsWith('/o/')) {
      const key = keyOf(url, '/o/');
      if (!key) return json({error: 'bad key'}, 400);
      if (request.method === 'GET' || request.method === 'HEAD') {
        if (request.method === 'HEAD') {
          const o = await B.head(key);
          return o ? new Response(null, {headers: objHeaders(o)}) : new Response(null, {status: 404});
        }
        const head = await B.head(key);
        if (!head) return json({error: 'not found', key}, 404);
        const range = parseRange(request.headers.get('range'), head.size);
        const o = await B.get(key, range ? {range} : {});
        const h = objHeaders(o);
        if (range && o.range) {
          const off = o.range.offset ?? (head.size - o.range.length);
          const len = o.range.length ?? (head.size - off);
          h.set('content-range', `bytes ${off}-${off + len - 1}/${head.size}`);
          h.set('content-length', String(len));
          return new Response(o.body, {status: 206, headers: h});
        }
        return new Response(o.body, {headers: h});
      }
      if (request.method === 'PUT') {
        const sha = request.headers.get('x-sha256');
        const o = await B.put(key, request.body, {
          httpMetadata: {contentType: request.headers.get('content-type') || 'application/octet-stream'},
          customMetadata: sha ? {sha256: sha} : undefined});
        return json({key: o.key, size: o.size, etag: o.etag});
      }
      return json({error: 'method not allowed'}, 405);
    }

    if (url.pathname.startsWith('/mpu/')) {
      const key = keyOf(url, '/mpu/');
      if (!key) return json({error: 'bad key'}, 400);
      const action = url.searchParams.get('action');
      const uploadId = url.searchParams.get('uploadId');
      if (request.method === 'POST' && action === 'create') {
        const sha = request.headers.get('x-sha256');
        const m = await B.createMultipartUpload(key, {customMetadata: sha ? {sha256: sha} : undefined});
        return json({key: m.key, uploadId: m.uploadId});
      }
      if (!uploadId) return json({error: 'uploadId required'}, 400);
      const m = B.resumeMultipartUpload(key, uploadId);
      if (request.method === 'PUT') {
        const n = Number(url.searchParams.get('part'));
        if (!Number.isInteger(n) || n < 1 || n > 10000) return json({error: 'bad part number'}, 400);
        const p = await m.uploadPart(n, request.body);
        return json({partNumber: p.partNumber, etag: p.etag});
      }
      if (request.method === 'POST' && action === 'complete') {
        const body = await request.json();
        const o = await m.complete(body.parts);
        return json({key: o.key, size: o.size, etag: o.etag});
      }
      if (request.method === 'DELETE') {
        await m.abort();
        return json({aborted: true});
      }
      return json({error: 'bad multipart request'}, 400);
    }
    return json({error: 'not found'}, 404);
  },
};
