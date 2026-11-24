<!-- Original master engine specification, provided by the owner on 2026-11-24 to restore requirements lost in the
     move from the cloud workspace to the local PC. Kept verbatim below this comment: do not edit the specification
     text. Track implementation status in DEVELOPMENT.md ("Master spec checklist"), not here. -->

# PHASE1MEDIA — AI VIDEO EDITING ENGINE
Act as a senior software engineer, professional commercial video editor, motion graphics designer, sound designer, and AI systems architect.
Your objective is to build a complete, modular, reusable AI-powered video editing engine that runs locally on my computer and allows you, Claude Code, to act as my professional video editor.
This is not a slideshow generator, a basic caption generator, or a generic AI video generator. The purpose is to take my actual raw camera footage and transform it into professionally edited, modern, high-retention social media content comparable to the work of skilled editors using Adobe Premiere Pro and After Effects.
I own a real estate media business called Phase1Media. My primary use cases include real estate agent talking-head reels, property showcase videos, cinematic real estate reels, promotional videos, advertisements, and short-form educational content.
## 1. Technical architecture
Use the following technologies where appropriate:

* Remotion and React/TypeScript for video compositions, motion graphics, animations, and rendering.
* Official Remotion Claude Code plugin and agent skills.
* FFmpeg and FFprobe for media processing.
* Faster-Whisper or an equivalent local transcription solution for accurate word-level timestamps.
* SAM 2 or an appropriate video matting model for subject segmentation and masking.
* OpenCV, MediaPipe, or appropriate tracking models for subject and face tracking.
* PySceneDetect or an equivalent solution for scene detection.
* Python for AI and computer vision processing.
* JSON-based editing timelines with a validated schema.

Official resources:
https://www.remotion.dev/docs/agents/
https://www.remotion.dev/docs/agents/skills
https://github.com/facebookresearch/sam2
https://github.com/SYSTRAN/faster-whisper
https://ffmpeg.org/
Inspect my computer's operating system, GPU, available VRAM, CPU, RAM, installed software, and available storage before selecting dependencies and model configurations.
Prioritize local processing, open-source tools, and minimal recurring expenses. Do not introduce paid APIs or cloud services without my approval.
Verify current documentation, compatibility, and commercial licensing requirements before installing dependencies.
## 2. Footage intelligence
Build a media analysis pipeline capable of:

* Inspecting resolution, frame rate, duration, codecs, color space, and audio streams.
* Transcribing spoken dialogue with word-level timestamps.
* Identifying pauses, filler words, repeated takes, and potential dialogue cuts.
* Detecting subjects, faces, and subject positions throughout a clip.
* Tracking subject movement.
* Detecting shot changes and identifying usable B-roll.
* Measuring audio levels and identifying music beats and transients.
* Generating timestamped contact sheets and extracted video frames for you to visually analyze.
* Creating structured media analysis reports that you can reference when making creative editing decisions.

Support high-resolution Sony camera footage, including 4K footage, 10-bit footage, and S-Log3 where decoding and hardware support permit.
Create lightweight editing proxies while preserving links to the original footage for final rendering.
Never modify or overwrite original footage.
## 3. Reference video analysis
Build a system that allows me to provide one or multiple locally available reference videos.
Analyze the references for:

* Overall visual style.
* Cutting frequency and pacing.
* Caption positioning and typography.
* Caption animation techniques.
* Camera zooms and movement.
* Transitions.
* Text placement in front of and behind subjects.
* Sound effect timing.
* Music synchronization.
* Color grading.
* Motion graphics.
* Hook development.
* Visual hierarchy.
* Use of B-roll.
* Overall editing rhythm.

Convert the analysis into a structured editing style profile that can be saved and reused.
Distinguish directly observed characteristics from inferred editing techniques. Do not invent details from inaccessible reference videos.
Do not blindly copy reference videos. Extract their editing principles and apply them appropriately to my footage.
## 4. Camera movement and framing engine
Create reusable, configurable components for:

* Smooth cinematic push-ins.
* Fast punch-in zooms.
* Punch-out zooms.
* Progressive zooms during dialogue.
* Subject-centered zooms.
* Face-tracked framing.
* Dynamic horizontal and vertical repositioning.
* Keyframed camera movement.
* Simulated handheld movement.
* Controlled camera shake.
* Motion blur.
* Speed ramps.
* Freeze frames.
* Automatic vertical reframing.
* Smooth easing and spring-based animations.

