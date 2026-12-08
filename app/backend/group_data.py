"""
Data that belongs to a group (ADR-0010): its settings (protocol types, highlight terms)
and its speaker profiles, under DATA_DIR/groups/<group id>/.

A new group starts with copies of the shipped protocol types (seed) and no highlight
terms. Speaker profiles never leave their group (purpose of the consent). Dissolving a
group deletes its folder.
"""

from __future__ import annotations

import logging
import shutil
import threading
from pathlib import Path

from settings_store import ProtocolTypes, SettingsStore
from speakers import ProfileStore

logger = logging.getLogger(__name__)


class GroupData:
    def __init__(self, root: Path):
        self.data_root = root
        self.root = root / "groups"
        self.root.mkdir(parents=True, exist_ok=True)
        self._mutex = threading.Lock()
        self._settings: dict[str, SettingsStore] = {}
        self._types: dict[str, ProtocolTypes] = {}
        self._profiles: dict[str, ProfileStore] = {}

    def dir(self, group_id: str) -> Path:
        if not group_id or "/" in group_id or group_id.startswith("."):
            raise ValueError("ungültige Gruppe")
        return self.root / group_id

    def settings(self, group_id: str) -> SettingsStore:
        with self._mutex:
            if group_id not in self._settings:
                directory = self.dir(group_id)
                directory.mkdir(parents=True, exist_ok=True)
                self._settings[group_id] = SettingsStore(directory)
            return self._settings[group_id]

    def types(self, group_id: str) -> ProtocolTypes:
        settings = self.settings(group_id)
        with self._mutex:
            if group_id not in self._types:
                types = ProtocolTypes(settings)
                types.seed()  # shipped types such as "Diktat", once per group
                self._types[group_id] = types
            return self._types[group_id]

    def profiles(self, group_id: str) -> ProfileStore:
        with self._mutex:
            if group_id not in self._profiles:
                self._profiles[group_id] = ProfileStore(self.dir(group_id))
            return self._profiles[group_id]

    def delete(self, group_id: str) -> None:
        with self._mutex:
            self._settings.pop(group_id, None)
            self._types.pop(group_id, None)
            self._profiles.pop(group_id, None)
            shutil.rmtree(self.dir(group_id), ignore_errors=True)

    def has_legacy(self) -> bool:
        return (self.data_root / "settings.json").exists() or (self.data_root / "speakers" / "profiles.json").exists()

    def adopt_legacy(self, group_id: str) -> list[str]:
        """Move the former central settings and speaker profiles into a group (migration)."""
        moved = []
        target = self.dir(group_id)
        for source, dest in (
            (self.data_root / "settings.json", target / "settings.json"),
            (self.data_root / "speakers" / "profiles.json", target / "speakers" / "profiles.json"),
        ):
            if not source.exists():
                continue
            if dest.exists():
                logger.warning(f"{dest} exists already, keeping {source} untouched")
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(dest))
            moved.append(source.name)
        legacy_dir = self.data_root / "speakers"
        if legacy_dir.is_dir() and not any(legacy_dir.iterdir()):
            legacy_dir.rmdir()
        with self._mutex:  # stores created before the move must re-read
            self._settings.pop(group_id, None)
            self._types.pop(group_id, None)
            self._profiles.pop(group_id, None)
        return moved
