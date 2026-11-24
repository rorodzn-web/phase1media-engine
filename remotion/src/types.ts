// Mirrors p1m/timeline/schema.py (subset used by the preview). Source of truth: schema/timeline.schema.json
export type Easing = 'linear' | 'ease_in' | 'ease_out' | 'ease_in_out' | 'ease_out_back' | 'spring' | 'hold';
export type Point = [number, number];
export type Clip = {id: string; source: string; src_in: number; src_out: number; reframe: {mode: 'cover' | 'contain'; focus: Point}};
export type CameraKey = {t: number; scale: number; anchor: Point; easing: Easing};
export type CameraMove = {id: string; kind: string; start: number; end: number; from_scale: number; to_scale: number;
  anchor: Point; easing: Easing; ramp: number | null; keys: CameraKey[] | null; reason: string};
export type CaptionWord = {text: string; start: number; end: number; emphasis: boolean; color: string | null; scale: number | null};
/** Resolved per-word typography from the engine (p1m.captions.ass.resolve_word), added by remotion-sync. */
export type WordTypo = {text: string; family: string; weight: number; italic: boolean; color: string;
  gradient: string[] | null; scale: number; outline: boolean; role: string | null};
export type CaptionItem = {id: string; start: number; end: number; words: CaptionWord[]; position: Point | null; style: Record<string, unknown>;
  /** engine layout (p1m.captions.ass._Layout.export): shrink-to-fit factor, block centre and per-line centres */
  layout?: {fit: number; x: number; y: number; lines?: {y: number; words: number[]}[]};
  typo?: WordTypo[]};
export type CaptionStyle = {mode: 'highlight' | 'karaoke' | 'word' | 'phrase' | 'reveal'; animation: 'none' | 'pop' | 'fade' | 'blur_in';
  font_family: string; font_weight: number; font_size: number; uppercase: boolean; primary_color: string;
  highlight_color: string; emphasis_color: string; emphasis_scale: number; emphasis_font_family: string | null;
  outline_color: string; outline_width: number; shadow: number; position_y: number;
  background: {color: string; opacity: number; padding: number} | null};
// Written by `p1m remotion-sync`: font files in public/fonts + libass line height (em per Fontsize unit)
export type FontEntry = {family: string; weight: number; italic?: boolean; file: string; line_em: number;
  ascent_em?: number; descent_em?: number};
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
};
