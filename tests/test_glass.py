"""Glass captions: groups, colours by meaning, one word at a time, holograms picked from the words and placed in free space."""
import re
from pathlib import Path

import numpy as np
import pytest

from p1m import sound_rules
from p1m.graphics import everyword as ew
from p1m.graphics import glass as look
from p1m.graphics import hologram as holo
from p1m.jobs.caption_check import check_captions
from p1m.recipes import everyword as base
from p1m.recipes.glass import _box, _call, free_space
from p1m.timeline.schema import Element, Timeline
from p1m.recipes.beats import load_beats
from p1m.recipes.caption_system import custom
from p1m.recipes.caption_system import Options
from p1m.recipes.context import Ctx
from p1m.timeline.batch import apply_batch
from tests.test_caption_system import _els, _Proj, _run

ROOT = Path(__file__).parents[1]
OPTS = {"placement": "glass"}


def _words(ctx):
    return [e for e in _els(ctx) if "everyword" in (e["props"] or {})]


def _holos(ctx):
    return [e for e in _els(ctx) if "hologram" in (e["props"] or {})]


def _talk(tmp_path, text, opts=OPTS, step=0.32):
    """Like _run, with other words."""
    ws = [{"i": i, "text": w, "start": round(0.3 + i * step, 3), "end": round(0.3 + i * step + step * 0.9, 3)}
          for i, w in enumerate(text.split())]
    tl = Timeline.model_validate({"project": "t", "sources": {"s": {"path": "x.mp4"}}, "output": {"width": 1080, "height": 1920},
                                  "clips": [{"id": "c001", "source": "s", "src_in": 0.0, "src_out": ws[-1]["end"] + 0.4}]})
    ctx = Ctx(project=_Proj(tmp_path), tl=tl, words=ws, end=round(tl.duration, 3), width=1080, height=1920, cuts=[],
              caption_options=opts)
    custom(ctx, load_beats(ctx, {"heroes": []}, "balanced"), "balanced")
    apply_batch(tl, {}, {"steps": ctx.steps})
    return ctx


def test_every_spoken_word_is_shown_once_and_nothing_is_tilted(tmp_path):
    ctx = _run(tmp_path, OPTS)
    els = _words(ctx)
    shown = " ".join(e["props"]["everyword"]["text"] for e in els).split()
    said = [base._shown(w["text"]) for w in ctx.words if base._shown(w["text"])]
    call = _call(ctx)
    if call:
        del said[call["first"]:call["word"] + 1]
    assert sorted(shown) == sorted(said)
    for e in els:
        p = e["props"]["everyword"]
        assert "rock" not in p and p["out"] != "genie" and not e.get("rotation")      # owner: no tilted captions
        Element.model_validate(e)


def test_words_stay_in_the_frame_and_a_block_leaves_together(tmp_path):
    ends: dict[float, set] = {}
    for e in _words(_run(tmp_path, {**OPTS, "offsets": {"pay": {"dx": 0.4, "dy": 0, "s": 1.6}}})):
        p = e["props"]["everyword"]
        assert e["x"] - p["fit"] / 2 >= 0.02 and e["x"] + p["fit"] / 2 <= 0.98
        ends.setdefault(e["end"], set()).add(p["out"])
    assert all(len(v) == 1 for v in ends.values())


def test_colours_follow_the_meaning_and_brand_colours_replace_the_neutral_ones(tmp_path):
    assert look.meaning("$50") == "good" and look.meaning("free") == "good" and look.meaning("mistake") == "bad"
    big = [e["props"]["everyword"] for e in _words(_run(tmp_path, {**OPTS, "brand_colors": ["#7A0019"]}))
           if e["props"]["everyword"].get("light")]
    neutral = [p for p in big if look.meaning(p["text"]) == "neutral"]
    assert neutral and all((p["light"], p["deep"]) == ew.tones("#7A0019") for p in neutral)
    assert all(p["weight"] == look.BIG and p["tracking"] == look.TRACKING for p in big)


def test_every_word_keeps_its_own_letters_after_a_glass_video(tmp_path):
    before = base.TYPE.get()
    _run(tmp_path, OPTS)
    assert base.TYPE.get() == before == {"big": (800, ew.TRACKING), "small": (800, ew.TRACKING)}


