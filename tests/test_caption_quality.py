"""What went wrong on the three test reels of 2026-12-19, so it can't come back: a misheard last word, two sentences
joined, small chest words, pale colours on a white shirt, a word clipped by its own exit, captions on top of each
other, and delivery without anyone noticing."""
import pytest

from p1m.analysis.transcribe import drop_tail_ghosts, normalize, review_words, settle_word
from p1m.jobs.caption_check import check_captions
from p1m.recipes import caption_system as CS
from p1m.recipes import kit
from p1m.recipes.beats import load_beats
from p1m.recipes.context import Ctx, Head
from p1m.timeline.batch import apply_batch
from p1m.timeline.schema import Timeline


def W(text, start, end, prob=1.0):
    return {"text": text, "start": start, "end": end, "prob": prob}


# ---------------------------------------------------------------- the transcript
def _raw(*words):
    return {"language": "en", "duration": 28.5, "segments": [
        {"start": words[0]["start"], "end": words[-1]["end"], "text": "".join(w["text"] for w in words),
         "words": list(words)}]}


def test_words_invented_in_the_added_silence_are_dropped():
    out = drop_tail_ghosts(_raw(W(" will", 28.2, 28.3), W(" do.", 28.3, 28.6), W(" Thank", 30.0, 30.2, 0.2),
                                W(" you.", 30.2, 30.3)), 28.5)
    ws = out["segments"][0]["words"]
    assert [w["text"] for w in ws] == [" will", " do."] and ws[-1]["end"] == 28.5


def test_half_word_after_the_last_sentence_is_dropped_but_a_real_last_word_stays():
    a = drop_tail_ghosts(_raw(W(" do.", 28.0, 28.2), W(" with", 28.2, 28.4, 0.23)), 28.5)
    assert [w["text"] for s in a["segments"] for w in s["words"]] == [" do."]
    b = drop_tail_ghosts(_raw(W(" will", 28.0, 28.2), W(" deal", 28.2, 28.4, 0.28)), 28.5)
    assert len(b["segments"][0]["words"]) == 2                  # mid-sentence: kept, and listed as doubtful instead


def test_two_listens_that_disagree_are_listed_and_the_same_word_spelled_apart_is_not():
    first = [W("no", 0, .2), W("one", .2, .4), W("will", .4, .6), W("deal.", .6, .8, .9), W("On", .8, .9),
             W("TikTok", 1, 1.4)]
    second = [W("no", 0, .2), W("one", .2, .4), W("will", .4, .6), W("do", .6, .8), W("on", .8, .9),
              W("Tik", 1, 1.2), W("-Tok", 1.2, 1.4)]
    r = review_words(first, second)
    assert [(x["heard"], x["alt"], x["status"]) for x in r] == [("deal.", "do", "open")]
    assert review_words([W("um", 0, .1), W("yes", .2, .4)], [W("yes", .2, .4)]) == []
    assert review_words([W("them", 0, .2, 0.19)], None)[0]["why"] == "unsure (19%)"


def test_settling_a_doubt_rewrites_the_word_and_keeps_its_time():
    tr = normalize({**_raw(W("will", 28.0, 28.2), W("deal", 28.2, 28.5, .28)),
                    "review": review_words([W("will", 28.0, 28.2), W("deal", 28.2, 28.5, .28)], None)})
    fixed = settle_word(tr, 0, "do")
    assert fixed["segments"][0]["words"][1] == {"text": "do", "start": 28.2, "end": 28.5, "prob": 1.0}
    assert fixed["review"][0]["status"] == "fixed" and tr["review"][0]["status"] == "open"
    two = settle_word(tr, 0, "do it")["segments"][0]["words"]
    assert [w["text"] for w in two] == ["will", "do", "it"] and two[-1]["end"] == 28.5
    assert settle_word(tr, 0, None)["review"][0]["status"] == "kept"


# ---------------------------------------------------------------- the layout
SPEECH = [("the", .1, .3), ("problem", .32, .8), ("is", .9, 1.0), ("your", 1.1, 1.3), ("product", 1.32, 1.7),
          ("sucks", 1.8, 2.2), ("and", 2.5, 2.6), ("that", 2.62, 2.8), ("hurts", 2.82, 3.2), ("he", 3.3, 3.4),
          ("did", 3.42, 3.6), ("He", 3.7, 3.8), ("left", 3.82, 4.2)]


class _Proj:
    def __init__(self, root):
        self.root, self.meta = root, {"sources": {}}

    def dir(self, name):
        return self.root / name


