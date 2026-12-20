import numpy as np
import pytest

from p1m.analysis.audio import analyze_audio, load_audio, loudness, onsets, silences, tempo_and_beats
from p1m.analysis.dialogue import analyze_dialogue, cut_lines, find_fillers, find_retakes, keep_ranges, sentences
from p1m.analysis.scenes import detect_cuts, shots_from_cuts
from p1m.analysis.transcribe import import_transcript, normalize, transcribe_source
from p1m.util import write_json


def test_scene_cuts(media):
    cuts = detect_cuts(media["cuts"])
    assert [round(c["t"], 1) for c in cuts] == [2.0, 4.0]
    shots = shots_from_cuts(cuts, 6.0)
    assert len(shots) == 3


def test_tempo_and_beats(media):
    x = load_audio(media["music"], 22050)
    r = tempo_and_beats(x, 22050)
    assert abs(r["bpm"] - 120) < 1.5
    # beats land on the 0.5 s grid within 25 ms
    errs = [abs(b - round(b / 0.5) * 0.5) for b in r["beats"][:20]]
    assert max(errs) < 0.025


def test_onsets_and_silence(media):
    x = load_audio(media["talk"], 22050)
    s = silences(x, 22050)
    # the scripted take has a 1.05 s pause between 1.95 and 3.00
    assert any(a["start"] <= 2.1 and a["end"] >= 2.85 for a in s)
    assert len(onsets(x, 22050)) >= 10


def test_loudness(media):
    L = loudness(media["music"])
    assert -40 < L["integrated_lufs"] < 0 and L["true_peak_dbtp"] <= 0.5


def test_dialogue_fillers_retakes_and_keep_ranges(transcript):
    words = [w for s in transcript["segments"] for w in s["words"]]
    assert [f["text"] for f in find_fillers(words) if f["confidence"] == "high"] == ["um"]
    sents = sentences(words)
    rt = find_retakes(words, sents)
    assert rt and rt[0]["sentence"] == 0 and rt[0]["superseded_by"] == 1
    rep = analyze_dialogue(transcript, source_duration=12.0)
    assert set(rep["dropped_words"]) == {"0", "1", "2", "3", "4"}
    kr = rep["keep_ranges"]
    assert kr[0]["start"] >= 2.9 and kr[0]["start"] < 3.0  # starts just before the good take
    # every kept word lies inside some range
    kept = [w for i, w in enumerate(words) if str(i) not in rep["dropped_words"]]
    for w in kept:
        assert any(r["start"] <= w["start"] and w["end"] <= r["end"] for r in kr)


def _say(*lines):
    """[(text, pause before it)] -> words with timings, 0.25 s each."""
    out, t = [], 0.0
    for text, pause in lines:
        t += pause
        for w in text.split():
            out.append({"text": w, "start": round(t, 3), "end": round(t + 0.22, 3)})
            t += 0.25
    return out


def _cut(*lines):
    w = _say(*lines)
    rep = analyze_dialogue({"segments": [{"words": w}]}, source_duration=w[-1]["end"] + 1)
    return " ".join(w[int(k)]["text"] for k in rep["dropped_words"]), rep


@pytest.mark.parametrize("lines", [
    [("You've got radio.", 0), ("You've got newspaper.", .1), ("You've got direct mail.", .1), ("You've got TikTok.", 1.5)],
    [("you've got radio", 0), ("you've got newspaper", 1.0), ("you've got direct mail", 1.0)],        # no punctuation
    [("And the month after that, I'll sell 10 and I'll have 30.", 0),
     ("And the month after that, I'll sell 10 and I'll have 40.", 1.5)],
    [("We are fully no longer in social media.", 0), ("We are fully in interest media.", 1.2)],
    [("That's right.", 0), ("That's right.", 1.2)],
    [("Say, focus your eyes.", 0), ("Focus your eyes.", .2), ("Say, focus your mind.", 1.5), ("Focus your mind.", .2)],
    [("He wants to buy a big house downtown.", 0), ("She wants to buy a big house downtown.", 1.5)],
    [("This house comes with a big pool.", 0), ("This house comes with no big pool.", 1.5)],
    [("This home has three", 0), ("This home has four bedrooms.", 1.2)],                              # a number is content
    [("The right agent makes all the difference.", 0), ("Mine sold it in nine days.", .3),
     ("The right agent makes all the difference.", 1.2)],                                             # a refrain
    [("Faster, faster, faster, go, go, go.", 0), ("Hit hit hit.", .3), ("It is very very big.", .3)]])
def test_nothing_is_cut_that_is_not_said_again(lines):
    assert _cut(*lines)[0] == ""


