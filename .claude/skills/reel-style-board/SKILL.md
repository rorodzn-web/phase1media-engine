---
name: reel-style-board
description: Turn a reel the owner likes into a style board and a reusable 1:1 style guide. The owner sends a link (Instagram reel/post, TikTok, YouTube Short); download it to a temp folder on Z:, extract EVERY frame, measure it frame by frame (captions, zooms/punch-ins, cuts/transitions, text styling, colour grade, sound), sort frame screenshots into the same sections as the owner's Figma "Editing style training board", write descriptions and rules, run the final check, and publish the board. Use when the owner says /reel-style-board <url>, "make a style board from this reel", "copy this reel's editing style", "analyse this reel I like", or pastes a reel link asking for its style.
argument-hint: <reel url>
---

# Reel → style board (`/reel-style-board <url>`)

Output: a board with the **same sections as the owner's Figma board** (file `3Mcudxf8bCRZyqPyU9K7ZQ`, node `4:2`;
section layout = node `4:4`), filled with **this reel's** frames, plus a style guide that rebuilds the look 1:1 on
new footage. Load `phase1media-master` rules; this is a `p1m-reference-analysis` full-mode job with a board on top.

## 1. Fetch + measure (automatic)
```powershell
p1m ref-board fetch "<url>"          # run from the engine folder (.venv\Scripts\p1m.exe on the PC)
```
Writes `<REFS>/_temp/<id>/`. `<REFS>` is the `References` folder next to the engine (on the owner's PC: Z:\Phase1Media-Editor\References; outside git, never on C:; override with `P1M_REFS`):
- `source.mp4`, `info.json`; `frames\00001.jpg…` = **every frame**, full res (frame N is at `per_frame[N-1].t`);
- `measure.json` / `measure.md`: per-frame luma/contrast/black/white/saturation/tint, frame-to-frame camera
  transform (scale, pan, rotation via ORB), cuts with a transition label (hard, jump_cut, zoom_in_cut, flash,
  dip_black, blur, whip), per-shot zoom/punch-ins/drift/shake and grade, k-means grade palette;
- `sheets\frames_NN.jpg`: contact sheets of every frame (60 per sheet, labelled `#frame time`);
- `analysis\` = `p1m analyze-ref` (OCR text events with colours, size, placement vs face, entrance/exit motion,
  caption lead/lag vs the transcript, SFX candidates). Takes ~3–6 min.
Public posts only; no login, cookies or paid services. Third-party video stays on this PC; never commit it.

## 2. Look at every frame (don't skip)
1. Read `measure.md` and `analysis\findings.md`.
2. Open **every** `sheets\frames_NN.jpg` in order. Note frame numbers for: each caption page in/out, hero words,
   colour changes, UI/graphics, every cut and what kind, each punch-in, the hook beats (0–5 s), CTA.
3. Open full-res frames (`frames\NNNNN.jpg`) for each moment you'll cite, and the 2–4 frames *inside* every
   animation (entrance → settle, exit) to read easing, blur, scale and direction. Trust the transform numbers
   for zoom %, your eyes for style. Check the measured blind spots (p1m-reference-analysis): Difference blends,
   per-letter builds, whip/zoom transitions, fonts (inferred only).
4. Sample hexes from flat letter interiors (record `[frame, x_frac, y_frac]`; the check re-reads the pixel).

## 3. Write `<REFS>/style_boards/<id>/board.json`
```json
{"meta": {"title": "…", "short_title": "2–4 word name", "style_name": "…", "version": "YYYY-MM-DD",
          "source_url": "…", "temp_dir": "<REFS>/_temp/<id>", "summary": "…"},
 "sections": [ {"id": "01", "title": "How to do the captions", "description": "…", "timestamp": "0:00–0:30",
     "breakdown": {"frame": 57, "caption": "…", "annotate": {"what": "…", "why": "…", "how": "…"}},
     "principles": [{"heading": "Typography & emphasis", "body": "…"}, {"heading": "…"}, {"heading": "…"}],
     "reference": [{"frame": 12, "label": "…"}],  "reference_note": "…", "rule": "core rule"},
   {"id": "02", "status": "not_in_reference", "why_not": "…", "rule": "Don't add … in this style"} ],
 "hook_timeline": [{"beat": "01 Immediate attention", "window": "0–0.5 s", "what": "…", "frame": 3}],
 "placement": {"frame": 40, "zones": [{"x":0.08,"y":0.2,"w":0.8,"h":0.1}], "note": "…",
               "table": [{"zone": "…", "use": "…", "measured": "…"}]},
 "palette": [{"name": "…", "hex": "#RRGGBB", "sample": [frame, x, y]}],
 "gradients": [{"name": "…", "from": "#…", "to": "#…"}],
 "type_system": [{"role": "Hero", "treatment": "…", "font": "League Spartan Black (inferred)", "frames": [57]}],
 "rules": [{"rule": "…", "evidence": [57, 58], "confidence": "measured|observed|inferred"}],
 "tokens": {"fonts": {}, "colours": {}, "caption": {}, "motion": {}, "camera": {}, "transitions": {}, "grade": {}, "sound": {}},
 "engine": ["technique → p1m op / effect / Remotion"], "open_questions": ["…"]}
```
Sections (ids are fixed; 01–06 mirror the Figma board, 07–10 are the extra passes):
01 captions · 02 UI listicles · 03 pop-ups, numbers & counters · 04 hooks · 05 text placement & stronger hooks ·
06 complete inspiration board (8–16 frames grouped captions / UI / hooks) · 07 zooms & camera moves ·
08 cuts & transitions · 09 colour grade · 10 sound & pacing.
- Each present section: 1 breakdown frame + WHAT/WHY/HOW, **exactly 3 principle cards** (the Figma headings for
  01–03: Typography & emphasis / Placement & readability / Timing & behavior; Build sequence / Motion & timing /
  Hierarchy & sound; Trigger & purpose / Build & movement / Finish & restraint), 3–9 reference frames, a core rule.
- A technique the reel doesn't use → `"status": "not_in_reference"` + why + a rule ("no UI pills in this style").
  Never pad a section with frames that don't show the technique.
- Numbers in principles come from `measure.json` / `analysis/style.json` (durations in frames @ fps, zoom %,
  cap height % H, lead/lag). Say "measured" vs "observed" vs "inferred".
- `rules`: 10–25 ordered, imperative, each with evidence frames. Look for the repeated pattern, not just the most
  striking example.

## 4. Final check + render
```powershell
p1m ref-board render <REFS>/style_boards/<id>/board.json
```
It fails (exit 2, `check.json`) if a section is missing, a section lacks its breakdown/3 principles/references/
rule, a cited frame doesn't exist, a rule has no evidence, or a sampled hex doesn't match its pixel (ΔE > 14).
Fix and re-run. Then do the human check: read `style_guide.md` top to bottom and confirm the rules don't
contradict each other, the tokens match the principles, every section's frames really show what it says, and
someone could rebuild the reel's look from the guide alone. Open `board.html` and look at it (phone width too).

Outputs in `<REFS>/style_boards/<id>/`: `board.html` (self-contained), `frames\` (cited frames only),
`style_guide.md` (the 1:1 recipe), `style_tokens.json`, `check.json`. Add a line to
`<REFS>/style_boards/INDEX.md` (id, name, url, date, one-line look).

## 5. Deliver
Publish `board.artifact.html` (the page without the document wrapper) as an Artifact; it already follows the page
contract (tokens, dark mode, phone width). `board.html` is the copy to open locally and send the link. Tell the owner the 5–8 defining techniques, what wasn't in the reel, and what's
inferred (fonts). The temp folder can be deleted once the owner is happy (ask first).

## Using a board on a future project
"Edit this like the <name> board" → read `<REFS>/style_boards/<id>/style_guide.md` + `style_tokens.json` and
treat them as the style skill for that edit (authority: owner's words > this board > premium-reel defaults).
Map techniques to engine ops with `premium-reel/references/engine_mapping.md`; say what the engine can't do yet.
Copy techniques only: never the creator's branding, logos, handles or wording.
