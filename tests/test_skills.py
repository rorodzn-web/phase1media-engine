"""P2 skills system: structure, router coverage, and that skills only cite commands/effects/files that exist."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / ".claude" / "skills"
ROUTER = "phase1media-master"


def _skills() -> dict[str, str]:
    out = {}
    for d in sorted(SKILLS.iterdir()):
        if d.is_dir() and (d / "SKILL.md").exists():
            out[d.name] = (d / "SKILL.md").read_text(encoding="utf-8")
    return out


def _front(md: str) -> dict:
    m = re.match(r"^---\n(.*?)\n---\n", md, re.S)
    assert m, "missing YAML front matter"
    return dict(re.findall(r"^(\w+):\s*(.+)$", m.group(1), re.M))


ALL = _skills()


def test_expected_skills_present():
    for name in (ROUTER, "premium-reel", "p1m1", "phase1media-style", "phase1media-editor", "p1m-sound",
                 "p1m-motion", "p1m-reference-analysis", "p1m-cloud-job"):
        assert name in ALL, name


@pytest.mark.parametrize("name", sorted(ALL))
def test_front_matter(name):
    fm = _front(ALL[name])
    assert fm.get("name") == name
    assert 80 <= len(fm.get("description", "")) <= 1024, f"{name}: description length {len(fm.get('description',''))}"


def test_router_covers_every_skill_and_only_real_ones():
    router = ALL[ROUTER]
    for name in ALL:
        if name != ROUTER:
            assert f"`{name}`" in router or f"**{name}**" in router, f"router does not route to {name}"
    cited = set(re.findall(r"\*\*((?:p1m|phase1media|premium)[\w-]*)\*\*", router))
    cited |= set(re.findall(r"`((?:p1m-|phase1media-|premium-)[\w-]+)`", router))
    assert cited - set(ALL) <= {"phase1media-engine"}, cited - set(ALL)


@pytest.mark.parametrize("name", sorted(ALL))
def test_no_machine_specific_engine_paths(name):
    # the cloud clones the repo elsewhere; PC-only source folders may be named but must say so
    assert "Z:\\Phase1Media-Editor\\phase1media" not in ALL[name]
    for line in ALL[name].splitlines():
        if "Z:\\" in line:
            assert "PC" in line or "owner" in line, f"{name}: unexplained absolute path: {line.strip()}"


PLANNED = {"analyze-ref"}  # integration plan P5; skills cite it only as "not built yet"


def _cli_commands() -> set[str]:
    from p1m.cli import main
    names = set()

    def walk(cmd, prefix=""):
        for n, c in getattr(cmd, "commands", {}).items():
            names.add(prefix + n)
            walk(c, prefix + n + " ")
    walk(main)
    return names


@pytest.mark.parametrize("name", sorted(ALL))
def test_cited_cli_commands_exist(name):
    cmds = _cli_commands()
    top = {c.split()[0] for c in cmds} | PLANNED
    for m in re.finditer(r"`p1m ([a-z][\w-]*)(?: ([a-z][\w-]*))?", ALL[name]):
        first, second = m.group(1), m.group(2)
        assert first in top, f"{name}: `p1m {first}` is not a CLI command"
        sub = {c.split()[1] for c in cmds if c.startswith(first + " ")}
        if sub and second and not second.startswith("<"):
            assert second in sub or second in ("--help",), f"{name}: `p1m {first} {second}` is not a subcommand"


@pytest.mark.parametrize("name", ["p1m-motion", "premium-reel", ROUTER])
def test_cited_effects_exist(name):
    from p1m.graphics.effects import META
    known_non_effects = {"glow_light", "move", "make_plan", "hero", "add_effect", "add_graphic", "update_graphic",
                         "shift_graphic", "remove_graphic", "behind_subject", "sunset_deep", "electric_deep"}
    for m in re.finditer(r'"effect":"(\w+)"', ALL[name]):
        assert m.group(1) in META, f"{name}: effect {m.group(1)} not in registry"
    if name == "p1m-motion":
        cats = re.search(r"- Categories:(.*?)\n- Apply", ALL[name], re.S).group(1)
        for eid in re.findall(r"([a-z_]+)(?=[,;*\n]|\*\*)", cats):
            if "_" in eid and eid not in known_non_effects:
                assert eid in META, f"p1m-motion lists unknown effect {eid}"


def test_sound_skill_files_exist():
    lib = ROOT / "library" / "sfx"
    for f in set(re.findall(r"`(real/[\w.-]+\.(?:wav|mp3))`", ALL["p1m-sound"])):
        r = re.match(r"(.*_)(\d\d)\.\.(\d\d)(\.\w+)$", f)  # range: name_01..06.wav
        files = [f"{r[1]}{i:02d}{r[4]}" for i in range(int(r[2]), int(r[3]) + 1)] if r else [f]
        for x in files:
            assert (lib / x).exists(), x
    for f in set(re.findall(r"`([\w-]+\.(?:wav|mp3))`", ALL["p1m-sound"])):
        assert (lib / "real" / f).exists() or (lib / f).exists(), f
