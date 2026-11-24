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


class Clip(Model):
    id: str
    source: str
    src_in: float = Field(..., ge=0)
    src_out: float
    reframe: Reframe = Field(default_factory=Reframe)
    label: Optional[str] = None

    @model_validator(mode="after")
    def check_range(self) -> "Clip":
        if self.src_out <= self.src_in:
            raise ValueError(f"clip {self.id}: src_out must be > src_in")
        return self

    @property
    def duration(self) -> float:
        return self.src_out - self.src_in


class CameraKey(Model):
    t: float = Field(..., description="timeline seconds")
    scale: float = Field(..., ge=0.5, le=4.0)
    anchor: Point = (0.5, 0.5)
    easing: Easing = Field("ease_in_out", description="easing used to arrive at this key")

    _v = field_validator("anchor")(lambda cls, v: _norm_point(v))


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


class SfxEvent(Model):
    id: str
    path: str
    at: float = Field(..., ge=0)
    gain_db: float = -8.0
    tag: Optional[str] = None
    reason: Optional[str] = None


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
    layers: list[str] = Field(default_factory=lambda: ["video", "graphics_under", "subject", "captions",
                                                        "graphics_over"])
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
        for coll in (self.camera, self.audio.sfx, self.audio.music, self.captions.items):
            eids = [e.id for e in coll]
            if len(eids) != len(set(eids)):
                raise ValueError("event ids must be unique within each track")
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
