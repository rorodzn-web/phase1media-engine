"""Storage backends for `p1m sync`: the vault Worker over HTTPS (cloud/vault/worker.js, in front of R2) and a plain
directory (tests, a NAS or an external drive). Both speak the same small interface: keys are '/'-separated paths.

Configuration (environment):
  P1M_VAULT_URL    https://p1m-vault.<account>.workers.dev  (the deployed Worker)
  P1M_VAULT_TOKEN  the Worker's bearer token. On the PC: a user environment variable. In a cloud session: leave it
                   unset - the token is a network secret on the environment and the proxy adds the header itself.
  P1M_VAULT_DIR    use a directory instead of the Worker (tests / offline mirror)
Standard library only (urllib honours HTTPS_PROXY and SSL_CERT_FILE)."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from ..util import P1MError

PART = 64 * 2**20          # multipart part size (the Worker accepts bodies up to ~95 MB)
SINGLE_MAX = 80 * 2**20    # bigger files go multipart


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


class DirBackend:
    """A directory laid out like the bucket (keys = relative paths)."""

    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.where = str(self.root)

    def _p(self, key: str) -> Path:
        if not key or key.startswith("/") or ".." in key.split("/"):
            raise P1MError(f"bad key {key!r}")
        return self.root / key

    def get_bytes(self, key: str) -> bytes | None:
        p = self._p(key)
        return p.read_bytes() if p.exists() else None

    def put_bytes(self, key: str, data: bytes, sha256: str | None = None) -> None:
        p = self._p(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".part")
        tmp.write_bytes(data)
        os.replace(tmp, p)

    def put_file(self, key: str, path: Path, sha256: str | None = None, log=lambda m: None) -> None:
        p = self._p(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".part")
        shutil.copyfile(path, tmp)
        os.replace(tmp, p)

    def get_file(self, key: str, dest: Path, log=lambda m: None) -> None:
        src = self._p(key)
        if not src.exists():
            raise P1MError(f"{key}: not in the vault")
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        shutil.copyfile(src, tmp)
        os.replace(tmp, dest)

    def list(self, prefix: str = "") -> list[dict]:
        out = []
        for p in sorted(self.root.rglob("*")):
            if p.is_file() and not p.name.endswith(".part"):
                k = p.relative_to(self.root).as_posix()
                if k.startswith(prefix):
                    out.append({"key": k, "size": p.stat().st_size})
        return out


USER_AGENT = "p1m-sync/1 (Phase1Media engine)"


def _body(e: urllib.error.HTTPError) -> str:
    try:
        return e.read(2000).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 - only used for the error message
        return ""


class VaultBackend:
    """The p1m vault Worker (bearer token) in front of the R2 bucket."""

    def __init__(self, url: str, token: str | None = None, retries: int = 4):
        self.url = url.rstrip("/")
        self.where = self.url
        # in a cloud session the proxy replaces this header with the saved network secret
        self.token = token or "injected-by-proxy"
        self.retries = retries

    def _req(self, method: str, path: str, data=None, headers: dict | None = None, length: int | None = None,
             ok404: bool = False):
        # an explicit User-Agent: Cloudflare's bot filter answers 403 (error 1010) to Python's default one
        h = {"Authorization": f"Bearer {self.token}", "User-Agent": USER_AGENT, "Accept": "*/*", **(headers or {})}
        if length is not None:
            h["Content-Length"] = str(length)
        last = None
        for attempt in range(self.retries):
            body = data() if callable(data) else data
            req = urllib.request.Request(self.url + path, data=body, method=method, headers=h)
            try:
                return urllib.request.urlopen(req, timeout=300)
            except urllib.error.HTTPError as e:
                if e.code == 404 and ok404:
                    return None
                detail = _body(e)
                host = urllib.parse.urlparse(self.url).hostname
                if "VAULT_TOKEN secret is not set" in detail:
                    raise P1MError("the vault has no password yet: in cloud/vault run `npx wrangler secret put "
                                   "VAULT_TOKEN`") from None
                if e.code == 401 or (e.code == 403 and '"unauthorized"' in detail):
                    raise P1MError(f"vault refused the password ({e.code}): P1M_VAULT_TOKEN on this machine (or the "
                                   f"network secret for {host} in a cloud environment) must equal the Worker's "
                                   f"VAULT_TOKEN") from None
                if e.code == 403:
                    raise P1MError(f"Cloudflare blocked the request before it reached the vault (403): "
                                   f"{detail[:200]}") from None
                if e.code < 500 and e.code != 429:
                    raise P1MError(f"vault {method} {path}: HTTP {e.code} {detail[:300]}") from None
                last = e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                last = e
            time.sleep(min(30, 2 ** attempt))
        raise P1MError(f"vault {method} {path} failed after {self.retries} tries: {last}")

    @staticmethod
    def _q(key: str) -> str:
        return urllib.parse.quote(key, safe="/")

    def get_bytes(self, key: str) -> bytes | None:
        r = self._req("GET", "/o/" + self._q(key), ok404=True)
        return None if r is None else r.read()

    def put_bytes(self, key: str, data: bytes, sha256: str | None = None) -> None:
        h = {"Content-Type": "application/octet-stream"}
        if sha256:
            h["x-sha256"] = sha256
        self._req("PUT", "/o/" + self._q(key), data=data, headers=h, length=len(data)).read()

    def put_file(self, key: str, path: Path, sha256: str | None = None, log=lambda m: None) -> None:
        size = path.stat().st_size
        h = {"Content-Type": "application/octet-stream", **({"x-sha256": sha256} if sha256 else {})}
        if size <= SINGLE_MAX:
            def body():
                return path.read_bytes()
            self._req("PUT", "/o/" + self._q(key), data=body, headers=h, length=size).read()
            return
        up = json.loads(self._req("POST", f"/mpu/{self._q(key)}?action=create", data=b"", headers=h,
                                  length=0).read())
        uid = urllib.parse.quote(up["uploadId"], safe="")
        parts = []
        try:
            with open(path, "rb") as f:
                n = 0
                while True:
                    chunk = f.read(PART)
                    if not chunk:
                        break
                    n += 1
                    r = json.loads(self._req("PUT", f"/mpu/{self._q(key)}?uploadId={uid}&part={n}", data=chunk,
                                             length=len(chunk)).read())
                    parts.append({"partNumber": r["partNumber"], "etag": r["etag"]})
                    log(f"    part {n}: {min(size, n * PART) / 2**20:.0f}/{size / 2**20:.0f} MB")
            body = json.dumps({"parts": parts}).encode()
            self._req("POST", f"/mpu/{self._q(key)}?action=complete&uploadId={uid}", data=body,
                      headers={"Content-Type": "application/json"}, length=len(body)).read()
        except BaseException:
            try:
                self._req("DELETE", f"/mpu/{self._q(key)}?uploadId={uid}").read()
            except Exception:  # best effort: an unfinished upload expires on its own
                pass
            raise

    def get_file(self, key: str, dest: Path, log=lambda m: None) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        r = self._req("GET", "/o/" + self._q(key), ok404=True)
        if r is None:
            raise P1MError(f"{key}: not in the vault")
        with open(tmp, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
        os.replace(tmp, dest)

    def list(self, prefix: str = "") -> list[dict]:
        out, cursor = [], None
        while True:
            q = {"prefix": prefix, **({"cursor": cursor} if cursor else {})}
            d = json.loads(self._req("GET", "/list?" + urllib.parse.urlencode(q)).read())
            out += d["objects"]
            cursor = d.get("cursor")
            if not d.get("truncated") or not cursor:
                return out


def backend_from_env():
    if os.environ.get("P1M_VAULT_DIR"):
        return DirBackend(os.environ["P1M_VAULT_DIR"])
    url = os.environ.get("P1M_VAULT_URL")
    if url:
        return VaultBackend(url, os.environ.get("P1M_VAULT_TOKEN"))
    raise P1MError("no project vault configured: set P1M_VAULT_URL (+ P1M_VAULT_TOKEN on the PC) - see "
                   "cloud/vault/README.md - or P1M_VAULT_DIR for a folder")
