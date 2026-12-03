#!/usr/bin/env bash
# Smoke test for the GPU backend (Blackwell / RTX 50xx and older NVIDIA GPUs).
#
# Run from the repository root after
#   docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
#
# Usage: scripts/smoke-test-gpu.sh [audio-file]
#   Without an audio file a 20 s synthetic signal is used: it proves that the
#   pipeline runs on the GPU, but yields no meaningful transcript.
#
# Exit code 0 = all checks passed.

set -euo pipefail

cd "$(dirname "$0")/.."
[ -f .env ] && { set -a; . ./.env; set +a; }
BACKEND_URL="${BACKEND_URL:-http://localhost:${PORT_BACKEND:-8010}}"
COMPOSE=(docker compose -f docker-compose.yml -f docker-compose.gpu.yml)

fail() { echo "FEHLER: $*" >&2; exit 1; }
ok() { echo "OK: $*"; }

echo "== Host-GPU =="
nvidia-smi --query-gpu=name,compute_cap,memory.total,memory.used,driver_version --format=csv,noheader \
  || fail "nvidia-smi nicht verfuegbar"

echo "== PyTorch / CTranslate2 im Container =="
"${COMPOSE[@]}" exec -T backend python - <<'PY'
import sys
import torch
import ctranslate2

if not torch.cuda.is_available():
    sys.exit("torch.cuda.is_available() ist False")
major, minor = torch.cuda.get_device_capability(0)
arch = f"sm_{major}{minor}"
archs = torch.cuda.get_arch_list()
print(f"torch {torch.__version__} (CUDA {torch.version.cuda}), GPU {torch.cuda.get_device_name(0)}, {arch}")
print(f"torch arch list: {archs}")
if arch not in archs and f"compute_{major}{minor}" not in archs:
    sys.exit(f"{arch} fehlt in torch.cuda.get_arch_list()")
x = torch.randn(1024, 1024, device="cuda")
torch.cuda.synchronize()
print(f"Matmul auf GPU ok: {(x @ x).sum().item():.1f}")

n = ctranslate2.get_cuda_device_count()
types = ctranslate2.get_supported_compute_types("cuda")
print(f"ctranslate2 {ctranslate2.__version__}: {n} CUDA-Geraet(e), compute types {sorted(types)}")
if n < 1 or "float16" not in types:
    sys.exit("CTranslate2 sieht keine CUDA-GPU mit float16")
PY
ok "PyTorch und CTranslate2 nutzen die GPU"

echo "== Backend-Log: Geraet =="
device_line=$("${COMPOSE[@]}" logs backend 2>/dev/null | grep "Using device" | tail -1 || true)
[ -n "$device_line" ] || fail "Kein 'Using device' im Backend-Log"
echo "$device_line"
[[ "$device_line" == *"Using device: cuda"* ]] || fail "Backend laeuft nicht auf cuda"
ok "Backend laedt die Modelle auf cuda"

echo "== Testtranskription =="
AUDIO="${1:-}"
CLEANUP=""
if [ -z "$AUDIO" ]; then
  AUDIO="$(mktemp --suffix=.wav)"
  CLEANUP="$AUDIO"
  ffmpeg -loglevel error -y -f lavfi -i "sine=frequency=220:duration=20" -ar 16000 -ac 1 "$AUDIO"
  echo "(synthetisches Signal, kein echtes Transkript zu erwarten)"
fi
start=$(date +%s)
session=$(curl -sf -F "audio=@${AUDIO};type=audio/mpeg" "$BACKEND_URL/api/sessions") || fail "Upload fehlgeschlagen"
sid=$(echo "$session" | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
echo "Sitzung $sid"
while :; do
  status=$(curl -sf "$BACKEND_URL/api/sessions/$sid")
  state=$(echo "$status" | python3 -c 'import json,sys; t=json.load(sys.stdin)["transcription"]; print(t["status"], t["progress"], t["message"], sep="|")')
  case "$state" in
    completed*) break ;;
    failed*|cancelled*) curl -sf -X DELETE "$BACKEND_URL/api/sessions/$sid" >/dev/null; fail "Transkription fehlgeschlagen: $state" ;;
  esac
  sleep 2
done
end=$(date +%s)
curl -sf "$BACKEND_URL/api/sessions/$sid/transcript" | python3 -c '
import json, sys
lines = json.load(sys.stdin).get("sentences") or []
speakers = set(line["speaker"] for line in lines)
print(str(len(lines)) + " Sätze, " + str(len(speakers)) + " Sprecher")
for line in lines[:5]:
    print("  " + line["speaker"] + ": " + line["text"][:100])
'
echo "Dauer inkl. Upload: $((end - start)) s"
# the smoke test must not leave a session behind
curl -sf -X DELETE "$BACKEND_URL/api/sessions/$sid" >/dev/null || echo "Hinweis: Test-Sitzung $sid konnte nicht gelöscht werden"
[ -n "$CLEANUP" ] && rm -f "$CLEANUP"
nvidia-smi --query-gpu=memory.used --format=csv,noheader
ok "Smoke-Test bestanden"
