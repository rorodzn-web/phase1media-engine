"""Build the portable (cloud) P1M1 skill: dist/p1m1-skill.zip, ready to upload as a personal skill in Claude.

The cloud SKILL.md comes from skills_cloud/p1m1/SKILL.md; its {{section:<heading>}} placeholders are filled from the
local skill (.claude/skills/p1m1/SKILL.md) so the style rules have one source of truth. References are generated from
the engine: style profile, effect registry (graphics/typography entries), design tokens, and an example plan.

    python scripts/build_cloud_skill.py            # -> dist/p1m1-skill.zip (+ dist/p1m1/ unpacked)
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

LOCAL = ROOT / ".claude" / "skills" / "p1m1" / "SKILL.md"
TEMPLATE = ROOT / "skills_cloud" / "p1m1" / "SKILL.md"
DIST = ROOT / "dist"
REGISTRY_FIELDS = ("id", "name", "category", "status", "description", "params", "use_cases", "limitations", "avoid",
                   "default_animation", "sfx", "masking", "performance")


def sections(md: str) -> dict[str, str]:
    """'## Heading' -> the heading line + body, up to the next '## '."""
    out = {}
    for block in re.split(r"(?m)^(?=## )", md):
        if block.startswith("## "):
            out[block.splitlines()[0][3:].strip()] = block.strip()
    return out


def render_skill() -> str:
    local = sections(LOCAL.read_text(encoding="utf-8"))
    tpl = TEMPLATE.read_text(encoding="utf-8")

    def fill(m):
        name = m.group(1)
        if name not in local:
            raise SystemExit(f"local skill has no section '## {name}'")
        return local[name]
    text = re.sub(r"\{\{section:(.+?)\}\}", fill, tpl)
    if "{{" in text:
        raise SystemExit("unfilled placeholder in cloud skill")
    return text


def registry() -> list[dict]:
    reg = json.loads((ROOT / "effects" / "registry.json").read_text(encoding="utf-8"))
    entries = reg["effects"] if isinstance(reg, dict) else reg
    keep = []
    for e in entries:
        if not e["id"].startswith("graphics."):
            continue
        keep.append({k: e[k] for k in REGISTRY_FIELDS if k in e} | {"id": e["id"].split(".", 1)[1]})
    return keep


def tokens() -> dict:
    from p1m.graphics import tokens as t
    return {"styles": t.FONTS, "gradients": t.GRADIENTS, "colors": t.COLORS, "shadow_soft": t.SHADOW_SOFT,
            "note": "style = font role for text params; gradient = name or list of hex colours (top -> bottom)"}


def build(out_dir: Path = DIST) -> Path:
    pkg = out_dir / "p1m1"
    if pkg.exists():
        shutil.rmtree(pkg)
    (pkg / "references").mkdir(parents=True)
    (pkg / "SKILL.md").write_bytes(render_skill().replace("\r\n", "\n").encode("utf-8"))  # LF everywhere
    shutil.copy2(ROOT / "styles" / "premium_editorial_reel.json", pkg / "references" / "style_profile.json")
    (pkg / "references" / "effects.json").write_text(json.dumps(registry(), indent=1, ensure_ascii=False), "utf-8")
    (pkg / "references" / "design_tokens.json").write_text(json.dumps(tokens(), indent=1), "utf-8")
    example = ROOT / "skills_cloud" / "p1m1" / "example_plan.json"
    shutil.copy2(example, pkg / "references" / "example_plan.json")
    z = out_dir / "p1m1-skill.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(pkg.rglob("*")):
            if f.is_file():
                zf.write(f, f.relative_to(out_dir).as_posix())
    return z


if __name__ == "__main__":
    z = build()
    with zipfile.ZipFile(z) as zf:
        for i in zf.infolist():
            print(f"  {i.filename:45s} {i.file_size:>8d}")
    print(f"wrote {z}")
