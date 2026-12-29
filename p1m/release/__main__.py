"""`python -m p1m.release ...` = `p1m release ...` (see __init__.py)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import core


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="p1m release")
    ap.add_argument("--root", type=Path, default=core.ROOT, help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("manifest")
    m.add_argument("--write", action="store_true")
    c = sub.add_parser("check")
    c.add_argument("--deep", action="store_true", help="also fingerprint the model files (about 20 s)")
    c.add_argument("--expect", help="the commit this copy must be")
    c.add_argument("--json", action="store_true")
    j = sub.add_parser("job")
    j.add_argument("payload", type=Path)
    a = sub.add_parser("assets")
    a.add_argument("op", choices=["push", "pull", "verify"])
    a.add_argument("--store", type=Path)
    y = sub.add_parser("sync", help="studio PC: fetch the active release next to the current one and switch to it")
    y.add_argument("sha")
    y.add_argument("--home", type=Path, help="the runtime folder (default: engine-runtime next to the engine)")
    s = sub.add_parser("smoke", help="render short test videos with the real styles and check them")
    s.add_argument("clip", type=Path)
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--only", default="")
    o = ap.parse_args(argv)
    root: Path = o.root.resolve()

    if o.cmd == "manifest":
        text, f = core.dump(core.build_manifest(root)), root / core.MANIFEST
        if o.write:
            f.write_text(text, encoding="utf-8", newline="\n")
            print(f"  wrote {f}")
            return 0
        same = f.exists() and f.read_text(encoding="utf-8") == text
        print("  manifest is up to date" if same else "  manifest is out of date: run `p1m release manifest --write` and commit it")
        return 0 if same else 1
    if o.cmd == "check":
        r = core.check(root, deep=o.deep, expect=o.expect)
        if o.json:
            print(json.dumps(r))
        else:
            print(f"  {r['sha'][:7]} {r.get('release') or '(not a named release)'}: {'ok' if r['ok'] else 'NOT ok'}")
            for p in r["problems"]:
                print(f"  problem: {p}")
            for cap, why in (r.get("limits") or {}).items():
                print(f"  can't do {cap}: {why[0]}")
            for g, ids in r["supports"].items():
                print(f"  {g}: {', '.join(ids) or '-'}")
        return 0 if r["ok"] else 1
    if o.cmd == "job":
        try:
            r = core.check_job(json.loads(o.payload.read_text(encoding="utf-8-sig")), root)
        except core.Incompatible as e:
            print(json.dumps({"ok": False, "code": e.code, "problems": e.problems}))
            return 4
        print(json.dumps({"ok": True, "versioned": r is not None, "sha": core.git_sha(root)}))
        return 0
    if o.cmd == "assets":
        if o.op == "verify":
            bad = core._files_ok(root, core.lock(root)["assets"], True)
            print("\n".join(f"  {b}" for b in bad) or "  every private file is the approved one")
            return 1 if bad else 0
        if not o.store:
            ap.error("--store is needed")
        r = (core.push_assets if o.op == "push" else core.install_assets)(o.store, root)
        print(json.dumps(r))
        return 1 if r["missing"] or r.get("wrong") else 0
    if o.cmd == "sync":
        from .pc import SyncError, sync
        try:
            d = sync(o.sha, o.home, log=print)
        except SyncError as e:
            print(f"  not switched: {e}", file=sys.stderr)
            return 1
        print(f"  active: {d}")
        return 0
    from .smoke import run
    return run(o.clip, o.out, [x for x in o.only.split(",") if x], root)


if __name__ == "__main__":
    sys.exit(main())