def test_the_names_are_the_ones_the_renderer_can_draw():
    src = (ROOT / "remotion/src/holo/models.ts").read_text(encoding="utf-8")
    table = re.search(r"HOLO_NAMES[^=]*=\s*\[([^\]]+)\]", src)
    if table:
        assert set(re.findall(r"['\"]([a-z_0-9]+)['\"]", table.group(1))) == set(holo.names())
    else:
        assert all(re.search(rf"^\s*(['\"]?){n}\1\s*[:(]", src, re.M) for n in holo.names())


def _picked(text):
    return {(h["word"], h.get("name") or h["kind"], h.get("label") or "") for h in holo.for_words(text.split())}


def test_the_spoken_word_decides_the_hologram():
    got = _picked("you get $50 off anytime between December 14th and January 8th so grab the gift certificate")
    names = {n for _, n, _ in got}
    assert {"dollar", "calendar", "certificate"} <= names
    assert {lab for _, n, lab in got if n == "calendar"} == {"14", "8"}
    assert not _picked("and then it was so we did that")


def _person(monkeypatch, x0, x1, top=0.3):
    from p1m.recipes.context import COLS, ROWS, Ctx, Head
    m = np.zeros((ROWS, COLS), bool)
    m[round(top * ROWS):, round(x0 * COLS):round(x1 * COLS)] = True
    monkeypatch.setattr(Ctx, "outline", lambda self, a, b: m)
    h = Head(x=(x0 + x1) / 2, top=top, face_y=top + 0.09, face_r=0.12, tracked=True)
    monkeypatch.setattr(Ctx, "head", lambda self, t: h)
    monkeypatch.setattr(Ctx, "head_mean", lambda self, a, b: h)
    return m, h


@pytest.mark.parametrize("x0,x1,side", [(0.5, 1.0, "left"), (0.0, 0.5, "right")])
def test_a_hologram_goes_where_there_is_room_next_to_the_face(tmp_path, monkeypatch, x0, x1, side):
    m, h = _person(monkeypatch, x0, x1)
    ctx = _run(tmp_path, OPTS)
    k = 1080 / 1920
    x, y = free_space(ctx, 1.0, 2.0, [], 0.35, 0.35 * k)
    assert (x < 0.5) == (side == "left") and abs(y - h.face_y) < 0.12
    assert free_space(ctx, 1.0, 2.0, [(0.0, 1.0, 0.0, 1.0)], 0.35, 0.35 * k) is None        # captions everywhere: no room


def test_holograms_never_sit_on_the_captions_the_person_or_each_other(tmp_path, monkeypatch):
    text = ("we bought a new camera for the studio and then we shipped a gift to every single client in the city "
                      "because the calendar was full until December 14th and that is the plan for our house today")
    m, h = _person(monkeypatch, 0.3, 0.75, top=0.38)
    ctx = _talk(tmp_path, text)
    hs = [e for e in _holos(ctx) if e["props"]["hologram"].get("kind") == "object"]
    assert len(hs) >= 2
    k = 1080 / 1920
    for e in hs:
        w = e["width"] * 0.86 if e.get("width") else e["props"].get("w", 0.35) * 0.86
        me = (e["x"] - w / 2, e["x"] + w / 2, e["y"] - w * k / 2, e["y"] + w * k / 2)
        assert base._covered(m, me) <= 0.14
        for o in _words(ctx):
            if o["start"] < e["end"] - 0.1 and o["end"] > e["start"] + 0.1:
                q = _box(o, k)
                assert min(me[1], q[1]) - max(me[0], q[0]) <= 0.02 or min(me[3], q[3]) - max(me[2], q[2]) <= 0.012, \
                    (e["reason"], o["props"]["everyword"]["text"])
        assert e["layer"] == "behind_subject"
        Element.model_validate(e)
    ts = sorted((e["start"], e["end"]) for e in hs)
    assert all(b[0] >= a[1] - 0.01 for a, b in zip(ts, ts[1:]))


def test_a_comment_line_becomes_the_button(tmp_path):
    ctx = _talk(tmp_path, "this is how we plan every shoot for the brands we love so if you want the full checklist comment Guide")
    pill = [e for e in _holos(ctx) if e["props"]["hologram"]["kind"] == "pill"]
    assert len(pill) == 1 and "Guide" in pill[0]["props"]["hologram"]["text"]
    assert not any(e["props"]["everyword"]["text"].lower() in ("comment", "guide") for e in _words(ctx))