Zoom effects must support configurable scale, duration, position, anchor point, easing, and intensity.
Prevent unnecessary cropping of faces and important visual elements.
Do not apply repetitive zooms at arbitrary intervals. Camera movement must have a creative purpose.
## 5. Advanced caption engine
Create a professional caption system supporting:

* Word-by-word synchronized captions.
* Phrase-based captions.
* Active word highlighting.
* Karaoke-style captions.
* Kinetic typography.
* Oversized emphasis words.
* Pop-in animations.
* Scale and bounce animations.
* Sliding and rotating text.
* Blur-to-focus animations.
* Text reveals.
* Variable font sizes within a sentence.
* Multiple fonts, weights, and colors within a phrase.
* Outlines, shadows, gradients, and configurable backgrounds.
* Custom fonts.
* Manual caption positioning and timing overrides.

Captions must be accurately synchronized with speech.
Implement safe zones for Instagram Reels, TikTok, and YouTube Shorts.
Use subject tracking to avoid covering faces or important elements.
Caption layouts should feel custom-designed, not like generic auto-generated subtitles.
## 6. Subject masking and depth compositing
Implement a reusable subject isolation and masking pipeline that allows graphics, captions, and other elements to appear naturally behind a person or object.
The compositing system must support:

* Original footage as the background layer.
* Animated text and graphics as intermediate layers.
* An isolated moving subject as the foreground layer.
* Additional captions and graphics above the foreground subject.

Support:

* Person segmentation.
* Object segmentation.
* Temporal mask tracking.
* Mask edge refinement.
* Feathering.
* Temporal smoothing.
* Occlusion handling.
* Manual mask correction through keyframes, points, or bounding boxes.
* Cached mask generation.
* Transparent foreground video or synchronized mask sequences.

Ensure that masks, footage, camera movement, and graphics remain perfectly aligned during zooms, cropping, and other transforms.
When mask quality is inadequate, flag the affected segment and provide a foreground-text alternative rather than producing distracting visual artifacts.
## 7. Motion graphics and visual effects library
Build modular, parameterized components for:

* Animated headlines.
* Lower thirds.
* Animated callouts.
* Arrows and pointers.
* Animated underlines.
* Graphic shapes.
* Animated counters.
* Price displays.
* Property feature overlays.
* Animated location labels.
* Image and B-roll overlays.
* Split screens.
* Floating elements.
* Picture-in-picture.
* Light flashes.
* Directional blur.
* Mask reveals.
* Swipe transitions.
* Match-cut transitions.
* Whip-pan transitions.
* Custom logo animations.
* Calls to action.

Each effect must be reusable across projects without rewriting its implementation.
Store effect definitions, configurable parameters, recommended use cases, limitations, and preview examples in an effect registry.
## 8. Sound design engine
Build a sound design system that supports:

* Whooshes.
* Pops.
* Clicks.
* Impacts.
* Risers.
* Bass hits.
* Transition sounds.
* Text animation sounds.
* Camera movement sounds.
* Ambient audio.
* Background music.
* Beat-synchronized editing.
* Audio ducking beneath dialogue.
* Dialogue volume normalization.
* Audio fades.
* Noise reduction where appropriate.
* Peak limiting and clipping prevention.

Create an organized local sound effects library with searchable metadata.
Allow sound effects to be assigned to specific timeline events.
Automatically suggest sound effects based on the visual effect and emotional context.
Do not add sounds to every caption or animation. Sound design should complement the edit, not overwhelm it.
Only use music and sound effects that I supply or that have verified appropriate usage rights.
## 9. Color grading
Implement configurable color grading tools and presets for:

* Natural and clean.
* Luxury real estate.
* Warm cinematic.
* Cool cinematic.
* Bright and airy.
* High-contrast social media.
* Neutral talking-head footage.

Support exposure, contrast, highlights, shadows, saturation, white balance, temperature, tint, and LUT application.
Support color-managed S-Log3 conversion when appropriate to the source footage. Do not automatically apply log conversion to footage that is already normalized.
Maintain natural skin tones and realistic property colors.
## 10. Intelligent editing timeline
Create a structured, versioned editing timeline that contains:

* Source footage and source time ranges.
* Cuts.
* Dialogue segments.
* Captions.
* Camera movement keyframes.
* Subject masks.
* Motion graphics.
* Transitions.
* Music.
* Sound effects.
* Color grading.
* Layer ordering.
* Export settings.

