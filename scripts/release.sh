#!/usr/bin/env bash
# Veröffentlicht eine Version der Protokollierungsassistenz in einer (internen) Registry und
# schnürt das Startpaket für andere Rechner (deploy/: Compose-Datei, .env-Vorlage, Branding,
# Anleitung).
#
#   scripts/release.sh <registry>[/<namensraum>] [Optionen]
#
# Beispiele:
#   scripts/release.sh registry.example.intern/protokoll
#   scripts/release.sh registry.example.intern/protokoll --build --version 2026.12.10
#   scripts/release.sh localhost:5000/test --no-push          # nur taggen und Paket bauen
#
# Optionen:
#   --version V     Versionsname (Standard: JJJJ.MM.TT, im Git-Checkout mit -<commit>)
#   --build         Images vorher neu bauen (GPU); braucht HF_TOKEN (Umgebung oder Secrets-Datei)
#   --no-push       nicht hochladen (Test); das Paket wird trotzdem gebaut
#   --force         eine schon vorhandene Version in der Registry überschreiben
#   --allow-dirty   auch mit nicht eingecheckten Änderungen (Git-Checkout)
#   --out DIR       Zielordner für das Startpaket (Standard: ./release)
#
# Vorher einmal: docker login <registry-adresse>
# Verwendet die lokal gebauten Images aus .env (BACKEND_GPU_IMAGE, FRONTEND_IMAGE), also genau
# die, die auf diesem Rechner getestet wurden.
#
# Ergebnis in der Registry:
#   <registry>/protokollierungsassistenz-backend:gpu-<version>  und  :gpu-latest
#   <registry>/protokollierungsassistenz-frontend:<version>     und  :latest

set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"

fail() { echo "FEHLER: $*" >&2; exit 1; }
info() { echo "==> $*"; }

usage() { sed -n '2,29p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

REGISTRY=""
VERSION=""
BUILD=false
PUSH=true
FORCE=false
ALLOW_DIRTY=false
OUT="$ROOT/release"

while [ $# -gt 0 ]; do
  case "$1" in
    -h|--help) usage 0 ;;
    --version) VERSION="${2:-}"; shift 2 ;;
    --build) BUILD=true; shift ;;
    --no-push) PUSH=false; shift ;;
    --force) FORCE=true; shift ;;
    --allow-dirty) ALLOW_DIRTY=true; shift ;;
    --out) OUT="${2:-}"; shift 2 ;;
    -*) echo "Unbekannte Option: $1" >&2; usage 2 ;;
    *) [ -z "$REGISTRY" ] || fail "Nur eine Registry angeben"; REGISTRY="$1"; shift ;;
  esac
done

[ -n "$REGISTRY" ] || usage 2
REGISTRY="${REGISTRY#https://}"
REGISTRY="${REGISTRY#http://}"
REGISTRY="${REGISTRY%/}"
[[ "$REGISTRY" =~ ^[A-Za-z0-9.-]+(:[0-9]+)?(/[a-z0-9._/-]+)?$ ]] || fail "Ungültige Registry: $REGISTRY"

command -v docker >/dev/null || fail "docker nicht gefunden"

# One value from .env. The file is written for docker compose and may hold values with spaces
# that bash cannot source (e.g. PASSWORD_EXTRA_WORDS), so only the keys needed here are read.
env_value() {
  { [ -f .env ] && sed -n "s/^$1=//p" .env | tail -1 | sed -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'$/\1/"; } || true
}

# image names of this installation (as setup.sh / docker compose use them)
LOCAL_BACKEND="${BACKEND_GPU_IMAGE:-$(env_value BACKEND_GPU_IMAGE)}"
LOCAL_BACKEND="${LOCAL_BACKEND:-protokollierungsassistenz/backend:gpu}"
LOCAL_FRONTEND="${FRONTEND_IMAGE:-$(env_value FRONTEND_IMAGE)}"
LOCAL_FRONTEND="${LOCAL_FRONTEND:-protokollierungsassistenz/frontend:local}"

# ----- version -----
COMMIT="unbekannt (kein Git-Checkout)"
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  COMMIT="$(git rev-parse --short HEAD)"
  if [ -n "$(git status --porcelain)" ]; then
    $ALLOW_DIRTY || fail "Nicht eingecheckte Änderungen. Erst committen oder --allow-dirty angeben."
    COMMIT="$COMMIT (mit lokalen Änderungen)"
  fi
  [ -n "$VERSION" ] || VERSION="$(date +%Y.%m.%d)-$(git rev-parse --short HEAD)"
fi
[ -n "$VERSION" ] || VERSION="$(date +%Y.%m.%d)"
[[ "$VERSION" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,100}$ ]] || fail "Ungültige Version: $VERSION"
[ "$VERSION" != "latest" ] || fail "\"latest\" wird automatisch gesetzt; bitte eine echte Version angeben"

BACKEND="$REGISTRY/protokollierungsassistenz-backend"
FRONTEND="$REGISTRY/protokollierungsassistenz-frontend"
info "Version $VERSION (Commit $COMMIT) → $REGISTRY"

