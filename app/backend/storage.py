"""
Where the runtime data lives (ADR-0002, ADR-0013): DATA_DIR holds the database
protokoll.db (db.py), the session folders with audio and invitations, the database
copies (backups/) and temporary files (tmp/).
"""

import os
from pathlib import Path


def data_dir() -> Path:
    """Root of all runtime data."""
    return Path(os.environ.get("DATA_DIR", "data")).resolve()
