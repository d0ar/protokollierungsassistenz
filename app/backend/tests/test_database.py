"""Requirement 43 (ADR-0013): taking over the JSON data, start guard, backups, clean-up."""

import json
import os
import stat
import time

import pytest

from conftest import TEST_PASSWORD


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def legacy_data(root, sid="0123456789abcdef0123456789abcdef"):
    """A small installation from before requirement 43 (JSON files)."""
    from auth import hash_password

    _write(root / "auth" / "accounts.json", {"accounts": {"hmeier": {
        "username": "hmeier", "display_name": "Hanna Meier", "role": "admin", "disabled": False,
        "created_at": 1.0, "password_hash": hash_password(TEST_PASSWORD), "password_changed_at": time.time(),
        "must_change": False, "one_time_expires_at": None, "signins_valid_after": 1.0, "failures": 0,
        "wait_until": 0}}})  # no last_sign_in_at yet: the field is missing in older files
    _write(root / "auth" / "signins.json", {"signins": {"abc": {
        "id": "s1", "username": "hmeier", "created_at": 2.0, "last_seen": 3.0, "remember": False,
        "expires_at": None, "device": "Linux, Firefox", "ip": "10.0.0.1"}}})
    _write(root / "auth" / "groups.json", {"groups": {"g-1": {
        "id": "g-1", "name": "Bauamt", "members": ["hmeier"], "retention_days": None, "created_at": 1.5}}})
    _write(root / "groups" / "g-1" / "settings.json", {"highlight_terms": ["Haushalt"], "seeded_types": ["diktat"],
                                                       "protocol_types": []})
    _write(root / "groups" / "g-1" / "speakers" / "profiles.json", {"p1": {
        "id": "p1", "name": "Landrat", "created_at": 1, "updated_at": 2, "last_used_at": 2,
        "samples": [{"embedding": [0.1, 0.2], "session_id": sid, "speaker": "SPEAKER_00", "added_at": 2.5}]}})
    session = root / "sessions" / sid
    _write(session / "session.json", {
        # recent, or the retention clean-up at start would delete it
        "id": sid, "created_at": time.time() - 60, "updated_at": time.time() - 30.5, "title": "Bauausschuss", "audio_filename": "b.mp3",
        "audio_file": "audio.mp3", "audio_bytes": 3, "duration_seconds": None, "invitation_filename": None,
        "invitation_file": None, "transcription_job_id": "j1", "sentence_count": 1, "speaker_count": 1,
        "top_count": 1, "options": {"single_speaker": False}, "group_id": "g-1"})
    (session / "audio.mp3").write_bytes(b"ID3")
    _write(session / "transcript.json", {"sentences": [{"id": "s00000", "speaker": "SPEAKER_00", "text": "Ä",
                                                        "start": 0.0, "end": 1.25}]})
    _write(session / "speaker_embeddings.json", {"SPEAKER_00": [0.1, 0.2]})
    _write(session / "state.json", {"revision": 7, "state": {"tops": [{"id": "t1", "title": "Haushalt"}]}})
    _write(session / "summaries.json", {"t1": {"status": "done", "text": "Beschlossen.", "job_id": None,
                                               "previous": {"text": "Alt."}}})
    (session / ".state.json.123.tmp").write_text("{")  # leftover of an interrupted write
    _write(root / "jobs" / "j1.json", {
        "id": "j1", "session_id": sid, "kind": "transcribe", "params": {}, "status": "completed", "progress": 100,
        "message": "Fertig", "error": None, "result": {"sentence_count": 1}, "created_at": 9.0, "started_at": 9.5,
        "finished_at": 10.0, "attempts": 1})
    (root / "audit").mkdir()
    t = round(time.time() - 100, 3)  # recent, or the audit retention would delete them at start
    (root / "audit" / "2026-11.jsonl").write_text(
        f'{{"ts":{t},"event":"login","actor":"hmeier","ip":"10.0.0.1"}}\n'
        f'{{"ts":{t + 1},"event":"session_created","actor":"hmeier","ip":null,"session":"{sid}"}}\n',
        encoding="utf-8")
    return sid


def run(root, *args):
    """python -m migrate_json in DATA_DIR=root (set by the data_dir fixture)."""
    import migrate_json

    assert os.environ["DATA_DIR"] == str(root)
    return migrate_json.main(list(args))


