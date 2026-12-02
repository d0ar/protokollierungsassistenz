"""
FastAPI backend for the Protokollierungsassistenz.

Sessions, jobs and settings are persisted under DATA_DIR (ADR-0002, ADR-0005).
Transcription runs as a persistent job on the "gpu" queue; the browser follows
progress via Server-Sent Events.
"""

import asyncio
import json
import logging
import os
import shutil
import tempfile
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from starlette.background import BackgroundTask
from pydantic import BaseModel

import exports
from extract_tops import extract_tops_from_pdf
from llm_client import default_model
from jobs import ACTIVE_STATES, JobContext, JobManager
from llm_config import DEFAULT_CONFIG_ID, GENERIC_PROMPT_FILE, get_config, list_configs, load_prompt
from sessions import (
    AUDIO_EXTENSIONS,
    MAX_STATE_BYTES,
    SessionNotFound,
    SessionStore,
    StateConflict,
)
from settings_store import SettingsError, SettingsStore, default_settings
from speakers import ProfileNotFound, ProfileStore
from summaries import SummaryStore, prompt_hash
from storage import data_dir
from summarize import stream_summary, summarize_segment, top_label
from transcript import merge_paragraphs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

SESSION_RETENTION_DAYS = float(os.environ.get("SESSION_RETENTION_DAYS", "7"))
LLM_CONCURRENCY = int(os.environ.get("LLM_CONCURRENCY", "2"))
RETENTION_CHECK_SECONDS = 3600
SSE_POLL_SECONDS = 0.25
SSE_KEEPALIVE_SECONDS = 15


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
        result = transcribe_fn(str(audio_path), app.state.models, ctx.progress)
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
        return {"sentence_count": len(result.sentences), "speaker_count": len(speakers),
                "transcription_seconds": round(elapsed, 1)}

    return run_transcription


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
                on_text=on_text, on_thinking=on_thinking,
            )
            ctx.check_cancelled()
            if not result.summary:
                raise RuntimeError("Das Sprachmodell hat keinen Text geliefert"
                                   + (" (Token-Budget erschöpft)" if result.finish_reason == "length" else ""))
        except Exception as e:
            summaries.fail(session_id, top_id, job_id, "Abgebrochen" if ctx.is_cancelled() else str(e))
            raise
        truncated = result.finish_reason == "length"
        summaries.complete(
            session_id, top_id, job_id, result.summary,
            duration_seconds=round(result.duration_seconds, 1), truncated=truncated,
        )
        return {"chars": len(result.summary), "duration_seconds": round(result.duration_seconds, 1),
                "truncated": truncated}

    return run_summary


# ----- Lifespan -----


def _retention_loop(app: FastAPI, stop: threading.Event) -> None:
    max_age = SESSION_RETENTION_DAYS * 86400
    while True:
        try:
            for session_id in app.state.sessions.purge_expired(max_age):
                logger.info(f"Retention: deleted session {session_id}")
                app.state.jobs.forget_session(session_id)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Retention check failed: {e}")
        if stop.wait(RETENTION_CHECK_SECONDS):
            return


@asynccontextmanager
async def lifespan(app: FastAPI):
    root = data_dir()
    logger.info(f"Data directory: {root}")
    app.state.sessions = SessionStore(root)
    app.state.settings = SettingsStore(root)
    app.state.summaries = SummaryStore(app.state.sessions)
    app.state.profiles = ProfileStore(root)
    app.state.models = None
    app.state.models_loaded = False

    if os.environ.get("PA_SKIP_MODELS") == "1":
        logger.warning("PA_SKIP_MODELS=1: transcription models are not loaded")
        app.state.models_loaded = True
    else:
        try:
            from transcribe import load_models

            app.state.models = load_models()
            app.state.models_loaded = True
        except Exception as e:  # noqa: BLE001
            logger.error(f"Failed to load models: {e}", exc_info=True)

    jobs = JobManager(root, {"gpu": 1, "llm": LLM_CONCURRENCY})
    jobs.session_exists = app.state.sessions.exists
    jobs.register("transcribe", "gpu", make_transcription_handler(app))
    jobs.register("summarize", "llm", make_summary_handler(app))
    app.state.jobs = jobs
    jobs.start()

    stop = threading.Event()
    retention = threading.Thread(target=_retention_loop, args=(app, stop), daemon=True)
    retention.start()

    yield

    stop.set()
    if not jobs.stop(timeout=3):
        # A transcription is stuck in native code; finalizing the interpreter would
        # abort ("terminate called without an active exception") and the container
        # would be killed. The job is persisted as running and resumes on next start.
        logger.warning("Job still running at shutdown - exiting now, it will be re-queued on restart")
        logging.shutdown()
        os._exit(0)
    if app.state.models is not None:
        from transcribe import _cleanup_memory

        device = app.state.models.device
        app.state.models = None
        _cleanup_memory(device)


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

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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
    return {
        **{k: v for k, v in meta.items() if k not in ("audio_file", "invitation_file")},
        "has_invitation": bool(meta.get("invitation_file")),
        "audio_url": f"/api/sessions/{meta['id']}/audio",
        "transcription": _job_view(transcription),
        "active_jobs": [_job_view(j) for j in active],
    }


