// Local emulation of the vault (in-memory R2) for tests and dry runs: node dev_server.mjs [port] [token]
// Prints "READY <url>" when listening.
import {Miniflare} from 'miniflare';
import {fileURLToPath} from 'node:url';
import {dirname, join} from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const port = Number(process.argv[2] || 8787);
const token = process.argv[3] || 'dev-token';
const mf = new Miniflare({
  scriptPath: join(here, 'worker.js'), modules: true, port, host: '127.0.0.1',
  r2Buckets: ['BUCKET'], bindings: {VAULT_TOKEN: token},
});
const url = await mf.ready;
console.log(`READY ${url}`);
process.on('SIGTERM', async () => { await mf.dispose(); process.exit(0); });
