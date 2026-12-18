import json

from conftest import FAKE_SENTENCES, wait_for
from conftest import gurl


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
    import main

    assert set(main.app.state.sessions.read_speaker_embeddings(sid)) == {"SPEAKER_00", "SPEAKER_01"}

    listed = client.get("/api/sessions").json()
    assert [s["id"] for s in listed["sessions"]] == [sid]
    assert listed["retention_days"] == 7

    inv = client.get(f"/api/sessions/{sid}/invitation")
    assert inv.status_code == 200 and inv.content == b"%PDF-1.4 test"

    assert client.delete(f"/api/sessions/{sid}").status_code == 200
    assert client.get(f"/api/sessions/{sid}").status_code == 404
    assert not (data_dir / "sessions" / sid).exists()
    # state, documents and jobs went with the session (foreign keys, requirement 43)
    with main.app.state.db.read() as conn:
        for table in ("sessions", "session_documents", "session_states", "summaries", "jobs"):
            assert conn.exec_driver_sql(f"SELECT COUNT(*) FROM {table}").scalar() == 0, table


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
    assert events[0].startswith("event: ping")  # heartbeat right after connecting
    assert "no-transform" in r.headers["cache-control"]
    job_events = [json.loads(e.split("data: ", 1)[1]) for e in events if e.startswith("event: job")]
    assert [(j["kind"], j["status"]) for j in job_events] == [("transcribe", "completed")]
    assert events[-1].startswith("event: idle")


def test_settings_defaults_update_and_reset(client):
    view = client.get(gurl("/settings")).json()
    assert view["settings"]["highlight_terms"] == []
    assert view["settings"]["prompt_top"] == view["defaults"]["prompt_top"]
    assert view["customized"] == {"prompt_top": False, "prompt_generic": False, "highlight_terms": False}

    r = client.put(gurl("/settings"), json={"highlight_terms": [" Haushalt ", "haushalt", "", "Bebauungsplan Nr. 12"],
                                          "prompt_top": "Fasse zusammen."})
    assert r.status_code == 200
    s = r.json()
    assert s["settings"]["highlight_terms"] == ["Haushalt", "Bebauungsplan Nr. 12"]
    assert s["settings"]["prompt_top"] == "Fasse zusammen."
    assert s["customized"]["prompt_top"] is True

    assert client.put(gurl("/settings"), json={"prompt_generic": "  "}).status_code == 422

    r = client.put(gurl("/settings"), json={"reset": ["prompt_top"]})
    assert r.json()["settings"]["prompt_top"] == view["defaults"]["prompt_top"]
    assert r.json()["settings"]["highlight_terms"] == ["Haushalt", "Bebauungsplan Nr. 12"]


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


def test_api_answers_are_not_cached_in_the_browser(client, audio_bytes):
    """IT-Sicherheitskonzept S2: audio, transcripts and exports must not stay in the browser cache."""
    from conftest import new_client

    sid = create_session(client, audio_bytes)["id"]
    wait_transcribed(client, sid)
    for path in ("/api/sessions", f"/api/sessions/{sid}", f"/api/sessions/{sid}/audio",
                 f"/api/sessions/{sid}/transcript", f"/api/sessions/{sid}/export/protocol.md"):
        r = client.get(path)
        assert r.status_code == 200 and r.headers["cache-control"] == "no-store", path
    ranged = client.get(f"/api/sessions/{sid}/audio", headers={"Range": "bytes=0-9"})
    assert ranged.status_code == 206 and ranged.headers["cache-control"] == "no-store"
    assert new_client().get("/api/sessions").headers["cache-control"] == "no-store"  # 401
    # the event stream keeps its own header; outside /api/ nothing is added
    events = client.get(f"/api/sessions/{sid}/events", params={"close_when_idle": "true"})
    assert events.headers["cache-control"] == "no-cache, no-transform"
    assert "cache-control" not in client.get("/health").headers


def test_temporary_files_stay_in_the_data_directory(data_dir, audio_bytes):
    """Uploads, exports and PDFs pass through temporary files: DATA_DIR/tmp, emptied at start (B4, S1)."""
    import tempfile

    from fastapi.testclient import TestClient

    import main
    from conftest import add_account, add_group, sign_in

    (data_dir / "tmp").mkdir()
    (data_dir / "tmp" / "uebrig.mp3").write_bytes(b"leftover of a crash")
    before = tempfile.tempdir
    with TestClient(main.app, base_url="https://testserver") as c:
        assert tempfile.gettempdir() == str(data_dir / "tmp")
        assert not (data_dir / "tmp" / "uebrig.mp3").exists()
        add_account("tester", role="admin")
        add_group("Bauamt", ["tester"])
        sign_in(c, "tester")
        big = audio_bytes + b"\0" * (2 * 1024 * 1024)  # over Starlette's 1 MB in-memory limit
        assert create_session(c, big)["id"]
        assert list((data_dir / "tmp").iterdir()) == []  # the spooled upload is gone again
    assert tempfile.tempdir == before
