"""
Corporate design for the backend side (requirement 23): the Word export reads the
"export" section of <BRANDING_DIR>/theme.json and an optional Word template.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Optional


def branding_dir() -> Optional[Path]:
    value = os.environ.get("BRANDING_DIR", "").strip()
    path = Path(value) if value else None
    return path if path and path.is_dir() else None


def load_theme() -> dict[str, Any]:
    root = branding_dir()
    if root is None or not (root / "theme.json").exists():
        return {}
    try:
        return json.loads((root / "theme.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def asset_path(relative: Optional[str]) -> Optional[Path]:
    """Path of a branding file referenced in theme.json (absolute app paths are ignored)."""
    root = branding_dir()
    if not relative or root is None or relative.startswith("/") or "://" in relative:
        return None
    path = (root / relative).resolve()
    if root.resolve() not in path.parents or not path.is_file():
        return None
    return path


def export_settings() -> dict[str, Any]:
    """Export section with resolved file paths (logo, template) - missing files become None."""
    export = dict(load_theme().get("export") or {})
    export["logo_path"] = asset_path(export.get("logo"))
    export["template_path"] = asset_path(export.get("template"))
    return export
