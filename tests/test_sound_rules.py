"""Owner sound rules (2026-12-12): deep tap on running captions, page swish / woosh on hero words, woosh on
graphics, finger snap where the music comes in. Owner files present -> used; missing (cloud) -> CC0 fallback."""
import json

import pytest

from p1m import sound_rules as sr
from p1m.recipes import kit


@pytest.fixture
def owner_lib(tmp_path, monkeypatch):
    """A library/sfx with the owner's cuts present (empty wavs are enough for the rules)."""
    own = tmp_path / "owner"
    own.mkdir()
    entries = []
    for name, peak in [("tap_deep_01", 0.02), ("tap_deep_02", 0.02), ("tap_deep_03", 0.02), ("page_swish", 0.456),
                       ("page_whoosh", 0.4),
                       ("woosh", 0.104), ("finger_snap", 0.059)]:
        (own / f"{name}.wav").write_bytes(b"RIFF")
        entries.append({"file": f"owner/{name}.wav", "tags": ["x"], "license": "owner-supplied", "owner": True,
                        "peak_at": peak})
    (own / "index.json").write_text(json.dumps(entries), encoding="utf-8")
    monkeypatch.setattr(sr, "OWNER_ROOT", tmp_path / "owner")
    sr.owner_index.cache_clear()
    yield tmp_path
    sr.owner_index.cache_clear()


@pytest.fixture
def no_owner(tmp_path, monkeypatch):
    monkeypatch.setattr(sr, "OWNER_ROOT", tmp_path / "owner")
    sr.owner_index.cache_clear()
    yield tmp_path
    sr.owner_index.cache_clear()


def test_owner_sounds_win_and_rotate(owner_lib):
    assert {sr.pick("running_caption_word", k).file for k in range(4)} == {"owner/tap_deep_01.wav"}   # only the 00:08 click
    heroes = [sr.pick("hero_word", k).file for k in range(13)]
    assert heroes[:3] == ["owner/page_swish.wav", "owner/page_whoosh.wav", "owner/woosh.wav"]
    assert all(a != b for a, b in zip(heroes, heroes[1:]))                      # never the same one twice in a row
    assert sr.pick("running_caption_word", 0).gain_db == -19.0                  # owner level
    c = sr.cue("hero_word", 0)
    assert c["offset"] == -0.456 and c["on"] == "enter"                       # the swish peaks on the word
    assert sr.resolve_tag("ui_enter")[0].endswith("woosh.wav")


def test_cloud_falls_back_to_the_cc0_sounds(no_owner):
    p = sr.pick("running_caption_word", 2, gain_shift=-4)
    assert p.file == "real/iphone_typing_caitlin_03.wav" and p.gain_db == -16.0 and not p.owner
    assert sr.pick("ui_enter").file == "real/swoosh_air_qubodup.mp3"
    assert sr.pick("hero_word") is None and sr.cue("hero_word") is None       # recipes keep the old impact
    assert sr.pick("music_start") is None
    assert sr.fallback_for("owner/woosh.wav") == "real/swoosh_air_qubodup.mp3"


def test_snap_only_where_music_follows_silence():
    assert sr.music_snap_times([{"start": 0.0}], 20) == []                    # opens with music: no snap
    assert sr.music_snap_times([{"start": 4.2}], 20) == [4.2]
    assert sr.music_snap_times([{"start": 0.0, "duration": 3.0}, {"start": 6.0}], 20) == [6.0]
    assert sr.music_snap_times([{"start": 0.0, "duration": 3.0}, {"start": 3.2}], 20) == []   # no real gap
    assert sr.music_snap_times([{"start": 4.0, "muted": True}], 20) == []


def test_recipe_kit_uses_the_rules(owner_lib):
    from types import SimpleNamespace
    steps = []
    ctx = SimpleNamespace(taps=[(1.0, -12.0), (1.03, -12.0), (2.0, -16.0)], end=10.0, n_hero_sfx=0, notes=[],
                          tl=SimpleNamespace(audio=SimpleNamespace(music=[{"start": 5.0}])),
                          S=lambda op, why, **a: steps.append((op, a)))
    kit.flush_taps(ctx)
    ats = [a["at"] for _, a in steps]
    assert ats == [0.98, 1.05, 1.98]                         # peak on the onset, >= 70 ms apart
    assert [a["gain_db"] for _, a in steps] == [-19.0, -19.0, -23.0]
    assert all("owner" in a["path"] for _, a in steps)
    assert kit.hero_cue(ctx, -18.0)["path"].endswith("page_swish.wav")
    steps.clear()
    kit.music_snaps(ctx)
    assert len(steps) == 1 and steps[0][1]["at"] == round(5.0 - 0.059, 3) and steps[0][1]["tag"] == "snap"


def test_hero_cue_without_owner_files_is_the_old_impact(no_owner):
    from types import SimpleNamespace
    ctx = SimpleNamespace(n_hero_sfx=0)
    assert kit.hero_cue(ctx, -18.0) == {"on": "enter", "tag": "impact", "gain_db": -18.0}


def test_catalog_publishes_the_rules(owner_lib):
    sec = sr.catalog_section()
    assert [r["event"] for r in sec["rules"]] == ["running_caption_word", "hero_word", "ui_enter", "music_start"]
    assert all(r["owner_sound"] for r in sec["rules"])
    hero = sec["rules"][1]
    assert [s["id"] for s in hero["sounds"]] == ["owner/page_swish.wav", "owner/page_whoosh.wav", "owner/woosh.wav"]
    assert [s["id"] for s in sec["rules"][0]["sounds"]] == ["owner/tap_deep_01.wav"]


def test_every_word_mixes_both_page_whooshes(owner_lib):
    times = [0.7 * k for k in range(24)]
    got = [p.file for p in sr.every_word_big(times)]
    at = [k for k, f in enumerate(got) if f.startswith("owner/")]
    assert [got[k] for k in at] == [sr.EVERY_WORD_WHOOSHES[i % 2] for i in range(len(at))] and 6 <= len(at) <= 10
    assert len({b - a for a, b in zip(at, at[1:])}) > 1                         # not a fixed beat
    assert all(times[b] - times[a] >= sr.EVERY_WORD_APART for a, b in zip(at, at[1:]))
    assert all(f.startswith("ew_word") for f in got if not f.startswith("owner/"))
    assert sr.every_word_big([]) == [] and sr.every_word_big([1.0])[0].owner


def test_every_words_payoff_words_always_get_a_page_whoosh(owner_lib):
    times = [0.14, 0.85, 1.63, 3.58, 4.64, 5.13, 6.64]                          # the owner's own test edit
    got = [p.file for p in sr.every_word_big(times, {2, 6})]
    at = [k for k, f in enumerate(got) if f.startswith("owner/")]
    assert at == [2, 4, 6] or at == [2, 3, 6]
    assert [got[k] for k in at] == [sr.EVERY_WORD_WHOOSHES[i % 2] for i in range(len(at))]
    close = [p.owner for p in sr.every_word_big([0.0, 1.0, 1.3, 4.0], {1, 2})]
    assert close[1] and not close[2]                                            # too close: they share one


def test_every_word_without_the_owners_files_keeps_its_own(no_owner):
    assert all(p.file.startswith("ew_word") for p in sr.every_word_big([0.0, 1.0, 2.0, 3.0]))
