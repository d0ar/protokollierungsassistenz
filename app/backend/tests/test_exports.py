import io
import subprocess
import zipfile

import pytest

import exports
from conftest import wait_for
from test_api import create_session, wait_transcribed

SENTENCES = [
    {"id": "s0", "start": 0.0, "end": 2.0},
    {"id": "s1", "start": 2.0, "end": 4.0},
    {"id": "s2", "start": 4.0, "end": 6.0},
    {"id": "s3", "start": 6.0, "end": 8.0},
    {"id": "s4", "start": 8.0, "end": 10.0},
]


def test_blocks_only_cover_assigned_runs():
    assignments = {"s0": "a", "s1": "a", "s2": "b", "s3": "a"}
    assert exports.blocks_for_top(SENTENCES, assignments, "a") == [(0.0, 4.0), (6.0, 8.0)]
    assert exports.blocks_for_top(SENTENCES, assignments, "b") == [(4.0, 6.0)]
    assert exports.blocks_for_top(SENTENCES, assignments, "c") == []


def test_padding_is_clamped_and_overlaps_merge():
    assert exports.pad_and_merge([(0.5, 4.0), (5.5, 8.0)], duration=8.5) == [(0.0, 8.5)]
    assert exports.pad_and_merge([(10.0, 12.0), (20.0, 22.0)], duration=None) == [(9.0, 13.0), (19.0, 23.0)]


def test_safe_filenames():
    assert exports.top_audio_filename({"number": "Ö 5", "title": "Haushaltssatzung für 2027 – Anlagen"}) == \
        "TOP_Oe_5_Haushaltssatzung_fuer_2027_Anlagen.mp3"


def _probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=channels,bit_rate",
                          "-of", "default=nw=1", str(path)], capture_output=True, text=True)
    return dict(line.split("=", 1) for line in out.stdout.split())


def test_cut_audio_concatenates_blocks_with_gaps(tmp_path):
    source = tmp_path / "src.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=f=300:d=30", "-ac", "2", str(source)], check=True)
    target = tmp_path / "out.mp3"
    exports.cut_audio(source, [(1.0, 5.0), (10.0, 13.0)], target)
    info = _probe(target)
    assert info["channels"] == "1"
    assert abs(float(info["duration"]) - 7.5) < 0.3  # 4 + 0.5 + 3


def test_protocol_formats():
    state = {"tops": [{"id": "a", "number": "1", "title": "Eröffnung"}, {"id": "b", "number": "2", "title": "Haushalt"}],
             "meta": {"committee": "Bauausschuss", "date": "03.11.2026"}}
    summaries = {"a": {"status": "done", "text": "Die Sitzung wurde eröffnet."},
                 "b": {"status": "generating", "text": ""}}
    md = exports.protocol_markdown("Aufnahme", state, summaries)
    assert md.startswith("# Niederschrift: Bauausschuss")
    assert "**Datum:** 03.11.2026" in md
    assert "## TOP 1: Eröffnung\n\nDie Sitzung wurde eröffnet." in md
    assert "## TOP 2: Haushalt\n\n_Keine Zusammenfassung vorhanden._" in md
    assert "TOP 2: Haushalt\n" in exports.protocol_text("Aufnahme", state, summaries)


TRANSCRIPT = [
    {"id": "s0", "speaker": "SPEAKER_00", "start": 0.0, "end": 2.0, "text": "Ich eröffne die Sitzung."},
    {"id": "s1", "speaker": "SPEAKER_00", "start": 2.0, "end": 4.0, "text": "Gibt es Einwände?"},
    {"id": "s2", "speaker": "SPEAKER_01", "start": 4.0, "end": 6.0, "text": "Nein."},
    {"id": "s3", "speaker": "SPEAKER_00", "start": 3725.0, "end": 3730.0, "text": "Zum Haushalt."},
    {"id": "s4", "speaker": "SPEAKER_01", "start": 3731.0, "end": 3735.0, "text": "Kurze Zwischenfrage."},
    {"id": "s5", "speaker": "SPEAKER_00", "start": 3736.0, "end": 3740.0, "text": "Noch einmal zur Eröffnung."},
]
AGENDA = {"tops": [{"id": "a", "number": "1", "title": "Eröffnung"}, {"id": "b", "number": "2", "title": "Haushalt"}],
          "assignments": {"s0": "a", "s1": "a", "s2": "a", "s3": "b", "s5": "a"},
          "speakerNames": {"SPEAKER_00": "Frau Becker"},
          "meta": {"committee": "Bauausschuss", "date": "03.11.2026", "location": "Rathaus"}}


