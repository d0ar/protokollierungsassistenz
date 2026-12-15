#
# Protokollierungsassistenz - Setup Script for Windows
# Intelligentes Setup-Skript fuer nicht-technische Benutzer
#
# Verwendung:
#   .\setup.ps1           # Anwendung starten (Standard)
#   .\setup.ps1 stop      # Anwendung stoppen
#   .\setup.ps1 status    # Status anzeigen
#   .\setup.ps1 restart   # Anwendung neu starten
#   .\setup.ps1 logs      # Live-Logs anzeigen
#   .\setup.ps1 cleanup   # Alle Daten loeschen und neu starten
#   .\setup.ps1 help      # Hilfe anzeigen
#

param(
    [Parameter(Position=0)]
    [string]$Command = "start"
)

$ErrorActionPreference = "Continue"

# Get script directory
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir

# Read KEY=VALUE lines of an env file into the process environment
function Import-EnvFile([string]$Path) {
    if (-not (Test-Path $Path)) { return }
    foreach ($line in Get-Content $Path) {
        if ($line -match '^\s*(export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)$') {
            $key = $Matches[2]
            $value = $Matches[3].Trim()
            if ($value.Length -ge 2 -and (($value[0] -eq "'" -and $value[-1] -eq "'") -or ($value[0] -eq '"' -and $value[-1] -eq '"'))) {
                $value = $value.Substring(1, $value.Length - 2)
            } else {
                $value = ($value -replace '\s+#.*$', '').Trim()   # trailing " # comment" as in docker compose
            }
            [Environment]::SetEnvironmentVariable($key, $value, "Process")
        }
    }
}

# Non-secret configuration (.env) - created from .env.example on first start
Import-EnvFile ".env"

# Secrets (HF_TOKEN for the build, LLM_API_KEY at runtime) live outside the project
$SECRETS_FILE = if ($env:SECRETS_FILE) { $env:SECRETS_FILE } else { Join-Path $env:USERPROFILE ".config\protokollierungsassistenz\secrets.env" }

# Locally built Docker images (see docker-compose.yml)
$FRONTEND_IMAGE = if ($env:FRONTEND_IMAGE) { $env:FRONTEND_IMAGE } else { "protokollierungsassistenz/frontend:local" }
$BACKEND_CPU_IMAGE = if ($env:BACKEND_IMAGE) { $env:BACKEND_IMAGE } else { "protokollierungsassistenz/backend:cpu" }
$BACKEND_GPU_IMAGE = if ($env:BACKEND_GPU_IMAGE) { $env:BACKEND_GPU_IMAGE } else { "protokollierungsassistenz/backend:gpu" }

# Ports used by the application
$PORT_FRONTEND = if ($env:PORT_FRONTEND) { $env:PORT_FRONTEND } else { 3000 }
$PORT_BACKEND = if ($env:PORT_BACKEND) { $env:PORT_BACKEND } else { 8010 }

# Global state
$script:USE_GPU = $false
$script:MissingItems = @()

# Print colored messages (German)
function Write-Info { Write-Host "[INFO] " -ForegroundColor Blue -NoNewline; Write-Host $args }
function Write-Success { Write-Host "[OK] " -ForegroundColor Green -NoNewline; Write-Host $args }
function Write-Warn { Write-Host "[WARNUNG] " -ForegroundColor Yellow -NoNewline; Write-Host $args }
function Write-Err { Write-Host "[FEHLER] " -ForegroundColor Red -NoNewline; Write-Host $args }

#######################################
# Show help message
#######################################
function Show-Help {
    Write-Host ""
    Write-Host "==============================================" -ForegroundColor Cyan
    Write-Host "  Protokollierungsassistenz - Hilfe" -ForegroundColor Cyan
    Write-Host "==============================================" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Verwendung: .\setup.ps1 [BEFEHL]"
    Write-Host ""
    Write-Host "Befehle:"
    Write-Host "  (ohne)     Anwendung starten oder fortsetzen"
    Write-Host "  stop       Anwendung stoppen"
    Write-Host "  status     Status der Dienste anzeigen"
    Write-Host "  restart    Anwendung neu starten"
    Write-Host "  logs       Live-Logs anzeigen (Strg+C zum Beenden)"
    Write-Host "  cleanup    Alle Daten loeschen und neu starten"
    Write-Host "  help       Diese Hilfe anzeigen"
    Write-Host ""
    Write-Host "Beispiele:"
    Write-Host "  .\setup.ps1           # Normale Installation/Start"
    Write-Host "  .\setup.ps1 status    # Pruefen ob alles laeuft"
    Write-Host "  .\setup.ps1 logs      # Fehlersuche mit Logs"
    Write-Host ""
}

#######################################
# Check if Docker is installed and running
#######################################
function Test-Docker {
    Write-Info "Ueberpruefe Docker-Installation..."

    $dockerInstalled = Get-Command docker -ErrorAction SilentlyContinue
    if (-not $dockerInstalled) {
        Write-Err "Docker ist nicht installiert!"
        Write-Host ""
        Write-Host "Bitte installieren Sie Docker Desktop:"
        Write-Host "  https://docs.docker.com/desktop/install/windows-install/"
        Write-Host ""
        return $false
    }

    try {
        $null = docker info 2>&1
        if ($LASTEXITCODE -ne 0) {
            throw "Docker not running"
        }
    } catch {
        Write-Err "Docker ist installiert, aber nicht gestartet!"
        Write-Host ""
        Write-Host "Bitte starten Sie Docker Desktop und versuchen Sie es erneut."
        return $false
    }

    Write-Success "Docker ist installiert und laeuft"
    return $true
}

