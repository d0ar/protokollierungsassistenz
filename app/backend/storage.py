"""
File-based persistence helpers (ADR-0002: no database, JSON files with atomic writes).
"""

import json
import os
import threading
from pathlib import Path
from typing import Any

def data_dir() -> Path:
    """Root of all runtime data (sessions, jobs, settings, speaker profiles)."""
    return Path(os.environ.get("DATA_DIR", "data")).resolve()


def write_json_atomic(path: Path, data: Any) -> None:
    """Write JSON via temp file + fsync + rename, so readers never see a partial file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def read_json(path: Path, default: Any = None) -> Any:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
