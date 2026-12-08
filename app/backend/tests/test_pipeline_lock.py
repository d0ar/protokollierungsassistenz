import pytest

from conftest import wait_for
from test_api import create_session, wait_transcribed


def test_upload_with_invitation_extracts_agenda_and_assigns_automatically(client, audio_bytes):
    sid = create_session(client, audio_bytes, invitation=b"%PDF-1.4 test")["id"]
    wait_transcribed(client, sid)
    agenda = wait_for(lambda: client.get(f"/api/sessions/{sid}/agenda-extraction").json())
    assert [t["number"] for t in agenda["tops"]] == ["1", "2"]
    assert agenda["committee"] == "Bauausschuss"
    ids = [t["id"] for t in agenda["tops"]]
    result = wait_for(lambda: client.get(f"/api/sessions/{sid}/auto-assignment").json())
    assert result["trigger"] == "auto" and result["mode"] == "fill"
    assert result["assignments"] == {"s00000": ids[0], "s00001": ids[0], "s00002": ids[1]}
    assert [b["sentence_id"] for b in result["boundaries"]] == ["s00000", "s00002"]
    assert result["applied_at"] is None
    # started only once
    kinds = [j["kind"] for j in client.get(f"/api/sessions/{sid}/jobs").json()["jobs"]]
    assert kinds.count("auto_assign") == 1

    r = client.post(f"/api/sessions/{sid}/auto-assignment/applied", json={"job_id": result["job_id"]})
    assert r.status_code == 200
    assert client.post(f"/api/sessions/{sid}/auto-assignment/applied", json={"job_id": "other"}).status_code == 409


def test_manual_auto_assign_with_current_tops(client, audio_bytes):
    sid = create_session(client, audio_bytes)["id"]
    wait_transcribed(client, sid)
    assert client.get(f"/api/sessions/{sid}/agenda-extraction").json() is None
    assert client.get(f"/api/sessions/{sid}/auto-assignment").json() is None
    tops = [{"id": "a", "number": "1", "title": "A"}, {"id": "b", "number": "2", "title": "B"}]
    job = client.post(f"/api/sessions/{sid}/auto-assign", json={"tops": tops, "mode": "replace"}).json()
    assert job["kind"] == "auto_assign"
    result = wait_for(lambda: client.get(f"/api/sessions/{sid}/auto-assignment").json())
    assert result["mode"] == "replace" and result["trigger"] == "manual"
    assert result["assignments"]["s00002"] == "b"


def lock(client, sid, cid, bid="b1", takeover=False, ua="Mozilla/5.0 (Windows NT 10.0) Chrome/158.0"):
    # as nginx forwards it: X-Real-IP = its peer (the trusted reverse proxy), appended to X-Forwarded-For
    return client.post(f"/api/sessions/{sid}/lock", json={"client_id": cid, "browser_id": bid, "takeover": takeover},
                       headers={"user-agent": ua, "x-forwarded-for": "80.147.8.196, 10.10.1.39",
                                "x-real-ip": "10.10.1.39", "x-forwarded-proto": "https"}).json()


@pytest.fixture(autouse=True)
def trusted_proxy(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY", "10.10.1.0/24")


def test_lock_blocks_writes_of_other_clients(client, audio_bytes):
    sid = create_session(client, audio_bytes)["id"]
    wait_transcribed(client, sid)
    r = lock(client, sid, "tab-a")
    assert r["granted"] is True and r["holder"]["device"] == "Windows, Chrome" and r["holder"]["ip"] == "80.147.8.196"
    assert r["holder"]["user"] == "Test Person" and r["holder"]["username"] == "tester"
    assert client.get(f"/api/sessions/{sid}").json()["lock"]["client_id"] == "tab-a"

    other = lock(client, sid, "tab-b", bid="b2")
    assert other["granted"] is False

    body = {"revision": 0, "state": {"tops": []}}
    blocked = client.put(f"/api/sessions/{sid}/state", json=body, headers={"x-client-id": "tab-b"})
    assert blocked.status_code == 423
    assert blocked.json()["detail"]["holder"]["client_id"] == "tab-a"
    assert client.put(f"/api/sessions/{sid}/state", json=body, headers={"x-client-id": "tab-a"}).status_code == 200
    assert client.delete(f"/api/sessions/{sid}", headers={"x-client-id": "tab-b"}).status_code == 423

    # takeover: the holder sees the request, releases, the requester gets the lock
    assert lock(client, sid, "tab-b", bid="b2", takeover=True)["pending_takeover"] is True
    assert lock(client, sid, "tab-a")["takeover_requested"]["client_id"] == "tab-b"
    client.post(f"/api/sessions/{sid}/lock/release", json={"client_id": "tab-a"})
    assert lock(client, sid, "tab-b", bid="b2", takeover=True)["granted"] is True
    assert lock(client, sid, "tab-a")["displaced_by"]["client_id"] == "tab-b"
    client.post(f"/api/sessions/{sid}/lock/release", json={"client_id": "tab-b"})
    assert client.get(f"/api/sessions/{sid}").json()["lock"] is None