def test_transcript_sections_follow_the_recording():
    sections = exports.transcript_sections(AGENDA, TRANSCRIPT)
    assert [h for h, _ in sections] == ["TOP 1: Eröffnung", "TOP 2: Haushalt", "(ohne TOP)", "TOP 1: Eröffnung"]
    first = sections[0][1]
    assert [(p["speaker"], p["text"]) for p in first] == [
        ("Frau Becker", "Ich eröffne die Sitzung. Gibt es Einwände?"), ("SPEAKER_01", "Nein.")]
    assert exports.format_time(sections[1][1][0]["start"]) == "1:02:05"
    assert exports.format_time(65) == "1:05"


def test_dictation_transcript_has_no_heading():
    whole = {"tops": [{"id": "g", "number": "", "title": "Gesamtes Gespräch"}],
             "assignments": {s["id"]: "g" for s in TRANSCRIPT}}
    assert [h for h, _ in exports.transcript_sections(whole, TRANSCRIPT)] == [None]
    assert [h for h, _ in exports.transcript_sections({}, TRANSCRIPT)] == [None]


def test_transcript_docx_with_and_without_time_stamps(tmp_path):
    from docx import Document

    target = tmp_path / "t.docx"
    exports.transcript_docx("Aufnahme", AGENDA, TRANSCRIPT, target, timestamps=True,
                            style={"heading_color": "#123456", "body_font": "Calibri"})
    texts = [p.text for p in Document(str(target)).paragraphs]
    assert texts[0] == "Transkript: Bauausschuss"
    assert "Datum: 03.11.2026" in texts and "Ort: Rathaus" in texts
    assert "[0:00] Frau Becker: Ich eröffne die Sitzung. Gibt es Einwände?" in texts
    assert "[1:02:05] Frau Becker: Zum Haushalt." in texts
    assert texts.count("TOP 1: Eröffnung") == 2

    exports.transcript_docx("Aufnahme", AGENDA, TRANSCRIPT, target, timestamps=False)
    texts = [p.text for p in Document(str(target)).paragraphs]
    assert "Frau Becker: Ich eröffne die Sitzung. Gibt es Einwände?" in texts
    assert not any(t.startswith("[") for t in texts)


@pytest.fixture
def real_audio(tmp_path):
    path = tmp_path / "rec.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=f=200:d=8", str(path)], check=True)
    return path.read_bytes()


def test_export_endpoints(client, real_audio):
    sid = create_session(client, real_audio)["id"]
    wait_transcribed(client, sid)
    state = {"tops": [{"id": "t1", "number": "1", "title": "Eröffnung"},
                      {"id": "t2", "number": "2", "title": "Leer"}],
             "assignments": {"s00000": "t1", "s00001": "t1", "s00002": "t1"},
             "meta": {"committee": "Ausschuss für Soziales"}}
    client.put(f"/api/sessions/{sid}/state", json={"revision": 0, "state": state})

    r = client.get(f"/api/sessions/{sid}/export/audio/t1")
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg"
    assert "TOP_1_Eroeffnung.mp3" in r.headers["content-disposition"]
    assert client.get(f"/api/sessions/{sid}/export/audio/t2").status_code == 409

    z = client.get(f"/api/sessions/{sid}/export/audio.zip")
    assert z.status_code == 200
    assert zipfile.ZipFile(io.BytesIO(z.content)).namelist() == ["TOP_1_Eroeffnung.mp3"]

    md = client.get(f"/api/sessions/{sid}/export/protocol.md")
    assert md.status_code == 200 and md.text.startswith("# Niederschrift: Ausschuss für Soziales")
    docx = client.get(f"/api/sessions/{sid}/export/protocol.docx")
    assert docx.status_code == 200 and docx.content[:2] == b"PK"
    assert client.get(f"/api/sessions/{sid}/export/protocol.pdf").status_code == 404

    # requirement 37: transcript as Word, time stamps switchable
    from docx import Document

    t = client.get(f"/api/sessions/{sid}/export/transcript.docx")
    assert t.status_code == 200 and t.content[:2] == b"PK"
    assert "Transkript_Ausschuss_fuer_Soziales.docx" in t.headers["content-disposition"]
    texts = [p.text for p in Document(io.BytesIO(t.content)).paragraphs]
    assert texts[0] == "Transkript: Ausschuss für Soziales" and "TOP 1: Eröffnung" in texts
    plain = client.get(f"/api/sessions/{sid}/export/transcript.docx?timestamps=false")
    assert not any(p.text.startswith("[") for p in Document(io.BytesIO(plain.content)).paragraphs)
