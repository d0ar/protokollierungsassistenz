"""Groups as workspaces (ADR-0010, requirement 31 block 2)."""

import io
import time

import pytest

from conftest import add_account, add_group, new_client, sign_in
from test_api import wait_transcribed


def _upload(c, audio_bytes, group_id=None):
    data = {"group_id": group_id} if group_id else {}
    return c.post("/api/sessions", files={"audio": ("sitzung.mp3", io.BytesIO(audio_bytes), "audio/mpeg")}, data=data)


@pytest.fixture
def two_groups(client):
    """Bauamt (tester, hmeier) and Jugendamt (kschulz); returns their ids and signed-in clients."""
    import main

    groups = main.app.state.groups
    bau = groups.by_name("Bauamt")["id"]
    add_account("hmeier")
    add_account("kschulz")
    groups.set_members(bau, ["tester", "hmeier"])
    jugend = add_group("Jugendamt", ["kschulz"])
    hmeier, kschulz = new_client(), new_client()
    sign_in(hmeier, "hmeier")
    sign_in(kschulz, "kschulz")
    return {"bau": bau, "jugend": jugend, "hmeier": hmeier, "kschulz": kschulz}


def test_members_see_only_their_groups_sessions(client, two_groups, audio_bytes):
    hmeier, kschulz = two_groups["hmeier"], two_groups["kschulz"]
    sid = _upload(hmeier, audio_bytes).json()["id"]  # only one group: no choice needed
    wait_transcribed(hmeier, sid)
    meta = hmeier.get(f"/api/sessions/{sid}").json()
    assert meta["group_id"] == two_groups["bau"] and meta["group_name"] == "Bauamt"

    assert [s["id"] for s in hmeier.get("/api/sessions").json()["sessions"]] == [sid]
    assert kschulz.get("/api/sessions").json()["sessions"] == []
    # everything of the session looks as if it did not exist
    job_id = meta["transcription_job_id"]
    for path in ("", "/transcript", "/audio", "/state", "/summaries", "/events", "/export/protocol.md"):
        assert kschulz.get(f"/api/sessions/{sid}{path}").status_code == 404, path
    assert kschulz.get(f"/api/jobs/{job_id}").status_code == 404
    assert kschulz.put(f"/api/sessions/{sid}/state", json={"revision": 0, "state": {}}).status_code == 404
    assert kschulz.delete(f"/api/sessions/{sid}").status_code == 404
    assert kschulz.post(f"/api/sessions/{sid}/lock", json={"client_id": "x", "browser_id": "y"}).status_code == 404
    # the administrator sees all
    assert sid in [s["id"] for s in client.get("/api/sessions").json()["sessions"]]


def test_group_choice_when_creating(client, two_groups, audio_bytes):
    import main

    add_account("nobody")
    nobody = new_client()
    sign_in(nobody, "nobody")
    r = _upload(nobody, audio_bytes)
    assert r.status_code == 403 and "keiner Gruppe" in r.json()["detail"]

    main.app.state.groups.set_members(two_groups["jugend"], ["kschulz", "hmeier"])
    hmeier = two_groups["hmeier"]
    assert _upload(hmeier, audio_bytes).status_code == 422  # two groups: must choose
    assert _upload(hmeier, audio_bytes, two_groups["jugend"]).json()["group_id"] == two_groups["jugend"]
    assert _upload(two_groups["kschulz"], audio_bytes, two_groups["bau"]).status_code == 403
    rec = hmeier.post("/api/recordings", data={"mime": "audio/webm", "group_id": two_groups["bau"]})
    assert rec.status_code == 200 and rec.json()["group_id"] == two_groups["bau"]

    groups = {g["name"]: g for g in hmeier.get("/api/groups").json()["groups"]}
    assert set(groups) == {"Bauamt", "Jugendamt"} and groups["Bauamt"]["retention_days"] == 7
    assert [g["name"] for g in two_groups["kschulz"].get("/api/groups").json()["groups"]] == ["Jugendamt"]
    admin_view = {g["name"]: g["member"] for g in client.get("/api/groups").json()["groups"]}
    assert admin_view == {"Bauamt": True, "Jugendamt": False}


def test_sessions_list_can_be_filtered_by_group(client, two_groups, audio_bytes):
    a = _upload(client, audio_bytes, two_groups["bau"]).json()["id"]
    b = _upload(client, audio_bytes, two_groups["jugend"]).json()["id"]  # administrators may use any group
    assert {s["id"] for s in client.get("/api/sessions").json()["sessions"]} == {a, b}
    assert [s["id"] for s in client.get("/api/sessions", params={"group": two_groups["jugend"]}).json()["sessions"]] == [b]


