"""Editor rework R2: build the option cards' previews (poster JPG + silent hover loop as MP4 and WebM) from real
engine renders, as listed in scripts/previews_manifest.json.

    .venv/Scripts/python.exe scripts/build_previews.py [--only styles/page_cuts] [--check]

Output: catalog/previews/<group>/<id>.{jpg,mp4,webm} + catalog/previews/index.json (sizes, source render,
footage owner). catalog/previews/ is gitignored: the clips contain client / third-party footage and the engine repo
is public. The Editor app serves them from its own storage (plan R5).

Budget per file: loop <= 1.5 MB, poster <= 250 KB, 540x960, 30 fps, no audio, 0.12 s fade at both ends so the
hover loop doesn't jump."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "scripts" / "previews_manifest.json"
OUT = ROOT / "catalog" / "previews"
W, H = 540, 960
LOOP_MAX, POSTER_MAX = 1_500_000, 250_000
FADE = 0.12


def ffmpeg(*args: str) -> None:
    exe = shutil.which("ffmpeg")
    if not exe:
        sys.exit("ffmpeg not found on PATH")
    r = subprocess.run([exe, "-v", "error", "-y", *args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[-800:])


def source(entry: dict, renders: dict) -> tuple[Path, str]:
    r = renders[entry["src"]]
    if "file" in r:
        p = ROOT / r["file"]
    else:
        p = ROOT / "projects" / r["project"] / "renders" / "previews" / f"{r['project']}_v{entry['v']:04d}_draft.mp4"
    if not p.exists():
        raise FileNotFoundError(f"missing render {p} (render it first)")
    return p, r["footage"]


def build(group: str, oid: str, e: dict, renders: dict) -> dict:
    src, footage = source(e, renders)
    d = OUT / group
    d.mkdir(parents=True, exist_ok=True)
    s, dur = float(e["start"]), float(e["dur"])
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30,"
          f"fade=in:st=0:d={FADE},fade=out:st={dur - FADE:.3f}:d={FADE}")
    mp4, webm, jpg = d / f"{oid}.mp4", d / f"{oid}.webm", d / f"{oid}.jpg"
    for crf in (23, 26, 29, 32):
        ffmpeg("-ss", f"{s}", "-t", f"{dur}", "-i", str(src), "-an", "-vf", vf, "-c:v", "libx264", "-preset", "slow",
               "-crf", str(crf), "-pix_fmt", "yuv420p", "-profile:v", "high", "-movflags", "+faststart", str(mp4))
        if mp4.stat().st_size <= LOOP_MAX:
            break
    for crf in (34, 38, 42):
        ffmpeg("-ss", f"{s}", "-t", f"{dur}", "-i", str(src), "-an", "-vf", vf, "-c:v", "libvpx-vp9", "-crf", str(crf),
               "-b:v", "0", "-row-mt", "1", "-deadline", "good", "-cpu-used", "2", str(webm))
        if webm.stat().st_size <= LOOP_MAX:
            break
    for q in (3, 5, 8):
        ffmpeg("-ss", f"{e['poster']}", "-i", str(src), "-frames:v", "1",
               "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}", "-q:v", str(q), str(jpg))
        if jpg.stat().st_size <= POSTER_MAX:
            break
    return {"group": group, "id": oid, "source": str(src.relative_to(ROOT)), "start": s, "dur": dur,
            "poster_t": e["poster"], "footage": footage,
            "bytes": {"mp4": mp4.stat().st_size, "webm": webm.stat().st_size, "jpg": jpg.stat().st_size}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", action="append", default=[], help="group/id, e.g. styles/page_cuts")
    ap.add_argument("--check", action="store_true", help="only check every catalog card has its files")
    a = ap.parse_args()
    man = json.loads(MANIFEST.read_text(encoding="utf-8"))
    sys.path.insert(0, str(ROOT))
    from p1m.recipes.catalog import catalog
    cat = catalog()
    missing = [f"{g}/{o['id']}" for g in ("styles", "captions", "effects") for o in cat[g] if o["id"] not in man[g]]
    if missing:
        sys.exit(f"no preview recipe for: {', '.join(missing)}")
    index_p = OUT / "index.json"
    index = json.loads(index_p.read_text(encoding="utf-8")) if index_p.exists() else {}
    if not a.check:
        for g in ("styles", "captions", "effects"):
            for oid, e in man[g].items():
                if a.only and f"{g}/{oid}" not in a.only:
                    continue
                index[f"{g}/{oid}"] = build(g, oid, e, man["renders"])
                b = index[f"{g}/{oid}"]["bytes"]
                print(f"  {g}/{oid}: mp4 {b['mp4'] / 1e6:.2f} MB, webm {b['webm'] / 1e6:.2f} MB, jpg {b['jpg'] / 1e3:.0f} KB")
        OUT.mkdir(parents=True, exist_ok=True)
        index_p.write_text(json.dumps(index, indent=1), encoding="utf-8")
    bad = []
    for g in ("styles", "captions", "effects"):
        for o in cat[g]:
            for k in ("poster", "loop", "loop_webm"):
                p = ROOT / "catalog" / o["preview"][k]
                lim = POSTER_MAX if k == "poster" else LOOP_MAX
                if not p.exists() or p.stat().st_size > lim:
                    bad.append(f"{o['preview'][k]} ({'missing' if not p.exists() else f'{p.stat().st_size} B'})")
    total = sum(sum(v["bytes"].values()) for v in index.values())
    print(f"  {len(index)} cards, {total / 1e6:.1f} MB total" + (f"; PROBLEMS: {bad}" if bad else "; all files in budget"))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