You must be able to modify this timeline without rewriting the editing engine.
Store every edit as a separate project with persistent timeline versions.
Allow me to request revisions in natural language, such as:
"Make the first three seconds more engaging."
"Make the captions more minimalistic."
"Put the word LUXURY behind the agent."
"Add a subtle zoom when the agent mentions the price."
"Remove the sound effect at 00:08."
"Make the pacing faster without changing the dialogue."
Only change the relevant portions of the timeline unless a broader revision is requested.
## 11. Editing style presets
Create an extensible preset system with the following initial styles:

1. High-retention talking-head reel.
2. Cinematic real estate showcase.
3. Luxury real estate agent reel.
4. Educational short-form reel.
5. Modern commercial advertisement.
6. Clean professional interview.
7. High-energy promotional reel.

Each preset should define typography, color palette, caption behavior, pacing, camera movement intensity, transition preferences, sound design intensity, and motion graphics style.
Allow reference-video analysis to generate new presets.
Keep the underlying engine independent from the individual presets.
## 12. Preview and export
Use Remotion Studio for initial preview and editing review.
Support:

* Low-resolution draft renders.
* Full-resolution final renders.
* Individual effect previews.
* 9:16 vertical.
* 16:9 horizontal.
* 1:1 square.
* 4:5 portrait.
* 1080p and 4K.
* Configurable frame rates.
* H.264 MP4 exports.
* Optional high-quality intermediate exports where supported.
* Separate caption exports.

Automatically validate the output for audio/video synchronization, missing assets, blank frames, caption timing, clipping, and basic encoding errors.
## 13. Local project management
Create organized directories for:

* Original footage.
* Reference videos.
* Proxies.
* Extracted frames.
* Transcripts.
* Subject masks.
* Fonts.
* Music.
* Sound effects.
* LUTs.
* Editing presets.
* Project timelines.
* Preview renders.
* Final exports.

Provide a simple command-line interface for initializing a project, analyzing footage, generating masks, creating an editing plan, rendering previews, and exporting finished videos.
Implement caching so that transcription, masking, and analysis do not need to run again unnecessarily.
## 14. Development requirements
Do not attempt to build everything as one large, tightly coupled script.
Create a modular architecture where new editing capabilities can be added independently.
Build a working foundation first, then implement the advanced capabilities in verified stages.
Start with:
Phase 1: Environment setup, media ingestion, project structure, transcription, timeline schema, basic captions, zooms, audio layering, and rendering.
Phase 2: Subject tracking, advanced captions, masking, text-behind-subject effects, and motion graphics.
Phase 3: Reference analysis, intelligent editing plans, sound design, color grading, and reusable presets.
Phase 4: Quality assurance, performance optimization, documentation, and Claude Code skill integration.
Create automated tests and sample compositions for every major feature.
Build an effect showcase video demonstrating the available capabilities.
Maintain a development checklist that clearly identifies what is implemented, tested, partially implemented, or still pending.
Do not claim that a feature works unless it has been tested.
Do not substitute placeholder implementations for completed features.
## 15. Final deliverables
Deliver:

* A functional local editing engine.
* All required source code and configuration files.
* Reusable effect components.
* An effect registry.
* A validated editing timeline schema.
* Working editing presets.
* A sample demonstration video.
* Environment setup and installation scripts.
* A README containing exact usage instructions.
* Automated tests.
* A custom Claude Code video editing skill.

Begin by inspecting my environment, designing the technical architecture, and implementing Phase 1.
Do not stop at presenting a theoretical architecture or development plan. Build, execute, test, and verify the actual software.
Autonomous Development Instructions

* Use a modular, production-ready architecture.
* Break development into manageable milestones.
* Maintain a persistent DEVELOPMENT.md file tracking completed tasks, remaining tasks, technical decisions, known issues, and test results.
* Maintain a CLAUDE.md file containing permanent project instructions.
* Implement, execute, and test each feature before marking it complete.
* Create Git checkpoints after each successful milestone.
* Preserve context across sessions through structured documentation.
* Prioritize actual working functionality over theoretical implementation.
* Do not generate placeholder features and mark them as complete.
* Resolve technical issues independently where possible.
* Request my approval before introducing paid services or making destructive system changes.
* If approaching context or usage limits, document the exact continuation point so development can resume without losing progress.
* Build the engine so future video editing tasks require timeline modifications rather than rewriting source code.

Begin development with Phase 1 and verify its functionality before proceeding to subsequent phases.
