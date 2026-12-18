"""
Data that belongs to a group (ADR-0010): its settings (protocol types, highlight terms)
and its speaker profiles, in the tables group_settings, speaker_profiles and
speaker_samples (ADR-0013).

A new group starts with copies of the shipped protocol types (seed) and no highlight
terms. Speaker profiles never leave their group (purpose of the consent). Dissolving a
group deletes its rows (foreign keys) and the folder DATA_DIR/groups/<group id>/ that
held them until requirement 43.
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
        self._mutex = threading.Lock()
        self._settings: dict[str, SettingsStore] = {}
        self._types: dict[str, ProtocolTypes] = {}
        self._profiles: dict[str, ProfileStore] = {}

    @staticmethod
    def _check(group_id: str) -> None:
        if not group_id or "/" in group_id or group_id.startswith("."):
            raise ValueError("ungültige Gruppe")

    def settings(self, group_id: str) -> SettingsStore:
        self._check(group_id)
        with self._mutex:
            if group_id not in self._settings:
                self._settings[group_id] = SettingsStore(self.data_root, group_id)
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
        self._check(group_id)
        with self._mutex:
            if group_id not in self._profiles:
                self._profiles[group_id] = ProfileStore(self.data_root, group_id)
            return self._profiles[group_id]

    def delete(self, group_id: str) -> None:
        """After GroupStore.delete (the rows are gone with the group): forget the stores and
        remove the former JSON folder, which may still hold speaker profiles."""
        self._check(group_id)
        with self._mutex:
            self._settings.pop(group_id, None)
            self._types.pop(group_id, None)
            self._profiles.pop(group_id, None)
        shutil.rmtree(self.root / group_id, ignore_errors=True)
