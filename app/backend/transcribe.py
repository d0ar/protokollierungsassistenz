"""
Transcription module using WhisperX with speaker diarization.

Setup:
1. Install WhisperX: uv sync --extra whisperx
2. Set HuggingFace token: export HF_TOKEN=your_token

Configuration via environment variables:
- HF_TOKEN: HuggingFace token for pyannote diarization (required)
- WHISPER_MODEL: Whisper model size (default: large-v3-turbo)
- WHISPER_DEVICE: Device to use - cuda/cpu (default: auto-detect)
- WHISPER_BATCH_SIZE: Batch size for transcription (default: 16)
- WHISPER_LANGUAGE: Language code (default: de)
- WHISPER_IDLE_UNLOAD_SECONDS: free the models after this idle time (default: 300, 0 = keep), see model_holder.py

NOTE: For GPU support, you must set LD_LIBRARY_PATH before starting the server:
  export LD_LIBRARY_PATH=$(python -c "import nvidia.cudnn; print(nvidia.cudnn.__path__[0])")/lib:$LD_LIBRARY_PATH
See: https://github.com/m-bain/whisperX/issues/902
"""

import os
import gc

# PyTorch 2.6+ changed torch.load() to use weights_only=True by default for security.
# WhisperX uses pyannote-audio 3.x which stores OmegaConf configs in checkpoints.
# pyannote-audio 4.x has the fix, but WhisperX pins to <4.0.0.
# This env var is the official workaround until WhisperX updates its dependency.
# See: https://github.com/m-bain/whisperX/issues/1304
os.environ.setdefault("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD", "1")
import re
import logging
from dataclasses import dataclass
from typing import List, Dict, Callable, Optional, Any

import torch
from whisperx.diarize import DiarizationPipeline

# Configure logging with timestamps
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# WhisperX configuration
WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "large-v3-turbo")
WHISPER_DEVICE = os.environ.get("WHISPER_DEVICE", "auto")
WHISPER_BATCH_SIZE = int(os.environ.get("WHISPER_BATCH_SIZE", "16"))
WHISPER_LANGUAGE = os.environ.get("WHISPER_LANGUAGE", "de")


@dataclass
class TranscriptionModels:
    """Container for pre-loaded transcription models."""
    whisper_model: Any
    align_model: Any
    align_metadata: Any
    diarize_pipeline: Any
    device: str


def load_models() -> TranscriptionModels:
    """
    Load all models required for transcription.
    Call this once at server startup to cache models in memory.

    Returns:
        TranscriptionModels containing all loaded models
    """
    logger.info("=" * 60)
    logger.info("LOADING TRANSCRIPTION MODELS (this may take several minutes)")
    logger.info("=" * 60)

    try:
        import whisperx
        import torch
        logger.info("Successfully imported whisperx and torch")
    except ImportError:
        logger.error("WhisperX not installed")
        raise RuntimeError(
            "WhisperX nicht installiert. Installieren Sie mit: uv sync --extra whisperx"
        )

    # Determine device
    if WHISPER_DEVICE == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    else:
        device = WHISPER_DEVICE

    compute_type = "float16" if device == "cuda" else "int8"
    logger.info(f"Using device: {device}, compute_type: {compute_type}")

    # Load WhisperX model
    logger.info(f"[1/3] Loading WhisperX model: {WHISPER_MODEL}...")
    whisper_model = whisperx.load_model(
        WHISPER_MODEL,
        device,
        compute_type=compute_type,
        language=WHISPER_LANGUAGE,
    )
    logger.info(f"[1/3] WhisperX model loaded successfully")

    # Load alignment model
    logger.info(f"[2/3] Loading alignment model for language: {WHISPER_LANGUAGE}...")
    align_model, align_metadata = whisperx.load_align_model(
        language_code=WHISPER_LANGUAGE,
        device=device,
    )
    logger.info("[2/3] Alignment model loaded successfully")

    # Load diarization pipeline
    hf_token = os.environ.get("HF_TOKEN")
    models_precached = os.environ.get("MODELS_PRECACHED") == "1"

    # When models are pre-cached (Docker image with bundled models), HF_TOKEN is not required
    # PyAnnote will load from the local cache without authentication
    if not hf_token and not models_precached:
        logger.error("HF_TOKEN not set and models not pre-cached")
        raise RuntimeError(
            "HuggingFace Token nicht gesetzt und Modelle nicht vorinstalliert. "
            "Setzen Sie die HF_TOKEN Umgebungsvariable oder verwenden Sie das "
            "vorgefertigte Docker-Image mit vorinstallierten Modellen."
        )

    logger.info("[3/3] Loading diarization pipeline...")
    if models_precached:
        logger.info("Using pre-cached models (no HF_TOKEN required)")
    diarize_pipeline = DiarizationPipeline(
        use_auth_token=hf_token if hf_token else None,
        device=device,
    )
    logger.info("[3/3] Diarization pipeline loaded successfully")

    logger.info("=" * 60)
    logger.info("ALL MODELS LOADED SUCCESSFULLY - Server ready for requests")
    logger.info("=" * 60)

    return TranscriptionModels(
        whisper_model=whisper_model,
        align_model=align_model,
        align_metadata=align_metadata,
        diarize_pipeline=diarize_pipeline,
        device=device,
    )