def _ctx(tmp_path, chin=0.60, luma=None, words=SPEECH):
    tl = Timeline.model_validate({
        "project": "t", "version": 1, "output": {"width": 1080, "height": 1920, "fps": 24},
        "sources": {"a": {"path": "a.mp4"}},
        "clips": [{"id": "c0", "source": "a", "src_in": 0, "src_out": 5}],
        "captions": {"items": [{"id": "cap0", "start": .1, "end": 4.4,
                                "words": [{"text": t, "start": a, "end": b} for t, a, b in words]}]}})
    ctx = Ctx(project=_Proj(tmp_path), tl=tl, end=5.0, width=1080, height=1920, cuts=[],
              words=[{"i": i, "text": t, "start": a, "end": b} for i, (t, a, b) in enumerate(words)])
    k = 1080 / 1920
    ctx.head = lambda t: Head(0.5, 0.28, chin - 0.12 * k, 0.12, True)
    ctx.luma = lambda *a, **kw: luma
    ctx.caption_options = {"look": "gold_page", "color": "neonpink", "finish": "glow", "placement": "sandwich",
                           "words": 3}
    return ctx


BEATS = {"heroes": [{"word": 1, "text": "PROBLEM", "until": 1.05}, {"word": 5, "text": "SUCKS", "until": 2.9},
                    {"word": 8, "text": "HURTS", "until": 3.28}]}


def _draw(ctx, beats=BEATS):
    CS.custom(ctx, load_beats(ctx, beats, "balanced"), "balanced")
    return [s["args"]["element"] for s in ctx.steps if s["op"] == "add_graphic"]


def _big(els, text):
    return next(e for e in els if e["type"] == "text" and e["props"]["spans"][0]["text"] == text)


@pytest.mark.parametrize("chin", [0.55, 0.60, 0.64, 0.70, 0.76])
def test_a_chest_word_is_big_or_goes_behind_the_head(tmp_path, chin):
    ctx = _ctx(tmp_path, chin)
    e = _big(_draw(ctx), "SUCKS")
    sp = e["props"]["spans"][0]
    w = kit.text_w(sp["text"], sp["size"], sp["font"], sp["weight"])
    if e["layer"] == "behind_subject":
        assert any("behind the head" in n for n in ctx.notes)
    else:
        cap, shift = (v * sp["size"] for v in kit.cap_metrics(sp["font"], sp["weight"]))
        assert cap >= CS.CHEST_BIG_CAP or w >= CS.CHEST_BIG_WIDTH
        cap, mid = cap * 1080 / 1920, e["y"] + shift * 1080 / 1920
        assert mid - cap / 2 > chin and mid + cap / 2 <= kit.SAFE_BOTTOM      # never on the chin or the buttons


@pytest.mark.parametrize("chin", [0.55, 0.60, 0.64, 0.70])
@pytest.mark.parametrize("words", [1, 3, 5])
@pytest.mark.parametrize("font", ["anton", "dm_serif", "montserrat", "bebas"])
def test_the_sandwich_passes_its_own_check(tmp_path, chin, words, font):
    ctx = _ctx(tmp_path, chin)
    ctx.caption_options["pay_font"] = font
    ctx.caption_options["words"] = words
    _draw(ctx)
    tl, _ = apply_batch(ctx.tl, {}, {"name": "t", "steps": ctx.steps})
    assert check_captions(tl) == []


def test_lines_never_join_two_sentences(tmp_path):
    ctx = _ctx(tmp_path)
    ctx.words[10]["stop"] = True                                 # "did." in the transcript, "did" in the captions
    lines = load_beats(ctx, BEATS, "balanced").lines
    assert not any(10 in ln and 11 in ln for ln in lines)


def test_full_stops_reach_the_layout_from_the_transcript(tmp_path):
    import json

    from p1m.recipes.context import _spoken_stops
    ctx = _ctx(tmp_path)
    (tmp_path / "transcripts").mkdir()
    (tmp_path / "transcripts" / "a.json").write_text(json.dumps({"segments": [{"words": [
        W("did.", 3.42, 3.6), W("He", 3.7, 3.8), W("left,\"", 3.82, 4.2)]}]}))
    assert _spoken_stops(ctx.project, ctx.tl) == [3.42, 3.82]


def test_on_a_white_shirt_every_chest_word_gets_the_dark_edge_and_keeps_its_colour(tmp_path):
    for luma, want in ((0.3, False), (0.85, True), (None, False)):
        els = _draw(_ctx(tmp_path, 0.6, luma))
        sp = _big(els, "SUCKS")["props"]["spans"][0]
        assert sp["gradient"]["colors"] == ["#FF5FCF", "#FFB3EC", "#A8FEFC"] and "glow" in sp
        assert (sp.get("shadow") == CS.BRIGHT_SHADOW) is want


