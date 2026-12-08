"""
Gruppen als Arbeitsbereiche (ADR-0010).

Every session belongs to exactly one group; its members see and edit it, nobody else
(administrators see everything). Groups and their members live in
DATA_DIR/auth/groups.json. Each group has its own retention period, at most
SESSION_RETENTION_DAYS_MAX; without one it uses SESSION_RETENTION_DAYS.
"""

from __future__ import annotations

import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Optional

from storage import read_json, write_json_atomic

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
        self.path = root / "auth" / "groups.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._mutex = threading.RLock()
        self._cache: dict[str, dict[str, Any]] = {}
        self._mtime: Optional[int] = None

    def _load(self) -> dict[str, dict[str, Any]]:
        try:
            mtime = self.path.stat().st_mtime_ns
        except FileNotFoundError:
            self._cache, self._mtime = {}, None
            return self._cache
        if mtime != self._mtime:
            self._cache = (read_json(self.path, {}) or {}).get("groups", {})
            self._mtime = mtime
        return self._cache

    def _save(self, groups: dict[str, dict[str, Any]]) -> None:
        write_json_atomic(self.path, {"groups": groups})
        self._cache = groups
        self._mtime = self.path.stat().st_mtime_ns

    # -- reading --

    def list(self) -> list[dict[str, Any]]:
        with self._mutex:
            return sorted((dict(g) for g in self._load().values()), key=lambda g: g["name"].lower())

    def get(self, group_id: Optional[str]) -> Optional[dict[str, Any]]:
        if not group_id:
            return None
        with self._mutex:
            group = self._load().get(group_id)
            return dict(group) if group else None

    def groups_of(self, username: str) -> list[str]:
        with self._mutex:
            return [g["id"] for g in self.list() if username in g.get("members", [])]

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
        with self._mutex:
            if self.by_name(name):
                raise GroupError("Eine Gruppe mit diesem Namen gibt es bereits")
            groups = dict(self._load())
            group = {"id": f"g-{secrets.token_hex(6)}", "name": name, "members": [],
                     "retention_days": retention_days, "created_at": now or time.time()}
            groups[group["id"]] = group
            self._save(groups)
            return dict(group)

    def _modify(self, group_id: str, fn) -> dict[str, Any]:
        with self._mutex:
            groups = dict(self._load())
            if group_id not in groups:
                raise GroupNotFound()
            group = dict(groups[group_id])
            fn(group)
            groups[group_id] = group
            self._save(groups)
            return dict(group)

    def rename(self, group_id: str, name: str) -> dict[str, Any]:
        name = self._clean_name(name)
        with self._mutex:
            other = self.by_name(name)
            if other and other["id"] != group_id:
                raise GroupError("Eine Gruppe mit diesem Namen gibt es bereits")
            return self._modify(group_id, lambda g: g.update(name=name))

    def set_retention(self, group_id: str, days: Optional[float]) -> dict[str, Any]:
        """None: back to the standard (SESSION_RETENTION_DAYS)."""
        days = self._check_retention(days)
        return self._modify(group_id, lambda g: g.update(retention_days=days))

    def set_members(self, group_id: str, usernames: list[str]) -> tuple[list[str], list[str]]:
        """Replace the members; returns (added, removed)."""
        wanted = sorted(set(usernames))
        before: list[str] = []

        def change(g: dict[str, Any]) -> None:
            before.extend(g.get("members", []))
            g["members"] = wanted

        self._modify(group_id, change)
        return sorted(set(wanted) - set(before)), sorted(set(before) - set(wanted))

    def remove_member_everywhere(self, username: str) -> list[str]:
        with self._mutex:
            groups = dict(self._load())
            changed = []
            for gid, g in groups.items():
                if username in g.get("members", []):
                    groups[gid] = {**g, "members": [m for m in g["members"] if m != username]}
                    changed.append(gid)
            if changed:
                self._save(groups)
            return changed

    def delete(self, group_id: str) -> dict[str, Any]:
        with self._mutex:
            groups = dict(self._load())
            if group_id not in groups:
                raise GroupNotFound()
            group = groups.pop(group_id)
            self._save(groups)
            return group

    def ensure_default(self) -> dict[str, Any]:
        """The start group "Allgemein" (created on demand for data without a group)."""
        with self._mutex:
            existing = self.by_name(DEFAULT_GROUP_NAME)
            return existing or self.create(DEFAULT_GROUP_NAME)