def test_it_has_its_own_sounds_and_none_of_every_words(tmp_path):
    ctx = _run(tmp_path, OPTS)
    assert not ctx.taps
    files = [s["args"]["path"].replace("\\", "/").rsplit("/", 1)[-1] for s in ctx.steps if s["op"] == "add_sfx"]
    assert files and all(f.startswith("gl_") for f in files)
    for ev, row in sound_rules.GLASS.items():
        for k in range(len(row[0])):
            assert Path(sound_rules.glass(ev, k).path).exists(), ev


def test_the_sounds_fade_out_instead_of_stopping(tmp_path):
    import wave
    for f in sorted((ROOT / "library/sfx").glob("gl_*.wav")):
        with wave.open(str(f)) as w:
            a = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, w.getnchannels()).astype(float)
            sr = w.getframerate()
        assert np.abs(a[-int(0.004 * sr):]).max() < 0.02 * np.abs(a).max(), f.name


def test_the_check_allows_single_quick_words_but_not_a_flash():
    def tl(end):
        return Timeline.model_validate({"project": "t", "sources": {"s": {"path": "x.mp4"}},
                                        "clips": [{"id": "c1", "source": "s", "src_in": 0, "src_out": 3}], "graphics": [
            ew.word("a", "exact", 1, end, x=0.5, y=0.6, size=0.11, layer="foreground", weight=600, tracking=-0.05,
                    from_="left", out="pass", quick=3.4, dist=0.6, fit=0.3)]})
    assert check_captions(tl(1.2)) == []
    assert [p["key"].split(":")[0] for p in check_captions(tl(1.1))] == ["short"]


def test_by_hand_wins_over_the_automatic_choice(tmp_path, monkeypatch):
    from p1m.recipes import glass
    monkeypatch.setattr(glass, "_holograms", lambda ctx, wants, *a: ctx.notes.append(f"wants {len(wants)}") or [])
    from p1m.recipes.beats import Beats

    class C:
        words = [{"text": "gift", "start": 0, "end": 1}]
    assert glass._wanted(C, Beats(lines=[], heroes=[], extra={"holograms": []})) == []
    assert glass._wanted(C, Beats(lines=[], heroes=[], extra={"holograms": [{"word": 0, "name": "rocket"}]}))[0]["name"] == "rocket"
    with pytest.raises(ValueError):
        glass._wanted(C, Beats(lines=[], heroes=[], extra={"holograms": [{"word": 0, "name": "no_such_thing"}]}))
    with pytest.raises(ValueError):
        glass._wanted(C, Beats(lines=[], heroes=[], extra={"holograms": [{"word": 9, "name": "gift"}]}))


def test_the_thing_the_video_is_about_beats_a_passing_word(tmp_path):
    ctx = _talk(tmp_path, "today you can share the gift of confidence with a friend and then your friend can open the gift at home "
                          "because a gift is always nice")
    from p1m.recipes import glass
    from p1m.recipes.beats import Beats
    got = [(h["word"], h.get("name")) for h in glass._wanted(ctx, Beats(lines=[], heroes=[], extra={}))]
    assert "gift" in [n for _, n in got] and [n for _, n in got].count("gift") == 1
    assert next(w for w, n in got if n == "gift") == 5 and "shield" not in [n for _, n in got]
    assert ("certificate", 2) in {(h.get("name"), h["span"]) for h in holo.for_words("get your gift certificate now".split())}


def test_a_picture_never_says_the_opposite():
    assert "growth" in {n for _, n, _ in _picked("we help your business grow every single month")}
    for t in ("your business stopped growing last year", "we are not making money right now"):
        assert not {"growth", "cash"} & {n for _, n, _ in _picked(t)}, t
    assert "growth" in {n for _, n, _ in _picked("you will not stop growing")}
    assert not any(n == "leaf" for _, n, _ in _picked("the future landscape for brands"))


def test_moving_light_is_checked():
    import pytest
    from p1m.graphics.everyword import word
    kw = dict(x=.5, y=.5, size=.1, layer="foreground")
    e = word("a", "real", 0, 1, rays={"from": [.5, .55], "to": [.48, .45]}, **kw)
    assert e["props"]["everyword"]["rays"]["to"] == [.48, .45]
    for bad in ({"from": [.5, .55]}, {"from": [.5, .5], "to": [.5, .4], "strength": 3}, {"from": [.5, .5], "to": [.5, .4], "flare": 1}):
        with pytest.raises(ValueError):
            word("a", "real", 0, 1, rays=bad, **kw)


