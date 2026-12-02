"""
Central settings (ADR-0005): the two editable prompts and the highlight terms,
stored in <data>/settings.json and edited at runtime via GET/PUT /api/settings.
"""

import threading
from pathlib import Path
from typing import Any

from llm_config import load_prompt
from storage import read_json, write_json_atomic

PROMPT_TOP_FILE = "prompt_llama.txt"
PROMPT_GENERIC_FILE = "prompt_generic.txt"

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
    def __init__(self, root: Path):
        self.path = root / "settings.json"
        self._lock = threading.Lock()

    def get(self) -> dict[str, Any]:
        """Stored settings merged over the defaults (new keys get their default)."""
        stored = read_json(self.path, {}) or {}
        merged = default_settings()
        merged.update({k: v for k, v in stored.items() if k in merged})
        return merged

    def is_customized(self) -> dict[str, bool]:
        stored = read_json(self.path, {}) or {}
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
        with self._lock:
            stored = read_json(self.path, {}) or {}
            stored.update(clean)
            write_json_atomic(self.path, stored)
        return self.get()

    def reset(self, keys: list[str]) -> dict[str, Any]:
        """Back to the shipped defaults for the given keys."""
        with self._lock:
            stored = read_json(self.path, {}) or {}
            for key in keys:
                stored.pop(key, None)
            write_json_atomic(self.path, stored)
        return self.get()
