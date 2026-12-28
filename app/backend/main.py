"""
FastAPI backend for the Protokollierungsassistenz.

Sessions, jobs and settings are persisted under DATA_DIR (ADR-0002, ADR-0005).
Every endpoint except /health and the sign-in needs a sign-in (ADR-0010, auth_api.py).
Transcription runs as a persistent job on the "gpu" queue; the browser follows
progress via Server-Sent Events.
"""

import asyncio
import json
import logging
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from starlette.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from starlette.background import BackgroundTask
from pydantic import BaseModel

import exports
from audit import AuditLog
from auth import AccountStore, SignInStore
from auth import COOKIE_NAME, ROLE_ADMIN
from auth_api import AuthMiddleware, NoStoreMiddleware, audit, request_client, resolve_signin, signin_purge_loop_step
from auth_api import router as auth_router
from extract_tops import extract_tops_from_pdf
from autoassign import ContextTooSmall, auto_assign
from llm_client import chat_completion_full, context_tokens, default_model
from locks import Client, LockManager, SessionLocked, describe_device
from model_holder import ModelHolder
from jobs import ACTIVE_STATES, JobContext, JobManager
from sessions import (
    AUDIO_EXTENSIONS,
    MAX_STATE_BYTES,
    ChunkGap,
    RecordingError,
    SessionNotFound,
    SessionStore,
    StateConflict,
)
import branding
from groups import (
    GroupError,
    GroupNotFound,
    GroupStore,
    default_retention_days,
    effective_retention_days,
    max_retention_days,
)
from group_data import GroupData
from settings_store import STANDARD_TYPE_ID, ProtocolTypes, SettingsError, SettingsStore, default_settings
from speakers import ProfileNotFound, ProfileStore
from summaries import SummaryStore, prompt_hash
from storage import data_dir
from session_folder import FolderError, group_minutes, minute_start
from session_folder import assemble as assemble_folder
from backup import daily_backup
from db import JsonNotMigrated, backups_dir, database
from summarize import stream_summary, top_label
from voices import EDITED_EMBEDDINGS, current_fingerprints, pending_speakers

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

LLM_CONCURRENCY = int(os.environ.get("LLM_CONCURRENCY", "2"))
RETENTION_CHECK_SECONDS = 3600
SSE_POLL_SECONDS = 0.25
SSE_KEEPALIVE_SECONDS = 15
SSE_AUTH_CHECK_SECONDS = 5


# ----- Transcription job -----


def make_transcription_handler(app: FastAPI):
    def run_transcription(ctx: JobContext) -> dict[str, Any]:
        store: SessionStore = app.state.sessions
        session_id = ctx.session_id
        audio_path = store.audio_path(session_id)
        started = time.time()
        # Tests inject a fake; the real one pulls in torch/WhisperX.
        transcribe_fn = getattr(app.state, "transcribe_fn", None)
        if transcribe_fn is None:
            from transcribe import transcribe_audio as transcribe_fn
        whisper_model = os.environ.get("WHISPER_MODEL", "large-v3-turbo")
        batch_size = os.environ.get("WHISPER_BATCH_SIZE", "16")
        holder: ModelHolder = app.state.model_holder
        diarize = ctx.job.params.get("diarize", True)  # False: one speaker (requirement 30)
        with holder.use(on_load=lambda: ctx.progress(2, "Lade Modelle...")) as models:
            result = transcribe_fn(str(audio_path), models, ctx.progress, diarize=diarize)
        ctx.check_cancelled()

        speakers = sorted({s["speaker"] for s in result.sentences})
        store.write_transcript(
            session_id,
            {
                "sentences": result.sentences,
                "whisper_model": whisper_model,
                "duration_seconds": result.audio_duration_seconds,
            },
        )
        store.write_speaker_embeddings(session_id, result.speaker_embeddings)
        store.update(
            session_id,
            sentence_count=len(result.sentences),
            speaker_count=len(speakers),
            duration_seconds=round(result.audio_duration_seconds, 3),
        )
        elapsed = time.time() - started
        logger.info(
            f"[Session {session_id}] Metrics: audio={result.audio_duration_seconds:.1f}s "
            f"transcription={elapsed:.1f}s sentences={len(result.sentences)} "
            f"speakers={len(speakers)} model={whisper_model} batch_size={batch_size}"
        )
        _maybe_auto_assign(app, session_id)
        return {"sentence_count": len(result.sentences), "speaker_count": len(speakers),
                "transcription_seconds": round(elapsed, 1)}

    return run_transcription


# ----- Voice fingerprints after corrections (requirement 25) -----


def _fingerprints(store: SessionStore, session_id: str) -> dict[str, dict[str, Any]]:
    raw = (store.read_transcript(session_id) or {}).get("sentences", [])
    fingerprints = current_fingerprints(
        raw,
        store.effective_sentences(session_id),
        store.read_speaker_embeddings(session_id),
        store.read_extra(session_id, EDITED_EMBEDDINGS),
    )
    if (store.get(session_id).get("options") or {}).get("single_speaker"):
        # one speaker without speaker detection (requirement 30): no voice biometrics at all
        for entry in fingerprints.values():
            entry.update(embedding=None, pending=False)
    return fingerprints


def make_embeddings_handler(app: FastAPI):
    def run_embeddings(ctx: JobContext) -> dict[str, Any]:
        store: SessionStore = app.state.sessions
        embed_fn = getattr(app.state, "embed_fn", None)  # tests inject a fake
        if embed_fn is None:
            from transcribe import embed_speakers as embed_fn
        computed: list[str] = []
        # the sentences may change again while we compute: a few rounds until nothing is pending
        for _ in range(3):
            fingerprints = _fingerprints(store, ctx.session_id)
            pending = pending_speakers(fingerprints)
            if not pending:
                break
            ctx.progress(10, f"Stimm-Fingerabdruck für {len(pending)} Sprecher wird berechnet …")
            holder: ModelHolder = app.state.model_holder
            with holder.use(on_load=lambda: ctx.progress(5, "Lade Modelle...")) as models:
                result = embed_fn(
                    str(store.audio_path(ctx.session_id)),
                    {speaker: fingerprints[speaker]["segments"] for speaker in pending},
                    models,
                )
            ctx.check_cancelled()
            stored = store.read_extra(ctx.session_id, EDITED_EMBEDDINGS) or {}
            for speaker in pending:
                stored[speaker] = {"signature": fingerprints[speaker]["signature"], "embedding": result.get(speaker)}
            store.write_extra(ctx.session_id, EDITED_EMBEDDINGS, stored)
            computed.extend(pending)
        logger.info(f"[Session {ctx.session_id}] voice fingerprints recomputed: {', '.join(computed) or '-'}")
        return {"speakers": computed}

    return run_embeddings


# ----- Agenda extraction and automatic assignment (requirement 17) -----


def make_extraction_handler(app: FastAPI):
    def run_extraction(ctx: JobContext) -> dict[str, Any]:
        store: SessionStore = app.state.sessions
        path = store.invitation_path(ctx.session_id)
        if path is None or not path.exists():
            raise RuntimeError("Keine Einladung vorhanden")
        ctx.progress(20, "Tagesordnung wird aus der Einladung gelesen …")
        extract = getattr(app.state, "extract_fn", None) or extract_tops_from_pdf  # tests inject a fake
        result = extract(str(path))
        ctx.check_cancelled()
        tops = [{"id": f"t-{uuid.uuid4().hex[:12]}", "number": t["number"], "title": t["title"]} for t in result["tops"]]
        store.write_extra(ctx.session_id, "agenda_extraction", {
            "job_id": ctx.job.id, "created_at": time.time(), "tops": tops,
            "committee": result.get("committee"), "date": result.get("date"),
        })
        _maybe_auto_assign(app, ctx.session_id)
        return {"tops": len(tops)}

    return run_extraction


def _maybe_auto_assign(app: FastAPI, session_id: str) -> None:
    """Start the automatic assignment once, as soon as transcript and extracted agenda exist."""
    store: SessionStore = app.state.sessions
    try:
        with store.lock(session_id):
            meta = store.get(session_id)
            if meta.get("auto_assign_started"):
                return
            agenda = store.read_extra(session_id, "agenda_extraction")
            if not agenda or not agenda.get("tops") or store.read_transcript(session_id) is None:
                return
            job = app.state.jobs.submit(session_id, "auto_assign", {
                "tops": agenda["tops"], "mode": "fill", "trigger": "auto",
            })
            store.update(session_id, auto_assign_started=job.id)
            logger.info(f"[Session {session_id}] automatic TOP assignment queued ({len(agenda['tops'])} TOPs)")
    except SessionNotFound:
        return