def test_administrator_access_to_a_foreign_group_is_logged_once(client, two_groups, audio_bytes):
    import main

    sid = _upload(two_groups["kschulz"], audio_bytes).json()["id"]
    for _ in range(3):
        assert client.get(f"/api/sessions/{sid}").status_code == 200
    client.get(f"/api/sessions/{sid}/state")
    entries = [e for e in main.app.state.audit.entries() if e["event"] == "admin_session_access"]
    assert len(entries) == 1
    assert entries[0]["actor"] == "tester" and entries[0]["session"] == sid and entries[0]["group_name"] == "Jugendamt"
    # in his own group nothing is logged
    own = _upload(client, audio_bytes, two_groups["bau"]).json()["id"]
    client.get(f"/api/sessions/{own}")
    assert len([e for e in main.app.state.audit.entries() if e["event"] == "admin_session_access"]) == 1


def test_administrators_move_sessions(client, two_groups, audio_bytes):
    import main

    hmeier, kschulz = two_groups["hmeier"], two_groups["kschulz"]
    sid = _upload(hmeier, audio_bytes).json()["id"]
    wait_transcribed(hmeier, sid)
    assert hmeier.post(f"/api/sessions/{sid}/group", json={"group_id": two_groups["jugend"]}).status_code == 403
    before = main.app.state.sessions.get(sid)["updated_at"]
    r = client.post(f"/api/sessions/{sid}/group", json={"group_id": two_groups["jugend"]})
    assert r.status_code == 200 and r.json()["group_name"] == "Jugendamt"
    assert r.json()["updated_at"] == before  # moving does not restart the retention period
    assert hmeier.get(f"/api/sessions/{sid}").status_code == 404
    assert kschulz.get(f"/api/sessions/{sid}").status_code == 200
    moved = next(e for e in main.app.state.audit.entries() if e["event"] == "session_moved")
    assert moved["from_group"] == two_groups["bau"] and moved["to_group"] == two_groups["jugend"]


def test_retention_per_group(client, two_groups, audio_bytes, monkeypatch):
    import main

    monkeypatch.setenv("SESSION_RETENTION_DAYS_MAX", "30")
    a = _upload(client, audio_bytes, two_groups["bau"]).json()["id"]
    b = _upload(client, audio_bytes, two_groups["jugend"]).json()["id"]
    for sid in (a, b):
        wait_transcribed(client, sid)
        main.app.state.sessions.update(sid, updated_at=time.time() - 10 * 86400, keep_updated_at=True)

    assert client.patch(f"/api/admin/groups/{two_groups['jugend']}", json={"retention_days": 31}).status_code == 422
    preview = client.get(f"/api/admin/groups/{two_groups['jugend']}/retention-preview", params={"days": 14}).json()
    assert preview["would_delete"] == 0
    r = client.patch(f"/api/admin/groups/{two_groups['jugend']}", json={"retention_days": 14})
    assert r.status_code == 200 and r.json()["retention_days"] == 14
    assert client.get(f"/api/admin/groups/{two_groups['bau']}/retention-preview").json()["would_delete"] == 1

    removed = main.app.state.sessions.purge_expired(lambda meta: main._max_age_seconds(main.app, meta))
    assert removed == [a]  # Bauamt keeps the standard 7 days, Jugendamt 14
    r = client.patch(f"/api/admin/groups/{two_groups['jugend']}", json={"standard_retention": True})
    assert r.json()["retention_days"] == 7 and r.json()["retention_custom"] is None
    events = [e["event"] for e in main.app.state.audit.entries()]
    assert events.count("group_retention_changed") == 2


def test_retention_without_a_maximum_can_only_be_shortened(client, two_groups):
    assert client.patch(f"/api/admin/groups/{two_groups['bau']}", json={"retention_days": 8}).status_code == 422
    assert client.patch(f"/api/admin/groups/{two_groups['bau']}", json={"retention_days": 3}).json()["retention_days"] == 3


