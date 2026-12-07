"""Transcript corrections (requirements 25/29): overlay, recomputed voice fingerprints, consumers."""

from conftest import FAKE_SENTENCES, wait_for
from test_api import create_session, wait_transcribed
from transcript import apply_edits, speaker_segments
from voices import current_fingerprints

RAW = [dict(s) for s in FAKE_SENTENCES]


def test_apply_edits_split_delete_and_speaker():
    edits = {
        "s00001": [
            {"id": "s00001", "text": "Wir kommen", "start": 2.0, "end": 3.0},
            {"id": "s00001~1", "text": "zu TOP 1.", "speaker": "MANUELL_01", "start": 3.0, "end": 4.0},
        ],
        "s00002": [{"id": "s00002", "text": "Keine Einwände.", "deleted": True}],
        "s00000": "garbage",  # ignored
    }
    out = apply_edits(RAW, edits)
    assert [s["id"] for s in out] == ["s00000", "s00001", "s00001~1"]
    assert out[2] == {"id": "s00001~1", "speaker": "MANUELL_01", "text": "zu TOP 1.", "start": 3.0, "end": 4.0}
    assert out[1]["speaker"] == "SPEAKER_00"
    assert [s["id"] for s in apply_edits(RAW, edits, keep_deleted=True)][-1] == "s00002"
    assert apply_edits(RAW, None) == RAW


def test_fingerprints_pending_only_for_changed_speakers():
    diarized = {"SPEAKER_00": [1.0, 0.0], "SPEAKER_01": [0.0, 1.0]}
    # a split keeps the speaker's time ranges: no recomputation needed
    split = apply_edits(RAW, {"s00001": [
        {"id": "s00001", "text": "Wir kommen", "start": 2.0, "end": 3.0},
        {"id": "s00001~1", "text": "zu TOP 1.", "start": 3.0, "end": 4.0},
    ]})
    fp = current_fingerprints(RAW, split, diarized, None)
    assert not fp["SPEAKER_00"]["pending"] and fp["SPEAKER_00"]["embedding"] == [1.0, 0.0]

    moved = apply_edits(RAW, {"s00001": [{"id": "s00001", "text": "Wir kommen zu TOP 1.", "speaker": "MANUELL_01"}]})
    fp = current_fingerprints(RAW, moved, diarized, None)
    assert fp["SPEAKER_00"]["pending"] and fp["MANUELL_01"]["pending"]
    assert fp["SPEAKER_00"]["embedding"] is None  # never the mixed voice
    assert not fp["SPEAKER_01"]["pending"]

    recomputed = {"MANUELL_01": {"signature": fp["MANUELL_01"]["signature"], "embedding": [0.6, 0.8]}}
    fp2 = current_fingerprints(RAW, moved, diarized, recomputed)
    assert fp2["MANUELL_01"] == {**fp["MANUELL_01"], "embedding": [0.6, 0.8], "pending": False}
    assert speaker_segments(moved)["MANUELL_01"] == [(2.0, 4.0)]


def fake_embed(path, segments_by_speaker, models):
    return {s: ([1.0, 0.0] if s == "SPEAKER_00" else [0.6, 0.8]) for s in segments_by_speaker}


def test_recompute_job_and_profile_for_a_new_speaker(client, audio_bytes):
    import main

    main.app.state.embed_fn = fake_embed
    try:
        sid = create_session(client, audio_bytes)["id"]
        wait_transcribed(client, sid)
        state = {"version": 1, "tops": [], "assignments": {}, "speakerNames": {"MANUELL_01": "Frau Schulz"},
                 "transcriptEdits": {"s00001": [{"id": "s00001", "text": "Wir kommen zu TOP 1.", "speaker": "MANUELL_01"}]}}
        assert client.put(f"/api/sessions/{sid}/state", json={"revision": 0, "state": state}).status_code == 200

        speakers = client.get(f"/api/sessions/{sid}/speakers").json()["speakers"]
        assert speakers["MANUELL_01"] == {"has_embedding": False, "pending": True, "linked_profile": None, "match": None}
        assert speakers["SPEAKER_01"]["pending"] is False and speakers["SPEAKER_01"]["has_embedding"]
        r = client.post(f"/api/sessions/{sid}/speakers/MANUELL_01/profile", json={"name": "Frau Schulz"})
        assert r.status_code == 409

        job = client.post(f"/api/sessions/{sid}/speaker-embeddings").json()["job"]
        assert job["kind"] == "speaker_embeddings"
        wait_for(lambda: client.get(f"/api/jobs/{job['id']}").json()["status"] == "completed")
        speakers = client.get(f"/api/sessions/{sid}/speakers").json()["speakers"]
        assert speakers["MANUELL_01"]["has_embedding"] and not speakers["MANUELL_01"]["pending"]
        assert not speakers["SPEAKER_00"]["pending"]
        assert client.post(f"/api/sessions/{sid}/speaker-embeddings").json() == {"job": None}

        r = client.post(f"/api/sessions/{sid}/speakers/MANUELL_01/profile", json={"name": "Frau Schulz"})
        assert r.status_code == 200
        # recognized in the next session by the recomputed voice
        s2 = create_session(client, audio_bytes)["id"]
        wait_transcribed(client, s2)
        main.app.state.embed_fn = lambda p, segs, m: {s: [0.6, 0.8] for s in segs}
        state2 = {**state, "speakerNames": {}}
        client.put(f"/api/sessions/{s2}/state", json={"revision": 0, "state": state2})
        job2 = client.post(f"/api/sessions/{s2}/speaker-embeddings").json()["job"]
        wait_for(lambda: client.get(f"/api/jobs/{job2['id']}").json()["status"] == "completed")
        match = client.get(f"/api/sessions/{s2}/speakers").json()["speakers"]["MANUELL_01"]["match"]
        assert match["name"] == "Frau Schulz"
    finally:
        main.app.state.embed_fn = None


def test_auto_assignment_reads_the_corrected_transcript(client, audio_bytes):
    import main

    seen = []

    def complete(messages):
        seen.append("\n".join(m["content"] for m in messages))
        return "s00000 | 1\n", "stop"

    main.app.state.llm_complete_fn = complete
    sid = create_session(client, audio_bytes)["id"]
    wait_transcribed(client, sid)
    state = {"version": 1, "tops": [], "assignments": {}, "speakerNames": {},
             "transcriptEdits": {
                 "s00000": [{"id": "s00000", "text": "Ich eröffne die öffentliche Sitzung."}],
                 "s00002": [{"id": "s00002", "text": "Keine Einwände.", "deleted": True}],
             }}
    client.put(f"/api/sessions/{sid}/state", json={"revision": 0, "state": state})
    r = client.post(f"/api/sessions/{sid}/auto-assign", json={"tops": [{"id": "t1", "number": "1", "title": "Eröffnung"}]})
    wait_for(lambda: client.get(f"/api/jobs/{r.json()['id']}").json()["status"] == "completed")
    prompt = seen[-1]
    assert "öffentliche Sitzung" in prompt
    assert "Keine Einwände" not in prompt