#######################################
# Check if a Docker image exists locally
#######################################
function Test-ImageExists {
    param([string]$ImageName)

    try {
        $null = docker image inspect $ImageName 2>&1
        return $LASTEXITCODE -eq 0
    } catch {
        return $false
    }
}

#######################################
# Smart disk space check
#######################################
function Test-DiskSpace {
    Write-Info "Ueberpruefe verfuegbaren Speicherplatz..."

    # Calculate required space based on what's already downloaded
    $requiredGB = 3  # Base runtime buffer
    $script:MissingItems = @()

    if (-not (Test-ImageExists $BACKEND_CPU_IMAGE) -and -not (Test-ImageExists $BACKEND_GPU_IMAGE)) {
        $requiredGB += 20
        $script:MissingItems += "Backend-Image bauen (~15GB inkl. Build-Cache)"
    }

    if (-not (Test-ImageExists $FRONTEND_IMAGE)) {
        $requiredGB += 1
        $script:MissingItems += "Frontend-Image bauen (~1GB)"
    }

    # Get available disk space
    $drive = (Get-Location).Drive.Name
    $disk = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='${drive}:'" -ErrorAction SilentlyContinue
    if (-not $disk) {
        $disk = Get-WmiObject Win32_LogicalDisk -Filter "DeviceID='${drive}:'"
    }
    $availableGB = [math]::Floor($disk.FreeSpace / 1GB)

    if ($script:MissingItems.Count -eq 0) {
        Write-Success "Alle Images bereits gebaut"
        Write-Success "Verfuegbarer Speicherplatz: ${availableGB}GB (nur ~3GB benoetigt)"
        return $true
    }

    Write-Host "  Noch zu bauen:"
    foreach ($item in $script:MissingItems) {
        Write-Host "    - $item"
    }
    Write-Host ""

    if ($availableGB -lt $requiredGB) {
        Write-Err "Nicht genuegend Speicherplatz!"
        Write-Host ""
        Write-Host "  Verfuegbar: ${availableGB}GB"
        Write-Host "  Benoetigt:  ${requiredGB}GB"
        Write-Host ""
        Write-Host "Bitte geben Sie Speicherplatz frei und versuchen Sie es erneut."
        return $false
    }

    Write-Success "Speicherplatz OK (${availableGB}GB verfuegbar, ~${requiredGB}GB benoetigt)"
    return $true
}

#######################################
# Check RAM
#######################################
function Test-RAM {
    Write-Info "Ueberpruefe verfuegbaren Arbeitsspeicher..."

    $computerSystem = Get-CimInstance Win32_ComputerSystem -ErrorAction SilentlyContinue
    if (-not $computerSystem) {
        $computerSystem = Get-WmiObject Win32_ComputerSystem
    }
    $totalRAMGB = [math]::Floor($computerSystem.TotalPhysicalMemory / 1GB)

    if ($totalRAMGB -lt 8) {
        Write-Warn "Wenig Arbeitsspeicher erkannt (${totalRAMGB}GB). Empfohlen: 8GB+"
        Write-Host "  Die Anwendung koennte langsam laufen."
    } else {
        Write-Success "Arbeitsspeicher OK (${totalRAMGB}GB verfuegbar)"
    }
    return $true
}

#######################################
# Check if a port is in use
#######################################
function Test-PortInUse {
    param([int]$Port)

    try {
        $connection = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
        return $null -ne $connection
    } catch {
        return $false
    }
}

#######################################
# Get process using a port
#######################################
function Get-PortProcess {
    param([int]$Port)

    try {
        $connection = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($connection) {
            $process = Get-Process -Id $connection.OwningProcess -ErrorAction SilentlyContinue
            if ($process) {
                return "$($process.ProcessName) (PID: $($process.Id))"
            }
        }
    } catch {
        # Ignore errors
    }
    return "Unbekannter Prozess"
}

#######################################
# Kill process using a port
#######################################
function Stop-PortProcess {
    param([int]$Port)

    try {
        $connection = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($connection) {
            Stop-Process -Id $connection.OwningProcess -Force -ErrorAction SilentlyContinue
            return $true
        }
    } catch {
        # Ignore errors
    }
    return $false
}

