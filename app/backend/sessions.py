"""
Persistent sessions (ADR-0002).

Layout under <data>/sessions/<id>/:
    session.json             metadata (title, files, counts, timestamps)
    audio.<ext>              uploaded recording
    invitation.pdf           optional invitation (Einladung)
    transcript.json          {"sentences": [...], ...}  - written by the transcription job
    speaker_embeddings.json  {speaker: [float, ...]}    - biometric, never sent to the browser
    speaker_embeddings_edited.json  recomputed after corrections (voices.py), biometric too
    state.json               {"revision": n, "state": {...}} - the frontend's working state,
                             incl. the transcript corrections (transcriptEdits, ADR-0008)
"""

from __future__ import annotations

import re
import shutil
import subprocess
import threading
import time
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any, BinaryIO, Optional

from storage import read_json, write_json_atomic
from transcript import apply_edits

_ID_RE = re.compile(r"^[0-9a-f]{32}$")
AUDIO_EXTENSIONS = (".mp3", ".wav", ".m4a")

# Upper bound for the frontend working state (sentence assignments of a 3 h recording
# are well below 1 MB).
MAX_STATE_BYTES = 10 * 1024 * 1024


class SessionNotFound(Exception):
    pass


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


class SessionStore:
    def __init__(self, root: Path):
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

    def _meta_path(self, session_id: str) -> Path:
        return self.dir(session_id) / "session.json"

    def exists(self, session_id: str) -> bool:
        try:
            return self._meta_path(session_id).exists()
        except SessionNotFound:
            return False

    def audio_path(self, session_id: str) -> Path:
        meta = self.get(session_id)
        return self.dir(session_id) / meta["audio_file"]

    def invitation_path(self, session_id: str) -> Optional[Path]:
        meta = self.get(session_id)
        if not meta.get("invitation_file"):
            return None
        return self.dir(session_id) / meta["invitation_file"]

    # ----- metadata -----

    def create(self, audio: BinaryIO, audio_filename: str) -> dict[str, Any]:
        """Create a session and stream the audio to disk (no full read into memory)."""
        session_id = uuid.uuid4().hex
        directory = self.root / session_id
        directory.mkdir(parents=True)
        ext = Path(audio_filename).suffix.lower()
        if ext not in AUDIO_EXTENSIONS:
            ext = ".mp3"
        audio_file = f"audio{ext}"
        with open(directory / audio_file, "wb") as f:
            shutil.copyfileobj(audio, f, length=1024 * 1024)
        now = time.time()
        meta = {
            "id": session_id,
            "created_at": now,
            "updated_at": now,
            "title": Path(audio_filename).stem or "Sitzung",
            "audio_filename": audio_filename,
            "audio_file": audio_file,
            "audio_bytes": (directory / audio_file).stat().st_size,
            "duration_seconds": probe_duration(directory / audio_file),
            "invitation_filename": None,
            "invitation_file": None,
            "transcription_job_id": None,
            "sentence_count": 0,
            "speaker_count": 0,
            "top_count": 0,
        }
        write_json_atomic(directory / "session.json", meta)
        return meta

    def get(self, session_id: str) -> dict[str, Any]:
        meta = read_json(self._meta_path(session_id))
        if meta is None:
            raise SessionNotFound(session_id)
        return meta

    def update(self, session_id: str, **fields: Any) -> dict[str, Any]:
        with self.lock(session_id):
            meta = self.get(session_id)
            meta.update(fields)
            meta["updated_at"] = time.time()
            write_json_atomic(self._meta_path(session_id), meta)
            return meta

    def touch(self, session_id: str) -> None:
        self.update(session_id)

    def list(self) -> list[dict[str, Any]]:
        sessions = []
        for directory in self.root.iterdir():
            meta = read_json(directory / "session.json")
            if meta:
                sessions.append(meta)
        sessions.sort(key=lambda m: m.get("updated_at", 0), reverse=True)
        return sessions

    def delete(self, session_id: str) -> None:
        with self.lock(session_id):
            directory = self.dir(session_id)
            if not directory.exists():
                raise SessionNotFound(session_id)
            shutil.rmtree(directory)

    def purge_expired(self, max_age_seconds: float, now: Optional[float] = None) -> list[str]:
        """Delete sessions whose last activity is older than max_age_seconds."""
        now = now if now is not None else time.time()
        removed = []
        for meta in self.list():
            if now - meta.get("updated_at", now) > max_age_seconds:
                try:
                    self.delete(meta["id"])
                    removed.append(meta["id"])
                except SessionNotFound:
                    pass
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

    def write_transcript(self, session_id: str, transcript: dict[str, Any]) -> None:
        with self.lock(session_id):
            if not self.exists(session_id):
                raise SessionNotFound(session_id)
            write_json_atomic(self.dir(session_id) / "transcript.json", transcript)

    def read_transcript(self, session_id: str) -> Optional[dict[str, Any]]:
        self.get(session_id)
        return read_json(self.dir(session_id) / "transcript.json")

    def write_speaker_embeddings(self, session_id: str, embeddings: dict[str, list[float]]) -> None:
        with self.lock(session_id):
            if not self.exists(session_id):
                raise SessionNotFound(session_id)
            write_json_atomic(self.dir(session_id) / "speaker_embeddings.json", embeddings)

    def read_speaker_embeddings(self, session_id: str) -> dict[str, list[float]]:
        self.get(session_id)
        return read_json(self.dir(session_id) / "speaker_embeddings.json", {}) or {}

    def effective_sentences(self, session_id: str, keep_deleted: bool = False) -> list[dict[str, Any]]:
        """The transcript with the corrections of the working state (requirements 25/29)."""
        sentences = (self.read_transcript(session_id) or {}).get("sentences", [])
        state = self.read_state(session_id).get("state")
        edits = state.get("transcriptEdits") if isinstance(state, dict) else None
        return apply_edits(sentences, edits, keep_deleted)

    # ----- additional JSON files (agenda extraction, automatic assignment) -----

    def write_extra(self, session_id: str, name: str, data: Any) -> None:
        with self.lock(session_id):
            if not self.exists(session_id):
                raise SessionNotFound(session_id)
            write_json_atomic(self.dir(session_id) / f"{name}.json", data)

    def read_extra(self, session_id: str, name: str) -> Optional[Any]:
        self.get(session_id)
        return read_json(self.dir(session_id) / f"{name}.json")

    # ----- frontend working state (optimistic concurrency) -----

    def read_state(self, session_id: str) -> dict[str, Any]:
        self.get(session_id)
        return read_json(self.dir(session_id) / "state.json", {"revision": 0, "state": None})

    def write_state(self, session_id: str, state: Any, base_revision: int) -> int:
        """
        Store the frontend state if base_revision matches the stored one.
        Returns the new revision; raises StateConflict otherwise (e.g. a second tab).
        """
        with self.lock(session_id):
            current = self.read_state(session_id)
            if current["revision"] != base_revision:
                raise StateConflict(current["revision"])
            revision = current["revision"] + 1
            write_json_atomic(self.dir(session_id) / "state.json", {"revision": revision, "state": state})
            top_count = 0
            if isinstance(state, dict) and isinstance(state.get("tops"), list):
                top_count = len(state["tops"])
            self.update(session_id, top_count=top_count)
            return revision
