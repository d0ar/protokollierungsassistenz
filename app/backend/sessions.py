"""
Persistent sessions (ADR-0002, ADR-0013).

Database (db.py):
    sessions                 metadata (group, title, timestamps; files, counts, options in meta)
    session_states           {"revision": n, "state": {...}} - the frontend's working state,
                             incl. the transcript corrections (transcriptEdits, ADR-0008)
    session_documents        transcript            {"sentences": [...], ...} - transcription job
                             speaker_embeddings    {speaker: [float, ...]} - biometric, never
                                                   sent to the browser
                             speaker_embeddings_edited  recomputed after corrections (voices.py)
                             agenda_extraction, auto_assignment
Files under <data>/sessions/<id>/:
    audio.<ext>              uploaded recording (recording-<n>.<ext> while recording live)
    invitation.pdf           optional invitation (Einladung)

Deleting removes the rows first (one transaction, dependent rows by foreign key) and then
the folder: an interruption can leave a folder without a session, never a session without
its audio. remove_orphan_folders() clears such folders at start (requirement 43, Q15).
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import threading
import time
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any, BinaryIO, Callable, Optional, Union

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.sqlite import insert

from db import database, session_documents, session_states, sessions as sessions_table
from transcript import apply_edits

logger = logging.getLogger(__name__)

_ID_RE = re.compile(r"^[0-9a-f]{32}$")
AUDIO_EXTENSIONS = (".mp3", ".wav", ".m4a", ".webm", ".ogg", ".opus", ".wma")
# browsers cannot play these: stored as MP3 (requirement 46)
CONVERT_EXTENSIONS = (".wma",)
# browser recordings (MediaRecorder) by MIME type; Safari records MP4/AAC
RECORDING_EXTENSIONS = {"audio/webm": ".webm", "audio/ogg": ".ogg", "audio/mp4": ".m4a"}

# Upper bound for the frontend working state (sentence assignments of a 3 h recording
# are well below 1 MB).
MAX_STATE_BYTES = 10 * 1024 * 1024


class SessionNotFound(Exception):
    pass


class RecordingError(Exception):
    """The recording is not open, empty or could not be converted."""


class ChunkGap(Exception):
    """A chunk arrived before an earlier one; the browser resends from `expected`."""

    def __init__(self, expected: int):
        super().__init__(f"chunk {expected} expected")
        self.expected = expected


def concat_audio(inputs: list[Path], target: Path) -> None:
    """Join the parts of a browser recording into one MP3 (mono, speech quality)."""
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for path in inputs:
        cmd += ["-i", str(path)]
    if len(inputs) > 1:
        streams = "".join(f"[{i}:a]" for i in range(len(inputs)))
        cmd += ["-filter_complex", f"{streams}concat=n={len(inputs)}:v=0:a=1[a]", "-map", "[a]"]
    cmd += ["-vn", "-ac", "1", "-b:a", "64k", str(target)]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if out.returncode != 0 or not target.exists():
        raise RecordingError(f"Aufnahme konnte nicht umgewandelt werden: {out.stderr.strip()[-300:]}")


class StateConflict(Exception):
    def __init__(self, current_revision: int):
        super().__init__(f"state revision conflict (current {current_revision})")
        self.current_revision = current_revision


def probe_duration(path: Path) -> Optional[float]:
    """Audio duration in seconds via ffprobe, None if unavailable."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        return round(float(out.stdout.strip()), 3)
    except Exception:
        return None


_COLUMNS = ("id", "group_id", "title", "created_at", "updated_at")


