"""
Taking over the JSON data of an installation from before requirement 43 (ADR-0013).

    python -m migrate_json                  analyse, take over, check; installs the database
    python -m migrate_json --check          the same as a trial run: nothing is installed
    python -m migrate_json --remove-json    list the JSON files that were taken over
    python -m migrate_json --remove-json --yes   ... and delete them (after the OK)

Run it with the backend stopped:
    docker compose run --rm --no-deps backend python -m migrate_json

How it works:
1. Every JSON file under DATA_DIR is read and checked. Anything inconsistent (a session
   of a group that does not exist, a job of a deleted session, a member without an account,
   unknown fields or files) is a finding: the run stops, lists all findings and writes
   nothing (Q16). Leftovers without content (*.tmp, __pycache__, DATA_DIR/tmp) are ignored
   and named in the report.
2. Everything is written in one transaction into a new database in DATA_DIR/.migration/.
3. The data is read back through the application's own stores and compared field by field
   with the JSON originals. Any difference stops the run; the new database is discarded.
4. Only then the database is moved to DATA_DIR/protokoll.db and marked as taken over.
   The JSON files stay untouched (way back: the previous version) until --remove-json.

A second run finds the mark and changes nothing.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ID_RE = re.compile(r"^[0-9a-f]{32}$")

SESSION_DOCUMENTS = ("transcript", "speaker_embeddings", "speaker_embeddings_edited",
                     "agenda_extraction", "auto_assignment")
SESSION_JSON = {f"{name}.json" for name in SESSION_DOCUMENTS} | {"session.json", "state.json", "summaries.json"}

TOP_LEVEL_KNOWN = {"auth", "sessions", "groups", "jobs", "audit", "tmp", "backups", ".migration"}
ACCOUNT_DEFAULTS = {"disabled": False, "must_change": False, "failures": 0, "wait_until": 0}
PROFILE_FIELDS = {"id", "name", "samples", "created_at", "updated_at", "last_used_at"}
SAMPLE_FIELDS = {"embedding", "session_id", "speaker", "added_at"}
GROUP_FIELDS = {"id", "name", "members", "retention_days", "created_at"}


@dataclass
class Source:
    accounts: dict[str, dict[str, Any]] = field(default_factory=dict)
    signins: dict[str, dict[str, Any]] = field(default_factory=dict)
    groups: dict[str, dict[str, Any]] = field(default_factory=dict)
    sessions: dict[str, dict[str, Any]] = field(default_factory=dict)       # id -> meta
    states: dict[str, dict[str, Any]] = field(default_factory=dict)         # id -> {"revision", "state"}
    documents: dict[str, dict[str, Any]] = field(default_factory=dict)      # id -> {name: data}
    summaries: dict[str, dict[str, Any]] = field(default_factory=dict)      # id -> {top_id: entry}
    settings: dict[str, dict[str, Any]] = field(default_factory=dict)       # group id -> stored settings
    profiles: dict[str, dict[str, Any]] = field(default_factory=dict)       # group id -> {profile id: profile}
    jobs: dict[str, dict[str, Any]] = field(default_factory=dict)
    audit: list[dict[str, Any]] = field(default_factory=list)
    files: list[Path] = field(default_factory=list)                         # all JSON files taken over


@dataclass
class Report:
    findings: list[str] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def finding(self, text: str) -> None:
        self.findings.append(text)


def _read(path: Path, report: Report, root: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        report.finding(f"{path.relative_to(root)}: nicht lesbar ({e})")
        return None


def _is_junk(path: Path) -> bool:
    return path.name.endswith(".tmp") or path.name == "__pycache__" or path.suffix == ".pyc"


# ----- 1. reading and checking -----


def analyse(root: Path) -> tuple[Source, Report]:
    from auth import ACCOUNT_FIELDS, ROLES
    from auth import SIGNIN_FIELDS
    from jobs import Job

    src, report = Source(), Report()
    rel = lambda p: str(p.relative_to(root))  # noqa: E731

    for entry in sorted(root.iterdir()):
        name = entry.name
        if name in TOP_LEVEL_KNOWN or name.startswith("protokoll.db"):
            continue
        if _is_junk(entry):
            report.ignored.append(name)
        elif name in ("settings.json", "speakers"):
            report.finding(f"{name}: zentrale Einstellungen/Sprecherprofile aus der Zeit vor den Gruppen "
                           "(ADR-0010) - bitte einer Gruppe zuordnen oder verwerfen")
        else:
            report.finding(f"{name}: unbekannter Eintrag in DATA_DIR")
    if (root / "tmp").exists():
        report.ignored.append("tmp/ (temporäre Dateien, beim Start geleert)")

    # accounts
    path = root / "auth" / "accounts.json"
    if path.exists():
        data = _read(path, report, root) or {}
        src.files.append(path)
        for key, account in (data.get("accounts") or {}).items():
            if account.get("username") != key:
                report.finding(f"Konto {key}: Benutzername im Eintrag weicht ab ({account.get('username')})")
            unknown = set(account) - set(ACCOUNT_FIELDS)
            if unknown:
                report.finding(f"Konto {key}: unbekannte Felder {sorted(unknown)}")
            if account.get("role") not in ROLES or not account.get("password_hash"):
                report.finding(f"Konto {key}: Rolle oder Passwort-Hash fehlt")
            src.accounts[key] = account
    for other in sorted((root / "auth").glob("*")) if (root / "auth").exists() else []:
        if other.name not in ("accounts.json", "signins.json", "groups.json"):
            (report.ignored if _is_junk(other) else report.findings).append(f"{rel(other)}: unbekannte Datei")

    # sign-ins
    path = root / "auth" / "signins.json"
    if path.exists():
        data = _read(path, report, root) or {}
        src.files.append(path)
        ids: set[str] = set()
        for key, signin in (data.get("signins") or {}).items():
            unknown = set(signin) - set(SIGNIN_FIELDS)
            if unknown:
                report.finding(f"Anmeldung {signin.get('id')}: unbekannte Felder {sorted(unknown)}")
            if signin.get("username") not in src.accounts:
                report.finding(f"Anmeldung {signin.get('id')} von „{signin.get('username')}“: Konto gibt es nicht")
            if signin.get("id") in ids:
                report.finding(f"Anmeldung {signin.get('id')}: doppelt")
            ids.add(signin.get("id"))
            src.signins[key] = signin

    # groups
    path = root / "auth" / "groups.json"
    if path.exists():
        data = _read(path, report, root) or {}
        src.files.append(path)
        names: set[str] = set()
        for key, group in (data.get("groups") or {}).items():
            if group.get("id") != key:
                report.finding(f"Gruppe {key}: Kennung im Eintrag weicht ab")
            unknown = set(group) - GROUP_FIELDS
            if unknown:
                report.finding(f"Gruppe {key}: unbekannte Felder {sorted(unknown)}")
            for member in group.get("members", []):
                if member not in src.accounts:
                    report.finding(f"Gruppe „{group.get('name')}“: Mitglied „{member}“ hat kein Konto")
            lower = (group.get("name") or "").lower()
            if not lower or lower in names:
                report.finding(f"Gruppe {key}: Name fehlt oder doppelt („{group.get('name')}“)")
            names.add(lower)
            src.groups[key] = group

    # group settings and speaker profiles
    groups_dir = root / "groups"
    for directory in sorted(groups_dir.iterdir()) if groups_dir.exists() else []:
        gid = directory.name
        if _is_junk(directory):
            report.ignored.append(rel(directory))
            continue
        if gid not in src.groups:
            report.finding(f"{rel(directory)}: Daten einer Gruppe, die es nicht gibt")
        for item in sorted(directory.rglob("*")):
            if item.is_dir():
                continue
            relative = item.relative_to(directory).as_posix()
            if _is_junk(item):
                report.ignored.append(rel(item))
            elif relative == "settings.json":
                stored = _read(item, report, root)
                src.files.append(item)
                if isinstance(stored, dict):
                    src.settings[gid] = stored
            elif relative == "speakers/profiles.json":
                profiles = _read(item, report, root)
                src.files.append(item)
                if isinstance(profiles, dict):
                    for pid, profile in profiles.items():
                        if profile.get("id") != pid or set(profile) - PROFILE_FIELDS or not profile.get("name"):
                            report.finding(f"{rel(item)}: Sprecherprofil {pid} unvollständig oder mit unbekannten Feldern")
                        for sample in profile.get("samples", []):
                            if set(sample) - SAMPLE_FIELDS or not {"embedding", "session_id", "speaker"} <= set(sample):
                                report.finding(f"{rel(item)}: Stimmprobe in Profil {pid} unvollständig")
                    src.profiles[gid] = profiles
            else:
                report.finding(f"{rel(item)}: unbekannte Datei")

    # sessions
    sessions_dir = root / "sessions"
    for directory in sorted(sessions_dir.iterdir()) if sessions_dir.exists() else []:
        sid = directory.name
        if _is_junk(directory):
            report.ignored.append(rel(directory))
            continue
        if not directory.is_dir() or not ID_RE.match(sid):
            report.finding(f"{rel(directory)}: kein Sitzungsordner")
            continue
        meta_path = directory / "session.json"
        if not meta_path.exists():
            report.finding(f"{rel(directory)}: Ordner ohne session.json (z. B. abgebrochenes Löschen)")
            continue
        meta = _read(meta_path, report, root)
        if not isinstance(meta, dict):
            continue
        src.files.append(meta_path)
        title = meta.get("title") or sid
        if meta.get("id") != sid:
            report.finding(f"Sitzung „{title}“: Kennung in session.json weicht vom Ordner ab")
        if not meta.get("group_id"):
            report.finding(f"Sitzung „{title}“: keiner Gruppe zugeordnet")
        elif meta["group_id"] not in src.groups:
            report.finding(f"Sitzung „{title}“: Gruppe {meta['group_id']} gibt es nicht")
        if not meta.get("title") or meta.get("created_at") is None or meta.get("updated_at") is None:
            report.finding(f"Sitzung {sid}: Titel oder Zeitstempel fehlen")
        recording = meta.get("recording") or {}
        if meta.get("audio_file"):
            if not (directory / meta["audio_file"]).exists():
                report.finding(f"Sitzung „{title}“: Aufnahme {meta['audio_file']} fehlt")
        elif recording.get("state") != "recording":
            report.finding(f"Sitzung „{title}“: keine Aufnahme eingetragen")
        if meta.get("invitation_file") and not (directory / meta["invitation_file"]).exists():
            report.finding(f"Sitzung „{title}“: Einladung {meta['invitation_file']} fehlt")
        src.sessions[sid] = meta
        docs: dict[str, Any] = {}
        for item in sorted(directory.iterdir()):
            if item.name == "session.json":
                continue
            if _is_junk(item) or item.name.startswith("."):
                report.ignored.append(rel(item))
                continue
            if item.suffix != ".json":
                continue  # audio, invitation, recording parts stay files
            if item.name not in SESSION_JSON:
                report.finding(f"{rel(item)}: unbekannte Datei")
                continue
            data = _read(item, report, root)
            src.files.append(item)
            if item.name == "state.json":
                if not isinstance(data, dict) or not isinstance(data.get("revision"), int) or set(data) - {"revision", "state"}:
                    report.finding(f"{rel(item)}: unerwarteter Aufbau")
                else:
                    src.states[sid] = data
            elif item.name == "summaries.json":
                if not isinstance(data, dict) or not all(isinstance(v, dict) for v in data.values()):
                    report.finding(f"{rel(item)}: unerwarteter Aufbau")
                else:
                    src.summaries[sid] = data
            else:
                docs[item.stem] = data
        if docs:
            src.documents[sid] = docs

    # jobs
    job_fields = {f for f in Job.__dataclass_fields__} - {"text", "version", "cancel_requested"}
    jobs_dir = root / "jobs"
    for path in sorted(jobs_dir.iterdir()) if jobs_dir.exists() else []:
        if _is_junk(path) or path.name.startswith("."):
            report.ignored.append(rel(path))
            continue
        if path.suffix != ".json":
            report.finding(f"{rel(path)}: unbekannte Datei")
            continue
        data = _read(path, report, root)
        src.files.append(path)
        if not isinstance(data, dict):
            continue
        if (data.get("id") != path.stem or set(data) - job_fields
                or not {"id", "session_id", "kind", "params", "status", "created_at"} <= set(data)):
            report.finding(f"{rel(path)}: unerwarteter Aufbau")
            continue
        if data["session_id"] not in src.sessions:
            report.finding(f"Job {data['id']} ({data['kind']}, {data['status']}): Sitzung {data['session_id']} gibt es nicht mehr")
            continue
        src.jobs[data["id"]] = data

    # audit log
    audit_dir = root / "audit"
    for path in sorted(audit_dir.iterdir()) if audit_dir.exists() else []:
        if _is_junk(path) or path.name.startswith("."):
            report.ignored.append(rel(path))
            continue
        if path.suffix != ".jsonl":
            report.finding(f"{rel(path)}: unbekannte Datei")
            continue
        src.files.append(path)
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                report.finding(f"{rel(path)}, Zeile {number}: kein gültiger Eintrag")
                continue
            if not isinstance(entry, dict) or not isinstance(entry.get("ts"), (int, float)) or not entry.get("event"):
                report.finding(f"{rel(path)}, Zeile {number}: Zeitstempel oder Ereignis fehlt")
                continue
            src.audit.append(entry)

    return src, report


# ----- normalisation (missing fields as the stores return them) -----


def norm_account(account: dict[str, Any]) -> dict[str, Any]:
    from auth import ACCOUNT_FIELDS

    result = {k: account.get(k) for k in ACCOUNT_FIELDS}
    for key, default in ACCOUNT_DEFAULTS.items():
        if result[key] is None:
            result[key] = default
    result["disabled"], result["must_change"] = bool(result["disabled"]), bool(result["must_change"])
    return result


def norm_signin(signin: dict[str, Any]) -> dict[str, Any]:
    from auth import SIGNIN_FIELDS

    result = {k: signin.get(k) for k in SIGNIN_FIELDS}
    result["remember"] = bool(result["remember"])
    return result


def norm_group(group: dict[str, Any]) -> dict[str, Any]:
    return {"id": group["id"], "name": group["name"], "members": sorted(set(group.get("members", []))),
            "retention_days": group.get("retention_days"), "created_at": group.get("created_at")}


def norm_profiles(profiles: dict[str, Any]) -> dict[str, Any]:
    return {pid: {"id": p["id"], "name": p["name"], "created_at": p.get("created_at"),
                  "updated_at": p.get("updated_at"), "last_used_at": p.get("last_used_at"),
                  "samples": [{"embedding": s["embedding"], "session_id": s["session_id"],
                               "speaker": s["speaker"], "added_at": s.get("added_at")} for s in p.get("samples", [])]}
            for pid, p in profiles.items()}


# ----- 2. writing -----


def write_all(db, src: Source) -> None:
    from auth import AccountStore, SignInStore
    from db import audit_log
    from groups import GroupStore
    from jobs import JobManager
    from sessions import SessionStore
    from settings_store import SettingsStore
    from speakers import ProfileStore
    from summaries import SummaryStore

    with db.write() as conn:
        for account in src.accounts.values():
            AccountStore.insert(conn, norm_account(account))
        for key, signin in src.signins.items():
            SignInStore.insert(conn, key, norm_signin(signin))
        for group in src.groups.values():
            GroupStore.insert(conn, norm_group(group))
        for gid, stored in src.settings.items():
            SettingsStore.put(conn, gid, stored)
        for gid, profiles in src.profiles.items():
            for profile in norm_profiles(profiles).values():
                ProfileStore.insert(conn, gid, profile)
        for sid, meta in src.sessions.items():
            SessionStore.insert(conn, meta)
            if sid in src.states:
                SessionStore.put_state(conn, sid, src.states[sid]["revision"], src.states[sid].get("state"))
            for name, data in src.documents.get(sid, {}).items():
                SessionStore.put_document(conn, sid, name, data)
            for top_id, entry in src.summaries.get(sid, {}).items():
                SummaryStore.put(conn, sid, top_id, entry)
        for data in src.jobs.values():
            JobManager.put(conn, data)
        if src.audit:
            conn.execute(audit_log.insert(), [
                {"ts": e["ts"], "event": e["event"], "actor": e.get("actor"), "entry": e} for e in src.audit])


# ----- 3. checking -----


def verify(work: Path, src: Source) -> list[str]:
    """Read everything back through the stores; returns the differences."""
    from audit import AuditLog
    from auth import AccountStore, SignInStore
    from groups import GroupStore
    from jobs import JobManager
    from sessions import SessionStore
    from settings_store import SettingsStore
    from speakers import ProfileStore
    from summaries import SummaryStore

    diffs: list[str] = []

    def same(label: str, stored: Any, original: Any) -> None:
        if stored != original:
            diffs.append(f"{label}: weicht ab")

    accounts = AccountStore(work)
    stored_accounts = {a["username"]: a for a in accounts.list()}
    same("Konten (Anzahl)", len(stored_accounts), len(src.accounts))
    for key, account in src.accounts.items():
        same(f"Konto {key}", stored_accounts.get(key), norm_account(account))
    same("Anmeldungen", SignInStore(work).all(), {k: norm_signin(v) for k, v in src.signins.items()})
    groups = GroupStore(work)
    same("Gruppen (Anzahl)", len(groups.list()), len(src.groups))
    for gid, group in src.groups.items():
        same(f"Gruppe {gid}", groups.get(gid), norm_group(group))
        same(f"Einstellungen {gid}", SettingsStore(work, gid).stored(), src.settings.get(gid, {}))
        same(f"Sprecherprofile {gid}", ProfileStore(work, gid).all(), norm_profiles(src.profiles.get(gid, {})))
    sessions = SessionStore(work)
    summaries = SummaryStore(sessions)
    same("Sitzungen (Anzahl)", len(sessions.list()), len(src.sessions))
    for sid, meta in src.sessions.items():
        label = f"Sitzung „{meta.get('title')}“"
        same(f"{label}, Metadaten", sessions.get(sid), meta)
        same(f"{label}, Arbeitsstand", sessions.read_state(sid), src.states.get(sid, {"revision": 0, "state": None}))
        same(f"{label}, Dokumente", sessions.documents(sid), src.documents.get(sid, {}))
        same(f"{label}, Zusammenfassungen", summaries.all(sid), src.summaries.get(sid, {}))
    same("Jobs", JobManager(work, {}).stored(), src.jobs)
    key = lambda e: (e["ts"], json.dumps(e, sort_keys=True, ensure_ascii=False))  # noqa: E731
    stored_audit = AuditLog(work).entries(limit=len(src.audit) + 1)
    same("Änderungsprotokoll", sorted(stored_audit, key=key), sorted(src.audit, key=key))
    return diffs


# ----- running -----


def _summary(src: Source) -> list[str]:
    return [
        f"Konten: {len(src.accounts)}, Anmeldungen: {len(src.signins)}, Gruppen: {len(src.groups)}",
        f"Sitzungen: {len(src.sessions)} (Arbeitsstände: {len(src.states)}, "
        f"Dokumente: {sum(len(d) for d in src.documents.values())}, "
        f"Zusammenfassungen: {sum(len(s) for s in src.summaries.values())} TOPs)",
        f"Gruppeneinstellungen: {len(src.settings)}, "
        f"Sprecherprofile: {sum(len(p) for p in src.profiles.values())}",
        f"Jobs: {len(src.jobs)}, Einträge im Änderungsprotokoll: {len(src.audit)}",
        f"JSON-Dateien gelesen: {len(src.files)}",
    ]


def _print_report(report: Report) -> None:
    if report.ignored:
        print(f"\nIgnoriert (ohne Inhalt): {len(report.ignored)}")
        for item in report.ignored:
            print(f"  - {item}")
    for note in report.notes:
        print(f"Hinweis: {note}")
    if report.findings:
        print(f"\nFUNDE ({len(report.findings)}) - es wurde nichts geschrieben:")
        for item in report.findings:
            print(f"  - {item}")


def migrate(root: Path, check_only: bool = False) -> int:
    from db import DB_FILENAME, JSON_MIGRATED_KEY, Database, forget_database, secure_file, upgrade_schema

    target = root / DB_FILENAME
    if target.exists():
        existing = Database(target)
        try:
            upgrade_schema(existing)
            marker = existing.info(JSON_MIGRATED_KEY)
            empty = existing.is_empty()
        finally:
            existing.dispose()
        if marker:
            print(f"Die JSON-Daten wurden bereits übernommen ({marker}). Nichts zu tun.")
            return 0
        if not empty:
            print("Abbruch: Die Datenbank enthält schon Daten, aber keinen Übernahme-Vermerk. "
                  "Bitte prüfen, nichts wurde geändert.", file=sys.stderr)
            return 1

    print(f"Datenverzeichnis: {root}")
    src, report = analyse(root)
    for line in _summary(src):
        print(line)
    _print_report(report)
    if report.findings:
        return 1

    work = root / ".migration"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(mode=0o700)
    try:
        os.close(os.open(work / DB_FILENAME, os.O_CREAT | os.O_WRONLY, 0o600))
        db = Database(work / DB_FILENAME)
        upgrade_schema(db)
        started = time.time()
        write_all(db, src)
        db.dispose()
        diffs = verify(work, src)
        forget_database(work)
        if diffs:
            print(f"\nPRÜFUNG FEHLGESCHLAGEN ({len(diffs)} Abweichungen) - die Datenbank wird verworfen:")
            for item in diffs:
                print(f"  - {item}")
            return 1
        print(f"\nPrüfung: alle Daten stimmen Feld für Feld mit den JSON-Dateien überein "
              f"({time.time() - started:.1f} s).")
        if check_only:
            print("Probelauf (--check): nichts installiert.")
            return 0
        db = Database(work / DB_FILENAME)
        summary = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "counts": _summary(src),
                   "ignored": report.ignored}
        db.set_info(JSON_MIGRATED_KEY, time.strftime("%Y-%m-%d %H:%M:%S"))
        db.set_info("json_migration_report", json.dumps(summary, ensure_ascii=False))
        with db.engine.connect() as conn:
            conn.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
        db.dispose()
        for suffix in ("", "-wal", "-shm"):
            Path(str(target) + suffix).unlink(missing_ok=True)
        os.replace(work / DB_FILENAME, target)
        secure_file(target)
        print(f"Datenbank installiert: {target}")
        print("Die JSON-Dateien bleiben unverändert liegen (Rückweg). Löschen erst nach Freigabe mit "
              "python -m migrate_json --remove-json --yes")
        return 0
    finally:
        forget_database(work)
        shutil.rmtree(work, ignore_errors=True)


def remove_json(root: Path, yes: bool) -> int:
    from db import DB_FILENAME, JSON_MIGRATED_KEY, Database

    target = root / DB_FILENAME
    if not target.exists():
        print("Keine Datenbank: zuerst übernehmen (python -m migrate_json).", file=sys.stderr)
        return 1
    db = Database(target)
    try:
        marker = db.info(JSON_MIGRATED_KEY)
    finally:
        db.dispose()
    if not marker:
        print("Die JSON-Daten wurden noch nicht übernommen: nichts gelöscht.", file=sys.stderr)
        return 1
    files: list[Path] = []
    for pattern in ("auth/accounts.json", "auth/signins.json", "auth/groups.json", "groups/*/settings.json",
                    "groups/*/speakers/profiles.json", "jobs/*.json", "audit/*.jsonl"):
        files.extend(sorted(root.glob(pattern)))
    for name in sorted(SESSION_JSON):
        files.extend(sorted(root.glob(f"sessions/*/{name}")))
    print(f"Übernommen am {marker}. {len(files)} JSON-Dateien:")
    for path in files:
        print(f"  {path.relative_to(root)}")
    if not yes:
        print("Nichts gelöscht. Zum Löschen: python -m migrate_json --remove-json --yes")
        return 0
    for path in files:
        path.unlink(missing_ok=True)
    for directory in ("jobs", "audit", "auth"):
        if (root / directory).is_dir() and not any((root / directory).iterdir()):
            (root / directory).rmdir()
    for directory in sorted((root / "groups").glob("*/speakers")) + sorted((root / "groups").glob("*")):
        if directory.is_dir() and not any(directory.iterdir()):
            directory.rmdir()
    if (root / "groups").is_dir() and not any((root / "groups").iterdir()):
        (root / "groups").rmdir()
    print(f"{len(files)} JSON-Dateien gelöscht.")
    return 0


def main(argv: list[str]) -> int:
    from storage import data_dir

    parser = argparse.ArgumentParser(prog="python -m migrate_json",
                                     description="JSON-Daten in die Datenbank übernehmen (Anforderung 43)")
    parser.add_argument("--check", action="store_true", help="Probelauf: analysieren, übernehmen, prüfen, nichts installieren")
    parser.add_argument("--remove-json", action="store_true", help="die übernommenen JSON-Dateien auflisten (mit --yes löschen)")
    parser.add_argument("--yes", action="store_true", help="mit --remove-json: wirklich löschen")
    args = parser.parse_args(argv)
    root = data_dir()
    if args.remove_json:
        return remove_json(root, args.yes)
    return migrate(root, check_only=args.check)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
