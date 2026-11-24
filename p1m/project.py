"""Project layout. Every edit lives in its own project directory; originals are never modified."""
from __future__ import annotations

import datetime as dt
import os
import re
from dataclasses import dataclass
from pathlib import Path

from .util import P1MError, read_json, write_json

ENGINE_ROOT = Path(__file__).resolve().parent.parent
PROJECTS_ROOT = Path(os.environ.get("P1M_PROJECTS", ENGINE_ROOT / "projects"))
LIBRARY_ROOT = Path(os.environ.get("P1M_LIBRARY", ENGINE_ROOT / "library"))
PRESETS_ROOT = ENGINE_ROOT / "presets"

SUBDIRS = {
    "footage": "footage",          # links/copies of ORIGINAL media (read-only)
    "references": "references",    # reference videos for style analysis
    "proxies": "proxies",
    "frames": "frames",            # extracted frames + contact sheets
    "transcripts": "transcripts",
    "analysis": "analysis",
    "masks": "masks",
    "timelines": "timelines",
    "previews": "renders/previews",
    "exports": "exports",
    "cache": "cache",
}


def slugify(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9_-]+", "-", name.strip()).strip("-").lower()
    if not s:
        raise P1MError("Project name must contain letters or digits")
    return s


@dataclass
class Project:
    root: Path

    @classmethod
    def create(cls, name: str, root: Path | None = None) -> "Project":
        base = Path(root) if root else PROJECTS_ROOT
        proj = cls(base / slugify(name))
        for sub in SUBDIRS.values():
            (proj.root / sub).mkdir(parents=True, exist_ok=True)
        if not proj.meta_path.exists():
            write_json(proj.meta_path, {
                "name": name, "slug": proj.root.name,
                "created": dt.datetime.now().isoformat(timespec="seconds"),
                "sources": {}, "references": {}, "settings": {},
            })
        return proj

    @classmethod
    def open(cls, name_or_path: str | Path, root: Path | None = None) -> "Project":
        p = Path(name_or_path)
        if not (p / "project.json").exists():
            p = (Path(root) if root else PROJECTS_ROOT) / slugify(str(name_or_path))
        if not (p / "project.json").exists():
            raise P1MError(f"No project at {p}. Create it with: p1m init <name>")
        return cls(p)

    def dir(self, key: str) -> Path:
        d = self.root / SUBDIRS[key]
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def meta_path(self) -> Path:
        return self.root / "project.json"

    @property
    def meta(self) -> dict:
        return read_json(self.meta_path)

    def save_meta(self, meta: dict) -> None:
        write_json(self.meta_path, meta)

    def source(self, source_id: str) -> dict:
        srcs = self.meta["sources"]
        if source_id not in srcs:
            raise P1MError(f"Unknown source '{source_id}'. Known: {', '.join(srcs) or 'none'}")
        return srcs[source_id]

    def resolve(self, rel_or_abs: str) -> Path:
        p = Path(rel_or_abs)
        return p if p.is_absolute() else (self.root / p)
