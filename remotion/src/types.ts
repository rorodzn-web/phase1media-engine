// Mirrors p1m/timeline/schema.py (subset used by the preview). Source of truth: schema/timeline.schema.json
export type Easing = 'linear' | 'ease_in' | 'ease_out' | 'ease_in_out' | 'ease_out_back' | 'spring' | 'hold';
export type Point = [number, number];
export type Clip = {id: string; source: string; src_in: number; src_out: number; reframe: {mode: 'cover' | 'contain'; focus: Point}};
export type CameraKey = {t: number; scale: number; anchor: Point; easing: Easing};
export type CameraMove = {id: string; kind: string; start: number; end: number; from_scale: number; to_scale: number;
  anchor: Point; easing: Easing; ramp: number | null; keys: CameraKey[] | null; reason: string;
  /** face lock (engine-rendered plate only: the Studio's plain-timeline preview does not apply it) */
  lock?: {target: 'nose'; at: Point; smoothing: number; strength: number; rotate: boolean; auto_zoom: boolean} | null};
export type CaptionWord = {text: string; start: number; end: number; emphasis: boolean; color: string | null; scale: number | null};
/** Resolved per-word typography from the engine (p1m.captions.ass.resolve_word), added by remotion-sync. */
export type WordTypo = {text: string; family: string; weight: number; italic: boolean; color: string;
  gradient: string[] | null; scale: number; outline: boolean; role: string | null};
export type CaptionItem = {id: string; start: number; end: number; words: CaptionWord[]; position: Point | null; style: Record<string, unknown>;
  /** false = a graphic carries these words; not drawn (still in SRT/VTT) */
  burn_in?: boolean;
  /** engine layout (p1m.captions.ass._Layout.export): shrink-to-fit factor, block centre and per-line centres */
  layout?: {fit: number; x: number; y: number; lines?: {y: number; words: number[]}[]};
  /** word mode only: one single-word layout per word, as libass draws them (composite.export_captions) */
  word_layouts?: {fit: number; x: number; y: number; lines?: {y: number; words: number[]}[]}[];
  typo?: WordTypo[]};
export type CaptionStyle = {mode: 'highlight' | 'karaoke' | 'word' | 'phrase' | 'reveal'; animation: 'none' | 'pop' | 'fade' | 'blur_in';
  font_family: string; font_weight: number; font_size: number; uppercase: boolean; primary_color: string;
  highlight_color: string; emphasis_color: string; emphasis_scale: number; emphasis_font_family: string | null;
  outline_color: string; outline_width: number; shadow: number; position_y: number;
  /** captions ride the presenter's nose; offsets arrive per frame in job.tracks.__captions__ */
  follow?: {target: 'nose'; ref: Point; strength: number; axes: 'xy' | 'x' | 'y'; smoothing: number} | null;
  background: {color: string; opacity: number; padding: number} | null};
// ---- Phase 2 compositions (mirror of p1m/timeline/schema.py Element / Motion / Keyframe / Track)
export type Motion = {preset: string; duration: number; delay: number; easing: string; unit: 'element' | 'word' | 'char' | 'line';
  stagger: number; distance: number; blur: number; motion_blur: boolean};
export type Keyframe = {t: number; x?: number | null; y?: number | null; scale?: number | null; rotation?: number | null;
  rotate_x?: number | null; rotate_y?: number | null; opacity?: number | null; value?: number | null; easing: string};
export type TrackSpec = {target: string; offset: [number, number]; smoothing: number};
/** Four-corner pin (TL, TR, BR, BL). Tracked corners arrive in job.tracks as `<id>#q<i>`; `corners` is the static fallback. */
export type QuadSpec = {corners: [number, number][] | null; targets: string[] | null; smoothing: number};
export type ElementT = {
  id: string; type: 'group' | 'text' | 'shape' | 'line' | 'arc' | 'counter' | 'bar' | 'chart' | 'media' | 'icon' | 'fx';
  start: number; end: number; layer: 'background' | 'behind_subject' | 'foreground' | 'overlay'; z: number;
  x: number; y: number; anchor: [number, number]; width: number | null; height: number | null; scale: number;
  rotation: number; rotate_x: number; rotate_y: number; perspective: number | null; opacity: number;
  track: TrackSpec | null; quad?: QuadSpec | null; props: Record<string, any>; style: Record<string, any>; enter: Motion | null; exit: Motion | null;
  idle: Record<string, number> | null; keyframes: Keyframe[]; children: ElementT[]; reason: string; effect: string | null;
};
export type Job = {id: string; width: number; height: number; fps: number; frames: number; plate: string; subjectDir: string;
  subjectFrames: [number, number][]; tracks: Record<string, [number, number, number][]>; fonts: FontEntry[]};

// Written by `p1m remotion-sync`: font files in public/fonts + libass line height (em per Fontsize unit)
export type FontEntry = {family: string; weight: number; italic?: boolean; file: string; line_em: number;
  ascent_em?: number; descent_em?: number; weight_range?: [number, number] | null};
export type Timeline = {
  version: number;
  fonts?: FontEntry[];
  output: {width: number; height: number; fps: number; background: string};
  sources: Record<string, {path: string; proxy: string | null; width?: number; height?: number}>;
  clips: Clip[];
  camera: CameraMove[];
  captions: {enabled: boolean; style: CaptionStyle; items: CaptionItem[]};
  audio: {music: {id: string; path: string; start: number; src_in: number; duration: number | null; gain_db: number;
    fade_in: number; fade_out: number}[]; sfx: {id: string; path: string; at: number; gain_db: number}[]};
  graphics?: ElementT[];
};
