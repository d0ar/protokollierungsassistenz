"""
Änderungsprotokoll (ADR-0010): security events, one row per event in the table
audit_log (ADR-0013; until requirement 43 one JSON line per event in monthly files).
Rows are only ever added; entries older than AUDIT_RETENTION_DAYS (default 365) are
deleted. Group members' read access is deliberately not recorded.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import delete, insert, select

from db import audit_log, database

AUDIT_RETENTION_DAYS = float(os.environ.get("AUDIT_RETENTION_DAYS", "365"))

_BATCH = 500


class AuditLog:
    def __init__(self, root: Path):
        self.db = database(root)

    def record(self, event: str, actor: Optional[str] = None, ip: Optional[str] = None, **details: Any) -> None:
        entry = {"ts": round(time.time(), 3), "event": event, "actor": actor, "ip": ip, **details}
        self.add(entry)

    def add(self, entry: dict[str, Any]) -> None:
        """Store a complete entry as it is (also used when taking over the former files)."""
        with self.db.write() as conn:
            conn.execute(insert(audit_log).values(ts=entry.get("ts", 0), event=entry.get("event", ""),
                                                  actor=entry.get("actor"), entry=entry))

    def entries(self, since: float = 0.0, actor: Optional[str] = None, event: Optional[str] = None,
                limit: int = 1000, until: Optional[float] = None, group: Optional[str] = None) -> list[dict[str, Any]]:
        """Newest first. actor: done by or concerning this account; group: concerning this group."""
        query = select(audit_log.c.id, audit_log.c.entry).where(audit_log.c.ts >= since)
        if until is not None:
            query = query.where(audit_log.c.ts <= until)
        if event:
            query = query.where(audit_log.c.event == event)
        query = query.order_by(audit_log.c.ts.desc(), audit_log.c.id.desc())
        result: list[dict[str, Any]] = []
        offset = 0
        with self.db.read() as conn:
            while len(result) < limit:
                rows = conn.execute(query.limit(_BATCH).offset(offset)).all()
                if not rows:
                    break
                offset += len(rows)
                for _, entry in rows:
                    if group and group not in (entry.get("group"), entry.get("from_group"), entry.get("to_group"),
                                               *(entry.get("groups") or ())):
                        continue
                    if actor and entry.get("actor") != actor and entry.get("account") != actor:
                        continue
                    result.append(entry)
                    if len(result) >= limit:
                        break
        return result

    def has_entries_for(self, username: str) -> bool:
        return bool(self.entries(actor=username, limit=1))

    def purge(self, max_age_days: float = AUDIT_RETENTION_DAYS, now: Optional[float] = None) -> int:
        """Delete entries older than max_age_days; returns how many."""
        now = now if now is not None else time.time()
        with self.db.write() as conn:
            return conn.execute(delete(audit_log).where(audit_log.c.ts < now - max_age_days * 86400)).rowcount
