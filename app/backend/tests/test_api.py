import json

from conftest import FAKE_SENTENCES, wait_for


def create_session(client, audio_bytes, invitation=None):
    files = {"audio": ("Bauausschuss 2026-11-03.mp3", audio_bytes, "audio/mpeg")}
    if invitation is not None:
        files["invitation"] = ("einladung.pdf", invitation, "application/pdf")
    r = client.post("/api/sessions", files=files)
    assert r.status_code == 200, r.text
    return r.json()


def wait_transcribed(client, session_id):
    return wait_for(
        lambda: (s := client.get(f"/api/sessions/{session_id}").json())["transcription"]["status"] == "completed" and s
    )


def test_session_lifecycle(client, audio_bytes, data_dir):
    session = create_session(client, audio_bytes, invitation=b"%PDF-1.4 test")
    sid = session["id"]
    assert session["title"] == "Bauausschuss 2026-11-03"
    assert session["has_invitation"] is True
    assert session["transcription"]["status"] in ("queued", "running", "completed")
    assert "audio_file" not in session

    done = wait_transcribed(client, sid)
    assert done["sentence_count"] == 3
    assert done["speaker_count"] == 2

    transcript = client.get(f"/api/sessions/{sid}/transcript").json()
    assert transcript["sentences"] == FAKE_SENTENCES

    # embeddings are stored but not exposed by any endpoint
    assert (data_dir / "sessions" / sid / "speaker_embeddings.json").exists()

    listed = client.get("/api/sessions").json()
    assert [s["id"] for s in listed["sessions"]] == [sid]
    assert listed["retention_days"] == 7

    inv = client.get(f"/api/sessions/{sid}/invitation")
    assert inv.status_code == 200 and inv.content == b"%PDF-1.4 test"

    assert client.delete(f"/api/sessions/{sid}").status_code == 200
    assert client.get(f"/api/sessions/{sid}").status_code == 404
    assert not (data_dir / "sessions" / sid).exists()
    assert list((data_dir / "jobs").glob("*.json")) == []


def test_audio_supports_range_requests(client, audio_bytes):
    sid = create_session(client, audio_bytes)["id"]
    full = client.get(f"/api/sessions/{sid}/audio")
    assert full.status_code == 200 and full.content == audio_bytes
    part = client.get(f"/api/sessions/{sid}/audio", headers={"Range": "bytes=0-9"})
    assert part.status_code == 206
    assert part.content == audio_bytes[:10]


def test_rejects_wrong_file_types(client):
    r = client.post("/api/sessions", files={"audio": ("notes.txt", b"x", "text/plain")})
    assert r.status_code == 400


def test_invalid_session_ids_are_404(client):
    assert client.get("/api/sessions/../../etc").status_code == 404
    assert client.get("/api/sessions/not-a-session").status_code == 404


def test_state_revisions_detect_conflicts(client, audio_bytes):
    sid = create_session(client, audio_bytes)["id"]
    assert client.get(f"/api/sessions/{sid}/state").json() == {"revision": 0, "state": None}

    state = {"tops": [{"id": "t1", "number": "1", "title": "Eröffnung"}], "assignments": {"s00000": "t1"}}
    r = client.put(f"/api/sessions/{sid}/state", json={"revision": 0, "state": state})
    assert r.json() == {"revision": 1}
    assert client.get(f"/api/sessions/{sid}/state").json() == {"revision": 1, "state": state}
    assert client.get(f"/api/sessions/{sid}").json()["top_count"] == 1

    stale = client.put(f"/api/sessions/{sid}/state", json={"revision": 0, "state": {}})
    assert stale.status_code == 409
    assert stale.json()["detail"]["current_revision"] == 1


def test_state_size_limit(client, audio_bytes):
    sid = create_session(client, audio_bytes)["id"]
    big = json.dumps({"revision": 0, "state": "x" * (11 * 1024 * 1024)})
    r = client.put(f"/api/sessions/{sid}/state", content=big, headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_events_stream_job_snapshots(client, audio_bytes):
    sid = create_session(client, audio_bytes)["id"]
    wait_transcribed(client, sid)
    r = client.get(f"/api/sessions/{sid}/events", params={"close_when_idle": "true"})
    assert r.headers["content-type"].startswith("text/event-stream")
    events = [block for block in r.text.split("\n\n") if block.startswith("event:")]
    job_events = [json.loads(e.split("data: ", 1)[1]) for e in events if e.startswith("event: job")]
    assert [(j["kind"], j["status"]) for j in job_events] == [("transcribe", "completed")]
    assert events[-1].startswith("event: idle")


def test_settings_defaults_update_and_reset(client):
    view = client.get("/api/settings").json()
    assert view["settings"]["highlight_terms"] == []
    assert view["settings"]["prompt_top"] == view["defaults"]["prompt_top"]
    assert view["customized"] == {"prompt_top": False, "prompt_generic": False, "highlight_terms": False}

    r = client.put("/api/settings", json={"highlight_terms": [" Haushalt ", "haushalt", "", "Bebauungsplan Nr. 12"],
                                          "prompt_top": "Fasse zusammen."})
    assert r.status_code == 200
    s = r.json()
    assert s["settings"]["highlight_terms"] == ["Haushalt", "Bebauungsplan Nr. 12"]
    assert s["settings"]["prompt_top"] == "Fasse zusammen."
    assert s["customized"]["prompt_top"] is True

    assert client.put("/api/settings", json={"prompt_generic": "  "}).status_code == 422

    r = client.put("/api/settings", json={"reset": ["prompt_top"]})
    assert r.json()["settings"]["prompt_top"] == view["defaults"]["prompt_top"]
    assert r.json()["settings"]["highlight_terms"] == ["Haushalt", "Bebauungsplan Nr. 12"]


def test_legacy_endpoints_still_serve_old_frontend(client, audio_bytes):
    r = client.post("/api/transcribe", files={"audio": ("a.mp3", audio_bytes, "audio/mpeg")})
    sid = r.json()["job_id"]
    status = wait_for(lambda: (j := client.get(f"/api/transcribe/{sid}").json())["status"] == "completed" and j)
    assert [(l["speaker"], l["text"]) for l in status["transcript"]] == [
        ("SPEAKER_00", "Ich eröffne die Sitzung. Wir kommen zu TOP 1."),
        ("SPEAKER_01", "Keine Einwände."),
    ]
    assert status["audio_url"] == f"/api/sessions/{sid}/audio"


def test_retention_purges_old_sessions(client, audio_bytes, data_dir):
    import main

    sid = create_session(client, audio_bytes)["id"]
    wait_transcribed(client, sid)
    store = main.app.state.sessions
    store.update(sid)  # fresh
    assert store.purge_expired(7 * 86400) == []
    meta = store.get(sid)
    removed = store.purge_expired(7 * 86400, now=meta["updated_at"] + 8 * 86400)
    assert removed == [sid]
