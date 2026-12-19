"""Prepare a planned project for White Page: 1080x1920, no auto camera moves / sounds, stock captions hidden (the
style draws every word itself; subtitle files keep them). Saves a new timeline version, nothing is overwritten.
    .venv\\Scripts\\python.exe .claude\\skills\\white-page\\build\\base.py <project> [--from-version N] [--fps 30]"""
import argparse

from p1m.project import Project
from p1m.timeline import ops
from p1m.timeline.store import TimelineStore

ap = argparse.ArgumentParser()
ap.add_argument("project")
ap.add_argument("--from-version", type=int)
ap.add_argument("--fps", type=float)
a = ap.parse_args()
st = TimelineStore(Project.open(a.project))
tl = st.load(a.from_version)
tl = ops.set_output(tl, width=1080, height=1920, fps=a.fps)
tl = ops.remove_camera_moves(tl, 0.0, 1e6)
for s in list(tl.audio.sfx):
    try:
        tl, _ = ops.remove_sfx_near(tl, s.at, 0.01)
    except Exception:  # noqa: BLE001 - already removed with its neighbour
        pass
tl = ops.hide_captions(tl, 0.0, 1e6)
v = st.save(tl, "White Page base: no auto camera / sfx, stock captions hidden")
print("saved version", v if isinstance(v, int) else getattr(v, "version", v), "duration", tl.duration)
