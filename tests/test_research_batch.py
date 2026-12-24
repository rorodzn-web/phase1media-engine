"""The daily batch of hits on Modal: one reel at a time, one bad reel never stops it, always reports the end."""
import json

import pytest

from p1m.jobs import research, research_batch

SPEC = {"base": "https://hq.test/", "batch_id": "b1", "token": "a" * 64}


@pytest.fixture
def hq(monkeypatch):
    """A pretend HQ: hands out `jobs`, records every post."""
    state = {"jobs": [], "posts": [], "claim_code": 200, "loaded": 0, "bad": set()}

    def post(url, auth, body, timeout=30):
        state["posts"].append((url.rsplit("/", 1)[1], auth, body))
        if url.endswith("research-claim"):
            return state["claim_code"], {"job": state["jobs"].pop(0) if state["jobs"] else None}
        return 200, {"ok": True}

    def load():
        state["loaded"] += 1
        return "model"

    def measure(job, log=print, transcriber=None, text_seconds=None):
        assert transcriber == "model"
        if job["job_id"] in state["bad"] or "*" in state["bad"]:
            raise RuntimeError("download: blocked")
        return {"version": 1, "duration_s": 5}

    monkeypatch.setattr(research_batch, "_post", post)
    monkeypatch.setattr(research_batch, "post_retry", post)
    monkeypatch.setattr(research, "reel_transcriber", load)
    monkeypatch.setattr(research, "run", measure)
    return state


def jobs(n, **kw):
    return [{"job_id": f"j{i}", "reel_id": f"r{i}", "token": "b" * 64, "media_url": None, "page_url": "p", **kw}
            for i in range(n)]


def go(**kw):
    return research_batch.run(SPEC, log=lambda *a: None, sleep=lambda s: None, **kw)


def sent(hq, route):
    return [b for r, _, b in hq["posts"] if r == route]


def test_measures_every_reel_with_one_model_and_reports_the_end(hq):
    hq["jobs"] = jobs(3)
    out = go()
    assert (out["measured"], out["failed"], out["note"], hq["loaded"]) == (3, 0, None, 1)
    results = sent(hq, "research-result")
    assert [r["job_id"] for r in results] == ["j0", "j1", "j2"] and all(r["observed"] for r in results)
    assert sent(hq, "research-finish") == [{"batch_id": "b1", **out}]
    assert {a for _, a, _ in hq["posts"]} == {"Bearer " + "a" * 64}


def test_one_bad_reel_is_reported_and_the_rest_go_on(hq):
    hq["jobs"], hq["bad"] = jobs(3), {"j1"}
    out = go()
    assert (out["measured"], out["failed"]) == (2, 1)
    assert sent(hq, "research-result")[1]["error"] == "download: blocked"


def test_stops_knocking_when_everything_fails(hq):
    hq["jobs"], hq["bad"] = jobs(40), {"*"}
    out = go()
    assert out["failed"] == research_batch.MAX_FAILS_IN_A_ROW and "in a row" in out["note"]
    assert len(sent(hq, "research-finish")) == 1


def test_an_empty_queue_or_a_refusal_loads_nothing(hq):
    assert go()["measured"] == 0
    hq["claim_code"] = 401
    assert "401" in go()["note"] and hq["loaded"] == 0


def test_a_reel_handed_back_is_not_tried_twice_in_one_batch(hq):
    hq["jobs"] = jobs(1) * 2
    assert go()["measured"] == 1


def test_stops_taking_reels_when_time_is_up(hq):
    hq["jobs"] = jobs(30)
    ticks = iter(range(0, 10**6, 300))
    out = go(clock=lambda: next(ticks))
    assert out["note"] == "time limit" and out["measured"] < 6


def test_facts_fit_hqs_format_as_json(hq):
    hq["jobs"] = jobs(1)
    go()
    json.dumps(sent(hq, "research-result")[0])


def test_a_broken_speech_tool_counts_as_failed_and_stops_the_batch(hq, monkeypatch):
    """2026-12-24: a library change on Modal broke every transcript, and the reels still passed as measured."""
    hq["jobs"] = jobs(20)
    monkeypatch.setattr(research_batch.research, "run",
                        lambda job, **kw: {"version": 1, "duration_s": 5, "unavailable": ["transcript: open() broke"]})
    out = go()
    assert (out["measured"], out["failed"]) == (0, research_batch.MAX_FAILS_IN_A_ROW)
    assert all(b["error"].startswith("transcript:") and "observed" not in b for b in sent(hq, "result"))


def test_speech_audio_is_read_without_other_libraries(tmp_path):
    import numpy as np
    from p1m.analysis.transcribe import extract_speech_wav, read_speech_wav
    from p1m.util import ffmpeg_base, run
    src = tmp_path / "a.m4a"
    run(ffmpeg_base() + ["-f", "lavfi", "-i", "sine=300:duration=2:sample_rate=44100", "-ac", "2", str(src)])
    audio = read_speech_wav(extract_speech_wav(src, tmp_path / "a.wav"))
    assert audio.dtype == np.float32 and abs(len(audio) / 16000 - 2) < 0.1 and 0.05 < abs(audio).max() <= 1
