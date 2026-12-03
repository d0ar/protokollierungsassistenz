import pytest

import autoassign
from autoassign import ContextTooSmall, auto_assign, boundary_evidenced, parse_changes, plan_windows

TOPS = [
    {"id": "t1", "number": "1", "title": "Eröffnung der Sitzung"},
    {"id": "t2", "number": "2", "title": "Haushaltssatzung 2027"},
    {"id": "t3", "number": "Ö 3", "title": "Radwegekonzept"},
]


def make_sentences(n, texts=None):
    texts = texts or {}
    return [{"id": f"s{i:05d}", "speaker": "SPEAKER_00", "text": texts.get(i, f"Satz {i} ohne Bezug."),
             "start": float(i), "end": float(i) + 0.9} for i in range(n)]


def fake_llm(answers):
    """Returns the queued answers in order and records the user prompts."""
    calls = []

    def complete(messages):
        calls.append(messages[1]["content"])
        return answers.pop(0)

    return complete, calls


def test_single_call_change_map_to_assignments_with_evidence():
    sentences = make_sentences(30, {5: "Wir kommen zu TOP 1, Eröffnung.", 12: "Nun zum Haushalt.",
                                    20: "Und jetzt der Punkt Radwegekonzept."})
    complete, calls = fake_llm([("s00000 | -\ns00005 | 1\ns00012 | TOP 2\ns00020 | Ö 3\ns00028 | -\n", "stop")])
    r = auto_assign(sentences, TOPS, {}, complete, context=100_000)
    assert len(calls) == 1 and r.calls == 1
    assert "s00004" not in r.assignments
    assert [r.assignments[f"s{i:05d}"] for i in (5, 11, 12, 19, 20, 27)] == ["t1", "t1", "t2", "t2", "t3", "t3"]
    assert "s00028" not in r.assignments
    assert [(b.sentence_id, b.top_id, b.evidenced) for b in r.boundaries] == [
        ("s00000", None, True), ("s00005", "t1", True), ("s00012", "t2", True),
        ("s00020", "t3", True), ("s00028", None, True),
    ]


def test_unevidenced_boundary_and_unknown_numbers():
    sentences = make_sentences(20)
    complete, _ = fake_llm([("s00000 | 1\ns00010 | 2\ns00015 | 99\n", "stop")])
    r = auto_assign(sentences, TOPS, {}, complete, context=100_000)
    assert r.unknown_tops == ["99"]
    assert r.assignments["s00019"] == "t2"  # unknown TOP 99 ignored, TOP 2 continues
    assert [b.evidenced for b in r.boundaries] == [False, False]


def test_cut_off_answer_is_continued_from_the_last_sentence_reached():
    sentences = make_sentences(40, {30: "Wir kommen zu TOP 2."})
    # the model listed every line and ran out of tokens at s00009
    first = "\n".join(f"s{i:05d} | 1" for i in range(10))
    complete, calls = fake_llm([(first, "length"), ("s00010 | 1\ns00030 | 2\n", "stop")])
    r = auto_assign(sentences, TOPS, {}, complete, context=100_000)
    assert len(calls) == 2
    assert "Zuletzt behandelt vor diesem Ausschnitt: [1] TOP 1: Eröffnung" in calls[1]
    assert calls[1].split("Ausschnitt:\n", 1)[1].startswith("s00005")  # 5 sentences overlap
    assert r.assignments["s00029"] == "t1" and r.assignments["s00039"] == "t2"


def test_windows_when_the_transcript_does_not_fit(monkeypatch):
    sentences = make_sentences(1200)
    lines = autoassign.transcript_lines(sentences, {})
    windows = plan_windows(lines, context=12_000, agenda=autoassign.agenda_text(TOPS))
    assert len(windows) > 1
    assert all(end - start >= autoassign.MIN_WINDOW_SENTENCES for start, end in windows[:-1])
    assert windows[0][0] == 0 and windows[-1][1] == 1200

    answers = [(f"s{start:05d} | {'1' if start == 0 else '2'}\n", "stop") for start, _ in windows]
    complete, calls = fake_llm(answers)
    r = auto_assign(sentences, TOPS, {}, complete, context=12_000)
    assert len(calls) == len(windows)
    assert r.assignments["s00000"] == "t1" and r.assignments["s01199"] == "t2"


def test_refuses_when_windows_would_be_too_small():
    sentences = make_sentences(2000)
    with pytest.raises(ContextTooSmall, match="zu wenig Kontext"):
        plan_windows(autoassign.transcript_lines(sentences, {}), context=6000, agenda="TOP 1: A")


def test_parse_changes_tolerates_formatting():
    ids = {"s00001", "s00002", "s00003"}
    assert parse_changes("**s00001 | [1]**\ns00002: Ö 3\nfoo\ns00009 | 2\n`s00003 | -`", ids) == [
        ("s00001", "[1]"), ("s00002", "Ö 3"), ("s00003", "-"),
    ]


def test_duplicate_numbers_are_resolved_by_reference():
    """A non-public part restarting at 1 must not swallow the public TOP 1."""
    tops = [{"id": "pub1", "number": "1", "title": "Eröffnung"}, {"id": "pub2", "number": "2", "title": "Haushalt"},
            {"id": "np1", "number": "1", "title": "Niederschrift nichtöffentlich"}]
    sentences = make_sentences(30)
    complete, calls = fake_llm([("s00000 | [1]\ns00010 | [2]\ns00020 | [3]\n", "stop")])
    r = auto_assign(sentences, tops, {}, complete, context=100_000)
    assert "[3] TOP 1: Niederschrift nichtöffentlich" in calls[0]
    assert (r.assignments["s00005"], r.assignments["s00015"], r.assignments["s00025"]) == ("pub1", "pub2", "np1")
    # a bare duplicate number is not guessed by title: it is taken as reference
    assert autoassign.resolve_reference("1", tops)["id"] == "pub1"
    assert autoassign.resolve_reference("TOP 2", tops)["id"] == "pub2"
    assert autoassign.resolve_reference("[9]", tops) is None


@pytest.mark.parametrize("text,expected", [
    ("Wir kommen zum Tagesordnungspunkt 2.", True),
    ("Kommen wir zu Tagesordnungspunkt zwei.", True),
    ("Die Haushaltssatzung liegt Ihnen vor.", True),
    ("Gibt es Wortmeldungen?", False),
    ("Wir haben 2 Anträge.", False),
])
def test_boundary_evidence(text, expected):
    sentences = make_sentences(6, {3: text})
    assert boundary_evidenced(sentences, 3, TOPS[1]) is expected
