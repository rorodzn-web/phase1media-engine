"""Full-length base: the auto plan's pacing cut (v1: 3 clips, pauses at 10.12 and 29.10 removed, 32.68 s) with its
camera moves / SFX removed and captions hidden (make_plan.py draws every word). Run: python -I make_base_full.py"""
from p1m.project import Project
from p1m.timeline import ops
from p1m.timeline.store import TimelineStore

st = TimelineStore(Project.open("eyefly-reel"))
tl = st.load(1)
tl = ops.set_output(tl, width=1080, height=1920)
tl = ops.remove_camera_moves(tl, 0.0, 100.0)
for s in list(tl.audio.sfx):
    tl, _ = ops.remove_sfx_near(tl, s.at)
tl = ops.hide_captions(tl, 0.0, 100.0)
tl = st.save(tl, "full base: auto pacing cut (3 clips), no auto camera/sfx, captions hidden")
print("clips", [(c.id, c.src_in, c.src_out) for c in tl.clips])