def _validate_audio(upload: UploadFile) -> None:
    allowed_types = ["audio/mpeg", "audio/wav", "audio/x-wav", "audio/mp4", "audio/x-m4a", "audio/mp3"]
    if upload.content_type not in allowed_types and not (upload.filename or "").lower().endswith(AUDIO_EXTENSIONS):
        raise HTTPException(status_code=400, detail="Ungültiger Dateityp. Erlaubt: MP3, WAV, M4A")


def _validate_pdf(upload: UploadFile) -> None:
    if upload.content_type != "application/pdf" and not (upload.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Nur PDF-Dateien sind erlaubt")


def _require_models() -> None:
    if not getattr(app.state, "models_loaded", False):
        raise HTTPException(status_code=503, detail="Server startet noch - Modelle werden geladen. Bitte warten.")


def _create_session(audio: UploadFile, invitation: Optional[UploadFile]) -> dict[str, Any]:
    _require_models()
    _validate_audio(audio)
    if invitation is not None:
        _validate_pdf(invitation)
    store = _store()
    meta = store.create(audio.file, audio.filename or "aufnahme.mp3")
    if invitation is not None:
        meta = store.save_invitation(meta["id"], invitation.file, invitation.filename or "einladung.pdf")
    job = _jobs().submit(meta["id"], "transcribe")
    meta = store.update(meta["id"], transcription_job_id=job.id)
    logger.info(f"Created session {meta['id']} ({meta['audio_filename']}, {meta['audio_bytes']} bytes)")
    return meta


# ----- Models -----


class TranscriptLine(BaseModel):
    speaker: str
    text: str
    start: float
    end: float


class TranscriptionJob(BaseModel):
    """Legacy shape for the pre-session frontend (removed with the frontend rewrite)."""

    job_id: str
    status: str
    progress: int
    message: str
    transcript: Optional[List[TranscriptLine]] = None
    audio_url: Optional[str] = None
    error: Optional[str] = None


class SummarizeRequest(BaseModel):
    top_title: str
    lines: List[TranscriptLine]
    top_index: Optional[int] = None
    config_id: Optional[str] = None
    model: Optional[str] = None
    system_prompt: Optional[str] = None


class SummarizeResponse(BaseModel):
    summary: str
    duration_seconds: float


class AgendaItem(BaseModel):
    number: str
    title: str


class ExtractTOPsResponse(BaseModel):
    tops: List[str]  # titles only (legacy frontend)
    items: List[AgendaItem]
    committee: Optional[str] = None
    date: Optional[str] = None


class SummaryLine(BaseModel):
    speaker: str
    text: str


class GenerateSummaryRequest(BaseModel):
    mode: str = "top"  # "top" | "generic"
    top_number: Optional[str] = None
    top_title: str
    lines: List[SummaryLine]
    input_fingerprint: Optional[str] = None


class EditSummaryRequest(BaseModel):
    text: str


class SpeakerProfileRequest(BaseModel):
    name: Optional[str] = None
    profile_id: Optional[str] = None


class RenameProfileRequest(BaseModel):
    name: str


class MergeProfileRequest(BaseModel):
    source_id: str


class LLMConfigPublic(BaseModel):
    id: str
    label: str
    model: str
    prompt_editable: bool
    system_prompt: str


class LLMConfigsResponse(BaseModel):
    configs: List[LLMConfigPublic]
    default_id: str
    generic_prompt: str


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


@app.get("/api/llm-configs", response_model=LLMConfigsResponse)
def get_llm_configs():
    return LLMConfigsResponse(
        configs=[
            LLMConfigPublic(
                id=cfg.id, label=cfg.label, model=cfg.model,
                prompt_editable=cfg.prompt_editable, system_prompt=cfg.system_prompt,
            )
            for cfg in list_configs()
        ],
        default_id=DEFAULT_CONFIG_ID,
        generic_prompt=load_prompt(GENERIC_PROMPT_FILE),
    )


# ----- Settings -----


def _settings_view() -> dict[str, Any]:
    store: SettingsStore = app.state.settings
    current = store.get()
    return {
        "settings": current,
        "defaults": default_settings(),
        "customized": store.is_customized(),
        # compared with Summary.prompt_hash to flag "Prompt seit Erstellung geändert"
        "prompt_hashes": {"top": prompt_hash(current["prompt_top"]),
                          "generic": prompt_hash(current["prompt_generic"])},
        "llm_model": default_model(),
    }


@app.get("/api/settings")
def get_settings():
    return _settings_view()


@app.put("/api/settings")
def put_settings(update: SettingsUpdate):
    store: SettingsStore = app.state.settings
    changes = {k: v for k, v in update.model_dump(exclude={"reset"}).items() if v is not None}
    try:
        if update.reset:
            store.reset(update.reset)
        if changes:
            store.update(changes)
    except SettingsError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return _settings_view()


# ----- Sessions -----


@app.get("/api/sessions")
def list_sessions():
    return {"sessions": [_session_view(m) for m in _store().list()],
            "retention_days": SESSION_RETENTION_DAYS}


@app.post("/api/sessions")
def create_session(audio: UploadFile = File(...), invitation: Optional[UploadFile] = File(None)):
    meta = _create_session(audio, invitation)
    return _session_view(meta)


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str):
    return _session_view(_session_or_404(session_id))


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str):
    _session_or_404(session_id)
    _jobs().cancel_session(session_id)
    _store().delete(session_id)
    _jobs().forget_session(session_id)
    return {"deleted": session_id}