#######################################
# Check for port conflicts
#######################################
function Test-Ports {
    Write-Info "Ueberpruefe Port-Verfuegbarkeit..."

    $conflicts = @()
    $conflictPorts = @()

    # Check each port (but ignore if our own containers are using them)
    # the backend port is not published any more (ADR-0010)
    foreach ($port in @($PORT_FRONTEND)) {
        if (Test-PortInUse $port) {
            # Check if it's our own Docker container
            $isOurContainer = $false
            $composePs = docker compose ps 2>&1
            if ($composePs -match ":${port}->") {
                $isOurContainer = $true
            }

            if (-not $isOurContainer) {
                $processInfo = Get-PortProcess $port
                $conflicts += "Port $port`: $processInfo"
                $conflictPorts += $port
            }
        }
    }

    if ($conflicts.Count -eq 0) {
        Write-Success "Port verfuegbar ($PORT_FRONTEND)"
        return $true
    }

    Write-Warn "Port-Konflikte erkannt!"
    Write-Host ""
    foreach ($conflict in $conflicts) {
        Write-Host "  - $conflict"
    }
    Write-Host ""

    $response = Read-Host "Sollen die Ports automatisch freigegeben werden? (j/N)"

    if ($response -match "^[Jj]$") {
        foreach ($port in $conflictPorts) {
            Write-Info "Gebe Port $port frei..."
            if (Stop-PortProcess $port) {
                Write-Success "Port $port freigegeben"
            } else {
                Write-Err "Konnte Port $port nicht freigeben"
                Write-Host "  Bitte beenden Sie den Prozess manuell und versuchen Sie es erneut."
                return $false
            }
        }
        Start-Sleep -Seconds 1  # Give processes time to release ports
        return $true
    } else {
        Write-Host ""
        Write-Host "Bitte beenden Sie die konfliktierenden Prozesse manuell im Task-Manager."
        return $false
    }
}

#######################################
# Check for existing installation
#######################################
function Test-ExistingInstallation {
    # Check if docker compose containers exist
    $containers = docker compose ps -q 2>&1

    if (-not $containers -or $containers.Count -eq 0) {
        return $true  # No existing installation, continue
    }

    # Check container states
    $runningContainers = docker compose ps --status running -q 2>&1
    $runningCount = if ($runningContainers) { @($runningContainers).Count } else { 0 }

    $composePs = docker compose ps 2>&1
    $unhealthyCount = ($composePs | Select-String "unhealthy").Count

    $exitedContainers = docker compose ps --status exited -q 2>&1
    $exitedCount = if ($exitedContainers) { @($exitedContainers).Count } else { 0 }

    $services = docker compose config --services 2>$null
    $expectedCount = if ($services) { @($services).Count } else { 2 }

    # GPU installations from before COMPOSE_FILE was remembered
    if (-not $env:COMPOSE_FILE -and (Test-Path ".env")) {
        $backendImage = docker compose ps backend --format "{{.Image}}" 2>$null
        if ($backendImage -match ":gpu") {
            Set-EnvValue "COMPOSE_FILE" "docker-compose.yml;docker-compose.gpu.yml"
            Write-Info "GPU-Modus erkannt und in .env gemerkt"
        }
    }

    # All healthy and running
    if ($runningCount -ge $expectedCount -and $unhealthyCount -eq 0) {
        Write-Host ""
        Write-Host "Die Anwendung laeuft bereits!" -ForegroundColor Green
        Write-Host ""
        Write-Host "  Adresse: $(Get-AppUrl)"
        Write-Host ""
        Write-Host "Optionen:"
        Write-Host "  1. Browser oeffnen"
        Write-Host "  2. Anwendung neu starten"
        Write-Host "  3. Anwendung stoppen"
        Write-Host "  4. Status anzeigen"
        Write-Host "  5. Nichts tun (beenden)"
        Write-Host ""
        $choice = Read-Host "Ihre Wahl (1/2/3/4/5)"

        switch ($choice) {
            "1" {
                Open-AppInBrowser
                exit 0
            }
            "2" {
                Invoke-Restart
                exit 0
            }
            "3" {
                Invoke-Stop
                exit 0
            }
            "4" {
                Show-Status
                exit 0
            }
            default {
                exit 0
            }
        }
    }

    # Some containers exist but not all healthy - partial/failed installation
    if ($exitedCount -gt 0 -or $unhealthyCount -gt 0 -or $runningCount -lt $expectedCount) {
        Write-Host ""
        Write-Warn "Es wurde eine unvollstaendige Installation gefunden!"
        Write-Host ""
        Write-Host "Container-Status:"
        docker compose ps 2>&1 | Select-Object -First 10
        Write-Host ""
        Write-Host "Optionen:"
        Write-Host "  1. Aufraeumen und neu starten (empfohlen)"
        Write-Host "  2. Versuchen, bestehende Container zu reparieren"
        Write-Host "  3. Abbrechen"
        Write-Host ""
        $choice = Read-Host "Ihre Wahl (1/2/3)"

        switch ($choice) {
            "1" {
                Write-Info "Raeume bestehende Container auf..."
                docker compose down --remove-orphans 2>&1 | Out-Null
                Write-Success "Aufgeraeumt. Starte neu..."
                return $true  # Continue with fresh setup
            }
            "2" {
                Write-Info "Versuche Container zu reparieren..."
                docker compose up -d 2>&1 | Out-Null
                Wait-ForServices
                exit 0
            }
            default {
                exit 0
            }
        }
    }

    return $true
}

#######################################
# Ensure .env with the LLM endpoint exists
#######################################
# .env is written as UTF-8 without BOM (docker compose reads it)
function Write-EnvLines([string[]]$Lines) {
    $path = Join-Path (Get-Location) ".env"
    [System.IO.File]::WriteAllLines($path, $Lines, (New-Object System.Text.UTF8Encoding($false)))
}