def unload_models(models: Optional[TranscriptionModels]) -> None:
    """Frees the GPU and RAM held by the models (see model_holder.ModelHolder)."""
    if models is None:
        return
    device = models.device
    # CTranslate2 keeps its weights outside of torch; release them explicitly.
    try:
        models.whisper_model.model.model.unload_model()
    except Exception as e:  # noqa: BLE001
        logger.debug(f"CTranslate2 unload_model not available: {e}")
    models.whisper_model = None
    models.align_model = None
    models.align_metadata = None
    models.diarize_pipeline = None
    del models
    _cleanup_memory(device)
    # glibc keeps freed heap pages; hand them back to the system
    try:
        import ctypes

        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:  # noqa: BLE001
        pass


def _cleanup_memory(device: str) -> None:
    """Force memory cleanup after transcription to prevent OOM on subsequent runs."""
    gc.collect()
    try:
        if device == "cuda" and torch.cuda.is_available():
            torch.cuda.synchronize()  # Wait for all CUDA ops to complete
            torch.cuda.empty_cache()
            logger.info("GPU memory cache cleared")
    except Exception as e:
        logger.warning(f"Failed to clear GPU cache: {e}")


@dataclass
class TranscriptionResult:
    """Result from transcription including metrics."""
    sentences: List[Dict[str, Any]]  # see transcript.sentences_from_segments
    speaker_embeddings: Dict[str, List[float]]  # voice fingerprint per diarized speaker
    audio_duration_seconds: float


def transcribe_audio(
    file_path: str,
    models: TranscriptionModels,
    progress_callback: Optional[Callable[[int, str], None]] = None,
    diarize: bool = True,
) -> TranscriptionResult:
    """
    Transcribe audio file with speaker diarization using WhisperX.

    Returns sentence-level output (WhisperX splits aligned segments into sentences) and
    one voice embedding per diarized speaker, used for persistent speaker profiles.

    Args:
        file_path: Path to audio file (MP3, WAV, M4A)
        models: Pre-loaded TranscriptionModels from load_models()
        progress_callback: Optional callback for progress updates (progress%, message)
        diarize: False for a single speaker (requirement 30): no speaker detection, every
            sentence gets SINGLE_SPEAKER and there are no voice embeddings
    """
    import whisperx
    from transcript import sentences_from_segments

    logger.info(f"Starting transcription for: {file_path}")

    audio = None
    result = None
    diarize_segments = None

    def report(progress: int, message: str) -> None:
        if progress_callback:
            progress_callback(progress, message)

    try:
        report(5, "Lade Audio...")
        audio = whisperx.load_audio(file_path)
        audio_duration_seconds = len(audio) / 16000
        logger.info(f"Audio loaded, duration: {audio_duration_seconds:.1f} seconds")

        report(15, "Transkription läuft...")
        logger.info(f"Starting transcription with batch_size={WHISPER_BATCH_SIZE}...")
        result = models.whisper_model.transcribe(
            audio,
            batch_size=WHISPER_BATCH_SIZE,
            language=WHISPER_LANGUAGE,
        )
        logger.info(f"Transcription complete, found {len(result.get('segments', []))} segments")

        report(45, "Alignment läuft...")
        result = whisperx.align(
            result["segments"],
            models.align_model,
            models.align_metadata,
            audio,
            models.device,
            return_char_alignments=False,
        )
        logger.info(f"Alignment complete, {len(result['segments'])} sentences")

        if diarize:
            report(65, "Sprechererkennung läuft...")
            diarize_segments, speaker_embeddings = models.diarize_pipeline(audio, return_embeddings=True)
            speaker_embeddings = speaker_embeddings or {}
            logger.info(f"Diarization complete, {len(speaker_embeddings)} speaker embeddings")

            report(85, "Segmente werden zusammengeführt...")
            result = whisperx.assign_word_speakers(diarize_segments, result)
        else:
            logger.info("Single speaker: diarization skipped")
            speaker_embeddings = {}
            for segment in result["segments"]:
                segment["speaker"] = SINGLE_SPEAKER

        report(95, "Transkript wird erstellt...")
        sentences = sentences_from_segments(result["segments"])
        logger.info(f"Transcription finished: {len(sentences)} sentences")
        return TranscriptionResult(
            sentences=sentences,
            speaker_embeddings=speaker_embeddings,
            audio_duration_seconds=audio_duration_seconds,
        )

    finally:
        logger.info("Cleaning up transcription memory...")
        del audio
        del result
        del diarize_segments
        _cleanup_memory(models.device)
        logger.info("Memory cleanup complete")


