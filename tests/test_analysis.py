import numpy as np

from p1m.analysis.audio import analyze_audio, load_audio, loudness, onsets, silences, tempo_and_beats
from p1m.analysis.dialogue import analyze_dialogue, find_fillers, find_retakes, keep_ranges, sentences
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