def test_json_data_is_taken_over_checked_and_kept(data_dir, capsys):
    sid = legacy_data(data_dir)
    assert run(data_dir) == 0
    out = capsys.readouterr().out
    assert "alle Daten stimmen Feld für Feld" in out and "Datenbank installiert" in out
    assert ".state.json.123.tmp" in out  # named as ignored
    db_file = data_dir / "protokoll.db"
    assert stat.S_IMODE(db_file.stat().st_mode) == 0o600
    assert (data_dir / "auth" / "accounts.json").exists()  # the JSON files stay (way back)
    assert not (data_dir / ".migration").exists()

    from auth import AccountStore
    from sessions import SessionStore
    from summaries import SummaryStore

    sessions = SessionStore(data_dir)
    assert sessions.get(sid)["title"] == "Bauausschuss"
    assert sessions.read_state(sid) == {"revision": 7, "state": {"tops": [{"id": "t1", "title": "Haushalt"}]}}
    assert SummaryStore(sessions).get(sid, "t1")["previous"] == {"text": "Alt."}
    assert AccountStore(data_dir).get("hmeier")["last_sign_in_at"] is None

    # a second run sees the mark and changes nothing
    before = db_file.stat().st_mtime_ns
    assert run(data_dir) == 0
    assert "bereits übernommen" in capsys.readouterr().out
    assert db_file.stat().st_mtime_ns == before


def test_the_app_runs_on_the_taken_over_data(data_dir):
    from fastapi.testclient import TestClient

    import main
    from conftest import sign_in

    sid = legacy_data(data_dir)
    assert run(data_dir) == 0
    with TestClient(main.app, base_url="https://testserver") as c:
        sign_in(c, "hmeier")
        listed = c.get("/api/sessions").json()["sessions"]
        assert [s["id"] for s in listed] == [sid]
        assert c.get(f"/api/sessions/{sid}/state").json()["revision"] == 7
        assert c.get(f"/api/sessions/{sid}/summaries").json()["summaries"]["t1"]["text"] == "Beschlossen."
        events = [e["event"] for e in c.get("/api/admin/audit").json()["entries"]]
        assert events[-2:] == ["session_created", "login"]  # the former entries, newest first


def test_inconsistent_data_stops_without_writing(data_dir, capsys):
    legacy_data(data_dir)
    _write(data_dir / "jobs" / "j2.json", {
        "id": "j2", "session_id": "f" * 32, "kind": "summarize", "params": {}, "status": "failed",
        "created_at": 1.0})
    groups = json.loads((data_dir / "auth" / "groups.json").read_text())
    groups["groups"]["g-1"]["members"].append("niemand")
    _write(data_dir / "auth" / "groups.json", groups)
    assert run(data_dir) == 1
    out = capsys.readouterr().out
    assert "FUNDE (2)" in out
    assert "Job j2" in out and "Mitglied „niemand“ hat kein Konto" in out
    assert not (data_dir / "protokoll.db").exists()


def test_a_difference_in_the_check_discards_the_database(data_dir, capsys, monkeypatch):
    import sessions

    legacy_data(data_dir)
    original = sessions.SessionStore.get
    monkeypatch.setattr(sessions.SessionStore, "get", lambda self, sid: {**original(self, sid), "title": "Falsch"})
    assert run(data_dir) == 1
    out = capsys.readouterr().out
    assert "PRÜFUNG FEHLGESCHLAGEN" in out and "Metadaten: weicht ab" in out
    assert not (data_dir / "protokoll.db").exists() and not (data_dir / ".migration").exists()


def test_trial_run_installs_nothing(data_dir, capsys):
    legacy_data(data_dir)
    assert run(data_dir, "--check") == 0
    assert "Probelauf" in capsys.readouterr().out
    assert not (data_dir / "protokoll.db").exists()


def test_backend_refuses_json_that_was_not_taken_over(data_dir):
    from fastapi.testclient import TestClient

    import main
    from db import JsonNotMigrated

    legacy_data(data_dir)
    with pytest.raises(JsonNotMigrated, match="migrate_json"):
        with TestClient(main.app, base_url="https://testserver"):
            pass
    assert not (data_dir / "protokoll.db").exists()


def test_command_line_refuses_json_that_was_not_taken_over(data_dir):
    import auth
    from db import JsonNotMigrated

    legacy_data(data_dir)
    with pytest.raises(JsonNotMigrated):
        auth._cli(["admin", "notfall"])


def test_removing_the_json_files_needs_the_mark_and_yes(data_dir, capsys):
    sid = legacy_data(data_dir)
    assert run(data_dir, "--remove-json", "--yes") == 1  # not taken over yet
    assert run(data_dir) == 0
    assert run(data_dir, "--remove-json") == 0
    assert "Nichts gelöscht" in capsys.readouterr().out
    assert (data_dir / "auth" / "accounts.json").exists()
    assert run(data_dir, "--remove-json", "--yes") == 0
    assert not (data_dir / "auth").exists() and not (data_dir / "jobs").exists()
    assert not (data_dir / "sessions" / sid / "session.json").exists()
    assert (data_dir / "sessions" / sid / "audio.mp3").exists()  # audio stays
    from db import legacy_json_files

    assert legacy_json_files(data_dir) == []