# ----- build (optional) -----
if $BUILD; then
  SECRETS_FILE="${SECRETS_FILE:-$HOME/.config/protokollierungsassistenz/secrets.env}"
  HF_TOKEN="${HF_TOKEN:-$(env_value HF_TOKEN)}"
  if [ -z "${HF_TOKEN:-}" ] && [ -f "$SECRETS_FILE" ]; then
    set -a; . "$SECRETS_FILE"; set +a
  fi
  [ -n "${HF_TOKEN:-}" ] || fail "HF_TOKEN fehlt (Umgebung oder $SECRETS_FILE) – nötig für die Sprechererkennungs-Modelle"
  info "Baue die Images (GPU) …"
  HF_TOKEN="$HF_TOKEN" docker compose -f docker-compose.yml -f docker-compose.gpu.yml build backend frontend
fi

docker image inspect "$LOCAL_BACKEND" >/dev/null 2>&1 || fail "Image $LOCAL_BACKEND fehlt – erst bauen (--build)"
docker image inspect "$LOCAL_FRONTEND" >/dev/null 2>&1 || fail "Image $LOCAL_FRONTEND fehlt – erst bauen (--build)"
docker image inspect "$LOCAL_BACKEND" --format '{{.Config.Env}}' | grep -q "MODELS_PRECACHED=1" \
  || fail "$LOCAL_BACKEND enthält die Modelle nicht (MODELS_PRECACHED fehlt)"
docker image inspect "$LOCAL_BACKEND" --format '{{json .Config.Env}}' | grep -q "CUDA_VERSION=" \
  || fail "$LOCAL_BACKEND ist nicht das GPU-Image (kein CUDA) – BACKEND_GPU_IMAGE prüfen"

# ----- do not overwrite a published version by accident -----
if $PUSH && ! $FORCE; then
  if docker manifest inspect "$BACKEND:gpu-$VERSION" >/dev/null 2>&1 \
     || docker manifest inspect "$FRONTEND:$VERSION" >/dev/null 2>&1; then
    fail "Version $VERSION gibt es in $REGISTRY schon (--force zum Überschreiben, oder --version …)"
  fi
fi

# ----- tag and push -----
info "Tagge die Images …"
docker tag "$LOCAL_BACKEND" "$BACKEND:gpu-$VERSION"
docker tag "$LOCAL_BACKEND" "$BACKEND:gpu-latest"
docker tag "$LOCAL_FRONTEND" "$FRONTEND:$VERSION"
docker tag "$LOCAL_FRONTEND" "$FRONTEND:latest"

if $PUSH; then
  info "Lade hoch (das Backend ist ca. 24 GB; unveränderte Schichten werden übersprungen) …"
  for ref in "$FRONTEND:$VERSION" "$FRONTEND:latest" "$BACKEND:gpu-$VERSION" "$BACKEND:gpu-latest"; do
    docker push "$ref" || fail "Hochladen von $ref fehlgeschlagen (docker login ${REGISTRY%%/*}?)"
  done
fi

digest() {
  docker image inspect "$1" --format '{{range .RepoDigests}}{{println .}}{{end}}' | grep "^${2}@" | head -1 || true
}

# ----- start bundle -----
NAME="protokollierungsassistenz-$VERSION"
BUNDLE="$OUT/$NAME"
info "Schnüre das Startpaket $BUNDLE.tar.gz …"
rm -rf "$BUNDLE"
mkdir -p "$BUNDLE"
cp deploy/docker-compose.yml deploy/ANLEITUNG.md "$BUNDLE/"
sed -e "s|__REGISTRY__|$REGISTRY|" -e "s|__VERSION__|$VERSION|" deploy/env.example > "$BUNDLE/.env.example"
cp -r branding "$BUNDLE/branding"
rm -rf "$BUNDLE"/branding/*/source   # Rohdateien (EPS, Farbblatt) braucht der Betrieb nicht
{
  echo "Protokollierungsassistenz $VERSION"
  echo "Erstellt:  $(date '+%Y-%m-%d %H:%M %Z') auf $(hostname)"
  echo "Commit:    $COMMIT"
  echo
  echo "Images:"
  echo "  $BACKEND:gpu-$VERSION"
  echo "  $FRONTEND:$VERSION"
  if $PUSH; then
    echo
    echo "Digests (unveränderlich):"
    echo "  $(digest "$BACKEND:gpu-$VERSION" "$BACKEND")"
    echo "  $(digest "$FRONTEND:$VERSION" "$FRONTEND")"
  else
    echo
    echo "(nicht hochgeladen: --no-push)"
  fi
  echo
  echo "Lokale Image-IDs:"
  echo "  backend  $(docker image inspect "$LOCAL_BACKEND" --format '{{.Id}}')"
  echo "  frontend $(docker image inspect "$LOCAL_FRONTEND" --format '{{.Id}}')"
} > "$BUNDLE/VERSION.txt"
tar -czf "$BUNDLE.tar.gz" -C "$OUT" "$NAME"

echo
info "Fertig."
$PUSH && echo "  Registry: $BACKEND:gpu-$VERSION, $FRONTEND:$VERSION (dazu gpu-latest / latest)"
echo "  Paket:    $BUNDLE.tar.gz"
echo
echo "Auf dem Ziel-PC: Paket auspacken, ANLEITUNG.md folgen (docker login, .env, docker compose pull && up -d)."
echo "Bestehende Installation aktualisieren: dort VERSION=$VERSION in .env, dann docker compose pull && docker compose up -d"
