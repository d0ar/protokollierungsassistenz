"""
Session folders of the recording software (requirement 46).

The recording software stores a meeting as one WMA file per minute and channel,
    <folder>/<YYYY_MM_DD>/<HH>/C001/<id>_<nn>_<id>_<YYYY>_<MM>_<DD>_<HHMM>_d.wma
next to encrypted project, level and marker files, which are not used. The browser sends
only the minute files; here they are joined in time order into one MP3: the channels of a
minute are mixed, gaps between blocks are closed without silence, and an unreadable minute
becomes 60 s of silence so that the times of the rest stay right.
"""
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

MINUTE_NAME = re.compile(r"_(\d{4})_(\d{2})_(\d{2})_(\d{2})(\d{2})_d\.wma$", re.IGNORECASE)
MINUTE_SECONDS = 60
# every file is an ffmpeg input (one file descriptor each, the limit is 1024): 900 files
# are 15 hours of one channel
MAX_FILES = 900
SAMPLE_RATE = 44100


class FolderError(Exception):
    """The folder cannot be turned into a recording; the message is shown to the user."""


@dataclass
class Minute:
    start: datetime
    files: list[Path] = field(default_factory=list)


def minute_start(name: str) -> Optional[datetime]:
    """Start of the minute from a file name such as …_2026_12_14_1800_d.wma (any folder part)."""
    m = MINUTE_NAME.search(Path(name.replace("\\", "/")).name)
    if not m:
        return None
    try:
        return datetime(*map(int, m.groups()))
    except ValueError:
        return None


def group_minutes(files: list[tuple[datetime, Path]]) -> list[Minute]:
    """Minutes in time order; files of the same minute are its channels."""
    by_start: dict[datetime, Minute] = {}
    for start, path in files:
        by_start.setdefault(start, Minute(start)).files.append(path)
    return [by_start[s] for s in sorted(by_start)]


def blocks(minutes: list[Minute]) -> list[dict[str, Any]]:
    """Runs of minutes without a gap: [{"start": iso, "minutes": n}]."""
    out: list[dict[str, Any]] = []
    previous: Optional[datetime] = None
    for minute in minutes:
        if previous is None or minute.start - previous != timedelta(seconds=MINUTE_SECONDS):
            out.append({"start": minute.start.isoformat(timespec="minutes"), "minutes": 0})
        out[-1]["minutes"] += 1
        previous = minute.start
    return out


def readable(path: Path) -> bool:
    """True if ffprobe finds an audio stream with a duration."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, timeout=60, check=False,
        )
        return out.returncode == 0 and float(out.stdout.strip() or 0) > 0
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def _command(minutes: list[list[Path]], target: Path) -> list[str]:
    """One ffmpeg call: every minute is trimmed to 60 s, its channels mixed, then all concatenated."""
    inputs: list[str] = []
    chains: list[str] = []
    count = 0
    fmt = f"aformat=sample_fmts=fltp:sample_rates={SAMPLE_RATE}:channel_layouts=mono"
    for i, files in enumerate(minutes):
        if not files:
            inputs += ["-f", "lavfi", "-t", str(MINUTE_SECONDS), "-i", f"anullsrc=r={SAMPLE_RATE}:cl=mono"]
            labels = [f"[{count}:a]"]
            count += 1
        else:
            labels = []
            for path in files:
                inputs += ["-i", str(path)]
                labels.append(f"[{count}:a]")
                count += 1
        mix = f"amix=inputs={len(labels)}:duration=longest," if len(labels) > 1 else ""
        # cut by samples: ffmpeg 4.4 trims a duration by the timestamps, which the recording software
        # writes in milliseconds, and left about 25 ms too much per minute (7 s in three hours)
        chains.append(f"{''.join(labels)}{mix}{fmt},atrim=end_sample={MINUTE_SECONDS * SAMPLE_RATE},"
                      f"asetpts=PTS-STARTPTS[m{i}]")
    joined = "".join(f"[m{i}]" for i in range(len(minutes)))
    graph = ";".join(chains) + f";{joined}concat=n={len(minutes)}:v=0:a=1[a]"
    return ["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[a]",
            "-vn", "-ac", "1", "-b:a", "64k", str(target)]


def assemble(minutes: list[Minute], target: Path, folder: str) -> dict[str, Any]:
    """
    Join the minutes into one MP3 at target. Returns the report stored with the session:
    folder name, minutes, blocks, channels and the minutes replaced by silence.
    """
    if not minutes:
        raise FolderError("Im Ordner wurden keine Minuten-Dateien (…_JJJJ_MM_TT_HHMM_d.wma) gefunden")
    files = [path for minute in minutes for path in minute.files]
    if len(files) > MAX_FILES:
        raise FolderError(f"Zu viele Dateien ({len(files)}); höchstens {MAX_FILES} auf einmal")
    with ThreadPoolExecutor(max_workers=8) as pool:
        ok = dict(zip(files, pool.map(readable, files)))
    usable = [[path for path in minute.files if ok[path]] for minute in minutes]
    if not any(usable):
        raise FolderError("Keine der Minuten-Dateien ist lesbar")
    out = subprocess.run(_command(usable, target), capture_output=True, text=True, timeout=3600, check=False)
    if out.returncode != 0 or not target.exists():
        raise FolderError(f"Die Minuten konnten nicht zusammengefügt werden: {out.stderr.strip()[-300:]}")
    return {
        "folder": folder,
        "minutes": len(minutes),
        "blocks": blocks(minutes),
        "channels": max(len(minute.files) for minute in minutes),
        "silent_minutes": [m.start.isoformat(timespec="minutes") for m, u in zip(minutes, usable) if not u],
    }
