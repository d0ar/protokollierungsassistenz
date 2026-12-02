from transcript import merge_paragraphs, sentences_from_segments


def test_sentences_get_ids_speakers_and_timestamps():
    segments = [
        {"text": " Guten Abend. ", "start": 0.0, "end": 1.2, "speaker": "SPEAKER_00"},
        {"text": "", "start": 1.2, "end": 1.3},
        {"text": "Gibt es Einwände?", "start": 1.3, "end": 2.5, "speaker": "SPEAKER_00"},
        {"text": "Nein.", "start": 3.0, "end": 3.4, "speaker": "SPEAKER_01"},
    ]
    sentences = sentences_from_segments(segments)
    assert [s["id"] for s in sentences] == ["s00000", "s00001", "s00002"]
    assert [s["text"] for s in sentences] == ["Guten Abend.", "Gibt es Einwände?", "Nein."]
    assert sentences[2] == {"id": "s00002", "speaker": "SPEAKER_01", "text": "Nein.", "start": 3.0, "end": 3.4}


def test_missing_speaker_and_times_fall_back_to_words_then_previous():
    segments = [
        {"text": "A.", "start": 0.0, "end": 1.0, "speaker": "SPEAKER_02"},
        {"text": "B.", "words": [{"word": "B.", "start": 1.5, "end": 1.9, "speaker": "SPEAKER_03"}]},
        {"text": "C."},
    ]
    a, b, c = sentences_from_segments(segments)
    assert (b["speaker"], b["start"], b["end"]) == ("SPEAKER_03", 1.5, 1.9)
    assert (c["speaker"], c["start"], c["end"]) == ("SPEAKER_03", 1.9, 1.9)


def test_first_sentence_without_speaker_is_unknown():
    (s,) = sentences_from_segments([{"text": "Hallo.", "start": 0, "end": 1}])
    assert s["speaker"] == "UNKNOWN"


def test_merge_paragraphs_groups_consecutive_speaker_sentences():
    sentences = [
        {"id": "s00000", "speaker": "A", "text": "Eins.", "start": 0, "end": 1},
        {"id": "s00001", "speaker": "A", "text": "Zwei.", "start": 1, "end": 2},
        {"id": "s00002", "speaker": "B", "text": "Drei.", "start": 2, "end": 3},
        {"id": "s00003", "speaker": "A", "text": "Vier.", "start": 3, "end": 4},
    ]
    paragraphs = merge_paragraphs(sentences)
    assert [(p["speaker"], p["text"], p["start"], p["end"], p["sentence_ids"]) for p in paragraphs] == [
        ("A", "Eins. Zwei.", 0, 2, ["s00000", "s00001"]),
        ("B", "Drei.", 2, 3, ["s00002"]),
        ("A", "Vier.", 3, 4, ["s00003"]),
    ]
