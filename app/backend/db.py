"""
The database (ADR-0013): structured data in one SQLite file, DATA_DIR/protokoll.db.

One backend process uses it (ADR-0002); command-line tools (python -m auth, backup,
migrate_json) may open it at the same time, which SQLite handles with its file lock
(WAL mode, busy timeout). Audio, invitations and exports stay files under DATA_DIR.

Transactions:
    with db.write() as conn:   BEGIN IMMEDIATE: takes the write lock at once, so a
                               read-modify-write never fails half-way with "busy"
    with db.read() as conn:    a consistent snapshot for several reads
Both are re-entrant per thread: a write() or read() inside an open write() joins it, so
several store calls can form one transaction (e.g. summary text + job status).

The schema is versioned with Alembic (migrations/). open_database() brings an existing
file up to date and saves a copy before it changes the schema (requirement 43, Q11).
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

from sqlalchemy import (
    JSON, Boolean, Column, Float, ForeignKey, Index, Integer, MetaData, String, Table, Text,
    create_engine, event, func, text,
)
from sqlalchemy.engine import Connection, Engine

logger = logging.getLogger(__name__)

DB_FILENAME = "protokoll.db"
FILE_MODE = 0o600
DIR_MODE = 0o700

# Marker in schema_info: the JSON data of a former installation has been taken over.
JSON_MIGRATED_KEY = "json_migrated_at"


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


metadata = MetaData()

schema_info = Table(
    "schema_info", metadata,
    Column("key", String, primary_key=True),
    Column("value", Text, nullable=False),
)

accounts = Table(
    "accounts", metadata,
    Column("username", String, primary_key=True),
    Column("display_name", String, nullable=False),
    Column("role", String, nullable=False),
    Column("disabled", Boolean, nullable=False, default=False),
    Column("created_at", Float),
    Column("password_hash", String, nullable=False),
    Column("password_changed_at", Float),
    Column("must_change", Boolean, nullable=False, default=False),
    Column("one_time_expires_at", Float),
    Column("signins_valid_after", Float),
    Column("failures", Integer, nullable=False, default=0),
    Column("wait_until", Float, nullable=False, default=0),
    Column("last_sign_in_at", Float),
)

signins = Table(
    "signins", metadata,
    Column("token_key", String, primary_key=True),  # SHA-256 of the cookie value
    Column("id", String, nullable=False, unique=True),
    Column("username", String, ForeignKey("accounts.username", ondelete="CASCADE"), nullable=False, index=True),
    Column("created_at", Float, nullable=False),
    Column("last_seen", Float, nullable=False),
    Column("remember", Boolean, nullable=False),
    Column("expires_at", Float),
    Column("device", String),
    Column("ip", String),
)

groups = Table(
    "groups", metadata,
    Column("id", String, primary_key=True),
    Column("name", String, nullable=False),
    Column("retention_days", Float),
    Column("created_at", Float),
)
Index("ix_groups_name_nocase", func.lower(groups.c.name), unique=True)

group_members = Table(
    "group_members", metadata,
    Column("group_id", String, ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True),
    Column("username", String, ForeignKey("accounts.username", ondelete="CASCADE"), primary_key=True, index=True),
)

# A session's group must not disappear under it: dissolving a group deletes its sessions
# (and their folders) first (RESTRICT).
sessions = Table(
    "sessions", metadata,
    Column("id", String, primary_key=True),
    Column("group_id", String, ForeignKey("groups.id", ondelete="RESTRICT"), index=True),
    Column("title", String, nullable=False),
    Column("created_at", Float, nullable=False),
    Column("updated_at", Float, nullable=False, index=True),
    Column("meta", JSON, nullable=False),  # the other fields of the session metadata
)

# The frontend's working state (optimistic concurrency via revision).
session_states = Table(
    "session_states", metadata,
    Column("session_id", String, ForeignKey("sessions.id", ondelete="CASCADE"), primary_key=True),
    Column("revision", Integer, nullable=False),
    Column("state", JSON),
)

# Larger documents of a session: transcript, speaker_embeddings, speaker_embeddings_edited,
# agenda_extraction, auto_assignment.
session_documents = Table(
    "session_documents", metadata,
    Column("session_id", String, ForeignKey("sessions.id", ondelete="CASCADE"), primary_key=True),
    Column("name", String, primary_key=True),
    Column("data", JSON),
)

# One row per TOP: current summary with its previous version (summaries.py).
summaries = Table(
    "summaries", metadata,
    Column("session_id", String, ForeignKey("sessions.id", ondelete="CASCADE"), primary_key=True),
    Column("top_id", String, primary_key=True),
    Column("status", String),
    Column("job_id", String),
    Column("entry", JSON, nullable=False),
)

jobs = Table(
    "jobs", metadata,
    Column("id", String, primary_key=True),
    Column("session_id", String, ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("kind", String, nullable=False),
    Column("status", String, nullable=False, index=True),
    Column("created_at", Float, nullable=False),
    Column("data", JSON, nullable=False),  # Job.public()
)

# Settings of a group: prompts, highlight terms, protocol types (settings_store.py).
group_settings = Table(
    "group_settings", metadata,
    Column("group_id", String, ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True),
    Column("data", JSON, nullable=False),
)

speaker_profiles = Table(
    "speaker_profiles", metadata,
    Column("id", String, primary_key=True),
    Column("group_id", String, ForeignKey("groups.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("name", String, nullable=False),
    Column("created_at", Float),
    Column("updated_at", Float),
    Column("last_used_at", Float),
)

# Voice samples; session_id deliberately without a foreign key: a profile outlives the
# session it was learned from (ADR-0004).
speaker_samples = Table(
    "speaker_samples", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("profile_id", String, ForeignKey("speaker_profiles.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("position", Integer, nullable=False),
    Column("session_id", String, nullable=False),
    Column("speaker", String, nullable=False),
    Column("added_at", Float),
    Column("embedding", JSON, nullable=False),
)

audit_log = Table(
    "audit_log", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("ts", Float, nullable=False, index=True),
    Column("event", String, nullable=False, index=True),
    Column("actor", String),
    Column("entry", JSON, nullable=False),
)


# ----- connection -----


class Database:
    def __init__(self, path: Path):
        self.path = path
        self.engine: Engine = create_engine(
            f"sqlite:///{path}",
            json_serializer=_dumps,
            connect_args={"timeout": 30, "check_same_thread": False},
        )
        event.listen(self.engine, "connect", self._on_connect)
        event.listen(self.engine, "begin", self._on_begin)
        self._local = threading.local()

    @staticmethod
    def _on_connect(dbapi_conn: sqlite3.Connection, _record: Any) -> None:
        # transactions are started explicitly in _on_begin (BEGIN / BEGIN IMMEDIATE)
        dbapi_conn.isolation_level = None
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA synchronous=FULL")  # like the former fsync per file
        cur.execute("PRAGMA busy_timeout=30000")
        # deleted rows are overwritten, not just marked free (deletion concept, retention)
        cur.execute("PRAGMA secure_delete=ON")
        cur.close()

    @staticmethod
    def _on_begin(conn: Connection) -> None:
        if conn.get_execution_options().get("immediate"):
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        else:
            conn.exec_driver_sql("BEGIN")

    @contextmanager
    def _transaction(self, immediate: bool) -> Iterator[Connection]:
        current: Optional[Connection] = getattr(self._local, "conn", None)
        if current is not None:
            if immediate and not getattr(self._local, "immediate", False):
                raise RuntimeError("write() inside read(): open the write transaction first")
            yield current
            return
        with self.engine.connect().execution_options(immediate=immediate) as conn:
            with conn.begin():
                self._local.conn, self._local.immediate = conn, immediate
                try:
                    yield conn
                finally:
                    self._local.conn = None
                    self._local.immediate = False

    def write(self):
        return self._transaction(immediate=True)

    def read(self):
        return self._transaction(immediate=False)

    def dispose(self) -> None:
        self.engine.dispose()

    # ----- schema_info -----

    def info(self, key: str) -> Optional[str]:
        with self.read() as conn:
            return conn.execute(text("SELECT value FROM schema_info WHERE key = :k"), {"k": key}).scalar_one_or_none()

    def set_info(self, key: str, value: str) -> None:
        with self.write() as conn:
            conn.execute(text("INSERT INTO schema_info (key, value) VALUES (:k, :v) "
                              "ON CONFLICT(key) DO UPDATE SET value = excluded.value"), {"k": key, "v": value})

    def is_empty(self) -> bool:
        """No user data at all (a fresh installation)."""
        with self.read() as conn:
            return not any(
                conn.execute(text(f"SELECT 1 FROM {name} LIMIT 1")).first()
                for name in ("accounts", "groups", "sessions", "audit_log")
            )


def secure_file(path: Path) -> None:
    """Only the backend's user may read the database and its copies (requirement 43, Q18)."""
    for candidate in (path, path.with_name(path.name + "-wal"), path.with_name(path.name + "-shm")):
        try:
            os.chmod(candidate, FILE_MODE)
        except FileNotFoundError:
            pass