SINGLE_SPEAKER = "SPEAKER_00"

EMBED_WINDOW_SECONDS = 10.0
EMBED_MAX_SECONDS = 120.0
EMBED_MIN_SECONDS = 1.0


def embed_speakers(
    file_path: str,
    segments_by_speaker: Dict[str, List[tuple]],
    models: TranscriptionModels,
) -> Dict[str, Optional[List[float]]]:
    """
    Voice fingerprint per speaker from the given time ranges (requirement 25), with the
    embedding model of the loaded PyAnnote pipeline (the one the diarization uses).

    Up to EMBED_MAX_SECONDS of speech (longest turns first) are cut into windows of
    EMBED_WINDOW_SECONDS; the fingerprint is the mean of the normalized window
    embeddings. Less than EMBED_MIN_SECONDS of speech gives None.
    """
    import numpy as np
    import whisperx

    sr = 16000
    audio = whisperx.load_audio(file_path)
    embedding = models.diarize_pipeline.model._embedding
    window = int(EMBED_WINDOW_SECONDS * sr)
    result: Dict[str, Optional[List[float]]] = {}
    try:
        for speaker, segments in segments_by_speaker.items():
            pieces = []
            total = 0.0
            for start, end in sorted(segments, key=lambda r: r[1] - r[0], reverse=True):
                if total >= EMBED_MAX_SECONDS:
                    break
                piece = audio[int(start * sr):int(end * sr)]
                if len(piece) < int(0.3 * sr):
                    continue
                pieces.append(piece)
                total += len(piece) / sr
            if total < EMBED_MIN_SECONDS:
                result[speaker] = None
                continue
            speech = np.concatenate(pieces)[: int(EMBED_MAX_SECONDS * sr)]
            windows = [speech[i:i + window] for i in range(0, len(speech), window)]
            if len(windows) > 1 and len(windows[-1]) < 3 * sr:
                windows.pop()
            vectors = []
            full = [w for w in windows if len(w) == window]
            if full:
                vectors.extend(embedding(torch.from_numpy(np.stack(full)).unsqueeze(1)))
            for w in windows:
                if len(w) != window:
                    vectors.extend(embedding(torch.from_numpy(np.ascontiguousarray(w))[None, None, :]))
            units = [v / np.linalg.norm(v) for v in vectors if np.all(np.isfinite(v)) and np.linalg.norm(v) > 0]
            result[speaker] = np.mean(units, axis=0).tolist() if units else None
            logger.info(f"Voice fingerprint for {speaker}: {total:.1f}s speech, {len(units)} windows")
    finally:
        del audio
        _cleanup_memory(models.device)
    return result


def parse_transcript_file(file_path: str) -> List[Dict[str, str]]:
    """
    Parse existing transcript file in [SPEAKER_XX]: text format.
    Useful for loading pre-generated transcripts.
    """
    transcript = []
    pattern = r"\[SPEAKER_(\d+)\]:\s*(.+)"

    with open(file_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue

            match = re.match(pattern, line)
            if match:
                speaker_id = match.group(1)
                text = match.group(2).strip()
                if text:
                    transcript.append({
                        "speaker": f"SPEAKER_{speaker_id}",
                        "text": text,
                    })

    return transcript