function Set-EnvValue([string]$Key, [string]$Value) {
    $lines = @(Get-Content ".env")
    $found = $false
    $pattern = "^" + [regex]::Escape($Key) + "="
    $lines = @($lines | ForEach-Object {
        if ($_ -match $pattern) { $found = $true; "$Key=$Value" } else { $_ }
    })
    if (-not $found) { $lines += "$Key=$Value" }
    Write-EnvLines $lines
    [Environment]::SetEnvironmentVariable($Key, $Value, "Process")
}

function Remove-EnvValue([string]$Key) {
    $pattern = "^" + [regex]::Escape($Key) + "="
    $lines = @(Get-Content ".env" | Where-Object { $_ -notmatch $pattern })
    Write-EnvLines $lines
    [Environment]::SetEnvironmentVariable($Key, $null, "Process")
}

#######################################
# Access and sign-in (ADR-0010): signing in needs https or a local-only installation
#######################################
# ACCESS_MODE in .env: "local" = only this computer, http://localhost (AUTH_INSECURE_HTTP=1,
# port bound to 127.0.0.1); "proxy" = in the network behind the IT's https reverse proxy.
function Initialize-Access {
    $mode = $env:ACCESS_MODE
    if (-not $mode) {
        # installations from before this setting
        if ($env:TRUSTED_PROXY) { $mode = "proxy" }
        elseif ($env:AUTH_INSECURE_HTTP -eq "1") { $mode = "local" }
    }
    if (-not $mode) {
        Write-Host ""
        Write-Host "Wie soll die Anwendung genutzt werden? Anmelden geht nur ueber https oder lokal."
        Write-Host "  1. Nur auf diesem Rechner (Einzelplatz oder Test): http://localhost:$PORT_FRONTEND"
        Write-Host "  2. Im Netzwerk ueber den https-Reverse-Proxy der IT"
        $choice = Read-Host "Ihre Wahl (1/2) [1]"
        $mode = if ($choice -eq "2") { "proxy" } else { "local" }
    }

    if ($mode -eq "local") {
        Set-EnvValue "ACCESS_MODE" "local"
        Set-EnvValue "FRONTEND_BIND" "127.0.0.1"
        Set-EnvValue "AUTH_INSECURE_HTTP" "1"
        Write-Success "Zugriff: nur auf diesem Rechner (http://localhost:$PORT_FRONTEND)"
        return
    }

    Set-EnvValue "ACCESS_MODE" "proxy"
    Remove-EnvValue "FRONTEND_BIND"
    Remove-EnvValue "AUTH_INSECURE_HTTP"
    if (-not $env:TRUSTED_PROXY -or -not $env:PUBLIC_URL) {
        Write-Host ""
        Write-Host "Adresse des Reverse-Proxys (IP oder Netz, kommagetrennt). Laeuft er auf diesem Rechner,"
        Write-Host "geben Sie ""lokal"" ein - die Adresse wird dann nach dem Start ermittelt."
        $proxy = Read-Host "Proxy [$($env:TRUSTED_PROXY)]"
        if ($proxy) { $env:TRUSTED_PROXY = $proxy }
        $url = Read-Host "https-Adresse der Anwendung, z. B. https://protokoll.example.intern [$($env:PUBLIC_URL)]"
        if ($url) { $env:PUBLIC_URL = $url }
    }
    if (-not $env:TRUSTED_PROXY) {
        Write-Warn "Kein Reverse-Proxy eingetragen: Anmelden ist erst moeglich, wenn TRUSTED_PROXY in .env gesetzt ist."
        Set-EnvValue "TRUSTED_PROXY" ""
    } elseif ($env:TRUSTED_PROXY -ne "lokal") {
        Set-EnvValue "TRUSTED_PROXY" $env:TRUSTED_PROXY
    }
    if ($env:PUBLIC_URL) { Set-EnvValue "PUBLIC_URL" $env:PUBLIC_URL }
    $shown = if ($env:TRUSTED_PROXY -eq "lokal") { "auf diesem Rechner (Adresse wird nach dem Start ermittelt)" } elseif ($env:TRUSTED_PROXY) { $env:TRUSTED_PROXY } else { "(noch nicht eingetragen)" }
    Write-Success "Zugriff: im Netzwerk ueber den Reverse-Proxy $shown"
}

# Proxy on this computer: it reaches nginx through the gateway of the app's Docker network.
function Resolve-LocalProxy {
    if ($env:ACCESS_MODE -ne "proxy" -or $env:TRUSTED_PROXY -ne "lokal") { return }
    $id = docker compose ps -q frontend 2>$null
    $gateway = if ($id) { docker inspect -f "{{range .NetworkSettings.Networks}}{{.Gateway}}{{end}}" $id 2>$null } else { $null }
    if (-not $gateway) {
        Write-Warn "Gateway des Docker-Netzes nicht gefunden - TRUSTED_PROXY bitte in .env von Hand setzen."
        return
    }
    Set-EnvValue "TRUSTED_PROXY" "$gateway"
    Write-Info "Reverse-Proxy auf diesem Rechner: TRUSTED_PROXY=$gateway"
    docker compose up -d backend 2>&1 | Out-Null
    # the recreated backend needs a moment before it answers again
    Start-Sleep -Seconds 2
    for ($i = 0; $i -lt 120; $i++) {
        try {
            $response = Invoke-WebRequest -Uri "http://localhost:$PORT_FRONTEND/health" -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
            if ($response.StatusCode -eq 200) { return }
        } catch { }
        Start-Sleep -Seconds 1
    }
    Write-Warn "Backend antwortet nach dem Neustart noch nicht - .\setup.ps1 status"
}

