"""
Settings of a group (ADR-0005, ADR-0010): the two editable prompts, the highlight terms
and the protocol types, stored per group in the table group_settings (ADR-0013) and
edited at runtime via the group's settings endpoints.
"""

import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from db import database, group_settings
from llm_config import load_prompt

PROMPT_TOP_FILE = "prompt_llama.txt"
PROMPT_GENERIC_FILE = "prompt_generic.txt"
PROMPT_DICTATION_FILE = "prompt_dictation.txt"

MAX_PROMPT_CHARS = 50_000
MAX_TERMS = 1000
MAX_TERM_CHARS = 200


class SettingsError(ValueError):
    pass


def default_settings() -> dict[str, Any]:
    return {
        "prompt_top": load_prompt(PROMPT_TOP_FILE),
        "prompt_generic": load_prompt(PROMPT_GENERIC_FILE),
        "highlight_terms": [],
    }


def normalize_terms(terms: Any) -> list[str]:
    """Strip, drop empties and case-insensitive duplicates, keep the first spelling."""
    if not isinstance(terms, list) or not all(isinstance(t, str) for t in terms):
        raise SettingsError("highlight_terms muss eine Liste von Texten sein")
    seen: set[str] = set()
    result = []
    for term in terms:
        term = term.strip()
        if not term:
            continue
        if len(term) > MAX_TERM_CHARS:
            raise SettingsError(f"Begriff zu lang (max. {MAX_TERM_CHARS} Zeichen): {term[:40]}…")
        key = term.casefold()
        if key not in seen:
            seen.add(key)
            result.append(term)
    if len(result) > MAX_TERMS:
        raise SettingsError(f"Zu viele Begriffe (max. {MAX_TERMS})")
    return result


class SettingsStore:
    def __init__(self, root: Path, group_id: str):
        self.db = database(root)
        self.group_id = group_id
        self._mutex = threading.RLock()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Read-modify-write of the stored settings."""
        with self._mutex, self.db.write():
            yield

    def stored(self) -> dict[str, Any]:
        """The stored values only (without defaults)."""
        with self.db.read() as conn:
            row = conn.execute(select(group_settings.c.data).where(group_settings.c.group_id == self.group_id)).first()
        return dict(row[0]) if row else {}

    def write(self, stored: dict[str, Any]) -> None:
        with self.db.write() as conn:
            self.put(conn, self.group_id, stored)

    @staticmethod
    def put(conn, group_id: str, stored: dict[str, Any]) -> None:
        """Store a group's settings (also used when taking over settings.json)."""
        stmt = insert(group_settings).values(group_id=group_id, data=stored)
        conn.execute(stmt.on_conflict_do_update(index_elements=["group_id"], set_={"data": stmt.excluded.data}))

    def get(self) -> dict[str, Any]:
        """Stored settings merged over the defaults (new keys get their default)."""
        stored = self.stored()
        merged = default_settings()
        merged.update({k: v for k, v in stored.items() if k in merged})
        return merged

    def is_customized(self) -> dict[str, bool]:
        stored = self.stored()
        defaults = default_settings()
        return {k: k in stored and stored[k] != defaults[k] for k in defaults}

    def update(self, changes: dict[str, Any]) -> dict[str, Any]:
        unknown = set(changes) - set(default_settings())
        if unknown:
            raise SettingsError(f"Unbekannte Einstellungen: {', '.join(sorted(unknown))}")
        clean: dict[str, Any] = {}
        for key in ("prompt_top", "prompt_generic"):
            if key in changes:
                value = changes[key]
                if not isinstance(value, str) or not value.strip():
                    raise SettingsError(f"{key} darf nicht leer sein")
                if len(value) > MAX_PROMPT_CHARS:
                    raise SettingsError(f"{key} ist zu lang (max. {MAX_PROMPT_CHARS} Zeichen)")
                clean[key] = value
        if "highlight_terms" in changes:
            clean["highlight_terms"] = normalize_terms(changes["highlight_terms"])
        with self.transaction():
            stored = self.stored()
            stored.update(clean)
            self.write(stored)
        return self.get()

    def reset(self, keys: list[str]) -> dict[str, Any]:
        """Back to the shipped defaults for the given keys."""
        with self.transaction():
            stored = self.stored()
            for key in keys:
                stored.pop(key, None)
            self.write(stored)
        return self.get()