def test_fresh_installation_starts_with_an_empty_database(client, data_dir):
    import main

    assert (data_dir / "protokoll.db").exists()
    assert stat.S_IMODE((data_dir / "protokoll.db").stat().st_mode) == 0o600
    with main.app.state.db.read() as conn:
        assert conn.exec_driver_sql("SELECT COUNT(*) FROM accounts").scalar() == 1  # "tester" of the fixture


def test_daily_backup_is_consistent_rotated_and_private(data_dir, monkeypatch):
    import sqlite3

    from auth import AccountStore
    from backup import daily_backup, daily_files
    from db import database

    monkeypatch.setenv("DB_BACKUP_KEEP", "3")
    AccountStore(data_dir).create("hmeier")
    db = database(data_dir)
    folder = data_dir / "backups"
    day = 86400
    start = time.mktime((2026, 12, 1, 12, 0, 0, 0, 0, -1))
    for i in range(5):
        daily_backup(db, folder, now=start + i * day)
    assert daily_backup(db, folder, now=start + 4 * day + 60) is None  # today's copy exists
    names = [p.name for p in daily_files(folder)]
    assert names == ["protokoll-2026-12-03.db", "protokoll-2026-12-04.db", "protokoll-2026-12-05.db"]
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    newest = folder / names[-1]
    assert stat.S_IMODE(newest.stat().st_mode) == 0o600
    with sqlite3.connect(newest) as conn:
        assert conn.execute("SELECT username FROM accounts").fetchall() == [("hmeier",)]


def test_manual_backup_command(data_dir, capsys):
    import backup

    assert backup.main([]) == 0
    assert "Kopie der Datenbank angelegt" in capsys.readouterr().out
    copies = list((data_dir / "backups").glob("protokoll-manuell-*.db"))
    assert len(copies) == 1 and backup.daily_files(data_dir / "backups") == []  # not rotated


def test_schema_update_saves_a_copy_first(data_dir, monkeypatch):
    import alembic.command

    import db as dbmod

    database = dbmod.database(data_dir)
    monkeypatch.setattr(dbmod, "current_revision", lambda d: "0000")  # pretend an older schema
    monkeypatch.setattr(alembic.command, "upgrade", lambda cfg, rev: None)
    assert dbmod.upgrade_schema(database, backup_dir=data_dir / "backups") is True
    assert len(list((data_dir / "backups").glob("protokoll-vor-schema-*.db"))) == 1


def test_interrupted_deletion_leaves_a_folder_that_is_cleared_at_start(data_dir, audio_bytes):
    from fastapi.testclient import TestClient

    import main
    from conftest import add_account, add_group, sign_in
    from test_api import create_session

    with TestClient(main.app, base_url="https://testserver") as c:
        add_account("tester", role="admin")
        add_group("Bauamt", ["tester"])
        sign_in(c, "tester")
        sid = create_session(c, audio_bytes)["id"]
        for i in range(3):  # other sessions keep the orphans a minority
            create_session(c, audio_bytes)
        with main.app.state.db.write() as conn:  # the rows are gone, the folder was not removed yet
            conn.exec_driver_sql("DELETE FROM sessions WHERE id = ?", (sid,))
        assert (data_dir / "sessions" / sid).exists()
    with TestClient(main.app, base_url="https://testserver"):
        assert not (data_dir / "sessions" / sid).exists()
        assert len(main.app.state.sessions.list()) == 3


def test_most_folders_without_sessions_are_left_alone(data_dir):
    from sessions import SessionStore

    store = SessionStore(data_dir)
    for i in range(5):
        (data_dir / "sessions" / f"{i:032x}").mkdir(parents=True)
    assert store.remove_orphan_folders() == []  # an empty or wrong database: only a warning
    assert len(list((data_dir / "sessions").iterdir())) == 5


def test_dissolving_a_group_with_sessions_needs_them_gone_first(client, audio_bytes):
    """The foreign key keeps a session's group (RESTRICT): no session without its group."""
    from sqlalchemy.exc import IntegrityError

    import main
    from test_api import create_session

    sid = create_session(client, audio_bytes)["id"]
    group_id = main.app.state.sessions.get(sid)["group_id"]
    with pytest.raises(IntegrityError):
        with main.app.state.db.write() as conn:
            conn.exec_driver_sql("DELETE FROM groups WHERE id = ?", (group_id,))
    assert main.app.state.groups.get(group_id) is not None