# Address people open in the browser
function Get-AppUrl {
    if ($env:ACCESS_MODE -eq "proxy") {
        if ($env:PUBLIC_URL) { return $env:PUBLIC_URL }
        return "https://<Adresse des Reverse-Proxys>"
    }
    return "http://localhost:$PORT_FRONTEND"
}

function Open-AppInBrowser {
    $url = Get-AppUrl
    if ($url -notmatch "<") { Start-Process $url }
}

# GPU mode is remembered in .env (COMPOSE_FILE), so every docker compose call uses it
function Save-GpuMode {
    if ($script:USE_GPU) {
        Set-EnvValue "COMPOSE_FILE" "docker-compose.yml;docker-compose.gpu.yml"
    } else {
        Remove-EnvValue "COMPOSE_FILE"
    }
}

function Initialize-Config {
    if (-not (Test-Path ".env")) {
        Copy-Item ".env.example" ".env"
        Write-Info ".env aus .env.example angelegt"
    }
    Import-EnvFile ".env"
    if (-not $env:LLM_BASE_URL -or -not $env:LLM_MODEL -or $env:LLM_BASE_URL -eq "http://localhost:8080/v1") {
        Write-Host ""
        Write-Host "Das Sprachmodell (LLM) laeuft separat, z. B. in Ollama, vLLM oder Strata."
        $url = Read-Host "URL des LLM-Endpunkts (OpenAI-kompatibel, z. B. http://192.168.1.10:8080/v1) [$($env:LLM_BASE_URL)]"
        $model = Read-Host "Modellname [$($env:LLM_MODEL)]"
        if ($url) { $env:LLM_BASE_URL = $url }
        if ($model) { $env:LLM_MODEL = $model }
        Set-EnvValue "LLM_BASE_URL" $env:LLM_BASE_URL
        Set-EnvValue "LLM_MODEL" $env:LLM_MODEL
    }
    Write-Success "LLM: $($env:LLM_MODEL) @ $($env:LLM_BASE_URL)"
}

#######################################
# Load secrets (HF_TOKEN, LLM_API_KEY)
#######################################
function Initialize-Secrets {
    if (-not (Test-Path $SECRETS_FILE)) {
        Write-Host ""
        Write-Info "Geheimnisse werden in $SECRETS_FILE abgelegt."
        Write-Host "  HF_TOKEN: Hugging-Face-Token mit akzeptierten Bedingungen fuer"
        Write-Host "            pyannote/speaker-diarization-3.1 und pyannote/segmentation-3.0"
        Write-Host "  LLM_API_KEY: Schluessel des LLM-Endpunkts (leer lassen, falls keiner noetig)"
        $hf = Read-Host "HF_TOKEN" -AsSecureString
        $key = Read-Host "LLM_API_KEY" -AsSecureString
        $plainHf = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($hf))
        $plainKey = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($key))
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $SECRETS_FILE) | Out-Null
        Set-Content -Path $SECRETS_FILE -Value @("HF_TOKEN=$plainHf", "LLM_API_KEY=$plainKey") -Encoding UTF8
        Write-Success "Geheimnisse gespeichert"
    }
    Import-EnvFile $SECRETS_FILE
    if (-not $env:HF_TOKEN -and -not (Test-ImageExists $BACKEND_CPU_IMAGE) -and -not (Test-ImageExists $BACKEND_GPU_IMAGE)) {
        Write-Err "HF_TOKEN fehlt in $SECRETS_FILE - wird zum Bauen des Backend-Images benoetigt."
        return $false
    }
    return $true
}

