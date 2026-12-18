"""
Gruppen als Arbeitsbereiche (ADR-0010).

Every session belongs to exactly one group; its members see and edit it, nobody else
(administrators see everything). Groups and their members live in the tables groups and
group_members (ADR-0013). Each group has its own retention period, at most
SESSION_RETENTION_DAYS_MAX; without one it uses SESSION_RETENTION_DAYS.
"""

from __future__ import annotations

import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import delete, insert, select, update

from db import database, group_members, groups as groups_table

DEFAULT_GROUP_NAME = "Allgemein"
NAME_MAX = 80


class GroupError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class GroupNotFound(GroupError):
    def __init__(self):
        super().__init__("Gruppe nicht gefunden")


def default_retention_days() -> float:
    return float(os.environ.get("SESSION_RETENTION_DAYS", "7"))


def max_retention_days() -> float:
    """Ceiling for the groups' retention; defaults to the standard (groups can only shorten it)."""
    default = default_retention_days()
    try:
        return max(default, float(os.environ.get("SESSION_RETENTION_DAYS_MAX", str(default))))
    except ValueError:
        return default


def effective_retention_days(group: Optional[dict[str, Any]]) -> float:
    days = (group or {}).get("retention_days")
    if days is None:
        days = default_retention_days()
    return min(float(days), max_retention_days())


class GroupStore:
    def __init__(self, root: Path):
        self.db = database(root)
        self._mutex = threading.RLock()

    @staticmethod
    def _rows_to_groups(conn, where=None) -> list[dict[str, Any]]:
        query = select(groups_table)
        if where is not None:
            query = query.where(where)
        result = {row.id: {"id": row.id, "name": row.name, "members": [], "retention_days": row.retention_days,
                           "created_at": row.created_at}
                  for row in conn.execute(query)}
        members = select(group_members).order_by(group_members.c.username)
        if where is not None:
            members = members.where(group_members.c.group_id.in_(list(result)))
        for row in conn.execute(members):
            if row.group_id in result:
                result[row.group_id]["members"].append(row.username)
        return list(result.values())

    # -- reading --

    def list(self) -> list[dict[str, Any]]:
        with self.db.read() as conn:
            return sorted(self._rows_to_groups(conn), key=lambda g: g["name"].lower())

    def get(self, group_id: Optional[str]) -> Optional[dict[str, Any]]:
        if not group_id:
            return None
        with self.db.read() as conn:
            found = self._rows_to_groups(conn, groups_table.c.id == group_id)
            return found[0] if found else None

    def groups_of(self, username: str) -> list[str]:
        with self.db.read() as conn:
            rows = conn.execute(select(group_members.c.group_id, groups_table.c.name)
                                .join(groups_table, groups_table.c.id == group_members.c.group_id)
                                .where(group_members.c.username == username)).all()
        return [gid for gid, _ in sorted(rows, key=lambda r: r[1].lower())]

    def by_name(self, name: str) -> Optional[dict[str, Any]]:
        key = name.strip().lower()
        return next((g for g in self.list() if g["name"].lower() == key), None)

    # -- changes --

    @staticmethod
    def _clean_name(name: str) -> str:
        name = " ".join((name or "").split())[:NAME_MAX]
        if not name:
            raise GroupError("Bitte einen Namen für die Gruppe angeben")
        return name

    @staticmethod
    def _check_retention(days: Optional[float]) -> Optional[float]:
        if days is None:
            return None
        ceiling = max_retention_days()
        if not 1 <= days <= ceiling:
            raise GroupError(f"Aufbewahrung: 1 bis {ceiling:g} Tage (Höchstwert SESSION_RETENTION_DAYS_MAX)")
        return float(days)

    def create(self, name: str, retention_days: Optional[float] = None, now: Optional[float] = None) -> dict[str, Any]:
        name = self._clean_name(name)
        retention_days = self._check_retention(retention_days)
        with self._mutex, self.db.write() as conn:
            if self.by_name(name):
                raise GroupError("Eine Gruppe mit diesem Namen gibt es bereits")
            group = {"id": f"g-{secrets.token_hex(6)}", "name": name, "members": [],
                     "retention_days": retention_days, "created_at": now or time.time()}
            self.insert(conn, group)
            return dict(group)

    @staticmethod
    def insert(conn, group: dict[str, Any]) -> None:
        """Store a complete group with its members (also used when taking over groups.json)."""
        conn.execute(insert(groups_table).values(id=group["id"], name=group["name"],
                                                 retention_days=group.get("retention_days"),
                                                 created_at=group.get("created_at")))
        for username in sorted(set(group.get("members", []))):
            conn.execute(insert(group_members).values(group_id=group["id"], username=username))

    def _exists(self, conn, group_id: str) -> None:
        if conn.execute(select(groups_table.c.id).where(groups_table.c.id == group_id)).first() is None:
            raise GroupNotFound()

    def rename(self, group_id: str, name: str) -> dict[str, Any]:
        name = self._clean_name(name)
        with self._mutex, self.db.write() as conn:
            other = self.by_name(name)
            if other and other["id"] != group_id:
                raise GroupError("Eine Gruppe mit diesem Namen gibt es bereits")
            self._exists(conn, group_id)
            conn.execute(update(groups_table).where(groups_table.c.id == group_id).values(name=name))
            return self.get(group_id)

    def set_retention(self, group_id: str, days: Optional[float]) -> dict[str, Any]:
        """None: back to the standard (SESSION_RETENTION_DAYS)."""
        days = self._check_retention(days)
        with self._mutex, self.db.write() as conn:
            self._exists(conn, group_id)
            conn.execute(update(groups_table).where(groups_table.c.id == group_id).values(retention_days=days))
            return self.get(group_id)

    def set_members(self, group_id: str, usernames: list[str]) -> tuple[list[str], list[str]]:
        """Replace the members; returns (added, removed)."""
        wanted = sorted(set(usernames))
        with self._mutex, self.db.write() as conn:
            self._exists(conn, group_id)
            before = [r[0] for r in conn.execute(
                select(group_members.c.username).where(group_members.c.group_id == group_id))]
            conn.execute(delete(group_members).where(group_members.c.group_id == group_id))
            for username in wanted:
                conn.execute(insert(group_members).values(group_id=group_id, username=username))
        return sorted(set(wanted) - set(before)), sorted(set(before) - set(wanted))

    def remove_member_everywhere(self, username: str) -> list[str]:
        with self._mutex, self.db.write() as conn:
            changed = [r[0] for r in conn.execute(
                select(group_members.c.group_id).where(group_members.c.username == username))]
            conn.execute(delete(group_members).where(group_members.c.username == username))
            return sorted(changed)

    def delete(self, group_id: str) -> dict[str, Any]:
        """The group's sessions must be gone already (foreign key); its settings and
        speaker profiles go with it."""
        with self._mutex, self.db.write() as conn:
            group = self.get(group_id)
            if group is None:
                raise GroupNotFound()
            conn.execute(delete(groups_table).where(groups_table.c.id == group_id))
            return group

    def ensure_default(self) -> dict[str, Any]:
        """The start group "Allgemein" (created on demand for data without a group)."""
        with self._mutex:
            existing = self.by_name(DEFAULT_GROUP_NAME)
            return existing or self.create(DEFAULT_GROUP_NAME)
