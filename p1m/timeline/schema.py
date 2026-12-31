"""Editing timeline schema (validated with pydantic, exported as JSON Schema to schema/timeline.schema.json).

Conventions
- All times are seconds. Clip `src_in/src_out` are SOURCE times; everything else (camera, captions,
  music, sfx) is TIMELINE (output) time.
- Clips on the primary video track play back-to-back in list order.
- Normalised coordinates are 0..1 (x from left, y from top).
- Every camera move must state a creative `reason` - the engine refuses purposeless zooms.
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SCHEMA_VERSION = "1.0"

Easing = Literal["linear", "ease_in", "ease_out", "ease_in_out", "ease_out_back", "spring", "hold"]
Point = tuple[float, float]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


def _norm_point(v: Point) -> Point:
    if not (0.0 <= v[0] <= 1.0 and 0.0 <= v[1] <= 1.0):
        raise ValueError("normalised point must be within 0..1")
    return v


class Output(Model):
    width: int = Field(1080, ge=16, le=8192)
    height: int = Field(1920, ge=16, le=8192)
    fps: float = Field(30.0, gt=0, le=240)
    background: str = "#000000"

    @field_validator("width", "height")
    @classmethod
    def even(cls, v: int) -> int:
        if v % 2:
            raise ValueError("width/height must be even for yuv420p H.264")
        return v

    @property
    def aspect(self) -> str:
        from math import gcd
        g = gcd(self.width, self.height)
        return f"{self.width // g}:{self.height // g}"


class SourceRef(Model):
    path: str = Field(..., description="ORIGINAL media path (absolute or project-relative). Never modified.")
    proxy: Optional[str] = Field(None, description="Proxy used for draft renders and preview")
    duration: Optional[float] = None
    fps: Optional[float] = None
    has_audio: bool = True
    color_profile: str = Field("rec709", description="rec709 | s-log3 | s-log3-cine | hlg | ... (from ingest)")
    input_lut: Optional[str] = Field(None, description=".cube applied at decode (e.g. Sony S-Log3->709 LUT)")
    input_transform: Optional[Literal["hdr_to_sdr"]] = Field(
        None, description="Built-in colour-managed conversion at decode. 'hdr_to_sdr': HLG/PQ BT.2020 -> SDR BT.709 "
        "(libplacebo BT.2390 tonemap on the GPU, zscale fallback). Set by the planner only when the stream tags declare "
        "HLG/PQ. Ignored when input_lut is set (the LUT is then the whole input transform).")


class Reframe(Model):
    mode: Literal["cover", "contain"] = "cover"
    focus: Point = Field((0.5, 0.5), description="Source point (normalised) kept centred when cropping")

    _v = field_validator("focus")(lambda cls, v: _norm_point(v))


TRANSITION_KINDS = ("dissolve", "flash", "dip_black", "whip_left", "whip_right", "zoom", "glitch", "light_leak",
                    "wipe_left", "wipe_right", "flicker")


class Transition(Model):
    """Visual transition from this clip into the NEXT one, centred on the cut (P4). It borrows `duration/2` of
    handle from each side (the outgoing clip runs past src_out, the incoming one starts before src_in), so the
    timeline, captions and dialogue timing never change; missing handle frames hold the edge frame."""
    kind: Literal[TRANSITION_KINDS] = "dissolve"  # type: ignore[valid-type]
    duration: float = Field(0.3, gt=0.0, le=2.0)
    color: Optional[str] = Field(None, description="flash / light_leak tint (default white / warm orange)")


class SpeedKey(Model):
    u: float = Field(..., ge=0.0, le=1.0, description="position in the clip's OUTPUT duration (0..1)")
    speed: float = Field(..., gt=0.05, le=8.0)


class Clip(Model):
    id: str
    source: str
    src_in: float = Field(..., ge=0)
    src_out: float
    reframe: Reframe = Field(default_factory=Reframe)
    label: Optional[str] = None
    speed: float = Field(1.0, gt=0.05, le=8.0, description="constant playback speed (2 = twice as fast)")
    speed_ramp: list[SpeedKey] = Field(default_factory=list, description=(
        "speed curve over the clip (piecewise linear in output time; overrides `speed`); e.g. "
        "[{u:0,speed:1},{u:0.4,speed:4},{u:0.6,speed:4},{u:1,speed:1}]. Dialogue of ramped clips is muted."))
    transition: Optional[Transition] = Field(None, description="transition into the next clip")
    gain_db: float = Field(0.0, ge=-60, le=12, description="this clip's dialogue level relative to the bus (manual "
                           "edit fader); the bus is still normalised as a whole")
    muted: bool = Field(False, description="silence this clip's dialogue")

    @model_validator(mode="after")
    def check_range(self) -> "Clip":
        if self.src_out <= self.src_in:
            raise ValueError(f"clip {self.id}: src_out must be > src_in")
        if self.speed_ramp and (len(self.speed_ramp) < 2 or self.speed_ramp[0].u != 0 or self.speed_ramp[-1].u != 1
                                or any(b.u <= a.u for a, b in zip(self.speed_ramp, self.speed_ramp[1:]))):
            raise ValueError(f"clip {self.id}: speed_ramp needs increasing u from 0 to 1")
        return self

    @property
    def src_duration(self) -> float:
        return self.src_out - self.src_in

    def _mean_speed(self) -> float:
        k = self.speed_ramp
        if not k:
            return self.speed
        return sum((b.u - a.u) * (a.speed + b.speed) / 2 for a, b in zip(k, k[1:]))

    @property
    def duration(self) -> float:
        """OUTPUT (timeline) duration."""
        return self.src_duration / self._mean_speed()

    @property
    def retimed(self) -> bool:
        return bool(self.speed_ramp) or abs(self.speed - 1.0) > 1e-9

    def src_at(self, tau: float) -> float:
        """Source time shown at output offset tau (seconds from the clip's start)."""
        tau = min(max(tau, 0.0), self.duration)
        if not self.speed_ramp:
            return self.src_in + tau * self.speed
        d, k, acc = self.duration, self.speed_ramp, 0.0
        u = tau / d
        for a, b in zip(k, k[1:]):
            if u <= b.u or b is k[-1]:
                du = min(u, b.u) - a.u
                v_end = a.speed + (b.speed - a.speed) * du / (b.u - a.u)
                return self.src_in + (acc + du * (a.speed + v_end) / 2) * d
            acc += (b.u - a.u) * (a.speed + b.speed) / 2
        return self.src_out

    def tau_at(self, src_t: float) -> float:
        """Inverse of src_at (output offset where source time src_t plays)."""
        src_t = min(max(src_t, self.src_in), self.src_out)
        if not self.speed_ramp:
            return (src_t - self.src_in) / self.speed
        lo, hi = 0.0, self.duration
        for _ in range(48):
            mid = (lo + hi) / 2
            if self.src_at(mid) < src_t:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2


class CameraKey(Model):
    t: float = Field(..., description="timeline seconds")
    scale: float = Field(..., ge=0.5, le=4.0)
    anchor: Point = (0.5, 0.5)
    easing: Easing = Field("ease_in_out", description="easing used to arrive at this key")

    _v = field_validator("anchor")(lambda cls, v: _norm_point(v))


class CameraLock(Model):
    """Face lock ("stabilizer" point-lock on the face): hold the presenter's nose at one screen point for the whole
    move, so the head stays put and the room moves around it. The path comes from analysis/<source>.facelock.json
    (computed on first render, cached). The move's scale still applies (zoom about the locked point)."""
    target: Literal["nose"] = "nose"
    at: Point = Field((0.5, 0.42), description="Output point the nose is held at")
    smoothing: float = Field(0.0, ge=0, le=3.0, description="Seconds of low-pass on the nose path before locking: "
                             "0 = rigid lock (the nose never moves on screen); 0.3-0.8 = a camera operator following "
                             "the head (the nose drifts a little on fast moves and settles back)")
    strength: float = Field(1.0, ge=0, le=1, description="1 = full lock; 0.5 = the frame follows half of the head's "
                            "motion (relative to its mean position in the move)")
    rotate: bool = Field(False, description="Also cancel head roll (keep the eye line level); the room tilts")
    auto_zoom: bool = Field(True, description="Base zoom (constant per clip, never per frame) just large enough that "
                            "the lock never runs into a frame edge; the move's scales multiply it (a x1.2 punch stays "
                            "a x1.2 punch). false = no base zoom: the lock gives way at the frame edges")

    _v = field_validator("at")(lambda cls, v: _norm_point(v))


class CameraMove(Model):
    id: str
    kind: Literal["push_in", "punch_in", "punch_out", "progressive", "keyframes"]
    start: float = Field(..., ge=0)
    end: float
    from_scale: float = Field(1.0, ge=0.5, le=4.0)
    to_scale: float = Field(1.15, ge=0.5, le=4.0)
    anchor: Point = Field((0.5, 0.4), description="Screen point that stays fixed while scaling (e.g. the face)")
    easing: Easing = "ease_in_out"
    ramp: Optional[float] = Field(None, ge=0, description="Seconds to reach to_scale, then hold. "
                                  "Default: whole move for push_in/progressive, 0.12 s for punches")
    keys: Optional[list[CameraKey]] = None
    lock: Optional[CameraLock] = Field(None, description="Face lock: the nose is held at lock.at (anchor ignored)")
    reason: str = Field(..., min_length=3, description="Creative purpose (emphasis, hook, reveal...)")

    _v = field_validator("anchor")(lambda cls, v: _norm_point(v))

    @model_validator(mode="after")
    def check(self) -> "CameraMove":
        if self.end <= self.start:
            raise ValueError(f"camera move {self.id}: end must be > start")
        if self.kind == "keyframes" and not self.keys:
            raise ValueError(f"camera move {self.id}: kind 'keyframes' requires keys")
        return self

    def ramp_seconds(self) -> float:
        if self.ramp is not None:
            return min(self.ramp, self.end - self.start)
        if self.kind in ("punch_in", "punch_out"):
            return min(0.12, self.end - self.start)
        return self.end - self.start


class CaptionWord(Model):
    text: str
    start: float
    end: float
    emphasis: bool = False
    color: Optional[str] = None
    scale: Optional[float] = Field(None, ge=0.3, le=4.0)
    role: Optional[str] = Field(None, description="Typography role (key of CaptionStyle.roles). None = automatic: "
                                "'number' for numerals/currency, 'emphasis' for emphasis words, else base style")
    break_before: bool = Field(False, description="Start a new line before this word (manual stacking)")


class CaptionItem(Model):
    id: str
    start: float
    end: float
    words: list[CaptionWord]
    position: Optional[Point] = Field(None, description="Manual override: normalised centre point")
    style: dict[str, Any] = Field(default_factory=dict, description="Per-item CaptionStyle overrides")
    burn_in: bool = Field(True, description="False = not drawn on the video (a graphic carries these words) but "
                          "still written to the SRT/VTT sidecars")

    @model_validator(mode="after")
    def check(self) -> "CaptionItem":
        if self.end <= self.start:
            raise ValueError(f"caption {self.id}: end must be > start")
        return self


class CaptionBackground(Model):
    color: str = "#000000"
    opacity: float = Field(0.6, ge=0, le=1)
    padding: int = 18


class WordRole(Model):
    """Typography for a class of words inside a caption (mixed-typography layouts: editorial serif keyword,
    italic conversational words, bold numerals...). Unset fields inherit from the CaptionStyle."""
    font_family: Optional[str] = None
    font_weight: Optional[int] = Field(None, ge=100, le=900)
    italic: Optional[bool] = None
    color: Optional[str] = None
    gradient: Optional[list[str]] = Field(None, min_length=2, max_length=4,
                                          description="Vertical fill gradient, top -> bottom (overrides color)")
    scale: Optional[float] = Field(None, ge=0.3, le=4.0, description="Size relative to the style's font_size")
    case: Optional[Literal["upper", "lower", "as_is"]] = None
    outline: Optional[bool] = Field(None, description="False = no outline for this role")
    break_before: bool = Field(False, description="Start a new line at words of this role (stacked hierarchy, e.g. "
                               "'real estate' / 'agent in 2027'); following words continue on that line")


class CaptionFollow(Model):
    """Captions move with the presenter's nose as it moves on screen: the caption's designed position (x 0.5,
    position_y) is where it sits when the nose is at `ref`; it is shifted by (nose on screen - ref) every frame."""
    target: Literal["nose"] = "nose"
    ref: Point = Field((0.5, 0.42), description="Screen point of the nose at which captions sit at their designed "
                       "position (use the camera lock's `at`)")
    strength: float = Field(1.0, ge=0, le=1.5, description="Fraction of the nose motion the captions copy")
    axes: Literal["xy", "x", "y"] = "xy"
    smoothing: float = Field(0.3, ge=0, le=2.0, description="Seconds of zero-phase (Gaussian, no lag) low-pass on "
                             "the caption motion: keeps the head's real moves, removes the tracker's frame-to-frame "
                             "jitter (0 = copy every frame: reads as choppy)")

    _v = field_validator("ref")(lambda cls, v: _norm_point(v))


class CaptionStyle(Model):
    mode: Literal["highlight", "karaoke", "word", "phrase", "reveal"] = Field(
        "highlight", description="reveal = words appear as spoken; layout is fixed for the whole caption page")
    animation: Literal["none", "pop", "fade", "blur_in"] = Field(
        "pop", description="blur_in = blur-to-focus + fade; in reveal mode it applies to each word as it appears")
    font_family: str = "Poppins"
    font_weight: int = Field(700, ge=100, le=900)
    italic: bool = False
    lowercase: bool = Field(False, description="Force lower case (when uppercase is false)")
    roles: dict[str, WordRole] = Field(default_factory=dict, description="Typography roles: 'emphasis' and 'number' "
                                       "apply automatically; other keys are assigned per word via CaptionWord.role")
    line_spacing: float = Field(0.9, ge=0.3, le=2.0, description="Distance between stacked line centres relative to "
                                "their (libass) line heights; < 1 tightens editorial stacks")
    font_size: float = Field(0.075, gt=0, le=0.3, description="libass Fontsize as a fraction of output width. libass "
                             "makes Fontsize the font's OS/2 win line height (Poppins 1.76 em, Anton 1.73 em), not the em")
    uppercase: bool = True
    letter_spacing: float = 0.0
    primary_color: str = "#FFFFFF"
    highlight_color: str = "#FFD400"
    emphasis_color: str = "#FFD400"
    emphasis_scale: float = Field(1.25, ge=1.0, le=3.0)
    emphasis_font_family: Optional[str] = None
    outline_color: str = "#000000"
    outline_width: float = Field(0.006, ge=0, le=0.05, description="Outline thickness as a fraction of output width")
    shadow: float = Field(0.003, ge=0, le=0.05)
    background: Optional[CaptionBackground] = None
    position_y: float = Field(0.66, ge=0, le=1, description="Normalised vertical centre of the caption block")
    max_words: int = Field(3, ge=1, le=12)
    max_chars: int = Field(18, ge=4, le=80)
    end_page_on_emphasis: bool = Field(False, description="Close a caption page after each emphasis word, so the "
                                       "keyword lands as the payoff line of its page (editorial stacks)")
    platform: Literal["reels", "tiktok", "shorts", "generic"] = "reels"
    follow: Optional[CaptionFollow] = Field(None, description="Captions ride the presenter's head: every caption "
                                              "moves with the tracked nose on screen (renders through the compositor)")


class CaptionTrack(Model):
    enabled: bool = True
    style: CaptionStyle = Field(default_factory=CaptionStyle)
    items: list[CaptionItem] = Field(default_factory=list)


class Duck(Model):
    enabled: bool = True
    depth_db: float = Field(10.0, ge=0, le=40)
    attack_ms: float = Field(20.0, gt=0)
    release_ms: float = Field(400.0, gt=0)


class MusicClip(Model):
    id: str
    path: str
    start: float = Field(0.0, ge=0)
    src_in: float = Field(0.0, ge=0)
    duration: Optional[float] = Field(None, gt=0, description="None = until the end of the edit")
    gain_db: float = -16.0
    fade_in: float = Field(0.5, ge=0)
    fade_out: float = Field(1.5, ge=0)
    duck: Duck = Field(default_factory=Duck)
    license: Optional[str] = Field(None, description="Usage-rights note (required for music you did not create)")
    muted: bool = False
    lane: int = Field(0, ge=0, le=31, description="editor track row (UI only; the mix ignores it)")


class SfxEvent(Model):
    id: str
    path: str
    at: float = Field(..., ge=0)
    gain_db: float = -8.0
    pitch: float = Field(0.0, ge=-12, le=12, description="Semitones (varispeed: also changes length)")
    fade_in: float = Field(0.0, ge=0)
    fade_out: float = Field(0.0, ge=0)
    tag: Optional[str] = None
    reason: Optional[str] = None
    muted: bool = False
    lane: int = Field(0, ge=0, le=31, description="editor track row (UI only; the mix ignores it)")


# ------------------------------------------------------------------ Phase 2: compositions (graphics) + masks
Layer = Literal["background", "behind_subject", "foreground", "overlay"]
MOTION_PRESETS = ("none", "fade", "rise", "drop", "slide_left", "slide_right", "scale", "pop", "blur", "wipe_left",
                  "wipe_right", "wipe_up", "wipe_down", "mask_reveal", "typewriter", "draw", "grow", "stretch",
                  "swing", "flip", "zoom_through", "reveal_up")


class Motion(Model):
    """Entrance or exit animation. `unit` splits text into words/chars/lines and staggers them."""
    preset: Literal[MOTION_PRESETS] = "fade"  # type: ignore[valid-type]
    duration: float = Field(0.45, ge=0, le=10)
    delay: float = Field(0.0, ge=0, le=10)
    easing: str = Field("out_cubic", description="named curve (see effects registry: easing), 'bezier(x1,y1,x2,y2)' "
                        "or 'spring(damping,stiffness,mass)'")
    unit: Literal["element", "word", "char", "line"] = "element"
    stagger: float = Field(0.0, ge=0, le=2, description="seconds between consecutive units")
    distance: float = Field(0.04, description="travel as a fraction of the frame (rise/drop/slide)")
    blur: float = Field(0.0, ge=0, le=80, description="peak gaussian blur (px at 1080) during the motion")
    motion_blur: bool = Field(False, description="sample-accumulated motion blur (slower to render)")


class Keyframe(Model):
    t: float = Field(..., ge=0, description="seconds from the element's start")
    x: Optional[float] = None
    y: Optional[float] = None
    scale: Optional[float] = None
    rotation: Optional[float] = None
    rotate_x: Optional[float] = None
    rotate_y: Optional[float] = None
    opacity: Optional[float] = None
    value: Optional[float] = Field(None, description="type-specific animated value (counter, progress...)")
    easing: str = "in_out_cubic"


class Track(Model):
    """Attach an element to something moving in the footage. The engine resolves it per output frame (through the
    camera transform) at render time."""
    target: str = Field(..., description="'face' | 'face_top' | 'subject' | 'subject_top' | 'point:<id>' "
                        "(id of an analysis point track)")
    offset: Point = Field((0.0, 0.0), description="output-normalised offset from the target")
    smoothing: float = Field(0.5, ge=0, le=1)
    lowpass: float = Field(0.0, ge=0, le=2.0, description="Seconds of zero-phase (Gaussian, no lag) low-pass on the "
                           "resolved screen path: removes tracker jitter so the element glides with the subject "
                           "(0.2-0.4 for text riding a head); applied after `smoothing`")


class Quad(Model):
    """Pin an element's box to a four-corner quadrilateral (screen replacement, signs, framed photos): the box
    (x/y/anchor ignored) is drawn at its own width x height and warped with a perspective transform so its corners
    land on the quad. Corner order: top-left, top-right, bottom-right, bottom-left.
    `targets` = four track targets (normally 'point:<id>' from `p1m track-point`, one per screen corner) resolved
    per output frame through the camera transform, like `track`; `corners` = static output-normalised corners, used
    on their own or as the fallback where a target has no data (Studio preview without a prepared job)."""
    corners: Optional[list[Point]] = Field(None, description="[[x,y] x4] TL, TR, BR, BL (output-normalised)")
    targets: Optional[list[str]] = Field(None, description="four track targets, same order as corners")
    smoothing: float = Field(0.3, ge=0, le=1)

    @model_validator(mode="after")
    def check(self) -> "Quad":
        if not self.corners and not self.targets:
            raise ValueError("quad needs corners and/or targets")
        for name in ("corners", "targets"):
            v = getattr(self, name)
            if v is not None and len(v) != 4:
                raise ValueError(f"quad.{name} needs exactly 4 entries (TL, TR, BR, BL)")
        return self


class SfxCue(Model):
    """Sound attached to an element event; expanded into audio events at render time (one source of truth)."""
    on: str = Field("enter", description="'enter' | 'exit' | seconds from element start (e.g. '0.4')")
    tag: Optional[str] = Field(None, description="SFX library tag (first match) - or give `path`")
    path: Optional[str] = None
    gain_db: float = -14.0
    pitch: float = 0.0
    offset: float = Field(0.0, description="seconds relative to the event (negative = anticipate)")
    fade_in: float = 0.0
    fade_out: float = 0.0


class Element(Model):
    """A graphic primitive or group in a composition. Types and their props/style are documented in
    effects/registry.json (category 'primitive'). Children times are relative to the parent's start."""
    id: str
    type: Literal["group", "text", "shape", "line", "arc", "counter", "bar", "chart", "media", "icon", "fx"]
    start: float = Field(..., ge=0)
    end: float
    layer: Layer = "foreground"
    z: int = 0
    x: float = 0.5
    y: float = 0.5
    anchor: Point = (0.5, 0.5)
    width: Optional[float] = Field(None, description="fraction of output width (type-specific meaning)")
    height: Optional[float] = Field(None, description="fraction of output height")
    scale: float = 1.0
    rotation: float = 0.0
    rotate_x: float = 0.0
    rotate_y: float = 0.0
    perspective: Optional[float] = Field(None, description="CSS perspective in px (3D cards); None = flat")
    opacity: float = Field(1.0, ge=0, le=1)
    track: Optional[Track] = None
    quad: Optional[Quad] = Field(None, description="warp the box onto a (tracked) four-corner quad")
    props: dict[str, Any] = Field(default_factory=dict)
    style: dict[str, Any] = Field(default_factory=dict)
    enter: Optional[Motion] = None
    exit: Optional[Motion] = None
    idle: Optional[dict[str, float]] = Field(None, description="looping drift (sway): {float_x, float_y (fractions "
                                             "of W/H), rotate (deg), scale (fraction, e.g. 0.025), period (s), phase "
                                             "(rad, offsets every term)}; starts from rest position at its fastest, "
                                             "so it continues an entrance's ease-out as a slow creep")
    keyframes: list[Keyframe] = Field(default_factory=list)
    sfx: list[SfxCue] = Field(default_factory=list)
    children: list["Element"] = Field(default_factory=list)
    reason: str = Field(..., min_length=3, description="Creative purpose, tied to the dialogue")
    effect: Optional[str] = Field(None, description="registry effect id that built this element")
    effect_params: dict[str, Any] = Field(default_factory=dict)
    lane: int = Field(0, ge=0, le=31, description="editor track row (UI only; `layer` and `z` decide drawing order)")

    @model_validator(mode="after")
    def check(self) -> "Element":
        if self.end <= self.start:
            raise ValueError(f"element {self.id}: end must be > start")
        if self.quad and (self.width is None or self.height is None):
            raise ValueError(f"element {self.id}: a quad element needs width and height (its unwarped box)")
        dur = self.end - self.start
        for c in self.children:
            if c.end > dur + 1e-6:
                raise ValueError(f"element {self.id}: child {c.id} ends after its parent (children use relative time)")
        if self.type == "text" and self.props.get("textfx") is not None:
            from ..graphics.textfx import validate as _textfx
            try:
                _textfx(self.props["textfx"])
            except ValueError as err:
                raise ValueError(f"element {self.id}: {err}") from None
        if self.type == "text" and self.props.get("everyword") is not None:
            from ..graphics.everyword import validate as _everyword
            try:
                _everyword(self.props["everyword"])
            except ValueError as err:
                raise ValueError(f"element {self.id}: {err}") from None
        if self.type == "fx" and self.props.get("hologram") is not None:
            from ..graphics.hologram import validate as _hologram
            try:
                _hologram(self.props["hologram"])
            except ValueError as err:
                raise ValueError(f"element {self.id}: {err}") from None
        return self

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


class MaskPrompt(Model):
    t: float = Field(..., description="SOURCE seconds")
    box: Optional[list[float]] = Field(None, description="[x0,y0,x1,y1] normalised (display orientation)")
    points: list[list[float]] = Field(default_factory=list, description="[[x, y, label]] label 1=subject, 0=not")


class MaskRefine(Model):
    mode: Literal["crisp", "soft"] = Field(
        "crisp", description="crisp (default since 2026-12-12): head close-up SAM 2 pass + sharp edges; "
                             "soft: the pre-2026-12-12 matte (blurrier hair edge)")
    temporal: float = Field(0.25, ge=0, le=1, description="neighbour-frame blend (de-flicker); soft mode used 0.5")
    edge: float = Field(1.0, ge=0, le=3, description="guided-filter edge snap strength (0 = off)")
    choke: float = Field(0.0, ge=-1, le=1, description=">0 shrink, <0 grow")
    feather: float = Field(0.0, ge=0, le=20, description="extra blur, px at 1080 lines; soft mode used 1.0")


class MaskSpec(Model):
    """Subject mask for a source range. Usually created automatically for the ranges that depth effects need;
    add `prompts` to correct it manually (points / boxes at specific source times)."""
    id: str
    source: str
    src_in: float = Field(..., ge=0)
    src_out: float
    model: Literal["large", "base_plus", "small", "tiny"] = "large"
    prompts: list[MaskPrompt] = Field(default_factory=list, description="empty = automatic from the subject track")
    refine: MaskRefine = Field(default_factory=MaskRefine)

    @model_validator(mode="after")
    def check(self) -> "MaskSpec":
        if self.src_out <= self.src_in:
            raise ValueError(f"mask {self.id}: src_out must be > src_in")
        return self


class DialogueSettings(Model):
    gain_db: float = 0.0
    normalize_lufs: Optional[float] = Field(-16.0, description="Target for the dialogue bus; None = no change")
    cut_fade_ms: float = Field(8.0, ge=0, le=200, description="Micro-fades at every cut to avoid clicks")
    highpass_hz: Optional[float] = Field(80.0, description="Rumble filter; None to disable")


class AudioTrack(Model):
    dialogue: DialogueSettings = Field(default_factory=DialogueSettings)
    music: list[MusicClip] = Field(default_factory=list)
    sfx: list[SfxEvent] = Field(default_factory=list)


class ColorSettings(Model):
    apply_input_transforms: bool = Field(True, description="Apply each source's input_lut (log->709)")
    lut: Optional[str] = Field(None, description="Creative look LUT applied after input transforms")


class ExportSettings(Model):
    codec: Literal["h264", "prores"] = "h264"
    crf: int = Field(18, ge=0, le=51)
    preset: str = "medium"
    audio_bitrate: str = "192k"
    loudness_lufs: float = -14.0
    true_peak_db: float = -1.0
    use_proxies: bool = Field(False, description="Draft renders use proxies; finals use originals")
    renderer: Literal["auto", "engine", "remotion"] = Field(
        "auto", description="auto = Remotion compositor when the timeline has graphics, else the engine (libass)")


class Meta(Model):
    created: Optional[str] = None
    message: str = ""
    parent_version: Optional[int] = None
    preset: Optional[str] = None
    notes: list[str] = Field(default_factory=list)


class Timeline(Model):
    schema_version: str = SCHEMA_VERSION
    project: str
    version: int = 0
    output: Output = Field(default_factory=Output)
    sources: dict[str, SourceRef]
    clips: list[Clip]
    camera: list[CameraMove] = Field(default_factory=list)
    captions: CaptionTrack = Field(default_factory=CaptionTrack)
    audio: AudioTrack = Field(default_factory=AudioTrack)
    color: ColorSettings = Field(default_factory=ColorSettings)
    layers: list[str] = Field(default_factory=lambda: ["video", "background", "behind_subject", "subject",
                                                        "foreground", "captions", "overlay"],
                              description="Compositing order (documentation of the fixed stack used by the "
                                          "Remotion compositor; element.layer + element.z place graphics)")
    graphics: list[Element] = Field(default_factory=list, description="Compositions: graphic elements (timeline s)")
    masks: list[MaskSpec] = Field(default_factory=list)
    export: ExportSettings = Field(default_factory=ExportSettings)
    meta: Meta = Field(default_factory=Meta)

    @model_validator(mode="after")
    def check(self) -> "Timeline":
        if not self.clips:
            raise ValueError("timeline needs at least one clip")
        ids = [c.id for c in self.clips]
        if len(ids) != len(set(ids)):
            raise ValueError("clip ids must be unique")
        for c in self.clips:
            if c.source not in self.sources:
                raise ValueError(f"clip {c.id} references unknown source '{c.source}'")
            dur = self.sources[c.source].duration
            if dur is not None and c.src_out > dur + 0.05:
                raise ValueError(f"clip {c.id}: src_out {c.src_out} beyond source duration {dur}")
        moves = sorted(self.camera, key=lambda m: m.start)
        for a, b in zip(moves, moves[1:]):
            if b.start < a.end - 1e-6:
                raise ValueError(f"camera moves {a.id} and {b.id} overlap")
        total = self.duration
        for it in self.captions.items:
            if it.start < -1e-6 or it.end > total + 0.05:
                raise ValueError(f"caption {it.id} [{it.start},{it.end}] outside timeline 0..{total:.3f}")
        for coll in (self.camera, self.audio.sfx, self.audio.music, self.captions.items, self.masks):
            eids = [e.id for e in coll]
            if len(eids) != len(set(eids)):
                raise ValueError("event ids must be unique within each track")
        gids = [e.id for g in self.graphics for e in g.walk()]
        if len(gids) != len(set(gids)):
            raise ValueError("graphic element ids must be unique (including children)")
        for g in self.graphics:
            if g.end > total + 0.05:
                raise ValueError(f"graphic {g.id} ends at {g.end:.2f}s after the timeline ({total:.2f}s)")
        for m in self.masks:
            if m.source not in self.sources:
                raise ValueError(f"mask {m.id} references unknown source '{m.source}'")
        return self

    @property
    def duration(self) -> float:
        return sum(c.duration for c in self.clips)

    def clip_starts(self) -> list[float]:
        out, t = [], 0.0
        for c in self.clips:
            out.append(t)
            t += c.duration
        return out


def json_schema() -> dict:
    return Timeline.model_json_schema()
