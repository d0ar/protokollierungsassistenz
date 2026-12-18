"""
Summaries per TOP, owned by the backend (table summaries, one row per TOP; ADR-0013).

Each TOP-ID maps to its current summary plus the previous version, so a regeneration
can be undone ("Vorherige Version wiederherstellen"). The frontend state never holds
summary texts; it reads them from here.

Entry fields:
    status            "generating" | "done" | "failed"
    text, edited      text and whether it was changed by hand
    job_id            the summarize job that produces / produced it
    mode              "top" | "generic" (whole conversation)
    prompt_hash       hash of the system prompt used (stale if the prompt changed)
    input_fingerprint computed by the frontend from TOP number/title + sentences +
                      speaker names (stale if the assignment changed)
    prompt_addition   the TOP's prompt addition this version was generated with (requirement
                      41), None if there was none; older entries lack the field (= none)
    top_number, top_title, model, duration_seconds, truncated, generated_at, error
    previous          the prior version (same fields, without "previous"), or None
"""

from __future__ import annotations

import hashlib
import time
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from db import summaries as summaries_table
from sessions import SessionNotFound, SessionStore

_SNAPSHOT_KEYS = (
    "text", "edited", "mode", "prompt_hash", "input_fingerprint", "top_number", "top_title",
    "model", "duration_seconds", "truncated", "generated_at", "prompt_addition",
)


def prompt_hash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16]


class SummaryStore:
    def __init__(self, sessions: SessionStore):
        self.sessions = sessions

    def _load(self, session_id: str) -> dict[str, Any]:
        with self.sessions.db.read() as conn:
            self.sessions.get(session_id)
            rows = conn.execute(select(summaries_table.c.top_id, summaries_table.c.entry)
                                .where(summaries_table.c.session_id == session_id)).all()
        return {top_id: entry for top_id, entry in rows}

    @staticmethod
    def put(conn, session_id: str, top_id: str, entry: dict[str, Any]) -> None:
        """Store one TOP's entry (also used when taking over summaries.json)."""
        stmt = insert(summaries_table).values(session_id=session_id, top_id=top_id, status=entry.get("status"),
                                              job_id=entry.get("job_id"), entry=entry)
        conn.execute(stmt.on_conflict_do_update(
            index_elements=["session_id", "top_id"],
            set_={"status": stmt.excluded.status, "job_id": stmt.excluded.job_id, "entry": stmt.excluded.entry}))

    def _save(self, session_id: str, top_id: str, entry: dict[str, Any]) -> None:
        with self.sessions.db.write() as conn:
            if not self.sessions.exists(session_id):
                raise SessionNotFound(session_id)
            self.put(conn, session_id, top_id, entry)
            self.sessions.touch(session_id)

    def all(self, session_id: str) -> dict[str, Any]:
        return self._load(session_id)

    def get(self, session_id: str, top_id: str) -> Optional[dict[str, Any]]:
        return self._load(session_id).get(top_id)

    def start_generation(self, session_id: str, top_id: str, job_id: str, info: dict[str, Any]) -> dict[str, Any]:
        """The old text moves to `previous` (if there was one) and the entry is emptied."""
        with self.sessions.lock(session_id), self.sessions.db.write():
            current = self._load(session_id).get(top_id)
            previous = None
            if current:
                if current.get("text"):
                    previous = {k: current.get(k) for k in _SNAPSHOT_KEYS}
                else:
                    previous = current.get("previous")
            entry = {
                "status": "generating", "text": "", "edited": False, "job_id": job_id,
                "error": None, "truncated": False, "generated_at": None, "duration_seconds": None,
                "previous": previous, **info,
            }
            self._save(session_id, top_id, entry)
            return entry

    def _finish(self, session_id: str, top_id: str, job_id: str, **fields: Any) -> Optional[dict[str, Any]]:
        with self.sessions.lock(session_id), self.sessions.db.write():
            try:
                entry = self._load(session_id).get(top_id)
            except SessionNotFound:
                return None
            if not entry or entry.get("job_id") != job_id:
                return None  # superseded by a newer generation
            entry.update(fields)
            self._save(session_id, top_id, entry)
            return entry

    def complete(self, session_id: str, top_id: str, job_id: str, text: str, **info: Any):
        return self._finish(session_id, top_id, job_id, status="done", text=text, error=None,
                            generated_at=time.time(), **info)

    def fail(self, session_id: str, top_id: str, job_id: str, error: str):
        return self._finish(session_id, top_id, job_id, status="failed", error=error)

    def edit(self, session_id: str, top_id: str, text: str) -> dict[str, Any]:
        with self.sessions.lock(session_id), self.sessions.db.write():
            entry = self._load(session_id).get(top_id)
            if entry is None:
                entry = {"status": "done", "mode": "top", "job_id": None, "previous": None,
                         "prompt_hash": None, "input_fingerprint": None, "generated_at": time.time()}
            if entry.get("status") == "generating":
                raise ValueError("Die Zusammenfassung wird gerade erzeugt")
            entry.update(text=text, edited=True, status="done", error=None)
            self._save(session_id, top_id, entry)
            return entry

    def restore_previous(self, session_id: str, top_id: str) -> dict[str, Any]:
        """Swap current and previous version (so a restore can be undone, too)."""
        with self.sessions.lock(session_id), self.sessions.db.write():
            entry = self._load(session_id).get(top_id)
            if not entry or not entry.get("previous"):
                raise KeyError(top_id)
            previous = entry["previous"]
            current = {k: entry.get(k) for k in _SNAPSHOT_KEYS} if entry.get("text") else None
            restored = {**previous, "status": "done", "job_id": None, "error": None, "previous": current}
            self._save(session_id, top_id, restored)
            return restored