def test_group_administration(client, two_groups):
    import main

    assert two_groups["hmeier"].get("/api/admin/groups").status_code == 403
    r = client.post("/api/admin/groups", json={"name": "  Kreistag   Büro "})
    assert r.status_code == 200 and r.json()["name"] == "Kreistag Büro"
    gid = r.json()["id"]
    assert client.post("/api/admin/groups", json={"name": "kreistag büro"}).status_code == 422  # unique
    assert client.put(f"/api/admin/groups/{gid}/members", json={"usernames": ["hmeier", "gibtsnicht"]}).status_code == 422
    r = client.put(f"/api/admin/groups/{gid}/members", json={"usernames": ["HMeier", "kschulz"]})
    assert r.json()["members"] == ["hmeier", "kschulz"]
    client.put(f"/api/admin/groups/{gid}/members", json={"usernames": ["kschulz"]})
    events = [(e["event"], e.get("account")) for e in main.app.state.audit.entries() if e.get("group") == gid]
    assert ("group_member_removed", "hmeier") in events and ("group_member_added", "kschulz") in events
    assert client.patch(f"/api/admin/groups/{gid}", json={"name": "Kreistagsbüro"}).json()["name"] == "Kreistagsbüro"
    listed = {g["name"]: g for g in client.get("/api/admin/groups").json()["groups"]}
    assert listed["Jugendamt"]["members"] == ["kschulz"] and listed["Bauamt"]["session_count"] == 0
    accounts = {a["username"]: a for a in client.get("/api/admin/accounts").json()["accounts"]}
    assert set(accounts["kschulz"]["groups"]) == {two_groups["jugend"], gid}


def test_dissolving_a_group_deletes_its_sessions(client, two_groups, audio_bytes):
    import main

    sid = _upload(two_groups["kschulz"], audio_bytes).json()["id"]
    other = _upload(two_groups["hmeier"], audio_bytes).json()["id"]
    wait_transcribed(client, sid)
    gid = two_groups["jugend"]
    r = client.post(f"/api/admin/groups/{gid}/delete", json={"confirm_name": "jugendamt"})
    assert r.status_code == 422
    r = client.post(f"/api/admin/groups/{gid}/delete", json={"confirm_name": "Jugendamt"})
    assert r.status_code == 200 and r.json()["sessions"] == 1
    assert not main.app.state.sessions.exists(sid) and main.app.state.sessions.exists(other)
    assert main.app.state.groups.get(gid) is None
    entry = next(e for e in main.app.state.audit.entries() if e["event"] == "group_deleted")
    assert entry["name"] == "Jugendamt" and entry["members"] == ["kschulz"]


def test_deleting_an_account_removes_its_memberships(client, two_groups):
    import main

    client.patch("/api/admin/accounts/hmeier", json={"disabled": True})
    for path in main.app.state.audit.dir.glob("*.jsonl"):
        path.unlink()
    assert client.delete("/api/admin/accounts/hmeier").status_code == 200
    assert main.app.state.groups.get(two_groups["bau"])["members"] == ["tester"]


def test_sessions_without_group_move_to_allgemein(data_dir, audio_bytes):
    from fastapi.testclient import TestClient

    import main
    from sessions import SessionStore

    old = SessionStore(data_dir).create(io.BytesIO(audio_bytes), "alt.mp3")
    assert old["group_id"] is None
    with TestClient(main.app, base_url="https://testserver"):
        groups = main.app.state.groups.list()
        assert [g["name"] for g in groups] == ["Allgemein"]
        migrated = main.app.state.sessions.get(old["id"])
        assert migrated["group_id"] == groups[0]["id"] and migrated["updated_at"] == old["updated_at"]
        entry = main.app.state.audit.entries()[0]
        assert entry["event"] == "sessions_migrated" and entry["sessions"] == 1
    # a second start changes nothing
    with TestClient(main.app, base_url="https://testserver"):
        assert len(main.app.state.groups.list()) == 1
        assert [e["event"] for e in main.app.state.audit.entries()] == ["sessions_migrated"]



def test_open_event_stream_ends_when_the_membership_ends(client, two_groups, audio_bytes, monkeypatch):
    import threading

    import main

    monkeypatch.setattr(main, "SSE_AUTH_CHECK_SECONDS", 0.1)
    hmeier = two_groups["hmeier"]
    sid = _upload(hmeier, audio_bytes).json()["id"]
    wait_transcribed(hmeier, sid)
    groups = main.app.state.groups
    timer = threading.Timer(0.3, lambda: groups.set_members(two_groups["bau"], ["tester"]))
    timer.start()
    with hmeier.stream("GET", f"/api/sessions/{sid}/events") as r:
        text = "".join(r.iter_text())
    assert "event: deleted" in text
