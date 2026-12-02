# ADR-0001: Ein GPU-Image für Blackwell, LLM extern

Status: angenommen (2026-12-02)

## Kontext

Das Backend soll auf NVIDIA RTX 50xx (Blackwell, sm_120) laufen. Das bisherige
`Dockerfile.gpu` nutzt CUDA 12.1 und die Standard-PyPI-Wheels von torch 2.7 (CUDA 12.6),
die keine Blackwell-Kernel enthalten. Außerdem enthielt das Repo HPI-spezifische Teile
(k8s mit A30, LiteLLM-Hub, Gemma-LoRA „Landtagstil“, Telemetrie-Webhook) und einen
Ollama-Service in Compose.

## Entscheidung

- `Dockerfile.gpu` wird auf `nvidia/cuda:12.8.1-cudnn-runtime` und torch/torchaudio aus
  dem Index `cu128` umgestellt. Ein GPU-Image (Turing bis Blackwell), dazu das CPU-Image
  für Entwicklung. Host-Treiber ≥ 570 ist Voraussetzung.
- Das LLM ist ein externer OpenAI-kompatibler Endpunkt; Compose startet kein LLM.
- Entfernt: `k8s/`, Ollama-Service, Konfiguration „Landtagstil“ samt Prompt/Notes/Dialog,
  Telemetrie.
- Whisper-Standard ist `large-v3-turbo`, im Image vorinstalliert.
- Images werden lokal gebaut (`build:` in Compose), `HF_TOKEN` nur als BuildKit-Secret.

## Folgen

- Hosts mit Treiber < 570 werden nicht mehr unterstützt.
- Kein Abgleich mehr mit den Images unter `ghcr.io/aihpi`.
- `large-v3-turbo` ist schneller, aber bei Eigennamen etwas schwächer als `large-v2`;
  über `WHISPER_MODEL` umstellbar.
