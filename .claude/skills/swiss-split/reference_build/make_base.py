"""Base for EyeFly v2 (Swiss Split): the auto pacing cut (3 clips, identical to eyefly-reel v0008), auto camera / SFX
removed, captions hidden (make_plan.py draws every word). Run: ..\..\.venv\Scripts\python.exe -I make_base.py"""
from p1m.project import Project
from p1m.timeline import ops
from p1m.timeline.store import TimelineStore

st = TimelineStore(Project.open("eyefly-swiss"))
tl = st.load(1)
tl = ops.set_output(tl, width=1080, height=1920)
tl = ops.remove_camera_moves(tl, 0.0, 100.0)
for s in list(tl.audio.sfx):
    tl, _ = ops.remove_sfx_near(tl, s.at)
tl = ops.hide_captions(tl, 0.0, 100.0)
assert [(c.src_in, c.src_out) for c in tl.clips] == [(0.0, 10.12), (10.36, 29.34), (29.66, 33.24)], tl.clips
tl = st.save(tl, "base: auto pacing cut (3 clips), no auto camera/sfx, captions hidden")
print("saved base", [(c.id, c.src_in, c.src_out) for c in tl.clips])
