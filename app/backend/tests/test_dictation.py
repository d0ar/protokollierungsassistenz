"""Requirement 30: live recording in chunks, single speaker, dictation type."""

import shutil
from pathlib import Path

import pytest

import sessions
from conftest import a_group, wait_for
from settings_store import DICTATION_TYPE_ID, ProtocolTypes, SettingsStore, shipped_types
from test_api import wait_transcribed


def test_dictation_type_is_shipped_once_and_resettable(tmp_path):
    settings = SettingsStore(tmp_path, a_group(tmp_path))
    types = ProtocolTypes(settings)
    types.seed()
    diktat = types.get(DICTATION_TYPE_ID)
    assert diktat["name"] == "Diktat" and diktat["shipped"] and not diktat["customized"]
    assert "Vermerk" in diktat["prompt_generic"]

    types.update(DICTATION_TYPE_ID, {"prompt_generic": "Kurz."})
    assert types.get(DICTATION_TYPE_ID)["customized"]
    types.reset(DICTATION_TYPE_ID)
    assert types.get(DICTATION_TYPE_ID)["prompt_generic"] == shipped_types()[DICTATION_TYPE_ID]["prompt_generic"]

    types.delete(DICTATION_TYPE_ID)
    types.seed()  # a deleted shipped type stays deleted
    assert DICTATION_TYPE_ID not in {t["id"] for t in types.list()}


def test_single_speaker_upload_skips_diarization_and_biometrics(client, audio_bytes):
    r = client.post(
        "/api/sessions",
        files={"audio": ("diktat.webm", audio_bytes, "audio/webm")},
        data={"single_speaker": "true", "speaker_name": " Frau Schulz ", "protocol_type_id": "diktat",
              "title": "Vermerk Radweg"},
    )
    assert r.status_code == 200, r.text
    session = r.json()
    assert session["title"] == "Vermerk Radweg"
    assert session["options"] == {"protocol_type_id": "diktat", "single_speaker": True,
                                  "speaker_name": "Frau Schulz", "dictation": True}
    assert session["transcription"]["params"] == {"diarize": False}
    sid = session["id"]
    done = wait_transcribed(client, sid)
    assert done["speaker_count"] == 1
    assert {s["speaker"] for s in client.get(f"/api/sessions/{sid}/transcript").json()["sentences"]} == {"SPEAKER_00"}
    speakers = client.get(f"/api/sessions/{sid}/speakers").json()["speakers"]
    assert speakers["SPEAKER_00"] == {"has_embedding": False, "pending": False, "linked_profile": None, "match": None}
    assert client.post(f"/api/sessions/{sid}/speaker-embeddings").json() == {"job": None}


def test_unknown_type_is_dropped_and_invitation_means_no_dictation(client, audio_bytes):
    r = client.post(
        "/api/sessions",
        files={"audio": ("s.mp3", audio_bytes, "audio/mpeg"), "invitation": ("e.pdf", b"%PDF-1.4", "application/pdf")},
        data={"protocol_type_id": "gibt-es-nicht"},
    )
    assert r.json()["options"] == {"protocol_type_id": None, "single_speaker": False, "speaker_name": None,
                                   "dictation": False}
    assert r.json()["transcription"]["params"] == {"diarize": True}


@pytest.fixture
def fake_concat(monkeypatch):
    """ffmpeg is not needed: the "conversion" just joins the parts."""
    joined = []

    def concat(inputs, target):
        joined.append([p.name for p in inputs])
        target.write_bytes(b"".join(Path(p).read_bytes() for p in inputs))

    monkeypatch.setattr(sessions, "concat_audio", concat)
    return joined


def test_recording_in_chunks_with_resume(client, fake_concat):
    session = client.post("/api/recordings", data={"mime": "audio/webm;codecs=opus", "single_speaker": "true"}).json()
    sid = session["id"]
    assert session["title"].startswith("Aufnahme ")
    assert session["recording"]["state"] == "recording" and session["transcription"] is None
    assert client.get(f"/api/sessions/{sid}/audio").status_code == 404

    def chunk(part, seq, data):
        return client.post(f"/api/sessions/{sid}/recording/chunks", params={"part": part, "seq": seq}, content=data)

    assert chunk(0, 0, b"aa").json() == {"part": 0, "next_seq": 1, "bytes": 2}
    assert chunk(0, 0, b"aa").json()["next_seq"] == 1  # resent after a lost response: ignored
    gap = chunk(0, 2, b"cc")
    assert gap.status_code == 409 and gap.json()["detail"]["expected"] == 1
    assert chunk(0, 1, b"bb").json()["bytes"] == 4

    # interrupted, then continued: a new part with its own header
    part = client.post(f"/api/sessions/{sid}/recording/parts", json={"mime": "audio/webm"}).json()["part"]
    assert part == 1
    assert chunk(0, 2, b"late").status_code == 200  # the last chunk of the old part may come late
    assert chunk(5, 0, b"x").status_code == 409
    chunk(1, 0, b"dd")

    done = client.post(f"/api/sessions/{sid}/recording/finish")
    assert done.status_code == 200, done.text
    meta = done.json()
    assert fake_concat == [["recording-0.webm", "recording-1.webm"]]
    assert meta["recording"]["state"] == "done" and meta["audio_filename"].endswith(".mp3")
    assert meta["transcription"]["params"] == {"diarize": False}
    assert client.get(f"/api/sessions/{sid}/audio").content == b"aabblatedd"
    wait_transcribed(client, sid)
    assert client.post(f"/api/sessions/{sid}/recording/finish").status_code == 409
    assert chunk(1, 1, b"ee").status_code == 409


def test_empty_recording_cannot_be_finished(client, fake_concat):
    sid = client.post("/api/recordings", data={"mime": "audio/mp4"}).json()["id"]
    r = client.post(f"/api/sessions/{sid}/recording/finish")
    assert r.status_code == 409 and "leer" in r.json()["detail"]


def test_recording_with_invitation_reads_the_agenda_meanwhile(client, fake_concat):
    session = client.post(
        "/api/recordings",
        data={"mime": "audio/webm", "title": "Bauausschuss live"},
        files={"invitation": ("einladung.pdf", b"%PDF-1.4 test", "application/pdf")},
    ).json()
    sid = session["id"]
    assert session["options"]["dictation"] is False
    wait_for(lambda: client.get(f"/api/sessions/{sid}/agenda-extraction").json())


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_concat_audio_with_ffmpeg(tmp_path):
    import subprocess

    parts = []
    for i, freq in enumerate((440, 880)):
        path = tmp_path / f"p{i}.webm"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration=1",
                        "-c:a", "libopus", str(path)], check=True)
        parts.append(path)
    target = tmp_path / "audio.mp3"
    sessions.concat_audio(parts, target)
    assert 1.9 < sessions.probe_duration(target) < 2.2
