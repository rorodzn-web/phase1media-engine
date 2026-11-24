"""Persistent, versioned timeline storage. Every save creates a new immutable version file; nothing is
overwritten. Reverting creates a new version that copies an older one."""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from ..project import Project
from ..util import P1MError, read_json, write_json
from .schema import Timeline


class TimelineStore:
    def __init__(self, project: Project):
        self.project = project
        self.dir = project.dir("timelines")

    def _path(self, v: int) -> Path:
        return self.dir / f"v{v:04d}.json"

    def versions(self) -> list[int]:
        return sorted(int(p.stem[1:]) for p in self.dir.glob("v[0-9][0-9][0-9][0-9].json"))

    def head(self) -> int | None:
        vs = self.versions()
        return vs[-1] if vs else None

    def load(self, version: int | None = None) -> Timeline:
        v = version if version is not None else self.head()
        if v is None:
            raise P1MError("Project has no timeline yet. Run: p1m plan <project>")
        if not self._path(v).exists():
            raise P1MError(f"Timeline version {v} does not exist (have {self.versions()})")
        return Timeline.model_validate(read_json(self._path(v)))

    def save(self, tl: Timeline, message: str) -> Timeline:
        Timeline.model_validate(tl.model_dump())  # full re-validation (cross-field checks)
        new_v = (self.head() or 0) + 1
        data = tl.model_dump(mode="json")
        data["meta"]["parent_version"] = tl.version or None
        data["meta"]["message"] = message
        data["meta"]["created"] = dt.datetime.now().isoformat(timespec="seconds")
        data["version"] = new_v
        write_json(self._path(new_v), data)
        return Timeline.model_validate(data)

    def history(self) -> list[dict]:
        out = []
        for v in self.versions():
            m = read_json(self._path(v))["meta"]
            out.append({"version": v, "created": m.get("created"), "message": m.get("message"),
                        "parent": m.get("parent_version")})
        return out

    def revert(self, version: int) -> Timeline:
        tl = self.load(version)
        return self.save(tl, f"revert to v{version}")

    def diff(self, a: int, b: int) -> list[str]:
        return diff_dicts(self.load(a).model_dump(mode="json"), self.load(b).model_dump(mode="json"))


def diff_dicts(a: Any, b: Any, path: str = "") -> list[str]:
    """Human-readable structural diff. Lists of objects with `id` are matched by id."""
    if path in (".version", ".meta.created", ".meta.parent_version", ".meta.message"):
        return []
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            p = f"{path}.{k}"
            if k not in a:
                out.append(f"+ {p} = {_short(b[k])}")
            elif k not in b:
                out.append(f"- {p}")
            else:
                out += diff_dicts(a[k], b[k], p)
        return out
    if isinstance(a, list) and isinstance(b, list) and all(isinstance(x, dict) and "id" in x for x in a + b):
        ia, ib = {x["id"]: x for x in a}, {x["id"]: x for x in b}
        out = []
        for k in ia.keys() | ib.keys():
            p = f"{path}[{k}]"
            if k not in ia:
                out.append(f"+ {p} {_short(ib[k])}")
            elif k not in ib:
                out.append(f"- {p}")
            else:
                out += diff_dicts(ia[k], ib[k], p)
        return sorted(out)
    if a != b:
        return [f"~ {path}: {_short(a)} -> {_short(b)}"]
    return []


def _short(v: Any, n: int = 90) -> str:
    s = repr(v)
    return s if len(s) <= n else s[: n - 3] + "..."
