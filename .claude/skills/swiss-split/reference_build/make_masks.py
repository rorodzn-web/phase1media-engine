"""Pin the automatic subject masks as explicit MaskSpecs with a slightly choked, tighter matte edge, so the head
breaking out of the card has no dark backdrop fringe on the light fields (refinement is applied at render; the
cached SAM 2 masks are reused). Run after the batch: ..\..\.venv\Scripts\python.exe -I make_masks.py"""
from p1m.project import Project
from p1m.render.composite import depth_intervals, mask_plan
from p1m.timeline.store import TimelineStore

st = TimelineStore(Project.open("eyefly-swiss"))
tl = st.load()          # latest version
specs = mask_plan(tl, depth_intervals(tl))
for m in specs:
    m.refine.choke = 0.4
    m.refine.feather = 0.6
    m.refine.edge = 1.4
tl.masks = specs
# louder key clicks (owner, 2026-11-30) + voice peaks pushed the AAC true peak to -0.4: limit 0.5 dB lower
tl.export.true_peak_db = -1.5
tl = st.save(tl, "masks pinned (choke 0.4, feather 0.6, edge 1.4); true peak target -1.5 dBTP")
print([(m.id, m.src_in, m.src_out) for m in specs])