def make_auto_assign_handler(app: FastAPI):
    def run_auto_assign(ctx: JobContext) -> dict[str, Any]:
        store: SessionStore = app.state.sessions
        sentences = store.effective_sentences(ctx.session_id)  # with the corrections (requirement 29)
        tops = ctx.params["tops"]
        ctx.progress(5, "Automatische Zuordnung wird vorbereitet …")
        context = getattr(app.state, "context_tokens", None) or context_tokens()
        complete = getattr(app.state, "llm_complete_fn", None) or (  # tests inject a fake
            lambda messages: chat_completion_full(messages, temperature=0.1)
        )
        try:
            result = auto_assign(sentences, tops, {}, complete=complete, context=context, progress=ctx.progress)
        except ContextTooSmall as e:
            raise RuntimeError(str(e))
        ctx.check_cancelled()
        payload = {
            "job_id": ctx.job.id,
            "created_at": time.time(),
            "trigger": ctx.params.get("trigger", "manual"),
            "mode": ctx.params.get("mode", "fill"),
            "top_ids": [t["id"] for t in tops],
            "assignments": result.assignments,
            "boundaries": [{"sentence_id": b.sentence_id, "top_id": b.top_id, "evidenced": b.evidenced}
                           for b in result.boundaries],
            "calls": result.calls,
            "windows": result.windows,
            "context_tokens": context,
            "unknown_tops": result.unknown_tops,
            "applied_at": None,
        }
        store.write_extra(ctx.session_id, "auto_assignment", payload)
        unevidenced = sum(1 for b in result.boundaries if b.top_id and not b.evidenced)
        return {"assigned": len(result.assignments), "boundaries": len(result.boundaries),
                "unevidenced": unevidenced, "calls": result.calls, "windows": result.windows}

    return run_auto_assign


# ----- Summary job -----


def make_summary_handler(app: FastAPI):
    def run_summary(ctx: JobContext) -> dict[str, Any]:
        summaries: SummaryStore = app.state.summaries
        p = ctx.params
        session_id, top_id, job_id = ctx.session_id, p["top_id"], ctx.job.id
        last_report = [0.0]
        writing = [False]

        def on_thinking(chars: int) -> None:
            if time.time() - last_report[0] >= 1.0:
                last_report[0] = time.time()
                ctx.progress(10, f"Modell überlegt … ({chars} Zeichen)")

        def on_text(delta: str) -> None:
            if not writing[0]:
                writing[0] = True
                ctx.progress(50, "Text wird geschrieben …")
            ctx.append_text(delta)

        ctx.progress(5, "Wartet auf das Sprachmodell …")
        try:
            result = stream_summary(
                p["system_prompt"], top_label(p.get("top_number"), p["top_title"]), p["lines"],
                on_text=on_text, on_thinking=on_thinking, addition=p.get("prompt_addition"),
            )
            ctx.check_cancelled()
            if not result.summary:
                raise RuntimeError("Das Sprachmodell hat keinen Text geliefert"
                                   + (" (Token-Budget erschöpft)" if result.finish_reason == "length" else ""))
        except Exception as e:
            summaries.fail(session_id, top_id, job_id, "Abgebrochen" if ctx.is_cancelled() else str(e))
            raise
        truncated = result.finish_reason == "length"
        # stored in the same transaction as the job's "completed" (requirement 43, Q8)
        ctx.on_success = lambda: summaries.complete(
            session_id, top_id, job_id, result.summary,
            duration_seconds=round(result.duration_seconds, 1), truncated=truncated,
        )
        return {"chars": len(result.summary), "duration_seconds": round(result.duration_seconds, 1),
                "truncated": truncated}

    return run_summary


# ----- Lifespan -----


def _max_age_seconds(app: FastAPI, meta: dict[str, Any]) -> float:
    """Retention of the session's group (ADR-0010)."""
    return effective_retention_days(app.state.groups.get(meta.get("group_id"))) * 86400


def _record_expired(app: FastAPI, meta: dict[str, Any], limit: float) -> None:
    """Automatic deletion after the group's retention period, in the audit log (actor "system")."""
    group = app.state.groups.get(meta.get("group_id"))
    app.state.audit.record("session_expired", actor="system", session=meta["id"],
                           title=meta.get("title") or meta.get("audio_filename"), group=meta.get("group_id"),
                           group_name=group["name"] if group else None, retention_days=round(limit / 86400, 2),
                           updated_at=meta.get("updated_at"))


def purge_expired_sessions(app: FastAPI) -> list[str]:
    removed = app.state.sessions.purge_expired(lambda meta: _max_age_seconds(app, meta),
                                               on_removed=lambda meta, limit: _record_expired(app, meta, limit))
    for session_id in removed:
        logger.info(f"Retention: deleted session {session_id}")
        app.state.jobs.forget_session(session_id)
    return removed


def _retention_loop(app: FastAPI, stop: threading.Event) -> None:
    while True:
        try:
            purge_expired_sessions(app)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Retention check failed: {e}")
        try:
            signin_purge_loop_step(app.state)  # expired sign-ins, audit entries older than 12 months
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Sign-in/audit housekeeping failed: {e}")
        try:
            daily_backup(app.state.db, backups_dir(data_dir()))  # requirement 43, Q14
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Daily database copy failed: {e}")
        if stop.wait(RETENTION_CHECK_SECONDS):
            return


def _use_private_tempdir(root: Path) -> Path:
    """
    Temporary files hold session content (uploads while they arrive, audio and Word
    exports, invitation PDFs). They go to DATA_DIR/tmp, on the encrypted data disk, not
    to /tmp in the container's own layer, which is also read-only (IT-Sicherheitskonzept
    S1, B4). Leftovers of an earlier run are removed.
    """
    tmp = root / "tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)
    tempfile.tempdir = str(tmp)
    return tmp


@asynccontextmanager
async def lifespan(app: FastAPI):
    root = data_dir()
    logger.info(f"Data directory: {root}")
    try:
        # refuses JSON data that was not taken over yet; brings the schema up to date (ADR-0013)
        app.state.db = database(root)
    except JsonNotMigrated as e:
        logger.error(str(e))
        raise
    previous_tempdir = tempfile.tempdir
    _use_private_tempdir(root)
    app.state.sessions = SessionStore(root)
    app.state.sessions.remove_orphan_folders()  # after an interrupted deletion (Q15)
    # settings (protocol types, highlight terms) and speaker profiles per group (ADR-0010)
    app.state.group_data = GroupData(root)
    app.state.summaries = SummaryStore(app.state.sessions)
    app.state.locks = LockManager()
    app.state.accounts = AccountStore(root)
    app.state.signins = SignInStore(root)
    app.state.audit = AuditLog(root)
    app.state.groups = GroupStore(root)
    app.state.access_guard = _access_guard
    app.state.admin_views = set()  # (sign-in, kind, id) already logged as administrator access
    _migrate_to_groups(app)
    if app.state.accounts.is_empty():
        logger.warning("No account yet. Create the first administrator with: "
                       "docker compose exec backend python -m auth admin <name>")
    app.state.models_loaded = False
    idle_seconds = float(os.environ.get("WHISPER_IDLE_UNLOAD_SECONDS", "300"))

    if os.environ.get("PA_SKIP_MODELS") == "1":
        logger.warning("PA_SKIP_MODELS=1: transcription models are not loaded")
        app.state.model_holder = ModelHolder(lambda: None, lambda _m: None, idle_seconds)
        app.state.models_loaded = True
    else:
        from transcribe import load_models, unload_models

        holder = ModelHolder(load_models, unload_models, idle_seconds)
        app.state.model_holder = holder
        try:
            # loaded once at startup so a broken GPU/model setup shows up in /health;
            # freed again after idle_seconds without a transcription
            holder.load()
            app.state.models_loaded = True
        except Exception as e:  # noqa: BLE001
            logger.error(f"Failed to load models: {e}", exc_info=True)
        holder.start()

    jobs = JobManager(root, {"gpu": 1, "llm": LLM_CONCURRENCY})
    jobs.session_exists = app.state.sessions.exists
    jobs.commit_lock = lambda job: app.state.sessions.lock(job.session_id)
    jobs.register("transcribe", "gpu", make_transcription_handler(app))
    jobs.register("summarize", "llm", make_summary_handler(app))
    jobs.register("extract_agenda", "llm", make_extraction_handler(app))
    jobs.register("auto_assign", "llm", make_auto_assign_handler(app))
    jobs.register("speaker_embeddings", "gpu", make_embeddings_handler(app))
    app.state.jobs = jobs
    jobs.start()

    stop = threading.Event()
    retention = threading.Thread(target=_retention_loop, args=(app, stop), daemon=True)
    retention.start()

    yield

    stop.set()
    app.state.signins.flush()
    if not jobs.stop(timeout=3):
        # A transcription is stuck in native code; finalizing the interpreter would
        # abort ("terminate called without an active exception") and the container
        # would be killed. The job is persisted as running and resumes on next start.
        logger.warning("Job still running at shutdown - exiting now, it will be re-queued on restart")
        logging.shutdown()
        os._exit(0)
    app.state.model_holder.close()
    tempfile.tempdir = previous_tempdir


app = FastAPI(
    title="Protokollierungsassistenz API",
    description="API für die automatische Erstellung von Sitzungsprotokollen",
    version="0.2.0",
    lifespan=lifespan,
)

CORS_ORIGINS = os.environ.get(
    "CORS_ORIGINS",
    "http://localhost:5173,http://localhost:5174,http://localhost:5175,http://localhost:3000",
).split(",")

