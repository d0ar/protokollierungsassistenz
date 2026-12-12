"""
Änderungsprotokoll (ADR-0010): security events, one JSON line per event in a file per
month under DATA_DIR/audit/. Kept AUDIT_RETENTION_DAYS (default 365); older months are
deleted as a whole. Group members' read access is deliberately not recorded.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Optional

AUDIT_RETENTION_DAYS = float(os.environ.get("AUDIT_RETENTION_DAYS", "365"))


class AuditLog:
    def __init__(self, root: Path):
        self.dir = root / "audit"
        self.dir.mkdir(parents=True, exist_ok=True)
        self._mutex = threading.Lock()

    def _file(self, ts: float) -> Path:
        return self.dir / (time.strftime("%Y-%m", time.localtime(ts)) + ".jsonl")

    def record(self, event: str, actor: Optional[str] = None, ip: Optional[str] = None, **details: Any) -> None:
        now = time.time()
        entry = {"ts": round(now, 3), "event": event, "actor": actor, "ip": ip, **details}
        line = json.dumps(entry, ensure_ascii=False, separators=(",", ":"))
        with self._mutex:
            with open(self._file(now), "a", encoding="utf-8") as f:
                f.write(line + "\n")
                f.flush()
                os.fsync(f.fileno())

    def entries(self, since: float = 0.0, actor: Optional[str] = None, event: Optional[str] = None,
                limit: int = 1000, until: Optional[float] = None, group: Optional[str] = None) -> list[dict[str, Any]]:
        """Newest first. actor: done by or concerning this account; group: concerning this group."""
        result: list[dict[str, Any]] = []
        for path in sorted(self.dir.glob("*.jsonl"), reverse=True):
            with open(path, encoding="utf-8") as f:
                lines = f.readlines()
            for line in reversed(lines):
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if entry.get("ts", 0) < since or (until is not None and entry.get("ts", 0) > until):
                    continue
                if group and group not in (entry.get("group"), entry.get("from_group"), entry.get("to_group"),
                                           *(entry.get("groups") or ())):
                    continue
                if actor and entry.get("actor") != actor and entry.get("account") != actor:
                    continue
                if event and entry.get("event") != event:
                    continue
                result.append(entry)
                if len(result) >= limit:
                    return result
        return result

    def has_entries_for(self, username: str) -> bool:
        return bool(self.entries(actor=username, limit=1))

    def purge(self, max_age_days: float = AUDIT_RETENTION_DAYS, now: Optional[float] = None) -> list[str]:
        """Delete month files whose last day is older than max_age_days."""
        now = now if now is not None else time.time()
        removed = []
        for path in self.dir.glob("*.jsonl"):
            try:
                year, month = (int(x) for x in path.stem.split("-"))
            except ValueError:
                continue
            next_month = (year + month // 12, month % 12 + 1)
            month_end = time.mktime((next_month[0], next_month[1], 1, 0, 0, 0, 0, 0, -1))
            if now - month_end > max_age_days * 86400:
                path.unlink(missing_ok=True)
                removed.append(path.name)
        return removed
