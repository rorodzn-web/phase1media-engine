"""Frame extraction and timestamped contact sheets for visual review."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ..util import ffmpeg_base, fmt_tc, run, write_json


def extract_frame(src: str | Path, t: float, dst: str | Path, width: int = 480) -> Path:
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    run(ffmpeg_base() + ["-ss", f"{max(t, 0):.3f}", "-i", str(src), "-frames:v", "1",
                         "-vf", f"scale={width}:-2", "-q:v", "3", str(dst)])
    return dst


def _font(size: int):
    for name in ("DejaVuSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def contact_sheet(src: str | Path, duration: float, out_dir: str | Path, count: int = 16, cols: int = 4,
                  thumb_width: int = 400, times: list[float] | None = None, label: str = "") -> dict:
    """Extract `count` evenly spaced frames (or explicit `times`) and tile them with timecodes."""
    out_dir = Path(out_dir)
    times = times or [duration * (i + 0.5) / count for i in range(count)]
    frames = []
    for i, t in enumerate(times):
        p = extract_frame(src, t, out_dir / f"frame_{i:03d}_{t:08.3f}.jpg", thumb_width)
        frames.append({"t": round(t, 3), "path": str(p)})
    thumbs = [Image.open(f["path"]).convert("RGB") for f in frames]
    tw, th = thumbs[0].size
    rows = (len(thumbs) + cols - 1) // cols
    header = 36
    sheet = Image.new("RGB", (cols * tw, rows * th + header), (16, 16, 16))
    draw = ImageDraw.Draw(sheet)
    font = _font(18)
    draw.text((10, 8), f"{label or Path(src).name}  ({fmt_tc(duration)})", fill=(255, 255, 255), font=font)
    for i, (im, f) in enumerate(zip(thumbs, frames)):
        x, y = (i % cols) * tw, (i // cols) * th + header
        sheet.paste(im, (x, y))
        txt = fmt_tc(f["t"])
        draw.rectangle([x + 4, y + 4, x + 12 + 11 * len(txt), y + 28], fill=(0, 0, 0))
        draw.text((x + 8, y + 6), txt, fill=(255, 220, 0), font=font)
    sheet_path = out_dir / "contact_sheet.jpg"
    sheet.save(sheet_path, quality=88)
    index = {"source": str(src), "sheet": str(sheet_path), "frames": frames}
    write_json(out_dir / "index.json", index)
    return index