def test_running_words_get_a_dark_edge_on_a_white_shirt_only(tmp_path):
    for luma, color, want in ((0.3, None, False), (0.85, None, True), (None, None, False), (0.85, "#101010", False)):
        ctx = _ctx(tmp_path, 0.6, luma)
        if color:
            ctx.caption_options["small_color"] = {"solid": color}
        small = [e["props"]["spans"][0] for e in _draw(ctx) if not e["props"]["spans"][0].get("gradient")]
        assert small and all((s.get("shadow") == CS.SMALL_EDGE) is want for s in small)
        assert not any("_cap" in s for s in small)


def test_letter_heights_come_from_the_font():
    assert kit.cap_metrics("Anton", 400)[0] > 0.8 and 0.65 < kit.cap_metrics("Poppins", 700)[0] < 0.75


def test_wide_words_never_zoom_or_slide_out_of_the_frame():
    hpx = 1920 / 1080
    for pair in kit.MOVES:
        for m in kit.inside_moves(pair, 0.5, 0.9, hpx):
            assert kit._half_out(m, 0.5, 0.9, hpx) == 0
        ent, ext = kit.inside_moves(pair, 0.5, 0.9, hpx)
        assert ent["preset"] != ext["preset"]
        assert kit.inside_moves(pair, 0.5, 0.3, hpx) == pair                                # small words keep their move


# ---------------------------------------------------------------- the check before delivery
def _tl(*els):
    base = {"project": "t", "version": 1, "output": {"width": 1080, "height": 1920, "fps": 24},
            "sources": {"a": {"path": "a.mp4"}},
            "clips": [{"id": "c0", "source": "a", "src_in": 0, "src_out": 5}]}
    return Timeline.model_validate({**base, "graphics": [
        {"id": f"g{i}", "type": "text", "start": a, "end": b, "x": x, "y": y, "reason": why,
         "props": {"spans": [{"text": t, "font": "Poppins", "weight": 700, "size": size}]}}
        for i, (t, a, b, x, y, size, why) in enumerate(els)]})


def test_the_check_finds_each_problem():
    run = [("one", 4.0, 4.4, .5, .75, .08, "caption"), ("two", 4.5, 4.9, .5, .75, .08, "caption")]
    kinds = lambda tl, tr=None: [p["key"].split(":")[0] for p in check_captions(tl, tr)]      # noqa: E731
    assert kinds(_tl(*run)) == []
    assert kinds(_tl(*run, ("DETAILS", 0, 1, .5, .2, .40, "big word"))) == ["clipped"]
    assert kinds(_tl(*run, ("SUCKS", 0, 1, .5, .7, .08, "sandwich: SUCKS in front"))) == ["small"]
    assert kinds(_tl(*run, ("YEAR", 0, 1, .5, .77, .2, "big word"), ("and", .5, 1.5, .5, .77, .06, "caption"))) \
        == ["overlap"]
    tr = {"a": {"review": [{"start": 4.2, "end": 4.4, "heard": "deal", "alt": "do", "why": "", "status": "open"}]}}
    assert kinds(_tl(*run), tr) == ["word"]
    assert kinds(_tl(), tr) == []                                        # a video without captions has nothing to settle
    tr["a"]["review"][0]["status"] = "kept"
    assert kinds(_tl(*run), tr) == []


def test_a_client_video_with_a_caption_problem_is_neither_rendered_nor_delivered(tmp_path, monkeypatch):
    from click.testing import CliRunner

    from p1m import jobs
    from p1m.cli import main
    from p1m.jobs import caption_check
    bad = ("DETAILS", 0, 1, .5, .2, .40, "big word")
    state = {"tl": _tl(bad)}
    ran = []
    monkeypatch.setattr(jobs, "job_dir", lambda pid: tmp_path)
    monkeypatch.setattr(jobs, "render_job", lambda pid, final=True: ran.append("final" if final else "draft") or
                        {"output": "x.mp4"})
    monkeypatch.setattr(jobs, "deliver", lambda *a: ran.append("delivered"))

    def probs(pid):
        f = tmp_path / "captions_accepted.json"
        import json
        ok = set(json.loads(f.read_text())) if f.exists() else set()
        return [p for p in check_captions(state["tl"]) if p["key"] not in ok]
    monkeypatch.setattr(caption_check, "open_problems", probs)
    video = tmp_path / "x.mp4"
    video.write_bytes(b"0")
    run = lambda *a: CliRunner().invoke(main, ["job", *a])                                   # noqa: E731

    r = run("render", "p1")
    assert r.exit_code != 0 and "DETAILS" in r.output and ran == []
    assert run("deliver", "p1", str(video)).exit_code != 0 and ran == []
    assert run("render", "p1", "--draft").exit_code == 0 and ran == ["draft"]                 # drafts are for looking
    assert run("captions", "p1", "--accept", "ok").exit_code != 0                             # needs a real reason
    assert run("captions", "p1", "--accept", "the style crops this word on purpose").exit_code == 0
    assert run("render", "p1").exit_code == 0 and run("deliver", "p1", str(video)).exit_code == 0
    assert ran == ["draft", "final", "delivered"]
    state["tl"] = _tl(bad, ("OTHER", 2, 3, .5, .2, .50, "big word"))                          # a new problem: blocked again
    assert run("render", "p1").exit_code != 0