#######################################
# Check that the LLM endpoint answers
#######################################
function Test-LLM {
    Write-Info "Ueberpruefe LLM-Endpunkt..."
    $url = $env:LLM_BASE_URL.TrimEnd('/') + "/models"
    try {
        $resp = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 10 -Headers @{ Authorization = "Bearer $($env:LLM_API_KEY)" }
        if ($resp.Content -match [regex]::Escape("`"$($env:LLM_MODEL)`"")) {
            Write-Success "LLM erreichbar, Modell $($env:LLM_MODEL) vorhanden"
        } else {
            Write-Warn "LLM erreichbar, aber Modell $($env:LLM_MODEL) nicht in /models gelistet"
        }
    } catch {
        $code = $_.Exception.Response.StatusCode.value__
        if ($code -eq 401 -or $code -eq 403) {
            Write-Warn "LLM erreichbar, aber der API-Schluessel wird abgelehnt (HTTP $code)."
        } else {
            Write-Warn "LLM-Endpunkt $($env:LLM_BASE_URL) nicht erreichbar. Zusammenfassungen funktionieren erst, wenn er laeuft."
        }
    }
}

#######################################
# Check for NVIDIA GPU
#######################################
function Test-GPU {
    $script:USE_GPU = $false

    Write-Info "Ueberpruefe NVIDIA GPU..."

    # Step 1: Detect NVIDIA GPU via Windows device manager (reliable, no nvidia-smi needed)
    $nvidiaGPU = $null
    $nvidiaGPU = Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | Where-Object { $_.Name -match "NVIDIA" } | Select-Object -First 1
    if (-not $nvidiaGPU) {
        $nvidiaGPU = Get-WmiObject Win32_VideoController -ErrorAction SilentlyContinue | Where-Object { $_.Name -match "NVIDIA" } | Select-Object -First 1
    }

    if (-not $nvidiaGPU) {
        Write-Info "Keine NVIDIA GPU im System gefunden, verwende CPU-Modus"
        return
    }

    Write-Success "NVIDIA GPU erkannt: $($nvidiaGPU.Name)"

    # Step 2: Verify NVIDIA driver works via nvidia-smi
    $nvidiaSmiCmd = Get-Command nvidia-smi -ErrorAction SilentlyContinue
    if ($nvidiaSmiCmd) {
        Write-Host "  Pruefe NVIDIA-Treiber ($($nvidiaSmiCmd.Source))..."
        $tempOut = Join-Path $env:TEMP "nvsmi_out.txt"
        $tempErr = Join-Path $env:TEMP "nvsmi_err.txt"
        try {
            $proc = Start-Process -FilePath $nvidiaSmiCmd.Source -NoNewWindow -Wait -PassThru -RedirectStandardOutput $tempOut -RedirectStandardError $tempErr
            if ($proc.ExitCode -ne 0) {
                $errMsg = ""
                if (Test-Path $tempErr) { $errMsg = (Get-Content $tempErr -Raw -ErrorAction SilentlyContinue).Trim() }
                Write-Warn "nvidia-smi fehlgeschlagen (Exit-Code: $($proc.ExitCode))"
                if ($errMsg) { Write-Host "  $errMsg" }
                Write-Host "  Treiber-Update empfohlen: https://www.nvidia.com/Download/index.aspx"
            } else {
                Write-Success "NVIDIA-Treiber OK"
            }
        } catch {
            Write-Warn "nvidia-smi konnte nicht ausgefuehrt werden: $($_.Exception.Message)"
        } finally {
            Remove-Item $tempOut -ErrorAction SilentlyContinue
            Remove-Item $tempErr -ErrorAction SilentlyContinue
        }
    } else {
        Write-Warn "nvidia-smi nicht gefunden - Treiberstatus konnte nicht geprueft werden"
    }

    # Step 3: Ask user about GPU mode
    Write-Host ""
    Write-Host "GPU-Modus bietet deutlich schnellere Transkription."
    # default: the mode of the last start (COMPOSE_FILE in .env)
    if ($env:COMPOSE_FILE -match "gpu") {
        $response = Read-Host "Moechten Sie den GPU-Modus verwenden? (J/n)"
        $wantGpu = -not ($response -match "^[Nn]$")
    } else {
        $response = Read-Host "Moechten Sie den GPU-Modus verwenden? (j/N)"
        $wantGpu = $response -match "^[Jj]$"
    }

    if ($wantGpu) {
        $dockerInfo = docker info 2>&1
        if ($dockerInfo -match "nvidia") {
            $script:USE_GPU = $true
            Write-Success "GPU-Modus aktiviert"
        } else {
            Write-Warn "NVIDIA Container Toolkit moeglicherweise nicht konfiguriert"
            Write-Host "  Fuer GPU-Modus stellen Sie sicher, dass Docker Desktop GPU-Unterstuetzung hat."
            Write-Host "  Siehe: https://docs.docker.com/desktop/gpu/"
            Write-Host ""
            $continue = Read-Host "GPU-Modus trotzdem versuchen? (j/N)"
            if ($continue -match "^[Jj]$") {
                $script:USE_GPU = $true
            } else {
                Write-Host "  Fahre mit CPU-Modus fort..."
            }
        }
    }
}

#######################################
# Wait for services to be ready
#######################################
function Wait-ForServices {
    Write-Host ""
    Write-Info "Warte auf Dienste..."
    Write-Host "Das System laedt KI-Modelle. Dies kann einige Minuten dauern."
    Write-Host ""

    $maxWait = 600  # 10 minutes
    $waitCount = 0
    $ready = $false

    while ($waitCount -lt $maxWait) {
        try {
            $response = Invoke-WebRequest -Uri "http://localhost:$PORT_FRONTEND/health" -UseBasicParsing -TimeoutSec 2 -ErrorAction SilentlyContinue
            if ($response.StatusCode -eq 200) {
                $ready = $true
                break
            }
        } catch {
            # Service not ready yet
        }

        # Show progress every 15 seconds
        if ($waitCount % 15 -eq 0) {
            Write-Host "  Laedt noch... (${waitCount}s vergangen)"
        }

        Start-Sleep -Seconds 1
        $waitCount++
    }

    if (-not $ready) {
        Write-Host ""
        Write-Err "Dienste konnten nicht gestartet werden!"
        Write-Host ""
        Show-FailureDiagnostics
        return $false
    }

    Write-Host ""
    Write-Success "Anwendung ist bereit!"
    Resolve-LocalProxy
    Initialize-Admin
    Show-SuccessMessage
    Open-AppInBrowser
    return $true
}

#######################################
# Show failure diagnostics
#######################################
# First administrator (ADR-0010)
function Initialize-Admin {
    docker compose exec -T backend python -c "import sys; from auth import AccountStore; from storage import data_dir; sys.exit(0 if AccountStore(data_dir()).is_empty() else 1)" 2>$null
    if ($LASTEXITCODE -ne 0) { return }
    Write-Host ""
    Write-Info "Es gibt noch kein Konto. Jetzt das erste Administratorkonto anlegen?"
    $name = Read-Host "Windows-Anmeldename (leer = spaeter)"
    if ($name) {
        docker compose exec backend python -m auth admin $name
        if ($LASTEXITCODE -eq 0) {
            Write-Host "Das Einmalpasswort bitte notieren; bei der ersten Anmeldung wird ein eigenes Passwort gesetzt."
        } else {
            Write-Warn "Konto konnte nicht angelegt werden. Spaeter: docker compose exec backend python -m auth admin <windows-anmeldename>"
        }
    } else {
        Write-Warn "Spaeter anlegen mit: docker compose exec backend python -m auth admin <windows-anmeldename>"
    }
}

function Show-FailureDiagnostics {
    Write-Host "========== Fehlerdiagnose ==========" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "Container-Status:"
    docker compose ps 2>&1
    Write-Host ""
    Write-Host "Letzte Log-Eintraege:"
    docker compose logs --tail=20 2>&1
    Write-Host ""
    Write-Host "========== Moegliche Ursachen ==========" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "1. Nicht genuegend Arbeitsspeicher"
    Write-Host "   -> Schliessen Sie andere Programme"
    Write-Host "   -> Erhoehen Sie Docker-Speicher in Docker Desktop Einstellungen"
    Write-Host ""
    Write-Host "2. Netzwerkprobleme"
    Write-Host "   -> Ueberpruefen Sie Ihre Internetverbindung"
    Write-Host "   -> Der Build braucht Internetzugang (PyPI, Hugging Face)"
    Write-Host ""
    Write-Host "3. Docker-Ressourcen"
    Write-Host "   -> Docker Desktop -> Einstellungen -> Resources"
    Write-Host "   -> Empfohlen: Mindestens 8GB RAM, 4 CPUs"
    Write-Host ""
    Write-Host "Naechste Schritte:"
    Write-Host "  1. .\setup.ps1 logs      # Detaillierte Logs anzeigen"
    Write-Host "  2. .\setup.ps1 cleanup   # Alles loeschen und neu starten"
    Write-Host ""
}

#######################################
# Show success message
#######################################
function Show-SuccessMessage {
    Write-Host ""
    Write-Host "==============================================" -ForegroundColor Cyan
    Write-Host "  Installation erfolgreich!" -ForegroundColor Cyan
    Write-Host "==============================================" -ForegroundColor Cyan
    Write-Host ""
    if ($env:ACCESS_MODE -eq "proxy") {
        Write-Host "Aufruf ueber den https-Reverse-Proxy:"
        Write-Host "  $(Get-AppUrl)" -ForegroundColor Green
        Write-Host ""
        Write-Host "Der Proxy leitet weiter an Port $PORT_FRONTEND dieses Rechners (per Firewall nur fuer ihn freigeben)."
        if (-not $env:TRUSTED_PROXY) { Write-Warn "TRUSTED_PROXY ist noch leer - ohne ihn ist keine Anmeldung moeglich." }
    } else {
        Write-Host "Oeffnen Sie Ihren Browser auf diesem Rechner:"
        Write-Host "  $(Get-AppUrl)" -ForegroundColor Green
        Write-Host ""
        Write-Host "Die Anwendung ist nur auf diesem Rechner erreichbar. Fuer den Zugriff aus dem Netzwerk"
        Write-Host "ACCESS_MODE=proxy in .env setzen (https-Reverse-Proxy) und .\setup.ps1 erneut starten."
    }
    Write-Host ""
    Write-Host "Nuetzliche Befehle:"
    Write-Host "  .\setup.ps1 stop      Anwendung stoppen"
    Write-Host "  .\setup.ps1 status    Status anzeigen"
    Write-Host "  .\setup.ps1 logs      Logs anzeigen"
    Write-Host ""
}

#######################################
# Start the application
#######################################
function Invoke-Start {
    Write-Host ""
    Write-Host "==============================================" -ForegroundColor Cyan
    Write-Host "  Protokollierungsassistenz - Setup" -ForegroundColor Cyan
    Write-Host "==============================================" -ForegroundColor Cyan
    Write-Host ""

    # Pre-flight checks
    if (-not (Test-Docker)) {
        Read-Host "Druecken Sie Enter zum Beenden"
        exit 1
    }

    if (-not (Test-ExistingInstallation)) {
        exit 1
    }

    if (-not (Test-DiskSpace)) {
        Read-Host "Druecken Sie Enter zum Beenden"
        exit 1
    }

    Test-RAM | Out-Null

    if (-not (Test-Ports)) {
        Read-Host "Druecken Sie Enter zum Beenden"
        exit 1
    }

    Test-GPU

    Initialize-Config
    Initialize-Access
    Save-GpuMode
    if (-not (Initialize-Secrets)) {
        Read-Host "Druecken Sie Enter zum Beenden"
        exit 1
    }
    Test-LLM

    # Runtime directories (sessions, settings, speaker profiles)
    New-Item -ItemType Directory -Force -Path "data" | Out-Null

    # Start the application
    Write-Host ""
    Write-Info "Starte die Anwendung..."

    Write-Host "Beim ersten Start werden die Images gebaut (15-40 Minuten)."
    Write-Host ""

    if ($script:USE_GPU) {
        Write-Info "Baue und starte im GPU-Modus..."
    } else {
        Write-Info "Baue und starte im CPU-Modus..."
    }
    # COMPOSE_FILE in .env selects the GPU override (Save-GpuMode)
    docker compose up -d --build
    if ($LASTEXITCODE -ne 0) {
        Write-Err "Build/Start fehlgeschlagen"
        Read-Host "Druecken Sie Enter zum Beenden"
        exit 1
    }

    $success = Wait-ForServices

    Write-Host ""
    Read-Host "Druecken Sie Enter zum Schliessen"
}

#######################################
# Stop the application
#######################################
function Invoke-Stop {
    Write-Host ""
    Write-Info "Stoppe die Anwendung..."
    docker compose down
    Write-Success "Anwendung gestoppt"
    Write-Host ""
}

#######################################
# Show status
#######################################
function Show-Status {
    Write-Host ""
    Write-Host "==============================================" -ForegroundColor Cyan
    Write-Host "  Protokollierungsassistenz - Status" -ForegroundColor Cyan
    Write-Host "==============================================" -ForegroundColor Cyan
    Write-Host ""

    # Check if containers exist
    $containers = docker compose ps -q 2>&1
    if (-not $containers -or $containers.Count -eq 0) {
        Write-Host "Die Anwendung ist nicht gestartet."
        Write-Host ""
        Write-Host "Starten mit: .\setup.ps1"
        return
    }

    Write-Host "Container-Status:"
    docker compose ps
    Write-Host ""

    # Check health
    try {
        $response = Invoke-WebRequest -Uri "http://localhost:$PORT_FRONTEND/health" -UseBasicParsing -TimeoutSec 2 -ErrorAction SilentlyContinue
        if ($response.StatusCode -eq 200) {
            Write-Host "Backend: Erreichbar" -ForegroundColor Green
        } else {
            Write-Host "Backend: Nicht erreichbar" -ForegroundColor Red
        }
    } catch {
        Write-Host "Backend: Nicht erreichbar" -ForegroundColor Red
    }

    try {
        $response = Invoke-WebRequest -Uri "http://localhost:$PORT_FRONTEND" -UseBasicParsing -TimeoutSec 2 -ErrorAction SilentlyContinue
        Write-Host "Frontend: Erreichbar" -ForegroundColor Green
    } catch {
        Write-Host "Frontend: Nicht erreichbar" -ForegroundColor Red
    }

    Import-EnvFile $SECRETS_FILE
    try {
        $null = Invoke-WebRequest -Uri ($env:LLM_BASE_URL.TrimEnd('/') + "/models") -UseBasicParsing -TimeoutSec 5 -Headers @{ Authorization = "Bearer $($env:LLM_API_KEY)" } -ErrorAction Stop
        Write-Host "LLM ($($env:LLM_BASE_URL)): Erreichbar" -ForegroundColor Green
    } catch {
        Write-Host "LLM ($($env:LLM_BASE_URL)): Nicht erreichbar" -ForegroundColor Red
    }

    Write-Host ""
    Write-Host "URL: $(Get-AppUrl)"
    Write-Host ""
}

#######################################
# Restart the application
#######################################
function Invoke-Restart {
    Write-Host ""
    Write-Info "Starte die Anwendung neu..."
    docker compose restart
    Write-Success "Anwendung neu gestartet"
    Write-Host ""

    # Brief wait and check
    Start-Sleep -Seconds 3
    Show-Status
}

#######################################
# Show logs
#######################################
function Show-Logs {
    Write-Host ""
    Write-Info "Zeige Live-Logs (Strg+C zum Beenden)..."
    Write-Host ""
    docker compose logs -f
}

#######################################
# Cleanup everything
#######################################
function Invoke-Cleanup {
    Write-Host ""
    Write-Warn "ACHTUNG: Dies loescht alle Anwendungsdaten!"
    Write-Host ""
    Write-Host "Folgendes wird entfernt:"
    Write-Host "  - Alle Docker-Container"
    Write-Host "  - Alle Volumes"
    Write-Host "  - Sitzungen, Einstellungen und Sprecherprofile (data/) bleiben erhalten"
    Write-Host ""
    $response = Read-Host "Sind Sie sicher? (j/N)"

    if ($response -notmatch "^[Jj]$") {
        Write-Host "Abgebrochen."
        return
    }

    Write-Info "Raeume auf..."
    docker compose down -v --remove-orphans 2>&1 | Out-Null
    Write-Success "Aufraeumen abgeschlossen"
    Write-Host ""

    $response = Read-Host "Moechten Sie die Anwendung jetzt neu installieren? (J/n)"

    if ($response -notmatch "^[Nn]$") {
        Invoke-Start
    }
}

#######################################
# Main entry point
#######################################
switch ($Command.ToLower()) {
    "start" {
        Invoke-Start
    }
    "" {
        Invoke-Start
    }
    "stop" {
        Invoke-Stop
    }
    "status" {
        Show-Status
    }
    "restart" {
        Invoke-Restart
    }
    "logs" {
        Show-Logs
    }
    "cleanup" {
        Invoke-Cleanup
    }
    "help" {
        Show-Help
    }
    "--help" {
        Show-Help
    }
    "-h" {
        Show-Help
    }
    default {
        Write-Err "Unbekannter Befehl: $Command"
        Show-Help
        exit 1
    }
}