# ----- Protocol types (requirement 24) -----
#
# A protocol type is a named pair of prompts (per TOP, whole conversation). "standard"
# always exists: its prompts are the settings' prompt_top / prompt_generic (so existing
# customisations carry over) and it cannot be deleted. Custom types are stored in
# the group's settings under "protocol_types"; "default_type_id" is preselected for new sessions.

STANDARD_TYPE_ID = "standard"
DICTATION_TYPE_ID = "diktat"


def shipped_types() -> dict[str, dict[str, Any]]:
    """
    Types delivered with the application besides "standard" (requirement 30). They are
    written into the group's settings once (seed) and then behave like own types: editable,
    deletable (stays deleted) and resettable to the shipped prompts.
    """
    dictation = load_prompt(PROMPT_DICTATION_FILE)
    return {
        DICTATION_TYPE_ID: {
            "id": DICTATION_TYPE_ID,
            "name": "Diktat",
            "description": "Vermerk aus einem Diktat: Anliegen, Kernaussagen, nächste Schritte",
            "prompt_top": dictation,
            "prompt_generic": dictation,
        },
    }
MAX_TYPE_NAME = 80
MAX_TYPE_DESCRIPTION = 500


def _check_prompt(key: str, value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SettingsError(f"{key} darf nicht leer sein")
    if len(value) > MAX_PROMPT_CHARS:
        raise SettingsError(f"{key} ist zu lang (max. {MAX_PROMPT_CHARS} Zeichen)")
    return value


class ProtocolTypes:
    def __init__(self, settings: SettingsStore):
        self.settings = settings

    def _stored(self) -> dict[str, Any]:
        return self.settings.stored()

    def _write(self, stored: dict[str, Any]) -> None:
        self.settings.write(stored)

    def list(self) -> list[dict[str, Any]]:
        current = self.settings.get()
        custom = self.settings.is_customized()
        standard = {
            "id": STANDARD_TYPE_ID,
            "name": "Standard",
            "description": "Mitgelieferter Prompt (anpassbar)",
            "prompt_top": current["prompt_top"],
            "prompt_generic": current["prompt_generic"],
            "builtin": True,
            "customized": custom["prompt_top"] or custom["prompt_generic"],
        }
        shipped = shipped_types()
        others = []
        for t in self._stored().get("protocol_types", []):
            original = shipped.get(t["id"])
            customized = original is None or any(t.get(k) != original[k] for k in ("prompt_top", "prompt_generic"))
            others.append({**t, "builtin": False, "shipped": original is not None, "customized": customized})
        return [{**standard, "shipped": True}, *others]

    def seed(self) -> None:
        """Add shipped types that were never added before (a deleted one stays deleted)."""
        with self.settings.transaction():
            stored = self._stored()
            seeded = stored.setdefault("seeded_types", [])
            types = stored.setdefault("protocol_types", [])
            changed = False
            for type_id, entry in shipped_types().items():
                if type_id in seeded:
                    continue
                seeded.append(type_id)
                changed = True
                if not any(t["id"] == type_id for t in types):
                    types.append(dict(entry))
            if changed:
                self._write(stored)

    def get(self, type_id: Optional[str]) -> dict[str, Any]:
        """The type, falling back to the default and then to "standard" for unknown ids."""
        types = {t["id"]: t for t in self.list()}
        return types.get(type_id or "") or types.get(self.default_id()) or types[STANDARD_TYPE_ID]

    def default_id(self) -> str:
        stored = self._stored()
        wanted = stored.get("default_type_id", STANDARD_TYPE_ID)
        ids = {t["id"] for t in stored.get("protocol_types", [])} | {STANDARD_TYPE_ID}
        return wanted if wanted in ids else STANDARD_TYPE_ID

    def _check_name(self, name: Any, exclude: Optional[str] = None) -> str:
        if not isinstance(name, str) or not name.strip():
            raise SettingsError("Der Protokolltyp braucht einen Namen")
        name = name.strip()
        if len(name) > MAX_TYPE_NAME:
            raise SettingsError(f"Name zu lang (max. {MAX_TYPE_NAME} Zeichen)")
        if any(t["name"].casefold() == name.casefold() and t["id"] != exclude for t in self.list()):
            raise SettingsError(f"Es gibt bereits einen Protokolltyp „{name}“")
        return name

    def create(self, name: str, description: str = "", copy_from: Optional[str] = None) -> dict[str, Any]:
        source = self.get(copy_from or STANDARD_TYPE_ID)
        with self.settings.transaction():
            entry = {
                "id": f"pt-{uuid.uuid4().hex[:10]}",
                "name": self._check_name(name),
                "description": (description or "")[:MAX_TYPE_DESCRIPTION],
                "prompt_top": source["prompt_top"],
                "prompt_generic": source["prompt_generic"],
            }
            stored = self._stored()
            stored.setdefault("protocol_types", []).append(entry)
            self._write(stored)
        return entry

    def update(self, type_id: str, changes: dict[str, Any]) -> None:
        allowed = {"name", "description", "prompt_top", "prompt_generic"}
        unknown = set(changes) - allowed
        if unknown:
            raise SettingsError(f"Unbekannte Felder: {', '.join(sorted(unknown))}")
        if type_id == STANDARD_TYPE_ID:
            if "name" in changes or "description" in changes:
                raise SettingsError("Name und Beschreibung von „Standard“ sind fest")
            prompts = {k: v for k, v in changes.items() if k in ("prompt_top", "prompt_generic")}
            if prompts:
                self.settings.update(prompts)
            return
        with self.settings.transaction():
            stored = self._stored()
            entry = next((t for t in stored.get("protocol_types", []) if t["id"] == type_id), None)
            if entry is None:
                raise KeyError(type_id)
            if "name" in changes:
                entry["name"] = self._check_name(changes["name"], exclude=type_id)
            if "description" in changes:
                entry["description"] = str(changes["description"] or "")[:MAX_TYPE_DESCRIPTION]
            for key in ("prompt_top", "prompt_generic"):
                if key in changes:
                    entry[key] = _check_prompt(key, changes[key])
            self._write(stored)

    def delete(self, type_id: str) -> None:
        if type_id == STANDARD_TYPE_ID:
            raise SettingsError("„Standard“ kann nicht gelöscht werden")
        with self.settings.transaction():
            stored = self._stored()
            types = stored.get("protocol_types", [])
            if not any(t["id"] == type_id for t in types):
                raise KeyError(type_id)
            stored["protocol_types"] = [t for t in types if t["id"] != type_id]
            if stored.get("default_type_id") == type_id:
                stored["default_type_id"] = STANDARD_TYPE_ID
            self._write(stored)

    def reset(self, type_id: str) -> None:
        """Back to the shipped prompts ("standard" and shipped types only)."""
        if type_id == STANDARD_TYPE_ID:
            self.settings.reset(["prompt_top", "prompt_generic"])
            return
        original = shipped_types().get(type_id)
        if original is None:
            raise SettingsError("Nur mitgelieferte Protokolltypen lassen sich zurücksetzen")
        with self.settings.transaction():
            stored = self._stored()
            entry = next((t for t in stored.get("protocol_types", []) if t["id"] == type_id), None)
            if entry is None:
                raise KeyError(type_id)
            entry["prompt_top"] = original["prompt_top"]
            entry["prompt_generic"] = original["prompt_generic"]
            self._write(stored)

    def reset_standard(self) -> None:
        self.reset(STANDARD_TYPE_ID)

    def set_default(self, type_id: str) -> None:
        if type_id not in {t["id"] for t in self.list()}:
            raise KeyError(type_id)
        with self.settings.transaction():
            stored = self._stored()
            stored["default_type_id"] = type_id
            self._write(stored)