# ----- schema migrations (Alembic) -----

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def _alembic_config(path: Path):
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{path}")
    return cfg


def head_revision() -> str:
    from alembic.script import ScriptDirectory

    return ScriptDirectory.from_config(_alembic_config(Path("unused.db"))).get_current_head()


def current_revision(db: Database) -> Optional[str]:
    with db.read() as conn:
        has_table = conn.execute(text(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'alembic_version'")).first()
        if not has_table:
            return None
        return conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()


def upgrade_schema(db: Database, backup_dir: Optional[Path] = None) -> bool:
    """Bring the schema to the newest revision. Returns True if it changed anything."""
    from alembic import command

    current, head = current_revision(db), head_revision()
    if current == head:
        return False
    if current is not None and backup_dir is not None:
        # an existing database is about to change: keep a copy first
        from backup import backup_database

        target = backup_database(db, backup_dir, label=f"vor-schema-{head}")
        logger.info(f"Database copy before the schema update: {target}")
    cfg = _alembic_config(db.path)
    with db.engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    logger.info(f"Database schema: {current or 'neu'} -> {head}")
    return True


# ----- opening -----


class JsonNotMigrated(RuntimeError):
    """JSON data of a former installation exists but has not been taken over (Q12)."""


LEGACY_PATTERNS = (
    "auth/accounts.json", "auth/groups.json", "auth/signins.json", "settings.json",
    "speakers/profiles.json", "sessions/*/session.json", "groups/*/settings.json",
    "groups/*/speakers/profiles.json", "jobs/*.json", "audit/*.jsonl",
)


def legacy_json_files(root: Path) -> list[Path]:
    found: list[Path] = []
    for pattern in LEGACY_PATTERNS:
        found.extend(sorted(root.glob(pattern)))
    return found


_NOT_MIGRATED = (
    "JSON-Daten gefunden, aber noch nicht in die Datenbank übernommen. Übernahme bei gestopptem "
    "Backend mit: docker compose run --rm backend python -m migrate_json"
)

_registry: dict[Path, Database] = {}
_registry_lock = threading.Lock()


def database(root: Path) -> Database:
    """The (shared) database of a data directory, opened and checked on first use."""
    path = (root / DB_FILENAME).resolve()
    with _registry_lock:
        db = _registry.get(path)
        if db is None:
            db = open_database(root)
            _registry[path] = db
        return db


def forget_database(root: Path) -> None:
    """Close and drop a registry entry (tests, migrate_json after replacing the file)."""
    path = (root / DB_FILENAME).resolve()
    with _registry_lock:
        db = _registry.pop(path, None)
    if db is not None:
        db.dispose()


def reset_registry() -> None:
    """Close every opened database (tests)."""
    with _registry_lock:
        entries = list(_registry.values())
        _registry.clear()
    for db in entries:
        db.dispose()


def open_database(root: Path, check_legacy: bool = True) -> Database:
    """
    Open DATA_DIR/protokoll.db, refusing to start on JSON data that was not taken over
    (Q12), and bring its schema up to date (Q11).
    """
    root.mkdir(parents=True, exist_ok=True)
    path = root / DB_FILENAME
    fresh = not path.exists()
    if check_legacy and fresh and legacy_json_files(root):
        raise JsonNotMigrated(_NOT_MIGRATED)
    db = Database(path)
    if fresh:
        # create the file with restricted permissions before SQLite writes anything
        fd = os.open(path, os.O_CREAT | os.O_WRONLY, FILE_MODE)
        os.close(fd)
    upgrade_schema(db, backup_dir=backups_dir(root))
    if check_legacy and db.info(JSON_MIGRATED_KEY) is None and legacy_json_files(root):
        db.dispose()
        raise JsonNotMigrated(_NOT_MIGRATED)
    secure_file(path)
    return db


def backups_dir(root: Path) -> Path:
    return Path(os.environ.get("DB_BACKUP_DIR") or (root / "backups"))
