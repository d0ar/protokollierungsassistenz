# syntax=docker/dockerfile:1.7
# Backend image for CPU-only use (development, machines without an NVIDIA GPU).
# For GPUs use Dockerfile.gpu.
#
# Build (HF_TOKEN only downloads the gated pyannote models; BuildKit secret, never
# stored in a layer):
#   HF_TOKEN=hf_... docker build --secret id=hf_token,env=HF_TOKEN -t backend:cpu .

FROM python:3.10-slim

ENV PYTHONUNBUFFERED=1 \
    UV_NO_CACHE=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir uv

# CPU-only PyTorch keeps the image ~2 GB smaller than the default CUDA wheels.
RUN uv pip install --system \
    "torch==2.7.1" "torchaudio==2.7.1" \
    --index-url https://download.pytorch.org/whl/cpu

# Exact versions verified on the target hardware (see constraints.txt).
COPY pyproject.toml constraints.txt ./
RUN uv pip install --system -r pyproject.toml -c constraints.txt

RUN mkdir -p data && chmod a+rwX data

# The container runs as the host user (PUID/PGID, see docker-compose.yml), so every
# cache it may write to lives in world-writable /app/.cache.
ENV HF_HOME=/app/.cache/huggingface \
    TORCH_HOME=/app/.cache/torch \
    XDG_CACHE_HOME=/app/.cache \
    HOME=/app/.cache/home \
    MPLCONFIGDIR=/app/.cache/matplotlib \
    NUMBA_CACHE_DIR=/app/.cache/numba

ARG WHISPER_MODEL=large-v3-turbo
ENV WHISPER_MODEL=${WHISPER_MODEL}

# Only transcribe.py is needed for the model download, so editing other modules
# keeps this (large) layer cached.
COPY transcribe.py ./
RUN --mount=type=secret,id=hf_token,required=true \
    HF_TOKEN="$(cat /run/secrets/hf_token)" \
    python -c "from transcribe import load_models; load_models()" \
    && chmod -R a+rwX /app/.cache

# Sentence splitter data of NLTK, used by the WhisperX alignment. Without it WhisperX
# downloads it from GitHub on the first transcription after every container start, and
# transcription fails where the server has no internet access (IT-Sicherheitskonzept N6/N7).
RUN python -c "import nltk; assert nltk.download('punkt_tab', download_dir='/usr/local/share/nltk_data', quiet=True)"

ENV MODELS_PRECACHED=1
# No requests to Hugging Face at runtime: every model is in the image (IT-Sicherheitskonzept N7).
# Compose sets the same from HF_HUB_OFFLINE; 0 allows a different WHISPER_MODEL to be downloaded.
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1

# Application code and prompts last, so edits do not invalidate the dependency and
# model layers.
COPY *.py *.txt ./
COPY migrations ./migrations

EXPOSE 8010

HEALTHCHECK --interval=30s --timeout=10s --retries=3 --start-period=120s \
    CMD curl -f http://localhost:8010/health || exit 1

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8010"]
