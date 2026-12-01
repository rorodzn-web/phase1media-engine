"""Base v2 for EyeFly v2 (Swiss Split): two sources so the head breakout holds on every card frame.
Card scenes play talking_head_eyefly_cardplate (every frame in the card layout: SAM 2 never has to track across a
layout cut); full-screen lines play talking_head_eyefly_vplate. Same pacing cut and timing as base v2 (clips split
only where the layout changes; captions are in timeline time and do not move).
Run: ..\..\.venv\Scripts\python.exe -I make_base_v2.py   (prints the saved version = BASE for the plan)"""
import json
from pathlib import Path

from p1m.project import Project
from p1m.timeline.store import TimelineStore

HERE = Path(__file__).parent
SCH = json.loads((HERE / "schedule.json").read_text())
proj = Project.open("eyefly-swiss")
st = TimelineStore(proj)
tl = st.load(2)
PJ = json.loads((HERE / "project.json").read_text())
base_src = tl.sources["talking_head_eyefly_splitplate"]
for sid in ("talking_head_eyefly_cardplate", "talking_head_eyefly_vplate"):
    info = PJ["sources"][sid]
    tl.sources[sid] = base_src.model_copy(update={"path": info["linked"], "proxy": f"proxies\{sid}_720p.mp4",
                                                  "duration": info["duration"]})
# layout runs (merge consecutive scenes with the same mode), split at the pacing cuts
runs = []
for sc in SCH["scenes"]:
    if runs and runs[-1][2] == sc["mode"]:
        runs[-1][1] = sc["end"]
    else:
        runs.append([sc["start"], sc["end"], sc["mode"]])
proto = tl.clips[0]
clips, k = [], 0
for a, b, mode in runs:
    for src_in, src_out, t0 in SCH["clips"]:
        t1 = t0 + (src_out - src_in)
        lo, hi = max(a, t0), min(b, t1)
        if hi - lo < 1e-3:
            continue
        k += 1
        sid = "talking_head_eyefly_cardplate" if mode == "split" else "talking_head_eyefly_vplate"
        clips.append(proto.model_copy(update={"id": f"c{k:03d}", "source": sid,
                                              "src_in": round(src_in + lo - t0, 4), "src_out": round(src_in + hi - t0, 4),
                                              "label": f"{mode} {lo:.2f}-{hi:.2f}"}))
tl.clips = clips
assert abs(sum(c.src_out - c.src_in for c in clips) - SCH["end"]) < 0.01
tl = st.save(tl, "base v2: card scenes from the card-only plate, full-screen lines from the 9:16 plate (2 sources)")
print("saved", [(c.id, c.source[-9:], c.src_in, c.src_out) for c in tl.clips])
