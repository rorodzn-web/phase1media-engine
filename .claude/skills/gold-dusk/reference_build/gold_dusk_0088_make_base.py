"""Base cut for gold-dusk-0088 (IMG_0088, 'What if you can give your child something that lasts a lifetime?')
in the Gold Dusk Kinetic board style (References/style_boards/DfSU1lKPC2w/style_guide.md).

v1 (clean_professional_interview preset) came out 1920x1080 with a 1.04 push and a bottom phrase caption. This makes:
  - 1080x1920 output, the preset push removed
  - c001 = src 0.58-3.62 (keeps the 'lifetime?' ring-out to ~3.55)
  - c002 = src 3.62-4.06 at 0.3x: a ~1.5 s tail that sits under the black end card (board: the last lockup holds
    alone on black ~2.4 s), joined to c001 by a cut so the glitch / RGB-split transition has a cut to ride
  - burnt-in captions hidden (the plan draws every word as designed type; SRT/VTT keep the text)
Run: .venv\\Scripts\\python.exe -I projects/gold-dusk-0088/make_base.py
"""
from p1m.project import Project
from p1m.timeline import ops
from p1m.timeline.schema import Clip
from p1m.timeline.store import TimelineStore

st = TimelineStore(Project.open("gold-dusk-0088"))
tl = st.load(1)
tl = ops.set_output(tl, width=1080, height=1920)
tl = ops.remove_camera_moves(tl, 0.0, 100.0)
tl = ops.trim_clip(tl, "c001", src_in=0.58, src_out=3.62)
c2 = tl.clips[0].model_dump()
c2.update(id="c002", src_in=3.62, src_out=4.06, label="end-card tail (slowed, under the black card)")
tl = ops.insert_clip(tl, Clip.model_validate(c2), 1)
tl = ops.set_clip_speed(tl, "c002", speed=0.3)
tl = ops.hide_captions(tl, 0.0, 100.0)
tl = st.save(tl, "Gold Dusk base: 9:16, preset push removed, end-card tail c002 (0.3x), burnt-in captions hidden")
print("saved v", tl.version, "clips", [(c.id, c.src_in, c.src_out, c.speed) for c in tl.clips],
      "starts", tl.clip_starts(), "duration", round(tl.duration, 3))
