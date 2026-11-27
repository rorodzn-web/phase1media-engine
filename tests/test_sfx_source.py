"""P1 licensed real-SFX sourcing: licence gate, manifest/index, credits, hit slicing (offline - no network)."""
import json
import wave
from pathlib import Path

import numpy as np
import pytest

from p1m import sfx_source as S
from p1m.util import P1MError

CC0_PAGE = '<a href="https://creativecommons.org/publicdomain/zero/1.0/">Creative Commons 0</a>'
BY_PAGE = '<a rel="license" href="http://creativecommons.org/licenses/by/4.0/">Attribution 4.0</a>'
NC_PAGE = '<a href="http://creativecommons.org/licenses/by-nc/4.0/">Attribution NonCommercial 4.0</a>'


def test_licence_gate_accepts_matching_page():
    assert S.check_licence_page(CC0_PAGE, "cc0")["ok"]
    assert S.check_licence_page(BY_PAGE, "by")["ok"]


def test_licence_gate_rejects_mismatch_forbidden_and_disallowed():
    assert not S.check_licence_page(BY_PAGE, "cc0")["ok"]          # aggregator said CC0, page says BY
    assert not S.check_licence_page(NC_PAGE, "by")["ok"]           # NC on the page wins
    assert not S.check_licence_page(CC0_PAGE, "by-nc")["ok"]       # never allowed
    assert not S.check_licence_page("<html>no licence here</html>", "cc0")["ok"]


def test_search_rejects_disallowed_licence_filter():
    with pytest.raises(P1MError):
        S.search("tap", ("cc0", "by-nc"))


def test_fetch_refuses_unverified_and_writes_manifest_when_verified(tmp_path, monkeypatch):
    item = {"id": "x", "title": "Tap", "creator": "someone", "license": "cc0", "license_version": "1.0",
            "license_url": "u", "attribution": "Tap by someone (CC0)", "provider": "freesound", "source": "freesound",
            "landing_url": "https://freesound.org/people/x/sounds/1/", "url": "https://cdn/x/1-hq.mp3",
            "filetype": "mp3", "filesize": 3, "duration": 0.3}
    pages = {item["landing_url"]: NC_PAGE.encode()}
    monkeypatch.setattr(S, "_get", lambda url, timeout=30: pages.get(url, b"abc"))
    with pytest.raises(P1MError):
        S.fetch(item, tmp_path, "tap", ["tap"])                     # page shows NC -> refused, nothing written
    assert not (tmp_path / "real").exists() or not list((tmp_path / "real").glob("*.mp3"))
    pages[item["landing_url"]] = CC0_PAGE.encode()
    m = S.fetch(item, tmp_path, "tap", ["tap", "text"], "single tap")
    assert m["licence"] == "CC0-1.0" and m["licence_confirmed"] and len(m["sha256"]) == 64
    assert json.loads((tmp_path / "real" / "manifest" / "tap.json").read_text())["page_url"] == item["landing_url"]
    idx = json.loads((tmp_path / "index.json").read_text())
    assert idx[-1]["file"] == "real/tap.mp3" and idx[-1]["license"] == "CC0-1.0"


def test_credits_flags_attribution_only_for_cc_by(tmp_path):
    (tmp_path / "index.json").write_text(json.dumps([
        {"file": "pop.wav", "tags": [], "license": "CC0 - generated", "source": "self-generated"},
        {"file": "real/a.mp3", "tags": [], "license": "CC0-1.0", "source": "https://a", "creator": "A"},
        {"file": "real/b.mp3", "tags": [], "license": "CC-BY-4.0", "source": "https://b", "attribution": "B by C"}]))
    txt = S.credits(tmp_path)
    assert "pop.wav" not in txt and "real/a.mp3" in txt
    assert "B by C - CC-BY-4.0 - https://b - **attribution required**" in txt


def test_find_hits_locates_synthetic_taps():
    sr = 48000
    x = np.zeros(sr * 2, np.float32)
    rng = np.random.default_rng(0)
    for t in (0.2, 0.55, 0.9, 1.4):
        i = int(t * sr)
        x[i:i + 480] += (rng.standard_normal(480) * np.exp(-np.arange(480) / 60)).astype(np.float32)
    hits = [h / sr for h in S.find_hits(x, sr)]
    assert len(hits) == 4 and all(abs(a - b) < 0.01 for a, b in zip(hits, (0.2, 0.55, 0.9, 1.4)))


def test_sam2_cpu_fallback_model(monkeypatch):
    """P0 cloud: CPU-only hosts never try SAM 2 large/base_plus; override via P1M_SAM2_CPU_MODEL."""
    from p1m.masking.sam2_masks import effective_model
    monkeypatch.delenv("P1M_SAM2_CPU_MODEL", raising=False)
    assert effective_model("large", cuda=True) == "large"
    assert effective_model("large", cuda=False) == "small"
    assert effective_model("tiny", cuda=False) == "tiny"
    monkeypatch.setenv("P1M_SAM2_CPU_MODEL", "tiny")
    assert effective_model("base_plus", cuda=False) == "tiny"
    monkeypatch.setenv("P1M_SAM2_CPU_MODEL", "huge")
    with pytest.raises(P1MError):
        effective_model("large", cuda=False)