def _split(meta: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Columns of the sessions table and the remaining fields (meta JSON)."""
    columns = {k: meta.get(k) for k in _COLUMNS}
    rest = {k: v for k, v in meta.items() if k not in _COLUMNS}
    return columns, rest


def _merge(row) -> dict[str, Any]:
    return {**row.meta, **{k: getattr(row, k) for k in _COLUMNS}}


class SessionStore:
    def __init__(self, root: Path):
        self.db = database(root)
        self.root = root / "sessions"
        self.root.mkdir(parents=True, exist_ok=True)
        self._locks: dict[str, threading.RLock] = defaultdict(threading.RLock)
        self._locks_guard = threading.Lock()

    # ----- paths -----

    def lock(self, session_id: str) -> threading.RLock:
        with self._locks_guard:
            return self._locks[session_id]

    def dir(self, session_id: str) -> Path:
        if not _ID_RE.match(session_id or ""):
            raise SessionNotFound(session_id)
        return self.root / session_id

    def exists(self, session_id: str) -> bool:
        if not _ID_RE.match(session_id or ""):
            return False
        with self.db.read() as conn:
            return conn.execute(select(sessions_table.c.id).where(sessions_table.c.id == session_id)).first() is not None

    def audio_path(self, session_id: str) -> Path:
        meta = self.get(session_id)
        return self.dir(session_id) / meta["audio_file"]

    def invitation_path(self, session_id: str) -> Optional[Path]:
        meta = self.get(session_id)
        if not meta.get("invitation_file"):
            return None
        return self.dir(session_id) / meta["invitation_file"]

    # ----- metadata -----

    def _new(self, title: str, options: Optional[dict[str, Any]], **fields: Any) -> tuple[Path, dict[str, Any]]:
        session_id = uuid.uuid4().hex
        directory = self.root / session_id
        directory.mkdir(parents=True)
        now = time.time()
        meta = {
            "id": session_id,
            "created_at": now,
            "updated_at": now,
            "title": title or "Sitzung",
            "audio_filename": None,
            "audio_file": None,
            "audio_bytes": 0,
            "duration_seconds": None,
            "invitation_filename": None,
            "invitation_file": None,
            "transcription_job_id": None,
            "sentence_count": 0,
            "speaker_count": 0,
            "top_count": 0,
            # requirement 30: single_speaker, speaker_name, protocol_type_id, dictation
            "options": dict(options or {}),
            **fields,
        }
        return directory, meta

    def create(self, audio: BinaryIO, audio_filename: str, options: Optional[dict[str, Any]] = None,
               title: Optional[str] = None, group_id: Optional[str] = None) -> dict[str, Any]:
        """Create a session and stream the audio to disk (no full read into memory)."""
        directory, meta = self._new(title or Path(audio_filename).stem, options, group_id=group_id)
        ext = Path(audio_filename).suffix.lower()
        if ext not in AUDIO_EXTENSIONS:
            ext = ".mp3"
        audio_file = f"audio{ext}"
        with open(directory / audio_file, "wb") as f:
            shutil.copyfileobj(audio, f, length=1024 * 1024)
        if ext in CONVERT_EXTENSIONS:
            try:
                concat_audio([directory / audio_file], directory / "audio.mp3")
            except RecordingError:
                shutil.rmtree(directory, ignore_errors=True)
                raise
            (directory / audio_file).unlink()
            audio_file = "audio.mp3"
        meta.update(
            audio_filename=audio_filename,
            audio_file=audio_file,
            audio_bytes=(directory / audio_file).stat().st_size,
            duration_seconds=probe_duration(directory / audio_file),
        )
        self._insert(meta)
        return meta

    def _insert(self, meta: dict[str, Any]) -> None:
        with self.db.write() as conn:
            self.insert(conn, meta)

    @staticmethod
    def insert(conn, meta: dict[str, Any]) -> None:
        """Store complete session metadata (also used when taking over session.json)."""
        columns, rest = _split(meta)
        conn.execute(insert(sessions_table).values(**columns, meta=rest))

    # ----- live recordings (requirement 30) -----

    def create_recording(self, title: str, mime: str, options: Optional[dict[str, Any]] = None,
                         group_id: Optional[str] = None) -> dict[str, Any]:
        """A session whose audio arrives in chunks while it is being recorded."""
        directory, meta = self._new(title, options, group_id=group_id, recording={
            "state": "recording", "started_at": time.time(), "last_chunk_at": None, "parts": [],
        })
        self._insert(meta)
        self.new_recording_part(meta["id"], mime)
        return self.get(meta["id"])

    def new_recording_part(self, session_id: str, mime: str) -> int:
        """Start a part (first recording or "Fortsetzen"): each part has its own container header."""
        with self.lock(session_id):
            meta = self.get(session_id)
            rec = meta.get("recording")
            if not rec or rec["state"] != "recording":
                raise RecordingError("Die Aufnahme ist bereits abgeschlossen")
            ext = RECORDING_EXTENSIONS.get(mime.split(";")[0].strip().lower(), ".webm")
            index = len(rec["parts"])
            rec["parts"].append({"file": f"recording-{index}{ext}", "mime": mime, "bytes": 0, "next_seq": 0})
            (self.dir(session_id) / rec["parts"][-1]["file"]).touch()
            self.update(session_id, recording=rec)
            return index

    def append_chunk(self, session_id: str, part: int, seq: int, data: bytes) -> dict[str, Any]:
        """Append chunk `seq` of `part`; repeated chunks are ignored, gaps raise ChunkGap."""
        with self.lock(session_id):
            meta = self.get(session_id)
            rec = meta.get("recording")
            if not rec or rec["state"] != "recording":
                raise RecordingError("Die Aufnahme ist bereits abgeschlossen")
            if not 0 <= part < len(rec["parts"]):
                raise RecordingError("Unbekannter Abschnitt der Aufnahme")
            # an older part still accepts its last chunks (sent after "Fortsetzen" began a new one)
            entry = rec["parts"][part]
            if seq < entry["next_seq"]:
                return rec  # sent twice (lost response): already stored
            if seq > entry["next_seq"]:
                raise ChunkGap(entry["next_seq"])
            with open(self.dir(session_id) / entry["file"], "ab") as f:
                f.write(data)
            entry["next_seq"] += 1
            entry["bytes"] += len(data)
            rec["last_chunk_at"] = time.time()
            self.update(session_id, recording=rec, audio_bytes=sum(p["bytes"] for p in rec["parts"]))
            return rec

    def finish_recording(self, session_id: str) -> dict[str, Any]:
        """Join the parts into audio.mp3; afterwards the session is like an uploaded one."""
        with self.lock(session_id):
            meta = self.get(session_id)
            rec = meta.get("recording")
            if not rec or rec["state"] != "recording":
                raise RecordingError("Die Aufnahme ist bereits abgeschlossen")
            directory = self.dir(session_id)
            parts = [directory / p["file"] for p in rec["parts"] if p["bytes"] > 0]
            if not parts:
                raise RecordingError("Die Aufnahme ist leer")
            target = directory / "audio.mp3"
            concat_audio(parts, target)
            for p in rec["parts"]:
                (directory / p["file"]).unlink(missing_ok=True)
            rec["state"] = "done"
            rec["finished_at"] = time.time()
            return self.update(
                session_id,
                recording=rec,
                audio_file="audio.mp3",
                audio_filename=f"{meta['title']}.mp3",
                audio_bytes=target.stat().st_size,
                duration_seconds=probe_duration(target),
            )

    def get(self, session_id: str) -> dict[str, Any]:
        self.dir(session_id)  # validates the id
        with self.db.read() as conn:
            row = conn.execute(select(sessions_table).where(sessions_table.c.id == session_id)).first()
        if row is None:
            raise SessionNotFound(session_id)
        return _merge(row)

    def update(self, session_id: str, keep_updated_at: bool = False, **fields: Any) -> dict[str, Any]:
        """keep_updated_at: administrative changes (group) must not restart the retention period."""
        with self.lock(session_id), self.db.write() as conn:
            meta = self.get(session_id)
            meta.update(fields)
            if not keep_updated_at:
                meta["updated_at"] = time.time()
            columns, rest = _split(meta)
            columns.pop("id")
            conn.execute(update(sessions_table).where(sessions_table.c.id == session_id).values(**columns, meta=rest))
            return meta

    def touch(self, session_id: str) -> None:
        self.update(session_id)

    def list(self) -> list[dict[str, Any]]:
        with self.db.read() as conn:
            rows = conn.execute(select(sessions_table).order_by(sessions_table.c.updated_at.desc())).all()
        return [_merge(row) for row in rows]

    def delete(self, session_id: str) -> None:
        """Rows first (with state, documents, summaries and jobs), then the folder (Q15)."""
        with self.lock(session_id):
            directory = self.dir(session_id)
            with self.db.write() as conn:
                removed = conn.execute(delete(sessions_table).where(sessions_table.c.id == session_id)).rowcount
            if not removed:
                raise SessionNotFound(session_id)
            shutil.rmtree(directory, ignore_errors=True)

    def remove_orphan_folders(self) -> list[str]:
        """
        Folders without a session (an interrupted deletion). Called at start, before
        requests arrive. Refuses to act when most folders look orphaned (e.g. an empty or
        wrong database): then it only warns, so audio is never removed by mistake.
        """
        folders = [d for d in self.root.iterdir() if d.is_dir() and _ID_RE.match(d.name)]
        if not folders:
            return []
        with self.db.read() as conn:
            known = {r[0] for r in conn.execute(select(sessions_table.c.id))}
        orphans = [d for d in folders if d.name not in known]
        if not orphans:
            return []
        if len(orphans) > 3 and len(orphans) * 2 > len(folders):
            logger.warning(f"{len(orphans)} of {len(folders)} session folders have no session in the database - "
                           "not removed, please check DATA_DIR and the database")
            return []
        for directory in orphans:
            shutil.rmtree(directory, ignore_errors=True)
            logger.info(f"Session folder without a session removed: {directory.name}")
        return [d.name for d in orphans]

    def purge_expired(self, max_age_seconds: Union[float, Callable[[dict[str, Any]], float]],
                      now: Optional[float] = None,
                      on_removed: Optional[Callable[[dict[str, Any], float], None]] = None) -> list[str]:
        """
        Delete sessions whose last activity is older than max_age_seconds (a number, or per
        session). on_removed(meta, limit) is called for each deleted session.
        """
        now = now if now is not None else time.time()
        removed = []
        for meta in self.list():
            limit = max_age_seconds(meta) if callable(max_age_seconds) else max_age_seconds
            if now - meta.get("updated_at", now) > limit:
                try:
                    self.delete(meta["id"])
                    removed.append(meta["id"])
                except SessionNotFound:
                    continue
                if on_removed is not None:
                    on_removed(meta, limit)
        return removed

    # ----- files -----

    def save_invitation(self, session_id: str, pdf: BinaryIO, filename: str) -> dict[str, Any]:
        with self.lock(session_id):
            directory = self.dir(session_id)
            self.get(session_id)
            tmp = directory / ".invitation.pdf.tmp"
            with open(tmp, "wb") as f:
                shutil.copyfileobj(pdf, f, length=1024 * 1024)
            tmp.replace(directory / "invitation.pdf")
            return self.update(session_id, invitation_filename=filename, invitation_file="invitation.pdf")

    def _put(self, session_id: str, name: str, data: Any) -> None:
        with self.lock(session_id), self.db.write() as conn:
            if not self.exists(session_id):
                raise SessionNotFound(session_id)
            self.put_document(conn, session_id, name, data)

    @staticmethod
    def put_document(conn, session_id: str, name: str, data: Any) -> None:
        stmt = insert(session_documents).values(session_id=session_id, name=name, data=data)
        conn.execute(stmt.on_conflict_do_update(index_elements=["session_id", "name"], set_={"data": stmt.excluded.data}))

    def _document(self, session_id: str, name: str, default: Any = None) -> Any:
        with self.db.read() as conn:
            self.get(session_id)
            row = conn.execute(select(session_documents.c.data).where(
                session_documents.c.session_id == session_id, session_documents.c.name == name)).first()
        return default if row is None else row[0]

    def documents(self, session_id: str) -> dict[str, Any]:
        """All documents of a session by name (migration check)."""
        with self.db.read() as conn:
            return {r.name: r.data for r in conn.execute(
                select(session_documents).where(session_documents.c.session_id == session_id))}

    def write_transcript(self, session_id: str, transcript: dict[str, Any]) -> None:
        self._put(session_id, "transcript", transcript)

    def read_transcript(self, session_id: str) -> Optional[dict[str, Any]]:
        return self._document(session_id, "transcript")

    def write_speaker_embeddings(self, session_id: str, embeddings: dict[str, list[float]]) -> None:
        self._put(session_id, "speaker_embeddings", embeddings)

    def read_speaker_embeddings(self, session_id: str) -> dict[str, list[float]]:
        return self._document(session_id, "speaker_embeddings", {}) or {}

    def effective_sentences(self, session_id: str, keep_deleted: bool = False) -> list[dict[str, Any]]:
        """The transcript with the corrections of the working state (requirements 25/29)."""
        sentences = (self.read_transcript(session_id) or {}).get("sentences", [])
        state = self.read_state(session_id).get("state")
        edits = state.get("transcriptEdits") if isinstance(state, dict) else None
        return apply_edits(sentences, edits, keep_deleted)

    # ----- additional documents (agenda extraction, automatic assignment, edited embeddings) -----

    def write_extra(self, session_id: str, name: str, data: Any) -> None:
        self._put(session_id, name, data)

    def read_extra(self, session_id: str, name: str) -> Optional[Any]:
        return self._document(session_id, name)

    # ----- frontend working state (optimistic concurrency) -----

    def read_state(self, session_id: str) -> dict[str, Any]:
        with self.db.read() as conn:
            self.get(session_id)
            row = conn.execute(select(session_states).where(session_states.c.session_id == session_id)).first()
        if row is None:
            return {"revision": 0, "state": None}
        return {"revision": row.revision, "state": row.state}

    @staticmethod
    def put_state(conn, session_id: str, revision: int, state: Any) -> None:
        stmt = insert(session_states).values(session_id=session_id, revision=revision, state=state)
        conn.execute(stmt.on_conflict_do_update(index_elements=["session_id"],
                                                set_={"revision": stmt.excluded.revision, "state": stmt.excluded.state}))

    def write_state(self, session_id: str, state: Any, base_revision: int) -> int:
        """
        Store the frontend state if base_revision matches the stored one.
        Returns the new revision; raises StateConflict otherwise (e.g. a second tab).
        """
        with self.lock(session_id), self.db.write() as conn:
            current = self.read_state(session_id)
            if current["revision"] != base_revision:
                raise StateConflict(current["revision"])
            revision = current["revision"] + 1
            self.put_state(conn, session_id, revision, state)
            top_count = 0
            if isinstance(state, dict) and isinstance(state.get("tops"), list):
                top_count = len(state["tops"])
            self.update(session_id, top_count=top_count)
            return revision
