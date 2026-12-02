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
    "torch>=2.7.0,<2.8.0" "torchaudio>=2.7.0,<2.8.0" \
    --index-url https://download.pytorch.org/whl/cpu

COPY pyproject.toml ./
RUN uv pip install --system -r pyproject.toml

RUN mkdir -p uploads data

ENV HF_HOME=/app/.cache/huggingface \
    TORCH_HOME=/app/.cache/torch

ARG WHISPER_MODEL=large-v3-turbo
ENV WHISPER_MODEL=${WHISPER_MODEL}

# Only transcribe.py is needed for the model download, so editing other modules
# keeps this (large) layer cached.
COPY transcribe.py ./
RUN --mount=type=secret,id=hf_token,required=true \
    HF_TOKEN="$(cat /run/secrets/hf_token)" \
    python -c "from transcribe import load_models; load_models()"

ENV MODELS_PRECACHED=1

# Application code and prompts last, so edits do not invalidate the dependency and
# model layers.
COPY *.py *.txt ./

EXPOSE 8010

HEALTHCHECK --interval=30s --timeout=10s --retries=3 --start-period=120s \
    CMD curl -f http://localhost:8010/health || exit 1

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8010"]
