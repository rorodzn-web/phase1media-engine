"""Markdown summary of a p1m render report (used by scripts/cloud_acceptance.sh)."""
import json
import sys

r = json.load(open(sys.argv[1]))
c = r.get("composite") or {}
print(f"\n- render: {r.get('seconds')} s total, remotion {c.get('remotion_seconds')} s, frames {r.get('frames')}")
for m in c.get("masks", []):
    print(f"- mask {m['id']} {m['range']}: {m['seconds']} s, flagged {m['flagged_ranges']}")
v = r.get("validation", {})
bad = "; ".join(f"{x['name']}: {x['detail']}" for x in v.get("checks", []) if not x.get("ok"))
print(f"- validation: {'PASSED' if v.get('ok') else 'FAILED'}" + (f"; {bad}" if bad else ""))
for w in c.get("warnings", []):
    print(f"- warning: {w}")