@pytest.mark.parametrize("lines, gone", [
    ([("So this home is um", 0), ("This home is listed at $1.2 million.", 1.0)], "So this home is um"),
    ([("For every new member that you refer that can, for", 0),
      ("For every new member that you refer that starts with us, you get $50.", 2.0)],
     "For every new member that you refer that can, for"),
    ([("This home is in the", 0), ("This home is in the best street.", .9)], "This home is in the"),
    ([("I sold this house in only nine days.", 0), ("So I sold this house in only nine days.", 1.5)],
     "I sold this house in only nine days."),
    ([("I sold this house in nine days.", 0), ("Call me when you want the same.", .2),
      ("I sold this house in nine days.", 2.0), ("Call me when you want the same.", .2)],
     "I sold this house in nine days. Call me when you want the same."),                              # a passage again
    ([("Look at the the house and this, this garden.", 0)], "the this,")])
def test_real_retakes_and_stutters_are_still_cut(lines, gone):
    assert _cut(*lines)[0] == gone


def test_possible_retakes_are_listed_not_cut():
    gone, rep = _cut(("This house has a great kitchen.", 0), ("This house has an amazing kitchen.", 1.5))
    assert gone == "" and rep["possible_retakes"][0]["only_here"] == ["great"]
    assert any(ln.startswith("KEPT") and "great" in ln for ln in cut_lines(rep))
    _, rep = _cut(("So this home is um", 0), ("This home is listed at $1.2 million.", 1.0))
    assert cut_lines(rep)[0].startswith("CUT") and "said again" in cut_lines(rep)[0]


def test_keep_ranges_padding_never_overlaps_neighbouring_words():
    words = [{"text": "a", "start": 1.0, "end": 1.2}, {"text": "uh", "start": 1.22, "end": 1.4},
             {"text": "b", "start": 1.42, "end": 1.6}]
    r = keep_ranges(words, {1}, max_gap=0.5)
    assert len(r) == 2 and r[0]["end"] <= 1.21 and r[1]["start"] >= 1.41


def test_untranscribed_sound_detection(transcript):
    words = [w for s in transcript["segments"] for w in s["words"]]
    db = np.full(int(12 / 0.02), -70.0)
    for w in words:
        db[int(w["start"] / 0.02):int(w["end"] / 0.02)] = -20
    db[int(2.2 / 0.02):int(2.6 / 0.02)] = -22  # an "uh" the ASR missed
    rep = analyze_dialogue(transcript, db)
    assert any(u["start"] <= 2.2 and u["end"] >= 2.6 for u in rep["untranscribed_sounds"])


def test_transcript_normalize_and_import(tmp_path):
    raw = {"language": "en", "segments": [{"start": 0, "end": 1, "text": " Hi there", "words": [
        {"word": " Hi", "start": 0.0, "end": 0.3, "probability": 0.9},
        {"word": " there", "start": 0.35, "end": 0.8, "probability": 0.8},
        {"word": " ", "start": 0.8, "end": 0.9},
        {"word": "x", "start": None, "end": None}]}]}
    n = normalize(raw)
    assert [w["text"] for w in n["segments"][0]["words"]] == ["Hi", "there"]
    p = write_json(tmp_path / "t.json", raw)
    assert import_transcript(p)["backend"] == "imported"


def test_numeric_fragments_are_merged():
    # real faster-whisper large-v3 output for "one point two million dollars" / "1,250 square feet" / "4 percent"
    toks = [(" Just", 0.0, 0.2), (" $1", 0.2, 0.5), (" .2", 0.5, 0.7), (" million.", 0.7, 1.1),
            (" 1", 1.2, 1.3), (",250", 1.3, 1.6), (" sq", 1.6, 1.8), (" 4", 1.9, 2.0), ("%", 2.0, 2.2),
            (" end.", 2.3, 2.5), (" .5", 2.6, 2.7)]  # last: not preceded by a digit -> stays separate
    raw = {"segments": [{"start": 0, "end": 3, "text": "", "words": [
        {"word": t, "start": s, "end": e, "probability": 0.9} for t, s, e in toks]}]}
    w = normalize(raw)["segments"][0]["words"]
    assert [x["text"] for x in w] == ["Just", "$1.2", "million.", "1,250", "sq", "4%", "end.", ".5"]
    assert (w[1]["start"], w[1]["end"]) == (0.2, 0.7)


class FakeTranscriber:
    name, model = "fake", "fake-1"

    def __init__(self):
        self.calls = 0

    def transcribe(self, wav, language):
        self.calls += 1
        assert wav.exists()
        return {"language": "en", "segments": [{"start": 0.5, "end": 1.0, "text": "So",
                                                "words": [{"word": "So", "start": 0.5, "end": 0.7, "probability": 1}]}]}


def test_transcription_cache(media, tmp_path):
    fake = FakeTranscriber()
    a, cached_a = transcribe_source(media["talk"], tmp_path, fake)
    b, cached_b = transcribe_source(media["talk"], tmp_path, fake)
    assert (cached_a, cached_b, fake.calls) == (False, True, 1)
    assert a == b and a["backend"] == "fake"


def test_analyze_audio_music(media):
    r = analyze_audio(media["music"], music=True)
    assert abs(r["tempo"]["bpm"] - 120) < 1.5