@app.get("/api/sessions/{session_id}/transcript")
def get_transcript(session_id: str):
    _session_or_404(session_id)
    transcript = _store().read_transcript(session_id)
    if transcript is None:
        raise HTTPException(status_code=409, detail="Transkript noch nicht fertig")
    return transcript


@app.get("/api/sessions/{session_id}/audio")
def get_audio(session_id: str):
    _session_or_404(session_id)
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
def put_invitation(session_id: str, invitation: UploadFile = File(...)):
    _session_or_404(session_id)
    _validate_pdf(invitation)
    meta = _store().save_invitation(session_id, invitation.file, invitation.filename or "einladung.pdf")
    return _session_view(meta)


@app.get("/api/sessions/{session_id}/state")
def get_state(session_id: str):
    _session_or_404(session_id)
    return _store().read_state(session_id)


@app.put("/api/sessions/{session_id}/state")
async def put_state(session_id: str, request: Request):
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

    close_when_idle=true ends the stream once no job of the session is queued/running.
    """
    _session_or_404(session_id)
    jobs = _jobs()

    async def stream():
        versions: dict[str, int] = {}
        text_sent: dict[str, int] = {}
        last_send = time.time()
        yield "retry: 2000\n\n"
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
            if time.time() - last_send > SSE_KEEPALIVE_SECONDS:
                yield ": keepalive\n\n"
                last_send = time.time()
            await asyncio.sleep(SSE_POLL_SECONDS)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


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
def generate_top_summary(session_id: str, top_id: str, request: GenerateSummaryRequest):
    """
    Queue a (re)generation. The prompt is read from the settings NOW, so a prompt
    changed just before the click is what the job uses. The previous text is kept as
    `previous`; a running generation of the same TOP is cancelled.
    """
    _session_or_404(session_id)
    if request.mode not in ("top", "generic"):
        raise HTTPException(status_code=422, detail="mode muss 'top' oder 'generic' sein")
    if not request.lines:
        raise HTTPException(status_code=400, detail="Diesem TOP sind keine Sätze zugeordnet")
    settings = app.state.settings.get()
    system_prompt = settings["prompt_top" if request.mode == "top" else "prompt_generic"]

    current = _summaries().get(session_id, top_id)
    if current and current.get("status") == "generating" and current.get("job_id"):
        _jobs().cancel(current["job_id"])

    job = _jobs().submit(session_id, "summarize", {
        "top_id": top_id,
        "top_number": request.top_number,
        "top_title": request.top_title,
        "lines": [l.model_dump() for l in request.lines],
        "system_prompt": system_prompt,
    })
    entry = _summaries().start_generation(session_id, top_id, job.id, {
        "mode": request.mode,
        "prompt_hash": prompt_hash(system_prompt),
        "input_fingerprint": request.input_fingerprint,
        "top_number": request.top_number,
        "top_title": request.top_title,
        "model": default_model(),
    })
    return _summary_view(session_id, top_id, entry)


@app.put("/api/sessions/{session_id}/summaries/{top_id}")
def edit_summary(session_id: str, top_id: str, request: EditSummaryRequest):
    _session_or_404(session_id)
    try:
        entry = _summaries().edit(session_id, top_id, request.text)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return _summary_view(session_id, top_id, entry)


@app.post("/api/sessions/{session_id}/summaries/{top_id}/restore")
def restore_summary(session_id: str, top_id: str):
    _session_or_404(session_id)
    current = _summaries().get(session_id, top_id)
    if current and current.get("status") == "generating" and current.get("job_id"):
        _jobs().cancel(current["job_id"])
    try:
        entry = _summaries().restore_previous(session_id, top_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Keine vorherige Version vorhanden")
    return _summary_view(session_id, top_id, entry)


@app.post("/api/sessions/{session_id}/summaries/{top_id}/cancel")
def cancel_summary(session_id: str, top_id: str):
    _session_or_404(session_id)
    current = _summaries().get(session_id, top_id)
    if not current or current.get("status") != "generating":
        raise HTTPException(status_code=409, detail="Keine laufende Erzeugung")
    _jobs().cancel(current["job_id"])
    return {"cancelled": current["job_id"]}


# ----- Exports -----


def _export_inputs(session_id: str) -> tuple[dict[str, Any], dict[str, Any], list[dict]]:
    meta = _session_or_404(session_id)
    state = _store().read_state(session_id).get("state") or {}
    sentences = (_store().read_transcript(session_id) or {}).get("sentences", [])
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
    base = f"Protokoll_{exports.safe_filename((state.get('meta') or {}).get('committee') or title)}"
    if fmt == "md":
        body = exports.protocol_markdown(title, state, summaries)
        return Response(body, media_type="text/markdown; charset=utf-8", headers=_content_disposition(base + ".md"))
    if fmt == "txt":
        body = exports.protocol_text(title, state, summaries)
        return Response(body, media_type="text/plain; charset=utf-8", headers=_content_disposition(base + ".txt"))
    if fmt == "docx":
        tmp = Path(tempfile.mkdtemp(prefix="pa-docx-"))
        target = tmp / (base + ".docx")
        exports.protocol_docx(title, state, summaries, target)
        return FileResponse(
            target, headers=_content_disposition(target.name),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            background=BackgroundTask(shutil.rmtree, tmp, ignore_errors=True),
        )
    raise HTTPException(status_code=404, detail="Format nicht unterstützt (md, txt, docx)")


# ----- Speaker profiles -----


def _profiles() -> ProfileStore:
    return app.state.profiles


@app.get("/api/speaker-profiles")
def list_speaker_profiles():
    return {"profiles": _profiles().list()}


@app.patch("/api/speaker-profiles/{profile_id}")
def rename_speaker_profile(profile_id: str, request: RenameProfileRequest):
    try:
        return _profiles().rename(profile_id, request.name)
    except ProfileNotFound:
        raise HTTPException(status_code=404, detail="Profil nicht gefunden")
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.delete("/api/speaker-profiles/{profile_id}")
def delete_speaker_profile(profile_id: str):
    try:
        _profiles().delete(profile_id)
    except ProfileNotFound:
        raise HTTPException(status_code=404, detail="Profil nicht gefunden")
    return {"deleted": profile_id}


@app.post("/api/speaker-profiles/{profile_id}/merge")
def merge_speaker_profiles(profile_id: str, request: MergeProfileRequest):
    try:
        return _profiles().merge(profile_id, request.source_id)
    except ProfileNotFound:
        raise HTTPException(status_code=404, detail="Profil nicht gefunden")


@app.get("/api/sessions/{session_id}/speakers")
def session_speakers(session_id: str):
    """Per diarized speaker: linked profile (already stored) and best profile match."""
    _session_or_404(session_id)
    embeddings = _store().read_speaker_embeddings(session_id)
    links = _profiles().linked_profiles(session_id)
    matches = _profiles().match(embeddings, session_id=session_id)
    profiles = {p["id"]: p for p in _profiles().list()}
    return {"speakers": {
        speaker: {
            "has_embedding": True,
            "linked_profile": profiles.get(links.get(speaker)) if speaker in links else None,
            "match": matches.get(speaker),
        }
        for speaker in embeddings
    }}


@app.post("/api/sessions/{session_id}/speakers/{speaker}/profile")
def save_speaker_profile(session_id: str, speaker: str, request: SpeakerProfileRequest):
    """Create a profile from this session speaker (name) or add it to an existing one (profile_id)."""
    _session_or_404(session_id)
    embedding = _store().read_speaker_embeddings(session_id).get(speaker)
    if embedding is None:
        raise HTTPException(status_code=404, detail="Für diesen Sprecher gibt es keinen Stimm-Fingerabdruck")
    try:
        return _profiles().add_sample(embedding, session_id, speaker, name=request.name, profile_id=request.profile_id)
    except ProfileNotFound:
        raise HTTPException(status_code=404, detail="Profil nicht gefunden")
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.delete("/api/sessions/{session_id}/speakers/{speaker}/profile")
def unlink_speaker_profile(session_id: str, speaker: str):
    _session_or_404(session_id)
    _profiles().remove_session_sample(session_id, speaker)
    return {"unlinked": speaker}


# ----- Legacy endpoints for the pre-session frontend (removed in the frontend rewrite) -----


@app.post("/api/transcribe", response_model=TranscriptionJob)
def legacy_start_transcription(audio: UploadFile = File(...)):
    meta = _create_session(audio, None)
    return TranscriptionJob(job_id=meta["id"], status="pending", progress=0, message="Transkription gestartet")


@app.get("/api/transcribe/{session_id}", response_model=TranscriptionJob)
def legacy_transcription_status(session_id: str):
    meta = _session_or_404(session_id)
    job = _jobs().get(meta.get("transcription_job_id") or "")
    if job is None:
        raise HTTPException(status_code=404, detail="Job nicht gefunden")
    status = {"queued": "pending", "running": "processing"}.get(job.status, job.status)
    transcript = None
    if job.status == "completed":
        sentences = (_store().read_transcript(session_id) or {}).get("sentences", [])
        transcript = [TranscriptLine(**{k: p[k] for k in ("speaker", "text", "start", "end")})
                      for p in merge_paragraphs(sentences)]
    return TranscriptionJob(
        job_id=session_id, status=status, progress=job.progress, message=job.message,
        transcript=transcript, audio_url=f"/api/sessions/{session_id}/audio" if transcript else None,
        error=job.error,
    )


# ----- LLM endpoints (blocking calls run in the threadpool, not on the event loop) -----


@app.post("/api/summarize", response_model=SummarizeResponse)
def generate_summary(request: SummarizeRequest):
    if not request.lines:
        raise HTTPException(status_code=400, detail="Keine Zeilen zum Zusammenfassen")

    # "Name: utterance" lines, consecutive turns of one speaker merged, so relabelled
    # speakers (several diarized ids mapped to one name) still give a clean prompt.
    merged: list[list[str]] = []
    for line in request.lines:
        if merged and merged[-1][0] == line.speaker:
            merged[-1][1] += " " + line.text
        else:
            merged.append([line.speaker, line.text])
    text = "\n".join(f"{spk}: {txt}" if spk else txt for spk, txt in merged)

    try:
        cfg = get_config(request.config_id)
    except KeyError:
        raise HTTPException(status_code=400, detail="Unbekannte Modellkonfiguration")
    model = request.model if (request.config_id is None and request.model) else cfg.model
    system_prompt = request.system_prompt or cfg.system_prompt

    try:
        result = summarize_segment(
            request.top_title, text, model=model, system_prompt=system_prompt, top_index=request.top_index,
        )
        return SummarizeResponse(summary=result.summary, duration_seconds=result.duration_seconds)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Fehler bei der Zusammenfassung: {e}")


@app.post("/api/extract-tops", response_model=ExtractTOPsResponse)
def extract_tops_endpoint(
    pdf: UploadFile = File(...),
    config_id: Optional[str] = Form(None),
    model: Optional[str] = Form(None),
    system_prompt: Optional[str] = Form(None),
):
    """Extract TOPs from an invitation PDF with the curated extraction prompt."""
    _validate_pdf(pdf)
    try:
        cfg = get_config(config_id)
    except KeyError:
        raise HTTPException(status_code=400, detail="Unbekannte Modellkonfiguration")
    resolved_model = model if (config_id is None and model) else cfg.model
    resolved_prompt = system_prompt if (config_id is None and system_prompt) else None

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "einladung.pdf"
        with open(path, "wb") as f:
            shutil.copyfileobj(pdf.file, f, length=1024 * 1024)
        result = _extract(path, resolved_model, resolved_prompt)
    logger.info(f"Extracted {len(result.items)} TOPs from {pdf.filename}")
    return result


def _extract(path: Path, model: Optional[str] = None, prompt: Optional[str] = None) -> ExtractTOPsResponse:
    try:
        result = extract_tops_from_pdf(str(path), model=model, system_prompt=prompt)
    except Exception as e:  # noqa: BLE001
        logger.error(f"TOP extraction failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Fehler bei der TOP-Extraktion: {e}")
    return ExtractTOPsResponse(
        tops=[t["title"] for t in result["tops"]],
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