def test_open_problems_reads_the_jobs_own_project(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace

    from p1m import jobs, project
    from p1m.jobs import caption_check
    from p1m.timeline import store
    (tmp_path / "transcripts").mkdir()
    (tmp_path / "transcripts" / "a.json").write_text(json.dumps({"segments": [], "review": [
        {"start": 4.2, "end": 4.4, "heard": "deal", "alt": "do", "why": "", "status": "open"}]}))
    proj = SimpleNamespace(meta={"sources": {"a": {}}}, dir=lambda k: tmp_path / k)
    monkeypatch.setattr(jobs, "load_job", lambda pid: SimpleNamespace(slug="s"))
    monkeypatch.setattr(jobs, "job_dir", lambda pid: tmp_path)
    monkeypatch.setattr(project.Project, "open", staticmethod(lambda slug: proj))
    monkeypatch.setattr(store, "TimelineStore", lambda p: SimpleNamespace(
        load=lambda: _tl(("one", 4.0, 4.4, .5, .75, .08, "caption"))))
    assert "second listen heard 'do'" in caption_check.open_problems("p")[0]["what"]
    caption_check.accept("p", "checked by ear: he says deal")
    assert caption_check.open_problems("p") == []


# ---------------------------------------------------------------- 2026-12-20: "I sold" drawn across the top of a big "10"
@pytest.mark.parametrize("top", [0.14, 0.18, 0.22, 0.28, 0.34])
@pytest.mark.parametrize("text", ["10", "365", "SUCKS", "CUSTOMERS"])
@pytest.mark.parametrize("font", ["anton", "montserrat", "bebas", "dm_serif"])
@pytest.mark.parametrize("placement", ["sandwich", "stacked"])
def test_setup_words_never_sit_on_the_word_behind_the_head(tmp_path, top, text, font, placement):
    ctx = _ctx(tmp_path)
    ctx.head = lambda t: Head(0.5, top, top + 0.2, 0.12, True)
    ctx.caption_options.update(placement=placement, pay_font=font)
    els = _draw(ctx, {"heroes": [{"word": 1, "text": text, "until": 1.6, "width": 0.6}]})
    big = _big(els, text)
    assert big["layer"] == "behind_subject"
    tl, _ = apply_batch(ctx.tl, {}, {"name": "t", "steps": ctx.steps})
    assert [p for p in check_captions(tl) if "behind the head" in p["what"]] == []
    shown = {e["props"]["spans"][0]["text"].lower() for e in els if e["type"] == "text"}
    assert ctx.words[0]["text"].lower() in shown                    # no room over the word: it runs as a normal line


def test_the_check_sees_a_front_word_on_a_word_behind_the_head():
    def g(i, text, size, y, layer, start, end, why):
        return {"id": i, "type": "text", "start": start, "end": end, "layer": layer, "x": .5, "y": y, "reason": why,
                "props": {"spans": [{"text": text, "font": "Montserrat", "weight": 900, "size": size}]}}

    def found(y, start=1.0):
        tl = Timeline.model_validate({
            "project": "t", "version": 1, "output": {"width": 1080, "height": 1920, "fps": 24},
            "sources": {"a": {"path": "a.mp4"}}, "clips": [{"id": "c0", "source": "a", "src_in": 0, "src_out": 5}],
            "graphics": [g("a", "10", .4766, .2359, "behind_subject", 1.0, 2.6, "sandwich: 10 behind the head"),
                         g("b", "sold", .06, y, "foreground", start, 3.0, "setup over '10'")]})
        return [p for p in check_captions(tl) if "behind the head" in p["what"]]
    assert len(found(.1346)) == 1                                   # as delivered on 2026-12-20
    assert found(.10) == [] and found(.1346, start=2.5) == []       # clear of it; a split-second handover


@pytest.mark.parametrize("fps,out", [(23.9761, 23.976), (24, 24.0), (25, 25.0), (29.97, 29.97), (30, 30.0), (59.94, 29.97),
                                     (60, 30.0), (50, 25.0), (119.88, 29.97), (240, 30.0), (12.5, 30.0), (0, 30.0)])
def test_the_edit_keeps_the_frame_rate_the_clip_was_filmed_at(fps, out):
    from p1m.plan import delivery_fps
    src = {"a": {"probe": {"video": {"fps": fps}}}, "b": {"probe": {"video": {"fps": 30}}}}
    assert delivery_fps(src, [{"source": "a", "src_in": 0, "src_out": 9}, {"source": "b", "src_in": 0, "src_out": 2}]) == out
    assert delivery_fps({}, []) == 30.0
