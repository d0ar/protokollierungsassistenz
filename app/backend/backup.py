"""
Copies of the database (requirement 43, Q14).

SQLite's online backup copies a consistent state while the backend keeps working.
    daily      protokoll-YYYY-MM-DD.db, once per day by the housekeeping loop; the
               newest DB_BACKUP_KEEP (default 7) are kept
    manual     protokoll-manuell-YYYY-MM-DD-HHMMSS.db (python -m backup), kept
    labelled   protokoll-<label>-YYYY-MM-DD-HHMMSS.db, e.g. before a schema update, kept

The copies lie in DATA_DIR/backups (DB_BACKUP_DIR), readable only by the backend's user.
They hold the structured data only; audio and invitations are files in DATA_DIR and
belong to the regular file backup. Copy the folder to another machine, too.
"""

from __future__ import annotations

import logging
import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from db import Database

logger = logging.getLogger(__name__)

DAILY_PREFIX = "protokoll-"


def keep_count() -> int:
    try:
        return max(1, int(os.environ.get("DB_BACKUP_KEEP", "7")))
    except ValueError:
        return 7


def _prepare_dir(directory: Path) -> None:
    from db import DIR_MODE

    directory.mkdir(parents=True, exist_ok=True)
    os.chmod(directory, DIR_MODE)


def backup_database(db: "Database", directory: Path, label: Optional[str] = None,
                    now: Optional[float] = None) -> Path:
    """Consistent copy of the live database; returns the new file."""
    from db import FILE_MODE

    now = now if now is not None else time.time()
    _prepare_dir(directory)
    if label is None:
        name = f"{DAILY_PREFIX}{time.strftime('%Y-%m-%d', time.localtime(now))}.db"
    else:
        name = f"{DAILY_PREFIX}{label}-{time.strftime('%Y-%m-%d-%H%M%S', time.localtime(now))}.db"
    target = directory / name
    tmp = directory / f".{name}.tmp"
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_CREAT | os.O_WRONLY, FILE_MODE)
    os.close(fd)
    source = sqlite3.connect(str(db.path), timeout=30)
    try:
        dest = sqlite3.connect(str(tmp))
        try:
            source.backup(dest)
            dest.execute("PRAGMA journal_mode=DELETE")  # one self-contained file
        finally:
            dest.close()
    finally:
        source.close()
    os.chmod(tmp, FILE_MODE)
    os.replace(tmp, target)
    return target


def daily_files(directory: Path) -> list[Path]:
    """The daily copies, oldest first (names sort by date)."""
    result = []
    for path in directory.glob(f"{DAILY_PREFIX}*.db"):
        stem = path.stem[len(DAILY_PREFIX):]
        if len(stem) == 10 and stem[4] == "-" and stem[7] == "-" and stem.replace("-", "").isdigit():
            result.append(path)
    return sorted(result)


def daily_backup(db: "Database", directory: Path, now: Optional[float] = None) -> Optional[Path]:
    """Today's copy if it does not exist yet; afterwards only the newest keep_count() stay."""
    now = now if now is not None else time.time()
    today = directory / f"{DAILY_PREFIX}{time.strftime('%Y-%m-%d', time.localtime(now))}.db"
    created = None
    if not today.exists():
        created = backup_database(db, directory, now=now)
        logger.info(f"Daily database copy: {created}")
    for old in daily_files(directory)[:-keep_count()]:
        old.unlink(missing_ok=True)
        logger.info(f"Old database copy removed: {old.name}")
    return created


def main(argv: list[str]) -> int:
    from db import backups_dir, database
    from storage import data_dir

    if argv:
        print("Aufruf: python -m backup   (legt eine Kopie der Datenbank in DATA_DIR/backups an)", file=sys.stderr)
        return 2
    root = data_dir()
    target = backup_database(database(root), backups_dir(root), label="manuell")
    print(f"Kopie der Datenbank angelegt: {target}")
    print("Audio und Einladungen sind nicht enthalten (Dateien in DATA_DIR, normale Dateisicherung).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
