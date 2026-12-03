"""Base: auto pacing cut (5 clips, 32.16 s) with auto camera/SFX removed, captions hidden (plan draws every word),
speaker name corrected (Whisper heard 'Edmonds'; owner's reference build: Eric Edmeades)."""
from p1m.project import Project
from p1m.timeline import ops
from p1m.timeline.store import TimelineStore

st = TimelineStore(Project.open("untitled-edit-1728fdcc-v"))
tl = st.load(1)
tl = ops.set_output(tl, width=1080, height=1920)
tl = ops.remove_camera_moves(tl, 0.0, 100.0)
for s in list(tl.audio.sfx):
    tl, _ = ops.remove_sfx_near(tl, s.at)
tl = ops.set_caption_text(tl, "cap014", ["Eric", "Edmeades"])
tl = ops.hide_captions(tl, 0.0, 100.0)
tl = st.save(tl, "base: auto pacing cut (5 clips), no auto camera/sfx, captions hidden, name fixed")
print("saved", tl.version, "clips", [(c.id, c.src_in, c.src_out) for c in tl.clips], "dur", tl.duration if hasattr(tl,'duration') else '')
