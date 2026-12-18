"""
Persistent background jobs with per-resource queues (ADR-0002).

Every job is a row in the table jobs (ADR-0013). Two queues exist: "gpu" (transcription,
one at a time because the VRAM is shared with other services) and "llm" (summaries,
configurable parallelism). After a restart, jobs that were queued or running are
re-queued automatically in their original order.

Handlers run in worker threads and talk to the manager through a JobContext
(progress, streamed text, cancellation). Streamed text lives in memory only; the final
result is persisted with the job. A handler can hand its final write to the manager
(ctx.on_success): it then happens in the same transaction as the job's "completed", so
e.g. a summary is never stored without its job being done, or the other way round.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
import uuid
from contextlib import nullcontext
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, ContextManager, Optional

from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import IntegrityError

from db import database, jobs as jobs_table

logger = logging.getLogger(__name__)

QUEUED = "queued"
RUNNING = "running"
COMPLETED = "completed"
FAILED = "failed"
CANCELLED = "cancelled"
ACTIVE_STATES = (QUEUED, RUNNING)


class JobCancelled(Exception):
    pass


@dataclass
class Job:
    id: str
    session_id: str
    kind: str
    params: dict[str, Any]
    status: str = QUEUED
    progress: int = 0
    message: str = ""
    error: Optional[str] = None
    result: Optional[dict[str, Any]] = None
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    finished_at: Optional[float] = None
    attempts: int = 0
    # in-memory only
    text: str = field(default="", repr=False)
    version: int = field(default=0, repr=False)
    cancel_requested: bool = field(default=False, repr=False)

    def public(self) -> dict[str, Any]:
        """Persisted / API view (without the in-memory streaming fields)."""
        data = asdict(self)
        for key in ("text", "version", "cancel_requested"):
            data.pop(key)
        return data


class JobContext:
    """Handle given to job handlers."""

    def __init__(self, manager: "JobManager", job: Job):
        self._manager = manager
        self.job = job
        # final write of the handler, run together with the job's completion
        self.on_success: Optional[Callable[[], None]] = None

    @property
    def session_id(self) -> str:
        return self.job.session_id

    @property
    def params(self) -> dict[str, Any]:
        return self.job.params

    def progress(self, progress: int, message: str) -> None:
        self.check_cancelled()
        self._manager._update(self.job, progress=progress, message=message)

    def append_text(self, delta: str) -> None:
        self.check_cancelled()
        self._manager._append_text(self.job, delta)

    def is_cancelled(self) -> bool:
        return self.job.cancel_requested

    def check_cancelled(self) -> None:
        if self.job.cancel_requested:
            raise JobCancelled()


Handler = Callable[[JobContext], Optional[dict[str, Any]]]


class JobManager:
    def __init__(self, root: Path, concurrency: dict[str, int]):
        self.db = database(root)
        self._concurrency = concurrency
        self._queues: dict[str, queue.Queue] = {name: queue.Queue() for name in concurrency}
        self._handlers: dict[str, tuple[str, Handler]] = {}
        self._jobs: dict[str, Job] = {}
        self._lock = threading.RLock()
        self._threads: list[threading.Thread] = []
        self._started = False
        # Set by the app: jobs of sessions that no longer exist are dropped when they end.
        self.session_exists: Callable[[str], bool] = lambda session_id: True
        # Set by the app: lock held while a job's final write and completion are stored
        # (the session lock, taken before the database's write lock like everywhere else).
        self.commit_lock: Callable[[Job], ContextManager[Any]] = lambda job: nullcontext()

    # ----- setup -----

    def register(self, kind: str, queue_name: str, handler: Handler) -> None:
        if queue_name not in self._queues:
            raise ValueError(f"unknown queue {queue_name}")
        self._handlers[kind] = (queue_name, handler)

    def start(self) -> None:
        """Load persisted jobs, re-queue interrupted ones and start the workers."""
        loaded = []
        with self.db.read() as conn:
            rows = conn.execute(select(jobs_table.c.data)).all()
        for (data,) in rows:
            job = Job(**data)
            self._jobs[job.id] = job
            loaded.append(job)
        for job in sorted(loaded, key=lambda j: j.created_at):
            if job.status not in ACTIVE_STATES:
                continue
            if job.kind not in self._handlers:
                self._update(job, status=FAILED, error="Unbekannter Job-Typ", finished_at=time.time())
                continue
            if job.status == RUNNING:
                logger.info(f"Re-queueing interrupted job {job.id} ({job.kind})")
                self._update(job, status=QUEUED, progress=0, message="Nach Neustart erneut eingereiht")
            self._enqueue(job)
        for name, count in self._concurrency.items():
            for i in range(count):
                t = threading.Thread(target=self._worker, args=(name,), name=f"jobs-{name}-{i}", daemon=True)
                t.start()
                self._threads.append(t)
        self._started = True

    def stop(self, timeout: float = 5.0) -> bool:
        """
        Ask the workers to finish. Returns False if a job is still running after
        timeout (it stays "running" on disk and is re-queued on the next start).
        """
        for name, count in self._concurrency.items():
            for _ in range(count):
                self._queues[name].put(None)
        deadline = time.time() + timeout
        for t in self._threads:
            t.join(timeout=max(0.0, deadline - time.time()))
        busy = any(t.is_alive() for t in self._threads)
        self._threads.clear()
        self._started = False
        return not busy

    # ----- public API -----

    def submit(self, session_id: str, kind: str, params: Optional[dict[str, Any]] = None) -> Job:
        if kind not in self._handlers:
            raise ValueError(f"unknown job kind {kind}")
        job = Job(id=uuid.uuid4().hex, session_id=session_id, kind=kind, params=params or {})
        with self._lock:
            self._jobs[job.id] = job
        self._persist(job)
        self._enqueue(job)
        return job

    def get(self, job_id: str) -> Optional[Job]:
        with self._lock:
            return self._jobs.get(job_id)

    def list(self, session_id: Optional[str] = None) -> list[Job]:
        with self._lock:
            jobs = [j for j in self._jobs.values() if session_id is None or j.session_id == session_id]
        return sorted(jobs, key=lambda j: j.created_at)

    def cancel(self, job_id: str) -> Optional[Job]:
        job = self.get(job_id)
        if job is None:
            return None
        persist = False
        with self._lock:
            if job.status == QUEUED:
                self._set(job, status=CANCELLED, message="Abgebrochen", finished_at=time.time())
                persist = job.id in self._jobs
            elif job.status == RUNNING:
                job.cancel_requested = True
        if persist:
            self._persist(job)
        return job

    def cancel_session(self, session_id: str) -> None:
        for job in self.list(session_id):
            if job.status in ACTIVE_STATES:
                self.cancel(job.id)

    def forget_session(self, session_id: str) -> None:
        """Cancel and delete all jobs of a deleted session."""
        self.cancel_session(session_id)
        with self._lock:
            gone = [j for j in self._jobs.values() if j.session_id == session_id and j.status != RUNNING]
            for job in gone:
                self._jobs.pop(job.id, None)
        for job in gone:
            self._remove(job)

    def queue_position(self, job: Job) -> Optional[int]:
        """1-based position among queued jobs of the same queue, None if not queued."""
        if job.status != QUEUED:
            return None
        queue_name = self._handlers.get(job.kind, (None,))[0]
        with self._lock:
            queued = sorted(
                (j for j in self._jobs.values()
                 if j.status == QUEUED and self._handlers.get(j.kind, (None,))[0] == queue_name),
                key=lambda j: j.created_at,
            )
        return next((i + 1 for i, j in enumerate(queued) if j.id == job.id), None)

    # ----- internals -----

    def _enqueue(self, job: Job) -> None:
        queue_name, _ = self._handlers[job.kind]
        self._queues[queue_name].put(job.id)

    @staticmethod
    def put(conn, data: dict[str, Any]) -> None:
        """Store a job's public view (also used when taking over the former job files)."""
        stmt = insert(jobs_table).values(id=data["id"], session_id=data["session_id"], kind=data["kind"],
                                         status=data["status"], created_at=data["created_at"], data=data)
        conn.execute(stmt.on_conflict_do_update(index_elements=["id"], set_={
            "status": stmt.excluded.status, "data": stmt.excluded.data}))

    def stored(self) -> dict[str, dict[str, Any]]:
        """job id -> stored view (migration check)."""
        with self.db.read() as conn:
            return {data["id"]: data for (data,) in conn.execute(select(jobs_table.c.data))}

    def _persist(self, job: Job) -> None:
        try:
            with self.db.write() as conn:
                self.put(conn, job.public())
        except IntegrityError:
            # the session was deleted meanwhile (its jobs went with it): nothing to keep
            logger.info(f"Job {job.id}: session {job.session_id} no longer exists, not stored")

    def _remove(self, job: Job) -> None:
        with self.db.write() as conn:
            conn.execute(delete(jobs_table).where(jobs_table.c.id == job.id))

    def _set(self, job: Job, **fields: Any) -> None:
        with self._lock:
            for key, value in fields.items():
                setattr(job, key, value)
            job.version += 1

    def _update(self, job: Job, **fields: Any) -> None:
        # the database is written outside the manager's lock: no thread ever waits for the
        # database's write lock while holding it (the worker's final write holds the
        # write lock and needs the manager's lock)
        self._set(job, **fields)
        if job.id in self._jobs:
            self._persist(job)

    def _append_text(self, job: Job, delta: str) -> None:
        with self._lock:
            job.text += delta
            job.version += 1

    def _worker(self, queue_name: str) -> None:
        q = self._queues[queue_name]
        while True:
            job_id = q.get()
            if job_id is None:
                return
            job = self.get(job_id)
            if job is None or job.status != QUEUED:
                continue
            _, handler = self._handlers[job.kind]
            self._update(
                job, status=RUNNING, started_at=time.time(), attempts=job.attempts + 1,
                progress=0, message="Läuft", error=None,
            )
            with self._lock:
                job.text = ""
            ctx = JobContext(self, job)
            try:
                result = handler(ctx)
                if job.cancel_requested:
                    raise JobCancelled()
                with self.commit_lock(job), self.db.write():
                    if ctx.on_success is not None:
                        ctx.on_success()
                    self._update(job, status=COMPLETED, progress=100, message="Fertig",
                                 result=result, finished_at=time.time())
            except JobCancelled:
                self._update(job, status=CANCELLED, message="Abgebrochen", finished_at=time.time())
            except Exception as e:  # noqa: BLE001 - every failure must end up on the job
                logger.error(f"Job {job.id} ({job.kind}) failed: {e}", exc_info=True)
                self._update(job, status=FAILED, message=f"Fehler: {e}", error=str(e),
                             finished_at=time.time())
            if not self.session_exists(job.session_id):
                with self._lock:
                    self._jobs.pop(job.id, None)
                self._remove(job)
