import pytest

from p1m.jobs import research
from p1m.util import P1MError


def w(text, start, end):
    return {"text": text, "start": start, "end": end}


def test_spoken_hook_stops_at_sentence_end():
    words = [w("Stop", 0.2, 0.4), w("paying", 0.4, 0.7), w("rent.", 0.7, 1.0), w("Here's", 1.1, 1.3), w("why", 1.3, 1.5)]
    assert research.spoken_hook(words) == {"text": "Stop paying rent.", "start_s": 0.2, "end_s": 1.0}


def test_spoken_hook_caps_at_six_seconds():
    words = [w(f"w{i}", 0.5 + i * 0.5, 0.9 + i * 0.5) for i in range(20)]
    hook = research.spoken_hook(words)
    assert hook["start_s"] == 0.5
    assert hook["end_s"] <= 0.5 + 6.0 + 0.5


def test_spoken_hook_empty():
    assert research.spoken_hook([]) is None


def test_words_per_minute():
    words = [w("a", i * 0.5, i * 0.5 + 0.4) for i in range(60)]
    assert research.words_per_minute(words) == pytest.approx(60 / (29.9 / 60), rel=0.01)
    assert research.words_per_minute(words[:3]) is None


@pytest.mark.parametrize("url", [
    "https://scontent-lhr11-1.cdninstagram.com/v/x.mp4?oh=1",
    "https://video.xx.fbcdn.net/v/t42/x.mp4",
])
def test_meta_cdn_allowed(url):
    assert research.safe_media_url(url) == url


@pytest.mark.parametrize("url", [
    "http://scontent.cdninstagram.com/x.mp4",          # not https
    "https://evil.com/cdninstagram.com/x.mp4",          # wrong host
    "https://cdninstagram.com.evil.com/x.mp4",          # look-alike host
    "file:///C:/Windows/win.ini",
])
def test_other_hosts_refused(url):
    with pytest.raises(P1MError):
        research.safe_media_url(url)


def test_run_requires_media_url():
    with pytest.raises(P1MError):
        research.run({"reel_id": "x"})


def test_hq_storage_signed_link_allowed():
    url = "https://abcdefgh.supabase.co/storage/v1/object/sign/footage/u/_research/r.mp4?token=x"
    assert research.safe_media_url(url) == url
    with pytest.raises(P1MError):
        research.safe_media_url("https://abcdefgh.supabase.co/rest/v1/secrets")


@pytest.mark.parametrize("url", ["https://evil.com/reel/abc", "https://www.instagram.com/tomferry/", "", None])
def test_page_download_only_for_reel_links(url, tmp_path):
    with pytest.raises(P1MError, match="download:"):
        research.download_page(url, tmp_path)


def test_run_uses_the_page_when_meta_gives_no_video(monkeypatch):
    seen = {}
    monkeypatch.setattr(research, "download_page", lambda url, work, log=print: seen.setdefault("page", url) and (_ for _ in ()).throw(P1MError("download: blocked")))
    with pytest.raises(P1MError, match="download: blocked"):
        research.run({"reel_id": "r", "page_url": "https://www.instagram.com/reel/Dg0sHhcRy9X/"})
    assert seen["page"].endswith("/reel/Dg0sHhcRy9X/")