def test_every_edit_opens_with_the_moving_light(tmp_path):
    from p1m.recipes import glass
    from p1m.recipes.beats import Beats
    ctx = _talk(tmp_path, "this holiday season share the gift of confidence with every family you love")
    lit = [e for e in _words(ctx) if "rays" in e["props"]["everyword"]]
    assert len(lit) == 1 and lit[0]["start"] < 1.0 and lit[0]["props"]["everyword"].get("light")
    x, y = 0.5, 0.45
    up, wide, face = glass.rays_for(x, y), glass.rays_for(x, y, 0.05, behind=True), glass.rays_for(x, y, near_face=True)
    assert up["from"][1] > y > up["to"][1]                     # rises from below the word to just past its line
    assert wide["from"][1] > wide["to"][1] > y                 # behind the head it stops just under it
    assert face["from"][1] < face["to"][1] < y                 # close under a face it comes from above: rays go down
    assert glass.rays_for(x, y, bright=False, size=0.4)["strength"] == 0.4 and "strength" not in up       # big letters, dark wall
    none = Beats(lines=[], heroes=[], extra={"rays": []})
    assert not [e for e in glass.layout(ctx, none, Options.from_dict(OPTS)) if "rays" in (e["props"].get("everyword") or {})]


def test_in_a_close_shot_the_groups_take_turns(tmp_path, monkeypatch):
    """Owner's rule: no words on top of each other. With the chin low there is only room for one group."""
    from p1m.recipes.context import Ctx, Head
    text = "if you do not lose customers your business will not stop growing and you can sleep well at night"

    def together(face_y, r):
        h = Head(x=0.5, top=0.05, face_y=face_y, face_r=r, tracked=True)
        monkeypatch.setattr(Ctx, "head", lambda self, t: h)
        monkeypatch.setattr(Ctx, "head_mean", lambda self, a, b: h)
        ctx = _talk(tmp_path, text)
        big = [e for e in _words(ctx) if e["props"]["everyword"]["size"] > 0.14]
        k, n = 1080 / 1920, 0
        for i, a in enumerate(big):
            for b in big[i + 1:]:
                if min(a["end"], b["end"]) - max(a["start"], b["start"]) > 0.12:
                    p, q = _box(a, k), _box(b, k)
                    n += min(p[1], q[1]) - max(p[0], q[0]) > 0 and min(p[3], q[3]) - max(p[2], q[2]) > 0.05
        said = [w["text"] for w in ctx.words]
        assert sum(len(e["props"]["everyword"]["text"].split()) for e in _words(ctx)) == len(said)      # none lost
        return n
    assert together(0.42, 0.22) == 0 and together(0.25, 0.12) == 0
    from p1m.recipes import glass
    monkeypatch.setattr(glass, "_one_by_one", lambda ctx, blocks, *a: blocks)
    assert together(0.42, 0.22) > 0                            # what it looked like before


def test_words_never_cover_the_mouth_in_a_close_up(tmp_path, monkeypatch):
    from p1m.recipes.context import Ctx, Head
    k = 1080 / 1920
    for face_y, r in ((0.505, 0.336), (0.46, 0.30), (0.40, 0.25)):
        h = Head(x=0.5, top=0.30, face_y=face_y, face_r=r, tracked=True)
        monkeypatch.setattr(Ctx, "head", lambda self, t: h)
        monkeypatch.setattr(Ctx, "head_mean", lambda self, a, b: h)
        ctx = _talk(tmp_path, "the problem is you can't afford them because your product sucks and that is the real problem we fix here today")
        for e in _words(ctx):
            if e["layer"] == "foreground":
                assert _box(e, k)[2] >= face_y + 0.6 * r * k, (face_y, e["props"]["everyword"]["text"])


def test_a_one_letter_word_is_as_tall_as_its_neighbours():
    """The renderer sets the size from the letters' real width; "I" was measured with the air around it and drawn as a tall bar."""
    from p1m.captions.fonts import _pil_font, resolve
    for t in ("I", "a", "it", "sold", "$50"):
        for w in (look.THIN, look.BOLD):
            f = resolve(ew.FONT, w)
            m = _pil_font(f["path"], 1000, w if f["variable"] else None).getmask(t).getbbox()
            real = (m[2] - m[0]) / 1000 + look.TRACKING * (len(t) - 1)
            assert ew.ink(t, w, look.TRACKING, True)[1] == pytest.approx(real, abs=0.004)
