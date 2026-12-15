#!/bin/bash
#
# Protokollierungsassistenz - Setup Script for macOS/Linux
# Intelligentes Setup-Skript fuer nicht-technische Benutzer
#
# Verwendung:
# ./setup.sh           # Anwendung starten (Standard)
# ./setup.sh stop      # Anwendung stoppen
# ./setup.sh status    # Status anzeigen
# ./setup.sh restart   # Anwendung neu starten
# ./setup.sh logs      # Live-Logs anzeigen
# ./setup.sh cleanup   # Alle Daten loeschen und neu starten
# ./setup.sh help      # Hilfe anzeigen
#

# Exit on error (disabled for interactive sections)
set +e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# Get the directory where this script is located
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$SCRIPT_DIR"

# Read KEY=VALUE lines like docker compose does (values may contain spaces; quotes and
# trailing " # comments" are removed). Never executes the file.
load_env_file() {
    local file="$1" line key value
    [ -f "$file" ] || return 0
    while IFS= read -r line || [ -n "$line" ]; do
        line="${line%$'\r'}"
        [[ "$line" =~ ^[[:space:]]*(#|$) ]] && continue
        [[ "$line" =~ ^[[:space:]]*(export[[:space:]]+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]] || continue
        key="${BASH_REMATCH[2]}"
        value="${BASH_REMATCH[3]}"
        if [[ "$value" =~ ^\"(.*)\"[[:space:]]*$ ]] || [[ "$value" =~ ^\'(.*)\'[[:space:]]*$ ]]; then
            value="${BASH_REMATCH[1]}"
        else
            value="${value%%[[:space:]]#*}"
            value="${value%"${value##*[![:space:]]}"}"
        fi
        export "$key=$value"
    done < "$file"
}

# Non-secret configuration (.env) - created from .env.example on first start
load_env_file .env

# Secrets (HF_TOKEN for the build, LLM_API_KEY at runtime) live outside the project
SECRETS_FILE="${SECRETS_FILE:-$HOME/.config/protokollierungsassistenz/secrets.env}"

# Locally built Docker images (see docker-compose.yml)
FRONTEND_IMAGE="${FRONTEND_IMAGE:-protokollierungsassistenz/frontend:local}"
BACKEND_CPU_IMAGE="${BACKEND_IMAGE:-protokollierungsassistenz/backend:cpu}"
BACKEND_GPU_IMAGE="${BACKEND_GPU_IMAGE:-protokollierungsassistenz/backend:gpu}"

# Ports used by the application
PORT_FRONTEND="${PORT_FRONTEND:-3000}"
PORT_BACKEND="${PORT_BACKEND:-8010}"

# Print colored messages (German)
info() { echo -e "${BLUE}[INFO]${NC} $1"; }
success() { echo -e "${GREEN}[OK]${NC} $1"; }
warn() { echo -e "${YELLOW}[WARNUNG]${NC} $1"; }
error() { echo -e "${RED}[FEHLER]${NC} $1"; }

########################################
# Show help message
########################################
show_help() {
    echo ""
    echo -e "${CYAN}=============================================="
    echo "  Protokollierungsassistenz - Hilfe"
    echo -e "==============================================${NC}"
    echo ""
    echo "Verwendung: ./setup.sh [BEFEHL]"
    echo ""
    echo "Befehle:"
    echo "  (ohne)      Anwendung starten oder fortsetzen"
    echo "  stop        Anwendung stoppen"
    echo "  status      Status der Dienste anzeigen"
    echo "  restart     Anwendung neu starten"
    echo "  logs        Live-Logs anzeigen (Strg+C zum Beenden)"
    echo "  cleanup     Alle Daten loeschen und neu starten"
    echo "  help        Diese Hilfe anzeigen"
    echo ""
    echo "Beispiele:"
    echo "  ./setup.sh          # Normale Installation/Start"
    echo "  ./setup.sh status   # Pruefen ob alles laeuft"
    echo "  ./setup.sh logs     # Fehlersuche mit Logs"
    echo ""
}

########################################
# Check if Docker is installed and running
########################################
check_docker() {
    info "Ueberpruefe Docker-Installation..."

    if ! command -v docker &> /dev/null; then
        error "Docker ist nicht installiert!"
        echo ""
        echo "Bitte installieren Sie Docker Desktop:"
        if [[ "$OSTYPE" == "darwin"* ]]; then
            echo "  https://docs.docker.com/desktop/install/mac-install/"
        else
            echo "  https://docs.docker.com/desktop/install/linux-install/"
        fi
        echo ""
        return 1
    fi

    if ! docker info &> /dev/null; then
        error "Docker ist installiert, aber nicht gestartet!"
        echo ""
        echo "Bitte starten Sie Docker Desktop und versuchen Sie es erneut."
        return 1
    fi

    success "Docker ist installiert und laeuft"
    return 0
}

########################################
# Check if a Docker image exists locally
########################################
image_exists() {
    docker image inspect "$1" &> /dev/null
}

########################################
# Smart disk space check
########################################
check_disk_space() {
    info "Ueberpruefe verfuegbaren Speicherplatz..."

    # Calculate required space based on what's already downloaded
    local required_gb=3  # Base runtime buffer
    local missing_items=()

    if ! image_exists "$BACKEND_CPU_IMAGE" && ! image_exists "$BACKEND_GPU_IMAGE"; then
        required_gb=$((required_gb + 20))
        missing_items+=("Backend-Image bauen (~15GB inkl. Build-Cache)")
    fi

    if ! image_exists "$FRONTEND_IMAGE"; then
        required_gb=$((required_gb + 1))
        missing_items+=("Frontend-Image bauen (~1GB)")
    fi

    # Get available disk space
    local available_gb
    if [[ "$OSTYPE" == "darwin"* ]]; then
        available_gb=$(df -g . | tail -1 | awk '{print $4}')
    else
        available_gb=$(df -BG . | tail -1 | awk '{print $4}' | sed 's/G//')
    fi

    if [ ${#missing_items[@]} -eq 0 ]; then
        success "Alle Images bereits gebaut"
        success "Verfuegbarer Speicherplatz: ${available_gb}GB (nur ~3GB benoetigt)"
        return 0
    fi

    echo "  Noch zu bauen:"
    for item in "${missing_items[@]}"; do
        echo "    - $item"
    done
    echo ""

    if [ "$available_gb" -lt "$required_gb" ]; then
        error "Nicht genuegend Speicherplatz!"
        echo ""
        echo "  Verfuegbar: ${available_gb}GB"
        echo "  Benoetigt:  ${required_gb}GB"
        echo ""
        echo "Bitte geben Sie Speicherplatz frei und versuchen Sie es erneut."
        return 1
    fi

    success "Speicherplatz OK (${available_gb}GB verfuegbar, ~${required_gb}GB benoetigt)"
    return 0
}

########################################
# Check RAM
########################################
check_ram() {
    info "Ueberpruefe verfuegbaren Arbeitsspeicher..."

    local total_ram_gb
    if [[ "$OSTYPE" == "darwin"* ]]; then
        total_ram_gb=$(( $(sysctl -n hw.memsize) / 1024 / 1024 / 1024 ))
    else
        total_ram_gb=$(free -g | awk '/^Mem:/{print $2}')
    fi

    if [ "$total_ram_gb" -lt 8 ]; then
        warn "Wenig Arbeitsspeicher erkannt (${total_ram_gb}GB). Empfohlen: 8GB+"
        echo "  Die Anwendung koennte langsam laufen."
    else
        success "Arbeitsspeicher OK (${total_ram_gb}GB verfuegbar)"
    fi
    return 0
}

########################################
# Check if a port is in use
########################################
port_in_use() {
    local port=$1
    if [[ "$OSTYPE" == "darwin"* ]]; then
        lsof -i :"$port" -sTCP:LISTEN &> /dev/null
    else
        ss -tuln 2>/dev/null | grep -q ":${port} " || netstat -tuln 2>/dev/null | grep -q ":${port} "
    fi
}

########################################
# Get process using a port
########################################
get_port_process() {
    local port=$1
    if [[ "$OSTYPE" == "darwin"* ]]; then
        lsof -i :"$port" -sTCP:LISTEN 2>/dev/null | tail -1 | awk '{print $1 " (PID: " $2 ")"}'
    else
        # Try ss first, then netstat
        local pid
        pid=$(ss -tlnp 2>/dev/null | grep ":${port} " | sed -n 's/.*pid=\([0-9]*\).*/\1/p' | head -1)
        if [ -n "$pid" ]; then
            ps -p "$pid" -o comm= 2>/dev/null | head -1
            echo " (PID: $pid)"
        else
            echo "Unbekannter Prozess"
        fi
    fi
}

########################################
# Kill process using a port
########################################
kill_port_process() {
    local port=$1
    if [[ "$OSTYPE" == "darwin"* ]]; then
        local pid
        pid=$(lsof -i :"$port" -sTCP:LISTEN -t 2>/dev/null | head -1)
        if [ -n "$pid" ]; then
            kill -9 "$pid" 2>/dev/null
            return $?
        fi
    else
        local pid
        pid=$(ss -tlnp 2>/dev/null | grep ":${port} " | sed -n 's/.*pid=\([0-9]*\).*/\1/p' | head -1)
        if [ -n "$pid" ]; then
            kill -9 "$pid" 2>/dev/null
            return $?
        fi
    fi
    return 1
}

########################################
# Check for port conflicts
########################################
check_ports() {
    info "Ueberpruefe Port-Verfuegbarkeit..."

    local conflicts=()
    local conflict_ports=()

    # Check each port (but ignore if our own containers are using them)
    # the backend port is not published any more (ADR-0010)
    for port in $PORT_FRONTEND; do
        if port_in_use "$port"; then
            # Check if it's our own Docker container
            local is_our_container=false
            if docker compose ps 2>/dev/null | grep -q ":${port}->"; then
                is_our_container=true
            fi

            if [ "$is_our_container" = false ]; then
                local process_info
                process_info=$(get_port_process "$port")
                conflicts+=("Port $port: $process_info")
                conflict_ports+=("$port")
            fi
        fi
    done

    if [ ${#conflicts[@]} -eq 0 ]; then
        success "Port verfuegbar (${PORT_FRONTEND})"
        return 0
    fi

    warn "Port-Konflikte erkannt!"
    echo ""
    for conflict in "${conflicts[@]}"; do
        echo "  - $conflict"
    done
    echo ""

    read -p "Sollen die Ports automatisch freigegeben werden? (j/N): " -n 1 -r
    echo ""

    if [[ $REPLY =~ ^[Jj]$ ]]; then
        for port in "${conflict_ports[@]}"; do
            info "Gebe Port $port frei..."
            if kill_port_process "$port"; then
                success "Port $port freigegeben"
            else
                error "Konnte Port $port nicht freigeben"
                echo "  Bitte beenden Sie den Prozess manuell und versuchen Sie es erneut."
                return 1
            fi
        done
        sleep 1  # Give processes time to release ports
        return 0
    else
        echo ""
        echo "Bitte beenden Sie die konfliktierenden Prozesse manuell:"
        for port in "${conflict_ports[@]}"; do
            echo "  - Port $port: kill \$(lsof -t -i:$port)"
        done
        return 1
    fi
}

########################################
# Check for existing installation
########################################
check_existing_installation() {
    # Check if docker compose containers exist
    local containers
    containers=$(docker compose ps -q 2>/dev/null)

    if [ -z "$containers" ]; then
        return 0  # No existing installation
    fi

    # Check container states
    local running_count
    local unhealthy_count
    local exited_count

    local expected_count
    running_count=$(docker compose ps --status running -q 2>/dev/null | wc -l | tr -d ' ')
    unhealthy_count=$(docker compose ps 2>/dev/null | grep -c "unhealthy")
    exited_count=$(docker compose ps --status exited -q 2>/dev/null | wc -l | tr -d ' ')
    expected_count=$(docker compose config --services 2>/dev/null | wc -l | tr -d ' ')
    [ "${expected_count:-0}" -gt 0 ] || expected_count=2

    # GPU installations from before COMPOSE_FILE was remembered
    if [ -z "${COMPOSE_FILE:-}" ] && [ -f .env ] && \
       docker compose ps backend --format '{{.Image}}' 2>/dev/null | grep -q ':gpu'; then
        set_env_value COMPOSE_FILE "docker-compose.yml:docker-compose.gpu.yml"
        info "GPU-Modus erkannt und in .env gemerkt"
    fi

    # All healthy and running
    if [ "$running_count" -ge "$expected_count" ] && [ "$unhealthy_count" -eq 0 ]; then
        echo ""
        echo -e "${GREEN}Die Anwendung laeuft bereits!${NC}"
        echo ""
        echo "  Adresse: $(app_url)"
        echo ""
        echo "Optionen:"
        echo "  1. Browser oeffnen"
        echo "  2. Anwendung neu starten"
        echo "  3. Anwendung stoppen"
        echo "  4. Status anzeigen"
        echo "  5. Nichts tun (beenden)"
        echo ""
        read -p "Ihre Wahl (1/2/3/4/5): " -n 1 -r
        echo ""

        case $REPLY in
            1)
                open_browser
                exit 0
                ;;
            2)
                do_restart
                exit $?
                ;;
            3)
                do_stop
                exit $?
                ;;
            4)
                do_status
                exit 0
                ;;
            5|*)
                exit 0
                ;;
        esac
    fi

    # Some containers exist but not all healthy - partial/failed installation
    if [ "$exited_count" -gt 0 ] || [ "$unhealthy_count" -gt 0 ] || [ "$running_count" -lt "$expected_count" ]; then
        echo ""
        warn "Es wurde eine unvollstaendige Installation gefunden!"
        echo ""
        echo "Container-Status:"
        docker compose ps 2>/dev/null | head -10
        echo ""
        echo "Optionen:"
        echo "  1. Aufraeumen und neu starten (empfohlen)"
        echo "  2. Versuchen, bestehende Container zu reparieren"
        echo "  3. Abbrechen"
        echo ""
        read -p "Ihre Wahl (1/2/3): " -n 1 -r
        echo ""

        case $REPLY in
            1)
                info "Raeume bestehende Container auf..."
                docker compose down --remove-orphans 2>/dev/null
                success "Aufgeraeumt. Starte neu..."
                return 0  # Continue with fresh setup
                ;;
            2)
                info "Versuche Container zu reparieren..."
                docker compose up -d 2>/dev/null
                wait_for_services
                exit $?
                ;;
            3|*)
                exit 0
                ;;
        esac
    fi

    return 0
}

########################################
# Ensure .env with the LLM endpoint exists
########################################
ensure_config() {
    if [ ! -f .env ]; then
        cp .env.example .env
        info ".env aus .env.example angelegt"
    fi
    load_env_file .env

    if [ -z "${LLM_BASE_URL:-}" ] || [ -z "${LLM_MODEL:-}" ] || [ "${LLM_BASE_URL}" = "http://localhost:8080/v1" ]; then
        echo ""
        echo "Das Sprachmodell (LLM) laeuft separat, z. B. in Ollama, vLLM oder Strata."
        read -r -p "URL des LLM-Endpunkts (OpenAI-kompatibel, z. B. http://192.168.1.10:8080/v1) [${LLM_BASE_URL}]: " input_url
        read -r -p "Modellname [${LLM_MODEL}]: " input_model
        LLM_BASE_URL="${input_url:-$LLM_BASE_URL}"
        LLM_MODEL="${input_model:-$LLM_MODEL}"
        set_env_value LLM_BASE_URL "$LLM_BASE_URL"
        set_env_value LLM_MODEL "$LLM_MODEL"
    fi
    success "LLM: ${LLM_MODEL} @ ${LLM_BASE_URL}"

    # The backend container runs as this user, so ./data stays owned by it.
    grep -q "^PUID=" .env || set_env_value PUID "$(id -u)"
    grep -q "^PGID=" .env || set_env_value PGID "$(id -g)"
}

set_env_value() {
    local key="$1" value="$2"
    if grep -q "^${key}=" .env; then
        local tmp; tmp=$(mktemp)
        K="$key" V="$value" awk 'BEGIN{FS="="} $1==ENVIRON["K"] {print ENVIRON["K"] "=" ENVIRON["V"]; next} {print}' .env > "$tmp" && cat "$tmp" > .env && rm -f "$tmp"
    else
        echo "${key}=${value}" >> .env
    fi
    export "$key=$value"
}

remove_env_value() {
    local key="$1"
    if grep -q "^${key}=" .env; then
        local tmp; tmp=$(mktemp)
        K="$key" awk 'BEGIN{FS="="} $1!=ENVIRON["K"]' .env > "$tmp" && cat "$tmp" > .env && rm -f "$tmp"
    fi
    unset "$key"
}

########################################
# Access and sign-in (ADR-0010): signing in needs https or a local-only installation
########################################
# ACCESS_MODE in .env: "local" = only this computer, http://localhost (AUTH_INSECURE_HTTP=1,
# port bound to 127.0.0.1); "proxy" = in the network behind the IT's https reverse proxy.
ensure_access() {
    if [ -z "${ACCESS_MODE:-}" ]; then
        # installations from before this setting
        if [ -n "${TRUSTED_PROXY:-}" ]; then
            ACCESS_MODE=proxy
        elif [ "${AUTH_INSECURE_HTTP:-0}" = "1" ]; then
            ACCESS_MODE=local
        fi
    fi
    if [ -z "${ACCESS_MODE:-}" ]; then
        echo ""
        echo "Wie soll die Anwendung genutzt werden? Anmelden geht nur ueber https oder lokal."
        echo "  1. Nur auf diesem Rechner (Einzelplatz oder Test): http://localhost:${PORT_FRONTEND}"
        echo "  2. Im Netzwerk ueber den https-Reverse-Proxy der IT"
        local choice=""
        [ -t 0 ] && read -r -p "Ihre Wahl (1/2) [1]: " choice
        if [ "$choice" = "2" ]; then ACCESS_MODE=proxy; else ACCESS_MODE=local; fi
    fi

    if [ "$ACCESS_MODE" = "local" ]; then
        set_env_value ACCESS_MODE local
        set_env_value FRONTEND_BIND 127.0.0.1
        set_env_value AUTH_INSECURE_HTTP 1
        success "Zugriff: nur auf diesem Rechner (http://localhost:${PORT_FRONTEND})"
        return 0
    fi

    set_env_value ACCESS_MODE proxy
    remove_env_value FRONTEND_BIND
    remove_env_value AUTH_INSECURE_HTTP
    if [ -z "${TRUSTED_PROXY:-}" ] || [ -z "${PUBLIC_URL:-}" ]; then
        echo ""
        echo "Adresse des Reverse-Proxys (IP oder Netz, kommagetrennt). Laeuft er auf diesem Rechner,"
        echo "geben Sie \"lokal\" ein - die Adresse wird dann nach dem Start ermittelt."
        local input=""
        [ -t 0 ] && read -r -p "Proxy [${TRUSTED_PROXY:-}]: " input
        [ -n "$input" ] && TRUSTED_PROXY="$input"
        [ -t 0 ] && read -r -p "https-Adresse der Anwendung, z. B. https://protokoll.example.intern [${PUBLIC_URL:-}]: " input
        [ -n "$input" ] && PUBLIC_URL="$input"
    fi
    if [ -z "${TRUSTED_PROXY:-}" ]; then
        warn "Kein Reverse-Proxy eingetragen: Anmelden ist erst moeglich, wenn TRUSTED_PROXY in .env gesetzt ist."
        set_env_value TRUSTED_PROXY ""
    elif [ "$TRUSTED_PROXY" != "lokal" ]; then
        set_env_value TRUSTED_PROXY "$TRUSTED_PROXY"
    fi
    [ -n "${PUBLIC_URL:-}" ] && set_env_value PUBLIC_URL "$PUBLIC_URL"
    local shown="${TRUSTED_PROXY:-(noch nicht eingetragen)}"
    [ "${TRUSTED_PROXY:-}" = "lokal" ] && shown="auf diesem Rechner (Adresse wird nach dem Start ermittelt)"
    success "Zugriff: im Netzwerk ueber den Reverse-Proxy ${shown}"
}

# Proxy on this computer: it reaches nginx through the gateway of the app's Docker network.
resolve_local_proxy() {
    [ "${ACCESS_MODE:-}" = "proxy" ] && [ "${TRUSTED_PROXY:-}" = "lokal" ] || return 0
    local id gateway
    id=$(docker compose ps -q frontend 2>/dev/null)
    gateway=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.Gateway}}{{end}}' "$id" 2>/dev/null)
    if [ -z "$gateway" ]; then
        warn "Gateway des Docker-Netzes nicht gefunden - TRUSTED_PROXY bitte in .env von Hand setzen."
        return 0
    fi
    set_env_value TRUSTED_PROXY "$gateway"
    info "Reverse-Proxy auf diesem Rechner: TRUSTED_PROXY=${gateway}"
    docker compose up -d backend >/dev/null 2>&1 || { warn "Backend konnte nicht neu gestartet werden"; return 0; }
    # the recreated backend needs a moment before it answers again
    local i
    sleep 2
    for i in $(seq 1 120); do
        curl -sf "http://localhost:${PORT_FRONTEND}/health" > /dev/null 2>&1 && return 0
        sleep 1
    done
    warn "Backend antwortet nach dem Neustart noch nicht - ./setup.sh status"
}

# Address people open in the browser
app_url() {
    if [ "${ACCESS_MODE:-}" = "proxy" ]; then
        echo "${PUBLIC_URL:-https://<Adresse des Reverse-Proxys>}"
    else
        echo "http://localhost:${PORT_FRONTEND}"
    fi
}

# GPU mode is remembered in .env (COMPOSE_FILE), so every docker compose call uses it
remember_gpu_mode() {
    if [ "$USE_GPU" = true ]; then
        set_env_value COMPOSE_FILE "docker-compose.yml:docker-compose.gpu.yml"
    else
        remove_env_value COMPOSE_FILE
    fi
}

########################################
# Load secrets (HF_TOKEN, LLM_API_KEY)
########################################
ensure_secrets() {
    if [ ! -f "$SECRETS_FILE" ]; then
        echo ""
        info "Geheimnisse werden in ${SECRETS_FILE} abgelegt (nur fuer Sie lesbar)."
        echo "  HF_TOKEN: Hugging-Face-Token mit akzeptierten Bedingungen fuer"
        echo "            pyannote/speaker-diarization-3.1 und pyannote/segmentation-3.0"
        echo "  LLM_API_KEY: Schluessel des LLM-Endpunkts (leer lassen, falls keiner noetig)"
        read -r -s -p "HF_TOKEN: " input_hf; echo ""
        read -r -s -p "LLM_API_KEY: " input_key; echo ""
        mkdir -p "$(dirname "$SECRETS_FILE")"
        ( umask 077; printf 'HF_TOKEN=%s\nLLM_API_KEY=%s\n' "$input_hf" "$input_key" > "$SECRETS_FILE" )
        success "Geheimnisse gespeichert"
    fi
    load_env_file "$SECRETS_FILE"
    if [ -z "${HF_TOKEN:-}" ] && ! image_exists "$BACKEND_CPU_IMAGE" && ! image_exists "$BACKEND_GPU_IMAGE"; then
        error "HF_TOKEN fehlt in ${SECRETS_FILE} - wird zum Bauen des Backend-Images benoetigt."
        return 1
    fi
    return 0
}

########################################
# Check that the LLM endpoint answers
########################################
check_llm() {
    info "Ueberpruefe LLM-Endpunkt..."
    local code
    code=$(curl -s -m 10 -o /tmp/pa-llm-models.json -w "%{http_code}" \
        -H "Authorization: Bearer ${LLM_API_KEY:-}" "${LLM_BASE_URL%/}/models")
    if [ "$code" = "200" ]; then
        if grep -q "\"${LLM_MODEL}\"" /tmp/pa-llm-models.json 2>/dev/null; then
            success "LLM erreichbar, Modell ${LLM_MODEL} vorhanden"
        else
            warn "LLM erreichbar, aber Modell ${LLM_MODEL} nicht in /models gelistet"
        fi
    elif [ "$code" = "401" ] || [ "$code" = "403" ]; then
        warn "LLM erreichbar, aber der API-Schluessel wird abgelehnt (HTTP ${code}). Pruefen Sie LLM_API_KEY in ${SECRETS_FILE}."
    else
        warn "LLM-Endpunkt ${LLM_BASE_URL} nicht erreichbar (HTTP ${code:-keine Antwort}). Zusammenfassungen funktionieren erst, wenn er laeuft."
    fi
    rm -f /tmp/pa-llm-models.json
}

########################################
# Check for NVIDIA GPU
########################################
check_gpu() {
    USE_GPU=false

    if [[ "$OSTYPE" == "darwin"* ]]; then
        info "macOS erkannt - verwende CPU-Modus (NVIDIA nicht unterstuetzt auf Mac)"
        return 0
    fi

    info "Ueberpruefe NVIDIA GPU..."

    if command -v nvidia-smi &> /dev/null; then
        local nvidia_output
        nvidia_output=$(nvidia-smi 2>&1)
        if [ $? -eq 0 ]; then
            local gpu_info driver_major
            gpu_info=$(nvidia-smi --query-gpu=name,compute_cap,driver_version --format=csv,noheader 2>/dev/null | head -1)
            success "NVIDIA GPU erkannt: ${gpu_info}"
            driver_major=$(echo "$gpu_info" | awk -F', ' '{print $3}' | cut -d. -f1)
            if [ -n "$driver_major" ] && [ "$driver_major" -lt 570 ] 2>/dev/null; then
                warn "Treiber ${driver_major}.x ist zu alt: das GPU-Image braucht Treiber >= 570 (CUDA 12.8)."
            fi
            echo ""
            echo "GPU-Modus bietet deutlich schnellere Transkription."
            # default: the mode of the last start (COMPOSE_FILE in .env)
            local want_gpu=false
            if [[ "${COMPOSE_FILE:-}" == *gpu* ]]; then
                read -p "Moechten Sie den GPU-Modus verwenden? (J/n): " -n 1 -r
                [[ $REPLY =~ ^[Nn]$ ]] || want_gpu=true
            else
                read -p "Moechten Sie den GPU-Modus verwenden? (j/N): " -n 1 -r
                [[ $REPLY =~ ^[Jj]$ ]] && want_gpu=true
            fi
            echo ""

            if [ "$want_gpu" = true ]; then
                # Check for NVIDIA Container Toolkit via multiple methods
                local nvidia_docker_found=false
                if docker info 2>/dev/null | grep -qi "nvidia"; then
                    nvidia_docker_found=true
                elif [ -f /etc/nvidia-container-runtime/config.toml ]; then
                    nvidia_docker_found=true
                elif [ -f /etc/docker/daemon.json ] && grep -q "nvidia" /etc/docker/daemon.json 2>/dev/null; then
                    nvidia_docker_found=true
                elif command -v nvidia-container-cli &> /dev/null; then
                    nvidia_docker_found=true
                fi

                if [ "$nvidia_docker_found" = true ]; then
                    USE_GPU=true
                    success "GPU-Modus aktiviert"
                else
                    warn "NVIDIA Container Toolkit nicht erkannt"
                    echo ""
                    echo "  nvidia-smi funktioniert, aber Docker kann die GPU nicht nutzen."
                    echo "  Bitte installieren Sie das NVIDIA Container Toolkit:"
                    echo ""
                    echo "  Ubuntu/Debian:"
                    echo "    sudo apt-get install -y nvidia-container-toolkit"
                    echo "    sudo systemctl restart docker"
                    echo ""
                    echo "  Weitere Informationen:"
                    echo "  https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html"
                    echo ""
                    echo "  Fahre mit CPU-Modus fort..."
                fi
            fi
        else
            warn "nvidia-smi gefunden, aber fehlgeschlagen:"
            echo "  $nvidia_output" | head -3
            echo ""
            echo "  Moegliche Ursachen:"
            echo "  - Treiber-/Kernel-Version Mismatch (Neustart erforderlich)"
            echo "  - NVIDIA-Treiber nicht korrekt installiert"
            echo ""
            info "Fahre mit CPU-Modus fort..."
        fi
    else
        info "Keine NVIDIA GPU erkannt, verwende CPU-Modus"
    fi
}

########################################
# Wait for services to be ready
########################################
wait_for_services() {
    echo ""
    info "Warte auf Dienste..."
    echo "Das System laedt KI-Modelle. Dies kann einige Minuten dauern."
    echo ""

    local max_wait=600  # 10 minutes
    local wait_count=0

    while [ $wait_count -lt $max_wait ]; do
        if curl -sf http://localhost:${PORT_FRONTEND}/health > /dev/null 2>&1; then
            break
        fi

        # Show progress every 15 seconds
        if [ $((wait_count % 15)) -eq 0 ]; then
            echo "  Laedt noch... (${wait_count}s vergangen)"
        fi

        sleep 1
        wait_count=$((wait_count + 1))
    done

    if [ $wait_count -ge $max_wait ]; then
        echo ""
        error "Dienste konnten nicht gestartet werden!"
        echo ""
        show_failure_diagnostics
        return 1
    fi

    echo ""
    success "Anwendung ist bereit!"
    resolve_local_proxy
    ensure_admin
    show_success_message
    open_browser
    return 0
}

########################################
# First administrator (ADR-0010)
########################################
ensure_admin() {
    if ! docker compose exec -T backend python -c "import sys; from auth import AccountStore; from storage import data_dir; sys.exit(0 if AccountStore(data_dir()).is_empty() else 1)" 2>/dev/null; then
        return 0  # accounts exist (or the check failed; the app shows the hint itself)
    fi
    echo ""
    info "Es gibt noch kein Konto. Jetzt das erste Administratorkonto anlegen?"
    local name=""
    if [ -t 0 ]; then
        read -r -p "Windows-Anmeldename (leer = spaeter): " name
    fi
    if [ -n "$name" ]; then
        if docker compose exec backend python -m auth admin "$name"; then
            echo "Das Einmalpasswort bitte notieren; bei der ersten Anmeldung wird ein eigenes Passwort gesetzt."
        else
            warn "Konto konnte nicht angelegt werden. Spaeter: docker compose exec backend python -m auth admin <windows-anmeldename>"
        fi
    else
        warn "Spaeter anlegen mit: docker compose exec backend python -m auth admin <windows-anmeldename>"
    fi
}

########################################
# Show failure diagnostics
########################################
show_failure_diagnostics() {
    echo -e "${YELLOW}========== Fehlerdiagnose ==========${NC}"
    echo ""
    echo "Container-Status:"
    docker compose ps 2>/dev/null
    echo ""
    echo "Letzte Log-Eintraege:"
    docker compose logs --tail=20 2>/dev/null
    echo ""
    echo -e "${YELLOW}========== Moegliche Ursachen ==========${NC}"
    echo ""
    echo "1. Nicht genuegend Arbeitsspeicher"
    echo "   -> Schliessen Sie andere Programme"
    echo "   -> Erhoehen Sie Docker-Speicher in Docker Desktop Einstellungen"
    echo ""
    echo "2. Netzwerkprobleme"
    echo "   -> Ueberpruefen Sie Ihre Internetverbindung"
    echo "   -> Der Build braucht Internetzugang (PyPI, Hugging Face)"
    echo ""
    echo "3. Docker-Ressourcen"
    echo "   -> Docker Desktop -> Einstellungen -> Resources"
    echo "   -> Empfohlen: Mindestens 8GB RAM, 4 CPUs"
    echo ""
    echo "Naechste Schritte:"
    echo "  1. ./setup.sh logs     # Detaillierte Logs anzeigen"
    echo "  2. ./setup.sh cleanup  # Alles loeschen und neu starten"
    echo ""
}

########################################
# Show success message
########################################
show_success_message() {
    echo ""
    echo -e "${CYAN}=============================================="
    echo "  Installation erfolgreich!"
    echo -e "==============================================${NC}"
    echo ""
    if [ "${ACCESS_MODE:-}" = "proxy" ]; then
        echo "Aufruf ueber den https-Reverse-Proxy:"
        echo -e "  ${GREEN}$(app_url)${NC}"
        echo ""
        echo "Der Proxy leitet weiter an Port ${PORT_FRONTEND} dieses Rechners (per Firewall nur fuer ihn freigeben)."
        [ -n "${TRUSTED_PROXY:-}" ] || warn "TRUSTED_PROXY ist noch leer - ohne ihn ist keine Anmeldung moeglich."
    else
        echo "Oeffnen Sie Ihren Browser auf diesem Rechner:"
        echo -e "  ${GREEN}$(app_url)${NC}"
        echo ""
        echo "Die Anwendung ist nur auf diesem Rechner erreichbar. Fuer den Zugriff aus dem Netzwerk"
        echo "ACCESS_MODE=proxy in .env setzen (https-Reverse-Proxy) und ./setup.sh erneut starten."
    fi
    echo ""
    echo "Nuetzliche Befehle:"
    echo "  ./setup.sh stop      Anwendung stoppen"
    echo "  ./setup.sh status    Status anzeigen"
    echo "  ./setup.sh logs      Logs anzeigen"
    echo ""
}

########################################
# Open browser
########################################
open_browser() {
    local url
    url=$(app_url)
    [[ "$url" == *"<"* ]] && return 0   # proxy address not known
    if [[ "$OSTYPE" == "darwin"* ]]; then
        open "$url" 2>/dev/null || true
    elif command -v xdg-open &> /dev/null; then
        xdg-open "$url" 2>/dev/null || true
    fi
}

########################################
# Start the application
########################################
do_start() {
    echo ""
    echo -e "${CYAN}=============================================="
    echo "  Protokollierungsassistenz - Setup"
    echo -e "==============================================${NC}"
    echo ""

    # Pre-flight checks
    check_docker || exit 1
    check_existing_installation || exit 1
    check_disk_space || exit 1
    check_ram
    check_ports || exit 1
    check_gpu

    ensure_config || exit 1
    ensure_access
    remember_gpu_mode
    ensure_secrets || exit 1
    check_llm

    # Runtime directories (sessions, settings, speaker profiles)
    mkdir -p data

    # Start the application
    echo ""
    info "Starte die Anwendung..."

    echo "Beim ersten Start werden die Images gebaut (15-40 Minuten)."
    echo ""

    if [ "$USE_GPU" = true ]; then
        info "Baue und starte im GPU-Modus..."
    else
        info "Baue und starte im CPU-Modus..."
    fi
    # COMPOSE_FILE in .env selects the GPU override (remember_gpu_mode)
    docker compose up -d --build || { error "Build/Start fehlgeschlagen"; exit 1; }

    wait_for_services
}

########################################
# Stop the application
########################################
do_stop() {
    echo ""
    info "Stoppe die Anwendung..."
    docker compose down
    success "Anwendung gestoppt"
    echo ""
}

########################################
# Show status
########################################
do_status() {
    echo ""
    echo -e "${CYAN}=============================================="
    echo "  Protokollierungsassistenz - Status"
    echo -e "==============================================${NC}"
    echo ""

    # Check if containers exist
    if ! docker compose ps -q 2>/dev/null | grep -q .; then
        echo "Die Anwendung ist nicht gestartet."
        echo ""
        echo "Starten mit: ./setup.sh"
        return
    fi

    echo "Container-Status:"
    docker compose ps
    echo ""

    # Check health
    if curl -sf "http://localhost:${PORT_FRONTEND}/health" > /dev/null 2>&1; then
        echo -e "${GREEN}Backend: Erreichbar${NC}"
    else
        echo -e "${RED}Backend: Nicht erreichbar${NC}"
    fi

    if curl -s "http://localhost:${PORT_FRONTEND}" > /dev/null 2>&1; then
        echo -e "${GREEN}Frontend: Erreichbar${NC}"
    else
        echo -e "${RED}Frontend: Nicht erreichbar${NC}"
    fi

    load_env_file "$SECRETS_FILE"
    if [ -n "${LLM_BASE_URL:-}" ] && curl -s -m 5 -o /dev/null -H "Authorization: Bearer ${LLM_API_KEY:-}" "${LLM_BASE_URL%/}/models"; then
        echo -e "${GREEN}LLM (${LLM_BASE_URL}): Erreichbar${NC}"
    else
        echo -e "${RED}LLM (${LLM_BASE_URL:-nicht konfiguriert}): Nicht erreichbar${NC}"
    fi

    echo ""
    echo "URL: $(app_url)"
    echo ""
}

########################################
# Restart the application
########################################
do_restart() {
    echo ""
    info "Starte die Anwendung neu..."
    docker compose restart
    success "Anwendung neu gestartet"
    echo ""

    # Brief wait and check
    sleep 3
    do_status
}

########################################
# Show logs
########################################
do_logs() {
    echo ""
    info "Zeige Live-Logs (Strg+C zum Beenden)..."
    echo ""
    docker compose logs -f
}

########################################
# Cleanup everything
########################################
do_cleanup() {
    echo ""
    warn "ACHTUNG: Dies loescht alle Anwendungsdaten!"
    echo ""
    echo "Folgendes wird entfernt:"
    echo "  - Alle Docker-Container"
    echo "  - Alle Volumes"
    echo "  - Sitzungen, Einstellungen und Sprecherprofile (data/) bleiben erhalten"
    echo ""
    read -p "Sind Sie sicher? (j/N): " -n 1 -r
    echo ""

    if [[ ! $REPLY =~ ^[Jj]$ ]]; then
        echo "Abgebrochen."
        exit 0
    fi

    info "Raeume auf..."
    docker compose down -v --remove-orphans 2>/dev/null
    success "Aufraeumen abgeschlossen"
    echo ""

    read -p "Moechten Sie die Anwendung jetzt neu installieren? (J/n): " -n 1 -r
    echo ""

    if [[ ! $REPLY =~ ^[Nn]$ ]]; then
        do_start
    fi
}

########################################
# Main entry point
########################################
main() {
    local command="${1:-start}"

    case "$command" in
        start|"")
            do_start
            ;;
        stop)
            do_stop
            ;;
        status)
            do_status
            ;;
        restart)
            do_restart
            ;;
        logs)
            do_logs
            ;;
        cleanup)
            do_cleanup
            ;;
        help|--help|-h)
            show_help
            ;;
        *)
            error "Unbekannter Befehl: $command"
            show_help
            exit 1
            ;;
    esac
}

# Run main function
main "$@"