# sign-in check on every request (ADR-0010); CORS stays outermost so 401s carry its headers
app.add_middleware(AuthMiddleware, cors_origins=CORS_ORIGINS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(NoStoreMiddleware)  # outermost: also covers 401/403 and CORS answers


app.include_router(auth_router)


# ----- Groups (ADR-0010) -----


def _groups() -> GroupStore:
    return app.state.groups


def _is_admin(account: dict[str, Any]) -> bool:
    return account.get("role") == ROLE_ADMIN


def _member_groups(account: dict[str, Any]) -> set[str]:
    return set(_groups().groups_of(account["username"]))


def _may_access(account: dict[str, Any], meta: dict[str, Any]) -> bool:
    return _is_admin(account) or meta.get("group_id") in _member_groups(account)


def _migrate_to_groups(app: FastAPI) -> None:
    """Sessions without a group go to the start group "Allgemein" (ADR-0010)."""
    store: SessionStore = app.state.sessions
    orphans = [m for m in store.list() if not m.get("group_id")]
    if not orphans:
        return
    group = app.state.groups.ensure_default()
    for meta in orphans:
        try:
            store.update(meta["id"], group_id=group["id"], keep_updated_at=True)
        except SessionNotFound:
            pass
    app.state.audit.record("sessions_migrated", actor="system", group=group["id"], sessions=len(orphans))
    logger.info(f"{len(orphans)} session(s) without a group moved to group '{group['name']}'")


_SESSION_PATH = re.compile(r"^/api/sessions/([0-9a-f]{32})(/.*)?$")
_GROUP_PATH = re.compile(r"^/api/groups/([^/]+)/")
_JOB_PATH = re.compile(r"^/api/jobs/([^/]+)")


def _access_guard(request: Request, account: dict[str, Any], signin: dict[str, Any]) -> Optional[tuple[int, str]]:
    """
    Called by the auth middleware for every signed-in request. Sessions (and their jobs)
    of other groups answer 404 as if they did not exist. Every access of an administrator
    to a session, job, settings or speaker profiles of a group he is not a member of is
    recorded, once per sign-in and session (or group).
    """
    path = request.url.path
    match = _GROUP_PATH.match(path)
    if match:  # settings and speaker profiles of a group: members (and administrators)
        group = _groups().get(match.group(1))
        if group is None or not (_is_admin(account) or account["username"] in group.get("members", [])):
            return 404, "Gruppe nicht gefunden"
        if account["username"] not in group.get("members", []):
            _record_admin_access(request, signin, ("group", group["id"]), "admin_group_access",
                                 group=group["id"], group_name=group["name"])
        return None
    session_id = None
    match = _SESSION_PATH.match(path)
    if match:
        session_id = match.group(1)
    else:
        match = _JOB_PATH.match(path)
        if match:
            job = app.state.jobs.get(match.group(1))
            session_id = job.session_id if job else None
    if session_id is None:
        return None
    try:
        meta = app.state.sessions.get(session_id)
    except SessionNotFound:
        return None  # the endpoint answers 404 itself
    if not _may_access(account, meta):
        return 404, "Sitzung nicht gefunden"
    if _is_admin(account) and meta.get("group_id") not in _member_groups(account):
        group = _groups().get(meta.get("group_id"))
        _record_admin_access(request, signin, ("session", session_id), "admin_session_access",
                             session=session_id, title=meta.get("title") or meta.get("audio_filename"),
                             group=meta.get("group_id"), group_name=group["name"] if group else None)
    return None


def _record_admin_access(request: Request, signin: dict[str, Any], key: tuple[str, str], event: str,
                         **details: Any) -> None:
    """Audit an administrator's access to a foreign group once per sign-in; `path` is the first request."""
    seen = (signin["id"], *key)
    if seen in app.state.admin_views:
        return
    app.state.admin_views.add(seen)
    audit(request, event, method=request.method, path=request.url.path, **details)


def _target_group(request: Request, group_id: Optional[str]) -> str:
    """Group for a new session: the chosen one, or the only one the person may use."""
    account = request.state.account
    allowed = [g["id"] for g in _groups().list()] if _is_admin(account) else sorted(_member_groups(account))
    if group_id:
        if group_id not in allowed:
            raise HTTPException(status_code=403, detail="Für diese Gruppe dürfen Sie keine Sitzungen anlegen")
        return group_id
    if len(allowed) == 1:
        return allowed[0]
    if not allowed:
        raise HTTPException(status_code=403, detail="Sie sind noch keiner Gruppe zugeordnet. "
                                                    "Bitte wenden Sie sich an einen Administrator.")
    raise HTTPException(status_code=422, detail="Bitte eine Gruppe wählen")


def _group_view(group: dict[str, Any], account: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    view = {"id": group["id"], "name": group["name"], "retention_days": effective_retention_days(group)}
    if account is not None:
        view["member"] = account["username"] in group.get("members", [])
    return view


# ----- Helpers -----


def _store() -> SessionStore:
    return app.state.sessions


def _jobs() -> JobManager:
    return app.state.jobs


def _session_or_404(session_id: str) -> dict[str, Any]:
    try:
        return _store().get(session_id)
    except SessionNotFound:
        raise HTTPException(status_code=404, detail="Sitzung nicht gefunden")


def _job_view(job) -> Optional[dict[str, Any]]:
    if job is None:
        return None
    view = job.public()
    view["queue_position"] = _jobs().queue_position(job)
    return view


def _session_view(meta: dict[str, Any]) -> dict[str, Any]:
    jobs = _jobs()
    transcription = jobs.get(meta["transcription_job_id"]) if meta.get("transcription_job_id") else None
    active = [j for j in jobs.list(meta["id"]) if j.status in ACTIVE_STATES]
    # A job stores its results before it reports "completed": metadata read after the job
    # states is at least as new as they are (no "completed" with the counts of before).
    try:
        meta = _store().get(meta["id"])
    except SessionNotFound:
        pass
    group = _groups().get(meta.get("group_id"))
    return {
        **{k: v for k, v in meta.items() if k not in ("audio_file", "invitation_file")},
        "has_invitation": bool(meta.get("invitation_file")),
        "audio_url": f"/api/sessions/{meta['id']}/audio",
        "transcription": _job_view(transcription),
        "active_jobs": [_job_view(j) for j in active],
        "lock": app.state.locks.status(meta["id"]),
        "group_name": group["name"] if group else None,
        "retention_days": effective_retention_days(group),
    }


def _validate_audio(upload: UploadFile) -> None:
    allowed_types = ["audio/mpeg", "audio/wav", "audio/x-wav", "audio/mp4", "audio/x-m4a", "audio/mp3",
                     "audio/webm", "audio/ogg", "audio/opus", "audio/x-ms-wma"]
    if upload.content_type not in allowed_types and not (upload.filename or "").lower().endswith(AUDIO_EXTENSIONS):
        raise HTTPException(status_code=400, detail="Ungültiger Dateityp. Erlaubt: MP3, WAV, M4A, WebM, OGG, Opus, WMA")


def _session_options(group_id: str, protocol_type_id: Optional[str], single_speaker: bool,
                     speaker_name: Optional[str], has_invitation: bool) -> dict[str, Any]:
    """Choices made when a session starts (requirement 30). Without an invitation it is a dictation."""
    known = {t["id"] for t in _types(group_id).list()}
    return {
        "protocol_type_id": protocol_type_id if protocol_type_id in known else None,
        "single_speaker": bool(single_speaker),
        "speaker_name": (speaker_name or "").strip()[:80] or None,
        "dictation": not has_invitation,
    }


def _start_transcription(meta: dict[str, Any]) -> dict[str, Any]:
    single = bool((meta.get("options") or {}).get("single_speaker"))
    job = _jobs().submit(meta["id"], "transcribe", {"diarize": not single})
    return _store().update(meta["id"], transcription_job_id=job.id)


def _validate_pdf(upload: UploadFile) -> None:
    if upload.content_type != "application/pdf" and not (upload.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Nur PDF-Dateien sind erlaubt")


def _require_models() -> None:
    if not getattr(app.state, "models_loaded", False):
        raise HTTPException(status_code=503, detail="Server startet noch - Modelle werden geladen. Bitte warten.")


def _require_write(session_id: str, request: Request) -> None:
    """423 if another browser tab holds the session lock (ADR-0006)."""
    try:
        app.state.locks.check_write(session_id, request.headers.get("x-client-id"))
    except SessionLocked as e:
        raise HTTPException(
            status_code=423,
            detail={"message": "Die Sitzung wird gerade an einem anderen Gerät bearbeitet", "holder": e.holder},
        )


def _create_session(audio: UploadFile, invitation: Optional[UploadFile], options: dict[str, Any],
                    title: Optional[str] = None, group_id: Optional[str] = None) -> dict[str, Any]:
    _require_models()
    _validate_audio(audio)
    if invitation is not None:
        _validate_pdf(invitation)
    try:
        meta = _store().create(audio.file, audio.filename or "aufnahme.mp3", options, title=title, group_id=group_id)
    except RecordingError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _start_new_session(meta, invitation)


def _start_new_session(meta: dict[str, Any], invitation: Optional[UploadFile]) -> dict[str, Any]:
    """Invitation, transcription and agenda extraction of a session that was just created."""
    store = _store()
    if invitation is not None:
        meta = store.save_invitation(meta["id"], invitation.file, invitation.filename or "einladung.pdf")
    meta = _start_transcription(meta)
    if invitation is not None:
        # the agenda is read in parallel to the transcription (llm queue)
        extraction = _jobs().submit(meta["id"], "extract_agenda")
        meta = store.update(meta["id"], extraction_job_id=extraction.id)
    logger.info(f"Created session {meta['id']} ({meta['audio_filename']}, {meta['audio_bytes']} bytes)")
    return meta


# ----- Models -----


class AgendaItem(BaseModel):
    number: str
    title: str


class ExtractTOPsResponse(BaseModel):
    items: List[AgendaItem]
    committee: Optional[str] = None
    date: Optional[str] = None


class SummaryLine(BaseModel):
    speaker: str
    text: str


class GenerateSummaryRequest(BaseModel):
    mode: str = "top"  # "top" | "generic"
    protocol_type_id: Optional[str] = None  # requirement 24; default type if missing
    top_number: Optional[str] = None
    top_title: str
    lines: List[SummaryLine]
    input_fingerprint: Optional[str] = None
    prompt_addition: Optional[str] = None  # requirement 41: hints for this TOP only


MAX_PROMPT_ADDITION = 2000


class EditSummaryRequest(BaseModel):
    text: str


class SpeakerProfileRequest(BaseModel):
    name: Optional[str] = None
    profile_id: Optional[str] = None


class RenameProfileRequest(BaseModel):
    name: str


class MergeProfileRequest(BaseModel):
    source_id: str


class LockRequest(BaseModel):
    client_id: str
    browser_id: str
    takeover: bool = False


class AgendaTop(BaseModel):
    id: str
    number: str = ""
    title: str


class AutoAssignRequest(BaseModel):
    tops: List[AgendaTop]
    mode: str = "fill"  # "fill" (only unassigned sentences) | "replace"


class AppliedRequest(BaseModel):
    job_id: str


class StateUpdate(BaseModel):
    revision: int
    state: Any


class SettingsUpdate(BaseModel):
    prompt_top: Optional[str] = None
    prompt_generic: Optional[str] = None
    highlight_terms: Optional[List[str]] = None
    reset: Optional[List[str]] = None  # keys to restore to the shipped default


# ----- Basic endpoints -----


@app.get("/")
def root():
    return {"message": "Protokollierungsassistenz API", "version": app.version}


@app.get("/health")
def health_check():
    if not getattr(app.state, "models_loaded", False):
        raise HTTPException(status_code=503, detail="Models not loaded yet - server starting up")
    return {"status": "healthy", "models_loaded": True, "version": app.version}


# ----- Settings and protocol types per group (ADR-0010, requirement 24) -----


def _types(group_id: str) -> ProtocolTypes:
    return app.state.group_data.types(group_id)


def _session_group(session_id: str) -> str:
    return _session_or_404(session_id).get("group_id") or ""


def _settings_view(group_id: str) -> dict[str, Any]:
    store: SettingsStore = app.state.group_data.settings(group_id)
    types = _types(group_id)
    current = store.get()
    protocol_types = types.list()
    return {
        "group_id": group_id,
        "settings": current,
        "defaults": default_settings(),
        "customized": store.is_customized(),
        # requirement 24: protocol types (each with both prompts) and the default for new sessions
        "protocol_types": protocol_types,
        "default_type_id": types.default_id(),
        # compared with Summary.prompt_hash to flag "Prompt seit Erstellung geändert"
        "type_prompt_hashes": {
            t["id"]: {"top": prompt_hash(t["prompt_top"]), "generic": prompt_hash(t["prompt_generic"])}
            for t in protocol_types
        },
        "prompt_hashes": {"top": prompt_hash(current["prompt_top"]),
                          "generic": prompt_hash(current["prompt_generic"])},
        "llm_model": default_model(),
    }


@app.get("/api/groups/{group_id}/settings")
def get_settings(group_id: str):
    return _settings_view(group_id)


@app.put("/api/groups/{group_id}/settings")
def put_settings(group_id: str, update: SettingsUpdate):
    store: SettingsStore = app.state.group_data.settings(group_id)
    changes = {k: v for k, v in update.model_dump(exclude={"reset"}).items() if v is not None}
    try:
        if update.reset:
            store.reset(update.reset)
        if changes:
            store.update(changes)
    except SettingsError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return _settings_view(group_id)


class ProtocolTypeCreate(BaseModel):
    name: str
    description: str = ""
    copy_from: Optional[str] = None


class ProtocolTypeUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    prompt_top: Optional[str] = None
    prompt_generic: Optional[str] = None


class DefaultTypeRequest(BaseModel):
    id: str


def _types_call(group_id: str, fn):
    try:
        fn()
    except SettingsError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except KeyError:
        raise HTTPException(status_code=404, detail="Protokolltyp nicht gefunden")
    return _settings_view(group_id)


@app.post("/api/groups/{group_id}/protocol-types")
def create_protocol_type(group_id: str, body: ProtocolTypeCreate, http: Request):
    created: dict[str, Any] = {}
    view = _types_call(group_id, lambda: created.update(_types(group_id).create(body.name, body.description, body.copy_from)))
    audit(http, "protocol_type_created", group=group_id, protocol_type=created.get("id"), name=body.name)
    return {**view, "created_id": created.get("id")}


# declared before /{type_id} so "default" is not taken for a type id
@app.put("/api/groups/{group_id}/protocol-types/default")
def set_default_protocol_type(group_id: str, body: DefaultTypeRequest, http: Request):
    view = _types_call(group_id, lambda: _types(group_id).set_default(body.id))
    audit(http, "protocol_type_default", group=group_id, protocol_type=body.id)
    return view


@app.patch("/api/groups/{group_id}/protocol-types/{type_id}")
def update_protocol_type(group_id: str, type_id: str, body: ProtocolTypeUpdate, http: Request):
    changes = {k: v for k, v in body.model_dump().items() if v is not None}
    view = _types_call(group_id, lambda: _types(group_id).update(type_id, changes))
    audit(http, "protocol_type_changed", group=group_id, protocol_type=type_id, fields=sorted(changes))
    return view


@app.delete("/api/groups/{group_id}/protocol-types/{type_id}")
def delete_protocol_type(group_id: str, type_id: str, http: Request):
    view = _types_call(group_id, lambda: _types(group_id).delete(type_id))
    audit(http, "protocol_type_deleted", group=group_id, protocol_type=type_id)
    return view


@app.post("/api/groups/{group_id}/protocol-types/{type_id}/reset")
def reset_protocol_type(group_id: str, type_id: str, http: Request):
    """Shipped prompts again ("standard" and shipped types such as "diktat")."""
    view = _types_call(group_id, lambda: _types(group_id).reset(type_id))
    audit(http, "protocol_type_reset", group=group_id, protocol_type=type_id)
    return view


# ----- Sessions -----


@app.get("/api/sessions")
def list_sessions(request: Request, group: Optional[str] = None):
    """Sessions of the person's groups (administrators: all), optionally of one group."""
    account = request.state.account
    visible = [m for m in _store().list() if _may_access(account, m) and (not group or m.get("group_id") == group)]
    if _is_admin(account):
        _record_admin_listing(request, account, visible)
    return {"sessions": [_session_view(m) for m in visible],
            "groups": _visible_groups(account),
            "retention_days": default_retention_days()}


def _record_admin_listing(request: Request, account: dict[str, Any], visible: list[dict[str, Any]]) -> None:
    """
    An administrator's session list shows titles of foreign groups: recorded once per sign-in
    and group, in one entry for all groups seen for the first time.
    """
    member = _member_groups(account)
    counts: dict[str, int] = {}
    for m in visible:
        gid = m.get("group_id")
        if gid and gid not in member:
            counts[gid] = counts.get(gid, 0) + 1
    signin_id = request.state.signin["id"]
    new = [gid for gid in sorted(counts) if (signin_id, "list", gid) not in app.state.admin_views]
    if not new:
        return
    app.state.admin_views.update((signin_id, "list", gid) for gid in new)
    names = {g["id"]: g["name"] for g in _groups().list()}
    audit(request, "admin_session_list", groups=new, group_names=[names.get(gid, gid) for gid in new],
          sessions=sum(counts[gid] for gid in new))


def _visible_groups(account: dict[str, Any]) -> list[dict[str, Any]]:
    member = _member_groups(account)
    return [_group_view(g, account) for g in _groups().list() if _is_admin(account) or g["id"] in member]


@app.get("/api/groups")
def list_my_groups(request: Request):
    """Groups the person works in (administrators: all, with `member`)."""
    return {"groups": _visible_groups(request.state.account)}


@app.post("/api/sessions")
def create_session(
    http: Request,
    audio: UploadFile = File(...),
    invitation: Optional[UploadFile] = File(None),
    title: Optional[str] = Form(None),
    protocol_type_id: Optional[str] = Form(None),
    single_speaker: bool = Form(False),
    speaker_name: Optional[str] = Form(None),
    group_id: Optional[str] = Form(None),
):
    group = _target_group(http, group_id)
    options = _session_options(group, protocol_type_id, single_speaker, speaker_name, invitation is not None)
    meta = _create_session(audio, invitation, options, title=(title or "").strip() or None, group_id=group)
    audit(http, "session_created", session=meta["id"], title=meta.get("title") or meta.get("audio_filename"),
          group=group)
    return _session_view(meta)


@app.post("/api/sessions/folder")
def create_session_from_folder(
    http: Request,
    minutes: List[UploadFile] = File(...),
    folder_name: str = Form(...),
    invitation: Optional[UploadFile] = File(None),
    title: Optional[str] = Form(None),
    protocol_type_id: Optional[str] = Form(None),
    single_speaker: bool = Form(False),
    speaker_name: Optional[str] = Form(None),
    group_id: Optional[str] = Form(None),
):
    """A session folder of the recording software: WMA minutes joined into one MP3 (requirement 46)."""
    group = _target_group(http, group_id)
    _require_models()
    if invitation is not None:
        _validate_pdf(invitation)
    options = _session_options(group, protocol_type_id, single_speaker, speaker_name, invitation is not None)
    folder = (folder_name or "").strip()[:200] or "Sitzungsordner"
    work = Path(tempfile.mkdtemp(prefix="ordner-"))
    try:
        files = []
        for i, upload in enumerate(minutes):
            start = minute_start(upload.filename or "")
            if start is None:
                raise HTTPException(status_code=400, detail=f"Keine Minuten-Datei der Aufnahmesoftware: {upload.filename}")
            path = work / f"{i:04d}.wma"
            with open(path, "wb") as f:
                shutil.copyfileobj(upload.file, f, length=1024 * 1024)
            files.append((start, path))
        target = work / "audio.mp3"
        try:
            report = assemble_folder(group_minutes(files), target, folder)
        except FolderError as e:
            raise HTTPException(status_code=400, detail=str(e))
        with open(target, "rb") as f:
            meta = _store().create(f, f"{folder}.mp3", options, title=(title or "").strip() or folder, group_id=group)
        meta = _store().update(meta["id"], folder_import=report)
        meta = _start_new_session(meta, invitation)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    audit(http, "session_created", session=meta["id"], title=meta.get("title"), group=group,
          folder=folder, minutes=report["minutes"], blocks=len(report["blocks"]),
          silent_minutes=len(report["silent_minutes"]))
    return _session_view(meta)


# ----- Live recordings (requirement 30) -----


@app.post("/api/recordings")
def create_recording(
    http: Request,
    mime: str = Form("audio/webm"),
    title: Optional[str] = Form(None),
    invitation: Optional[UploadFile] = File(None),
    protocol_type_id: Optional[str] = Form(None),
    single_speaker: bool = Form(False),
    speaker_name: Optional[str] = Form(None),
    group_id: Optional[str] = Form(None),
):
    """A session recorded in the browser: chunks follow, /recording/finish starts the transcription."""
    group = _target_group(http, group_id)
    if invitation is not None:
        _validate_pdf(invitation)
    options = _session_options(group, protocol_type_id, single_speaker, speaker_name, invitation is not None)
    stamp = time.strftime("%d.%m.%Y %H:%M")
    meta = _store().create_recording((title or "").strip() or f"Aufnahme {stamp}", mime, options, group_id=group)
    if invitation is not None:
        meta = _store().save_invitation(meta["id"], invitation.file, invitation.filename or "einladung.pdf")
        # the agenda is read while recording
        extraction = _jobs().submit(meta["id"], "extract_agenda")
        meta = _store().update(meta["id"], extraction_job_id=extraction.id)
    logger.info(f"Recording session {meta['id']} started ({mime})")
    audit(http, "session_created", session=meta["id"], title=meta.get("title"), recording=True, group=group)
    return _session_view(meta)


def _recording_call(fn):
    try:
        return fn()
    except SessionNotFound:
        raise HTTPException(status_code=404, detail="Sitzung nicht gefunden")
    except ChunkGap as e:
        raise HTTPException(status_code=409, detail={"message": "Teil der Aufnahme fehlt", "expected": e.expected})
    except RecordingError as e:
        raise HTTPException(status_code=409, detail=str(e))


@app.post("/api/sessions/{session_id}/recording/chunks")
async def append_recording_chunk(session_id: str, part: int, seq: int, http: Request):
    _require_write(session_id, http)
    data = await http.body()
    rec = await run_in_threadpool(lambda: _recording_call(lambda: _store().append_chunk(session_id, part, seq, data)))
    entry = rec["parts"][part]
    return {"part": part, "next_seq": entry["next_seq"], "bytes": entry["bytes"]}


class RecordingPartRequest(BaseModel):
    mime: str = "audio/webm"


@app.post("/api/sessions/{session_id}/recording/parts")
def new_recording_part(session_id: str, body: RecordingPartRequest, http: Request):
    """Continue an interrupted recording: a new part with its own container header."""
    _session_or_404(session_id)
    _require_write(session_id, http)
    return {"part": _recording_call(lambda: _store().new_recording_part(session_id, body.mime))}


@app.post("/api/sessions/{session_id}/recording/finish")
def finish_recording(session_id: str, http: Request):
    _session_or_404(session_id)
    _require_write(session_id, http)
    _require_models()
    meta = _recording_call(lambda: _store().finish_recording(session_id))
    meta = _start_transcription(meta)
    logger.info(f"Recording session {session_id} finished: {meta['duration_seconds']}s, {meta['audio_bytes']} bytes")
    return _session_view(meta)


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str):
    return _session_view(_session_or_404(session_id))


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str, http: Request):
    _session_or_404(session_id)
    _require_write(session_id, http)
    meta = _store().get(session_id)
    _remove_session(session_id)
    audit(http, "session_deleted", session=session_id, title=meta.get("title") or meta.get("audio_filename"))
    return {"deleted": session_id}


def _remove_session(session_id: str) -> None:
    _jobs().cancel_session(session_id)
    _store().delete(session_id)
    _jobs().forget_session(session_id)
    app.state.locks.forget(session_id)


class MoveSessionRequest(BaseModel):
    group_id: str


@app.post("/api/sessions/{session_id}/group")
def move_session(session_id: str, body: MoveSessionRequest, http: Request):
    """Administrators move a session to another group (e.g. chosen wrongly when it was created)."""
    if not _is_admin(http.state.account):
        raise HTTPException(status_code=403, detail="Nur für Administratoren.")
    meta = _session_or_404(session_id)
    target = _groups().get(body.group_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Gruppe nicht gefunden")
    previous = meta.get("group_id")
    if previous != target["id"]:
        meta = _store().update(session_id, group_id=target["id"], keep_updated_at=True)
        audit(http, "session_moved", session=session_id, title=meta.get("title"),
              from_group=previous, to_group=target["id"], to_group_name=target["name"])
    return _session_view(meta)


# ----- Group administration (ADR-0010) -----


class GroupCreate(BaseModel):
    name: str
    retention_days: Optional[float] = None


class GroupUpdate(BaseModel):
    name: Optional[str] = None
    retention_days: Optional[float] = None
    standard_retention: bool = False  # back to SESSION_RETENTION_DAYS


class GroupMembers(BaseModel):
    usernames: List[str]


class GroupDelete(BaseModel):
    confirm_name: str


def _group_call(fn):
    try:
        return fn()
    except GroupNotFound as e:
        raise HTTPException(status_code=404, detail=e.message)
    except GroupError as e:
        raise HTTPException(status_code=422, detail=e.message)


def _admin_group_view(group: dict[str, Any], sessions: Optional[list[dict[str, Any]]] = None) -> dict[str, Any]:
    sessions = sessions if sessions is not None else _store().list()
    return {
        **_group_view(group),
        "retention_custom": group.get("retention_days"),
        "members": group.get("members", []),
        "session_count": sum(1 for m in sessions if m.get("group_id") == group["id"]),
        "created_at": group.get("created_at"),
    }


@app.get("/api/admin/groups")
def admin_list_groups():
    sessions = _store().list()
    return {"groups": [_admin_group_view(g, sessions) for g in _groups().list()],
            "retention_default": default_retention_days(), "retention_max": max_retention_days()}


@app.post("/api/admin/groups")
def admin_create_group(body: GroupCreate, http: Request):
    group = _group_call(lambda: _groups().create(body.name, body.retention_days))
    audit(http, "group_created", group=group["id"], name=group["name"], retention_days=group.get("retention_days"))
    return _admin_group_view(group)


def _expired_by(group_id: str, days: float, now: Optional[float] = None) -> list[dict[str, Any]]:
    now = now or time.time()
    return [m for m in _store().list()
            if m.get("group_id") == group_id and now - m.get("updated_at", now) > days * 86400]


@app.get("/api/admin/groups/{group_id}/retention-preview")
def admin_retention_preview(group_id: str, days: Optional[float] = None):
    """How many sessions a new retention period would delete at the next clean-up."""
    group = _groups().get(group_id)
    if group is None:
        raise HTTPException(status_code=404, detail="Gruppe nicht gefunden")
    effective = min(days if days is not None else default_retention_days(), max_retention_days())
    hit = _expired_by(group_id, effective)
    return {"days": effective, "would_delete": len(hit), "titles": [m.get("title") for m in hit][:20]}


@app.patch("/api/admin/groups/{group_id}")
def admin_update_group(group_id: str, body: GroupUpdate, http: Request):
    before = _groups().get(group_id)
    if before is None:
        raise HTTPException(status_code=404, detail="Gruppe nicht gefunden")
    group = before
    if body.name is not None and body.name != before["name"]:
        group = _group_call(lambda: _groups().rename(group_id, body.name))
        audit(http, "group_renamed", group=group_id, name=group["name"], previous=before["name"])
    if body.standard_retention or body.retention_days is not None:
        days = None if body.standard_retention else body.retention_days
        group = _group_call(lambda: _groups().set_retention(group_id, days))
        audit(http, "group_retention_changed", group=group_id, name=group["name"],
              retention_days=effective_retention_days(group), previous=effective_retention_days(before))
    return _admin_group_view(group)


@app.put("/api/admin/groups/{group_id}/members")
def admin_set_members(group_id: str, body: GroupMembers, http: Request):
    from auth import normalize_username

    names = sorted({normalize_username(u) for u in body.usernames if u.strip()})
    unknown = [u for u in names if app.state.accounts.get(u) is None]
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unbekannte Konten: {', '.join(unknown)}")
    added, removed = _group_call(lambda: _groups().set_members(group_id, names))
    group = _groups().get(group_id)
    for user in added:
        audit(http, "group_member_added", group=group_id, name=group["name"], account=user)
    for user in removed:
        audit(http, "group_member_removed", group=group_id, name=group["name"], account=user)
    return _admin_group_view(group)


@app.post("/api/admin/groups/{group_id}/delete")
def admin_delete_group(group_id: str, body: GroupDelete, http: Request):
    """Dissolve a group with everything in it; the name must be typed to confirm."""
    group = _groups().get(group_id)
    if group is None:
        raise HTTPException(status_code=404, detail="Gruppe nicht gefunden")
    if body.confirm_name.strip() != group["name"]:
        raise HTTPException(status_code=422, detail="Der eingegebene Name stimmt nicht mit dem der Gruppe überein")
    sessions = [m for m in _store().list() if m.get("group_id") == group_id]
    for meta in sessions:
        try:
            _remove_session(meta["id"])
        except SessionNotFound:
            pass
    _groups().delete(group_id)
    app.state.group_data.delete(group_id)  # protocol types, highlight terms, speaker profiles
    audit(http, "group_deleted", group=group_id, name=group["name"], sessions=len(sessions),
          members=group.get("members", []))
    return {"deleted": group_id, "sessions": len(sessions)}


@app.get("/api/sessions/{session_id}/transcript")
def get_transcript(session_id: str):
    _session_or_404(session_id)
    transcript = _store().read_transcript(session_id)
    if transcript is None:
        raise HTTPException(status_code=409, detail="Transkript noch nicht fertig")
    return transcript


@app.get("/api/sessions/{session_id}/audio")
def get_audio(session_id: str):
    meta = _session_or_404(session_id)
    if not meta.get("audio_file"):
        raise HTTPException(status_code=404, detail="Die Aufnahme läuft noch")
    path = _store().audio_path(session_id)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Audio nicht mehr verfügbar")
    # FileResponse streams from disk and answers Range requests (seeking).
    return FileResponse(path)


@app.get("/api/sessions/{session_id}/invitation")
def get_invitation(session_id: str):
    meta = _session_or_404(session_id)
    path = _store().invitation_path(session_id)
    if path is None or not path.exists():
        raise HTTPException(status_code=404, detail="Keine Einladung vorhanden")
    return FileResponse(path, media_type="application/pdf", filename=meta.get("invitation_filename") or "einladung.pdf")


@app.put("/api/sessions/{session_id}/invitation")
def put_invitation(session_id: str, http: Request, invitation: UploadFile = File(...)):
    _session_or_404(session_id)
    _require_write(session_id, http)
    _validate_pdf(invitation)
    meta = _store().save_invitation(session_id, invitation.file, invitation.filename or "einladung.pdf")
    return _session_view(meta)


@app.get("/api/sessions/{session_id}/state")
def get_state(session_id: str):
    _session_or_404(session_id)
    return _store().read_state(session_id)


@app.put("/api/sessions/{session_id}/state")
async def put_state(session_id: str, request: Request):
    _require_write(session_id, request)
    body = await request.body()
    if len(body) > MAX_STATE_BYTES:
        raise HTTPException(status_code=413, detail="Arbeitsstand zu groß")
    try:
        update = StateUpdate.model_validate_json(body)
    except Exception:
        raise HTTPException(status_code=422, detail="Ungültiger Arbeitsstand")

    def write():
        return _store().write_state(session_id, update.state, update.revision)

    try:
        revision = await asyncio.to_thread(write)
    except SessionNotFound:
        raise HTTPException(status_code=404, detail="Sitzung nicht gefunden")
    except StateConflict as e:
        raise HTTPException(
            status_code=409,
            detail={"message": "Der Arbeitsstand wurde inzwischen an anderer Stelle geändert",
                    "current_revision": e.current_revision},
        )
    return {"revision": revision}


@app.get("/api/sessions/{session_id}/jobs")
def list_session_jobs(session_id: str):
    _session_or_404(session_id)
    return {"jobs": [_job_view(j) for j in _jobs().list(session_id)]}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = _jobs().get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job nicht gefunden")
    return _job_view(job)


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    job = _jobs().cancel(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job nicht gefunden")
    return _job_view(job)


@app.get("/api/sessions/{session_id}/events")
async def session_events(session_id: str, request: Request, close_when_idle: bool = False):
    """
    Server-Sent Events for all jobs of a session.

    event "job":  full job snapshot whenever it changes (status, progress, result)
    event "text": {"job_id", "delta"} streamed text of a running job; a client that
                  connects mid-stream first receives the full text so far.
    event "ping": heartbeat right after connecting and every SSE_KEEPALIVE_SECONDS, so
                  the browser can tell a working stream from one held back on the way
                  (buffering proxies / virus scanners) and fall back to polling.

    close_when_idle=true ends the stream once no job of the session is queued/running.
    event "signed_out": the sign-in ended (signed out elsewhere, account locked); the stream stops.
    """
    _session_or_404(session_id)
    jobs = _jobs()
    token = request.cookies.get(COOKIE_NAME)

    async def stream():
        versions: dict[str, int] = {}
        text_sent: dict[str, int] = {}
        last_send = last_auth_check = time.time()
        yield "retry: 2000\n\nevent: ping\ndata: {}\n\n"
        while True:
            if await request.is_disconnected():
                return
            for job in jobs.list(session_id):
                if versions.get(job.id) != job.version:
                    versions[job.id] = job.version
                    yield f"event: job\ndata: {json.dumps(_job_view(job), ensure_ascii=False)}\n\n"
                    last_send = time.time()
                    text = job.text
                    offset = text_sent.get(job.id, 0)
                    if len(text) < offset:  # restarted job: text was reset
                        offset = 0
                        yield f"event: text_reset\ndata: {json.dumps({'job_id': job.id})}\n\n"
                    if len(text) > offset:
                        payload = {"job_id": job.id, "delta": text[offset:]}
                        yield f"event: text\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                        text_sent[job.id] = len(text)
            if not _store().exists(session_id):
                yield "event: deleted\ndata: {}\n\n"
                return
            if close_when_idle and not any(j.status in ACTIVE_STATES for j in jobs.list(session_id)):
                yield "event: idle\ndata: {}\n\n"
                return
            if time.time() - last_auth_check > SSE_AUTH_CHECK_SECONDS:
                # a revoked sign-in or a locked account stops the stream (ADR-0010)
                last_auth_check = time.time()
                signin, account = resolve_signin(app.state, token, touch=False)
                if signin is None:
                    yield "event: signed_out\ndata: {}\n\n"
                    return
                try:
                    allowed = _may_access(account, _store().get(session_id))
                except SessionNotFound:
                    allowed = True  # reported as "deleted" above
                if not allowed:  # removed from the group, or the session was moved
                    yield "event: deleted\ndata: {}\n\n"
                    return
            if time.time() - last_send > SSE_KEEPALIVE_SECONDS:
                yield "event: ping\ndata: {}\n\n"
                last_send = time.time()
            await asyncio.sleep(SSE_POLL_SECONDS)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        # no-transform: intermediaries must not compress (and thereby buffer) the stream
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


# ----- Session lock (requirement 18, ADR-0006) -----


def _client(request: Request, body: LockRequest) -> Client:
    account = request.state.account
    return Client(
        client_id=body.client_id,
        browser_id=body.browser_id,
        device=describe_device(request.headers.get("user-agent", "")),
        ip=request_client(request)[0],
        user=account.get("display_name") or account["username"],
        username=account["username"],
    )


@app.post("/api/sessions/{session_id}/lock")
def acquire_lock(session_id: str, body: LockRequest, request: Request):
    """Acquire / heartbeat / request takeover. See locks.LockManager.acquire."""
    _session_or_404(session_id)
    return app.state.locks.acquire(session_id, _client(request, body), takeover=body.takeover)


@app.post("/api/sessions/{session_id}/lock/release")
async def release_lock(session_id: str, request: Request):
    """Release (also used with navigator.sendBeacon, hence tolerant body parsing)."""
    try:
        data = json.loads(await request.body() or b"{}")
    except ValueError:
        data = {}
    client_id = data.get("client_id") or request.query_params.get("client_id")
    if client_id:
        app.state.locks.release(session_id, client_id)
    return {"released": bool(client_id)}


# ----- Automatic assignment (requirement 17) -----


@app.get("/api/sessions/{session_id}/agenda-extraction")
def get_agenda_extraction(session_id: str):
    _session_or_404(session_id)
    # null while nothing was extracted (yet): polling clients need no error
    return _store().read_extra(session_id, "agenda_extraction")


@app.get("/api/sessions/{session_id}/auto-assignment")
def get_auto_assignment(session_id: str):
    _session_or_404(session_id)
    # null while there is no result (yet)
    return _store().read_extra(session_id, "auto_assignment")


@app.post("/api/sessions/{session_id}/auto-assign")
def start_auto_assign(session_id: str, body: AutoAssignRequest, http: Request):
    _session_or_404(session_id)
    _require_write(session_id, http)
    if body.mode not in ("fill", "replace"):
        raise HTTPException(status_code=422, detail="mode muss 'fill' oder 'replace' sein")
    if not body.tops:
        raise HTTPException(status_code=400, detail="Keine TOPs vorhanden")
    if _store().read_transcript(session_id) is None:
        raise HTTPException(status_code=409, detail="Transkript noch nicht fertig")
    running = [j for j in _jobs().list(session_id) if j.kind == "auto_assign" and j.status in ACTIVE_STATES]
    for j in running:
        _jobs().cancel(j.id)
    job = _jobs().submit(session_id, "auto_assign", {
        "tops": [t.model_dump() for t in body.tops], "mode": body.mode, "trigger": "manual",
    })
    return _job_view(job)


@app.post("/api/sessions/{session_id}/auto-assignment/applied")
def mark_auto_assignment_applied(session_id: str, body: AppliedRequest, http: Request):
    _session_or_404(session_id)
    _require_write(session_id, http)
    data = _store().read_extra(session_id, "auto_assignment")
    if not data or data.get("job_id") != body.job_id:
        raise HTTPException(status_code=409, detail="Die automatische Zuordnung wurde inzwischen ersetzt")
    data["applied_at"] = time.time()
    _store().write_extra(session_id, "auto_assignment", data)
    return {"applied_at": data["applied_at"]}


# ----- Summaries -----


def _summaries() -> SummaryStore:
    return app.state.summaries


def _summary_view(session_id: str, top_id: str, entry: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if entry is None:
        return None
    view = dict(entry)
    job = _jobs().get(entry["job_id"]) if entry.get("job_id") else None
    view["job"] = _job_view(job) if job and entry.get("status") == "generating" else None
    if view["job"] is not None:
        view["live_text"] = job.text
    return view


@app.get("/api/sessions/{session_id}/summaries")
def list_summaries(session_id: str):
    _session_or_404(session_id)
    data = _summaries().all(session_id)
    return {"summaries": {top_id: _summary_view(session_id, top_id, e) for top_id, e in data.items()}}


@app.post("/api/sessions/{session_id}/summaries/{top_id}/generate")
def generate_top_summary(session_id: str, top_id: str, request: GenerateSummaryRequest, http: Request):
    """
    Queue a (re)generation. The prompt is read from the settings NOW, so a prompt
    changed just before the click is what the job uses. The previous text is kept as
    `previous`; a running generation of the same TOP is cancelled.
    """
    _session_or_404(session_id)
    _require_write(session_id, http)
    if request.mode not in ("top", "generic"):
        raise HTTPException(status_code=422, detail="mode muss 'top' oder 'generic' sein")
    if not request.lines:
        raise HTTPException(status_code=400, detail="Diesem TOP sind keine Sätze zugeordnet")
    addition = (request.prompt_addition or "").strip() or None
    if addition and len(addition) > MAX_PROMPT_ADDITION:
        raise HTTPException(status_code=422,
                            detail=f"Die Prompt-Ergänzung darf höchstens {MAX_PROMPT_ADDITION} Zeichen lang sein")
    protocol_type = _types(_session_group(session_id)).get(request.protocol_type_id)
    system_prompt = protocol_type["prompt_top" if request.mode == "top" else "prompt_generic"]

    current = _summaries().get(session_id, top_id)
    if current and current.get("status") == "generating" and current.get("job_id"):
        _jobs().cancel(current["job_id"])

    job = _jobs().submit(session_id, "summarize", {
        "top_id": top_id,
        "top_number": request.top_number,
        "top_title": request.top_title,
        "lines": [l.model_dump() for l in request.lines],
        "system_prompt": system_prompt,
        "prompt_addition": addition,
    })
    entry = _summaries().start_generation(session_id, top_id, job.id, {
        "mode": request.mode,
        "prompt_hash": prompt_hash(system_prompt),
        "prompt_addition": addition,
        "protocol_type_id": protocol_type["id"],
        "protocol_type_name": protocol_type["name"],
        "input_fingerprint": request.input_fingerprint,
        "top_number": request.top_number,
        "top_title": request.top_title,
        "model": default_model(),
    })
    return _summary_view(session_id, top_id, entry)


@app.put("/api/sessions/{session_id}/summaries/{top_id}")
def edit_summary(session_id: str, top_id: str, request: EditSummaryRequest, http: Request):
    _session_or_404(session_id)
    _require_write(session_id, http)
    try:
        entry = _summaries().edit(session_id, top_id, request.text)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return _summary_view(session_id, top_id, entry)


@app.post("/api/sessions/{session_id}/summaries/{top_id}/restore")
def restore_summary(session_id: str, top_id: str, http: Request):
    _session_or_404(session_id)
    _require_write(session_id, http)
    current = _summaries().get(session_id, top_id)
    if current and current.get("status") == "generating" and current.get("job_id"):
        _jobs().cancel(current["job_id"])
    try:
        entry = _summaries().restore_previous(session_id, top_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Keine vorherige Version vorhanden")
    return _summary_view(session_id, top_id, entry)


@app.post("/api/sessions/{session_id}/summaries/{top_id}/cancel")
def cancel_summary(session_id: str, top_id: str, http: Request):
    _session_or_404(session_id)
    _require_write(session_id, http)
    current = _summaries().get(session_id, top_id)
    if not current or current.get("status") != "generating":
        raise HTTPException(status_code=409, detail="Keine laufende Erzeugung")
    _jobs().cancel(current["job_id"])
    return {"cancelled": current["job_id"]}


# ----- Exports -----


def _export_inputs(session_id: str) -> tuple[dict[str, Any], dict[str, Any], list[dict]]:
    meta = _session_or_404(session_id)
    state = _store().read_state(session_id).get("state") or {}
    sentences = _store().effective_sentences(session_id)
    return meta, state, sentences


def _content_disposition(filename: str) -> dict[str, str]:
    from urllib.parse import quote

    return {"Content-Disposition": f"attachment; filename=\"{exports.safe_filename(Path(filename).stem)}"
                                   f"{Path(filename).suffix}\"; filename*=UTF-8''{quote(filename)}"}


def _cut_top(session_id: str, meta: dict, state: dict, sentences: list[dict], top: dict, target: Path) -> bool:
    blocks = exports.blocks_for_top(sentences, state.get("assignments") or {}, top["id"])
    if not blocks:
        return False
    padded = exports.pad_and_merge(blocks, meta.get("duration_seconds"))
    exports.cut_audio(_store().audio_path(session_id), padded, target)
    return True


@app.get("/api/sessions/{session_id}/export/audio/{top_id}")
def export_top_audio(session_id: str, top_id: str):
    meta, state, sentences = _export_inputs(session_id)
    top = next((t for t in state.get("tops") or [] if t.get("id") == top_id), None)
    if top is None:
        raise HTTPException(status_code=404, detail="TOP nicht gefunden")
    tmp = Path(tempfile.mkdtemp(prefix="pa-audio-"))
    target = tmp / exports.top_audio_filename(top)
    try:
        if not _cut_top(session_id, meta, state, sentences, top, target):
            raise HTTPException(status_code=409, detail="Diesem TOP sind keine Sätze zugeordnet")
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return FileResponse(target, media_type="audio/mpeg", headers=_content_disposition(target.name),
                        background=BackgroundTask(shutil.rmtree, tmp, ignore_errors=True))


@app.get("/api/sessions/{session_id}/export/audio.zip")
def export_all_audio(session_id: str):
    import zipfile

    meta, state, sentences = _export_inputs(session_id)
    from concurrent.futures import ThreadPoolExecutor

    tmp = Path(tempfile.mkdtemp(prefix="pa-audio-"))
    try:
        tops = state.get("tops") or []
        targets = [tmp / exports.top_audio_filename(top) for top in tops]
        # one ffmpeg per TOP, a few in parallel (each is single-threaded MP3 encoding)
        with ThreadPoolExecutor(max_workers=max(1, min(6, (os.cpu_count() or 2) // 2))) as pool:
            cut = list(pool.map(lambda tt: _cut_top(session_id, meta, state, sentences, *tt), zip(tops, targets)))
        files = [t for t, ok in zip(targets, cut) if ok]
        if not files:
            raise HTTPException(status_code=409, detail="Keinem TOP sind Sätze zugeordnet")
        zip_name = f"{exports.safe_filename(meta.get('title') or 'Sitzung')}_TOPs.zip"
        zip_path = tmp / zip_name
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
            for f in files:
                zf.write(f, arcname=f.name)
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return FileResponse(zip_path, media_type="application/zip", headers=_content_disposition(zip_name),
                        background=BackgroundTask(shutil.rmtree, tmp, ignore_errors=True))


@app.get("/api/sessions/{session_id}/export/protocol.{fmt}")
def export_protocol(session_id: str, fmt: str):
    meta, state, _ = _export_inputs(session_id)
    summaries = _summaries().all(session_id)
    title = meta.get("title") or "Sitzung"
    # requirement 24: the protocol type names the document ("Standard" stays "Niederschrift")
    ptype = _types(meta.get("group_id") or "").get(state.get("protocolTypeId"))
    doc_title = "Niederschrift" if ptype["id"] == STANDARD_TYPE_ID else ptype["name"]
    base = f"Protokoll_{exports.safe_filename((state.get('meta') or {}).get('committee') or title)}"
    if fmt == "md":
        body = exports.protocol_markdown(title, state, summaries, doc_title)
        return Response(body, media_type="text/markdown; charset=utf-8", headers=_content_disposition(base + ".md"))
    if fmt == "txt":
        body = exports.protocol_text(title, state, summaries, doc_title)
        return Response(body, media_type="text/plain; charset=utf-8", headers=_content_disposition(base + ".txt"))
    if fmt == "docx":
        tmp = Path(tempfile.mkdtemp(prefix="pa-docx-"))
        target = tmp / (base + ".docx")
        exports.protocol_docx(title, state, summaries, target, doc_title=doc_title,
                              protocol_type=ptype["name"], style=branding.export_settings())
        return FileResponse(
            target, headers=_content_disposition(target.name),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            background=BackgroundTask(shutil.rmtree, tmp, ignore_errors=True),
        )
    raise HTTPException(status_code=404, detail="Format nicht unterstützt (md, txt, docx)")


@app.get("/api/sessions/{session_id}/export/transcript.docx")
def export_transcript(session_id: str, timestamps: bool = True):
    """Corrected transcript as Word (requirement 37), in recording order with TOP headings."""
    meta, state, sentences = _export_inputs(session_id)
    title = meta.get("title") or "Sitzung"
    base = f"Transkript_{exports.safe_filename((state.get('meta') or {}).get('committee') or title)}"
    tmp = Path(tempfile.mkdtemp(prefix="pa-docx-"))
    target = tmp / (base + ".docx")
    style = {k: v for k, v in branding.export_settings().items() if k != "template_path"}
    exports.transcript_docx(title, state, sentences, target, timestamps=timestamps, style=style)
    return FileResponse(
        target, headers=_content_disposition(target.name),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        background=BackgroundTask(shutil.rmtree, tmp, ignore_errors=True),
    )


# ----- Speaker profiles -----


def _profiles(group_id: str) -> ProfileStore:
    """Speaker profiles of a group; they never leave it (ADR-0010)."""
    return app.state.group_data.profiles(group_id)


@app.get("/api/groups/{group_id}/speaker-profiles")
def list_speaker_profiles(group_id: str):
    return {"profiles": _profiles(group_id).list()}


@app.get("/api/sessions/{session_id}/speaker-profiles")
def list_session_speaker_profiles(session_id: str):
    """Profiles of the session's group (to add a speaker to an existing profile)."""
    return {"profiles": _profiles(_session_group(session_id)).list()}


@app.patch("/api/groups/{group_id}/speaker-profiles/{profile_id}")
def rename_speaker_profile(group_id: str, profile_id: str, request: RenameProfileRequest):
    try:
        return _profiles(group_id).rename(profile_id, request.name)
    except ProfileNotFound:
        raise HTTPException(status_code=404, detail="Profil nicht gefunden")
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.delete("/api/groups/{group_id}/speaker-profiles/{profile_id}")
def delete_speaker_profile(group_id: str, profile_id: str, http: Request):
    try:
        name = next((p["name"] for p in _profiles(group_id).list() if p["id"] == profile_id), None)
        _profiles(group_id).delete(profile_id)
    except ProfileNotFound:
        raise HTTPException(status_code=404, detail="Profil nicht gefunden")
    audit(http, "speaker_profile_deleted", group=group_id, profile=profile_id, name=name)
    return {"deleted": profile_id}


@app.post("/api/groups/{group_id}/speaker-profiles/{profile_id}/merge")
def merge_speaker_profiles(group_id: str, profile_id: str, request: MergeProfileRequest, http: Request):
    try:
        merged = _profiles(group_id).merge(profile_id, request.source_id)
    except ProfileNotFound:
        raise HTTPException(status_code=404, detail="Profil nicht gefunden")
    audit(http, "speaker_profile_merged", group=group_id, profile=profile_id, source=request.source_id)
    return merged


@app.get("/api/sessions/{session_id}/speakers")
def session_speakers(session_id: str):
    """
    Per speaker of the corrected transcript: linked profile (already stored), best profile
    match, and whether the voice fingerprint is being recomputed after corrections.
    """
    profiles_store = _profiles(_session_group(session_id))  # only the profiles of the session's group
    fingerprints = _fingerprints(_store(), session_id)
    embeddings = {s: v["embedding"] for s, v in fingerprints.items() if v["embedding"] is not None}
    links = profiles_store.linked_profiles(session_id)
    matches = profiles_store.match(embeddings, session_id=session_id)
    profiles = {p["id"]: p for p in profiles_store.list()}
    return {"speakers": {
        speaker: {
            "has_embedding": v["embedding"] is not None,
            "pending": v["pending"],
            "linked_profile": profiles.get(links.get(speaker)) if speaker in links else None,
            "match": matches.get(speaker),
        }
        for speaker, v in fingerprints.items()
    }}


@app.post("/api/sessions/{session_id}/speaker-embeddings")
def recompute_speaker_embeddings(session_id: str, http: Request):
    """Recompute the fingerprints of speakers changed by hand (gpu queue); job null if none is pending."""
    _session_or_404(session_id)
    _require_write(session_id, http)
    if not pending_speakers(_fingerprints(_store(), session_id)):
        return {"job": None}
    for job in _jobs().list(session_id):
        if job.kind == "speaker_embeddings" and job.status == "queued":
            return {"job": _job_view(job)}  # it reads the state when it starts
    return {"job": _job_view(_jobs().submit(session_id, "speaker_embeddings"))}


@app.post("/api/sessions/{session_id}/speakers/{speaker}/profile")
def save_speaker_profile(session_id: str, speaker: str, request: SpeakerProfileRequest, http: Request):
    """Create a profile from this session speaker (name) or add it to an existing one (profile_id)."""
    _session_or_404(session_id)
    _require_write(session_id, http)
    fingerprint = _fingerprints(_store(), session_id).get(speaker)
    if fingerprint and fingerprint["pending"]:
        raise HTTPException(status_code=409, detail="Der Stimm-Fingerabdruck wird nach der Bearbeitung noch berechnet")
    embedding = fingerprint["embedding"] if fingerprint else None
    if embedding is None:
        raise HTTPException(status_code=404, detail="Für diesen Sprecher gibt es keinen Stimm-Fingerabdruck")
    try:
        group_id = _session_group(session_id)
        profile = _profiles(group_id).add_sample(embedding, session_id, speaker, name=request.name,
                                                 profile_id=request.profile_id)
        if not request.profile_id:
            audit(http, "speaker_profile_created", group=group_id, profile=profile["id"], name=profile.get("name"),
                  session=session_id)
        return profile
    except ProfileNotFound:
        raise HTTPException(status_code=404, detail="Profil nicht gefunden")
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.delete("/api/sessions/{session_id}/speakers/{speaker}/profile")
def unlink_speaker_profile(session_id: str, speaker: str, http: Request):
    _session_or_404(session_id)
    _require_write(session_id, http)
    _profiles(_session_group(session_id)).remove_session_sample(session_id, speaker)
    return {"unlinked": speaker}


# ----- Agenda extraction (blocking LLM call runs in the threadpool, not on the event loop) -----


@app.post("/api/extract-tops", response_model=ExtractTOPsResponse)
def extract_tops_endpoint(pdf: UploadFile = File(...)):
    """Extract TOPs from an uploaded invitation PDF with the curated extraction prompt."""
    _validate_pdf(pdf)

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "einladung.pdf"
        with open(path, "wb") as f:
            shutil.copyfileobj(pdf.file, f, length=1024 * 1024)
        result = _extract(path)
    logger.info(f"Extracted {len(result.items)} TOPs from {pdf.filename}")
    return result


def _extract(path: Path, model: Optional[str] = None, prompt: Optional[str] = None) -> ExtractTOPsResponse:
    try:
        result = extract_tops_from_pdf(str(path), model=model, system_prompt=prompt)
    except Exception as e:  # noqa: BLE001
        logger.error(f"TOP extraction failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Fehler bei der TOP-Extraktion: {e}")
    return ExtractTOPsResponse(
        items=[AgendaItem(**t) for t in result["tops"]],
        committee=result.get("committee"),
        date=result.get("date"),
    )


@app.post("/api/sessions/{session_id}/extract-tops", response_model=ExtractTOPsResponse)
def extract_session_tops(session_id: str):
    """Extract the agenda from the invitation stored with the session."""
    _session_or_404(session_id)
    path = _store().invitation_path(session_id)
    if path is None or not path.exists():
        raise HTTPException(status_code=404, detail="Keine Einladung vorhanden")
    return _extract(path)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8010)
