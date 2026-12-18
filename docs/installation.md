# Installation

Alle Wege laufen in Docker-Containern. Sie unterscheiden sich darin, wo die Images gebaut werden und wer die
Einstellungen anlegt.

| Weg | Geeignet für | Gebaut wird | Braucht |
|---|---|---|---|
| [A. Fertige Images aus einer eigenen Registry](#a-fertige-images-aus-einer-eigenen-registry) | Server im Betrieb (empfohlen) | nichts, die Images kommen aus einer internen Registry | Startpaket, Zugang zur Registry |
| [B. Docker Compose aus dem Quellcode](#b-docker-compose-aus-dem-quellcode) | Server, Entwicklung, eigene Anpassungen | auf dem Rechner selbst | Quellcode, Hugging-Face-Token, Internet beim Bauen |
| [C. Setup-Skript](#c-setup-skript-einzelner-pc-mit-docker-desktop) | einzelner PC mit Docker Desktop, zum Ausprobieren | auf dem Rechner selbst, vom Skript | Quellcode, Hugging-Face-Token, Internet beim Bauen |

In allen drei Fällen gilt: Die Anmeldung geht nur über https. Für den Betrieb gehört ein
[Reverse-Proxy mit Zertifikat](#https-und-reverse-proxy) vor das Frontend.

## Systemanforderungen

| Anforderung | Minimum | Empfohlen |
|-------------|---------|-----------|
| **Speicherplatz** | 30 GB | 50 GB, dazu Platz für Aufnahmen (eine 3-h-Sitzung ≈ 100–200 MB) |
| **Arbeitsspeicher** | 8 GB | 16 GB |
| **Grafikkarte** | keine (CPU-Image, deutlich langsamer) | NVIDIA ab Turing (RTX 20xx) bis Blackwell (RTX 50xx), Treiber ≥ 570, NVIDIA Container Toolkit |
| **Sprachmodell** | ein OpenAI-kompatibler Endpunkt, von diesem Rechner erreichbar | qwen3.8-flash-next, siehe [Sprachmodell](sprachmodell.md) |
| **Internet** | zum Bauen der Images (Wege B und C) | |
| **Betriebssystem** | Windows 10/11, macOS 11+, Linux | Linux (getestet: Debian 12) |

Das GPU-Image ist für NVIDIA Blackwell (sm_120, CUDA 12.8) gebaut und läuft auch auf älteren Karten ab Turing.
macOS unterstützt keine NVIDIA-Grafikkarten.

## A. Fertige Images aus einer eigenen Registry

Auf dem Server wird nichts gebaut; Quellcode und Hugging-Face-Token sind nicht nötig. Die Images enthalten alle
Modelle für Transkription und Sprechererkennung. Wie sie in die Registry kommen, steht unter
[Release](#release-images-für-andere-rechner).

Voraussetzungen: Linux mit NVIDIA-Grafikkarte (Treiber ≥ 570), Docker Engine mit NVIDIA Container Toolkit,
Docker Compose ≥ 2.24 und ein Reverse-Proxy mit Zertifikat.

```bash
tar -xzf protokollierungsassistenz-<version>.tar.gz
cd protokollierungsassistenz-<version>
docker login <registry-adresse>
cp .env.example .env
nano .env                                # LLM_BASE_URL, LLM_MODEL, TRUSTED_PROXY, BRANDING, PUID/PGID
mkdir -p data
docker compose pull                      # ca. 24 GB beim ersten Mal
docker compose up -d
docker compose exec backend python -m auth admin <windows-anmeldename> --name "Vorname Nachname"
```

Braucht das Sprachmodell einen Schlüssel, gehört er als `LLM_API_KEY=…` in eine Datei `secrets.env` im selben
Ordner (`chmod 600`), nicht in `.env`. Die vollständige Anleitung mit https-Proxy, Prüfschritten, Updates und
häufigen Fehlern liegt dem Startpaket bei: [deploy/ANLEITUNG.md](../deploy/ANLEITUNG.md).

## B. Docker Compose aus dem Quellcode

Die Images werden auf dem Rechner selbst gebaut, ohne Setup-Skript. Nötig sind Docker Engine oder Docker Desktop
mit Compose, für den GPU-Betrieb zusätzlich NVIDIA-Treiber ≥ 570 und das
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html).
Die Befehle sind für eine Bash (Linux, macOS, unter Windows WSL oder Git Bash).

**1. Quellcode holen**

```bash
git clone <url-dieses-repositorys> protokollierungsassistenz
cd protokollierungsassistenz
```

**2. Einstellungen in `.env`**

```bash
cp .env.example .env
```

Mindestens anpassen:

- `LLM_BASE_URL`, `LLM_MODEL` und `LLM_EXTRA_BODY`: der externe Endpunkt (siehe [Sprachmodell](sprachmodell.md))
- `PUID` und `PGID`: Ausgabe von `id -u` und `id -g`, damit `./data` dem eigenen Konto gehört
- `TRUSTED_PROXY`: Adresse des Reverse-Proxys (siehe [https und Reverse-Proxy](#https-und-reverse-proxy))
- `BRANDING`: optional ein eigenes Corporate Design (siehe [Betrieb](betrieb.md#corporate-design))

Mit NVIDIA-Grafikkarte zusätzlich diese Zeile, dann gilt jeder `docker compose`-Befehl unten für den GPU-Betrieb:

```bash
COMPOSE_FILE=docker-compose.yml:docker-compose.gpu.yml
```

**3. Geheimnisse außerhalb des Projektordners**

`HF_TOKEN` wird nur beim Bauen gebraucht. Das Hugging-Face-Konto muss die Bedingungen von
`pyannote/speaker-diarization-3.1` und `pyannote/segmentation-3.0` akzeptiert haben. `LLM_API_KEY` bleibt leer,
wenn der Endpunkt keinen Schlüssel braucht.

```bash
mkdir -p ~/.config/protokollierungsassistenz
( umask 077; printf 'HF_TOKEN=%s\nLLM_API_KEY=%s\n' 'hf_…' '' > ~/.config/protokollierungsassistenz/secrets.env )
```

Compose liest diese Datei nicht selbst. Sie wird vor jedem `docker compose up` in die Shell geladen; sonst
startet das Backend ohne LLM-Schlüssel:

```bash
set -a; . ~/.config/protokollierungsassistenz/secrets.env; set +a
```

**4. Bauen und starten**

```bash
mkdir -p data
docker compose up -d --build             # beim ersten Mal 15–40 Minuten
docker compose ps                        # backend wird nach 1–3 Minuten "healthy"
curl -s http://localhost:3000/health     # {"status":"healthy","models_loaded":true,…}
```

**5. Erstes Administratorkonto**

```bash
docker compose exec backend python -m auth admin <windows-anmeldename> --name "Vorname Nachname"
```

Der Befehl gibt ein Einmalpasswort aus (7 Tage gültig). Bei der ersten Anmeldung wird ein eigenes Passwort gesetzt.
Danach in der App unter „Verwaltung“ (Benutzermenü oben rechts) Gruppen und Konten anlegen; ohne Gruppe kann
niemand Sitzungen anlegen.

**6. https**

Reverse-Proxy mit Zertifikat vor Port 3000 und seine Adresse in `TRUSTED_PROXY`, siehe
[https und Reverse-Proxy](#https-und-reverse-proxy). Nur zum Ausprobieren auf demselben Rechner ohne Proxy:
`AUTH_INSECURE_HTTP=1` und `FRONTEND_BIND=127.0.0.1` in `.env`, dann `docker compose up -d` und
`http://localhost:3000` öffnen. Im Betrieb nie setzen.

**Betrieb**

| Aufgabe | Befehl |
|---|---|
| Starten | Geheimnisse laden (Schritt 3), dann `docker compose up -d` |
| Stoppen | `docker compose down` |
| Status | `docker compose ps` |
| Logs | `docker compose logs -f backend` |
| Neue Version | `git pull`, Geheimnisse laden, `docker compose up -d --build` |
| Nach Änderungen an `.env` | `docker compose up -d` (ein `restart` übernimmt neue Werte nicht) |

Alle Daten liegen in `./data` und bleiben bei Updates erhalten; Sicherung siehe [Betrieb](betrieb.md#daten-und-datensicherung).

## C. Setup-Skript (einzelner PC mit Docker Desktop)

Das Skript prüft die Voraussetzungen, fragt die Einstellungen ab, baut die Images und startet die Anwendung.

1. **Anwendung herunterladen:** Auf der Startseite dieses Repositorys auf **„Code“ → „Download ZIP“** klicken
   ([main.zip](../../../archive/refs/heads/main.zip)) und die Datei entpacken (Windows: Rechtsklick → „Alle
   extrahieren …“, macOS: Doppelklick). Danach gibt es einen Ordner `protokollierungsassistenz-main`.
2. **Docker Desktop installieren und starten**
   ([Windows](https://docs.docker.com/desktop/install/windows-install/),
   [macOS](https://docs.docker.com/desktop/install/mac-install/),
   [Linux](https://docs.docker.com/desktop/install/linux-install/)) und warten, bis „Docker Desktop is running“
   angezeigt wird.
3. **Setup-Skript ausführen:**
   - **Windows:** Rechtsklick auf **`setup.ps1`** → **„Mit PowerShell ausführen“**. Bei einer Sicherheitswarnung
     „Weitere Informationen“ → „Trotzdem ausführen“.
   - **macOS / Linux:** Terminal öffnen, `cd /pfad/zu/protokollierungsassistenz`, dann `./setup.sh`.
4. **Einstellungen:** Das Skript fragt nach
   - dem **LLM-Endpunkt** (`LLM_BASE_URL`, z. B. `http://192.168.1.10:8080/v1`) und dem **Modellnamen**
     (siehe [Sprachmodell](sprachmodell.md)) → landen in `.env`,
   - einem **Hugging-Face-Token** (`HF_TOKEN`, nur zum Bauen; das Konto muss die Bedingungen von
     `pyannote/speaker-diarization-3.1` und `pyannote/segmentation-3.0` akzeptiert haben) und dem
     **LLM-API-Schlüssel** → landen in `~/.config/protokollierungsassistenz/secrets.env` (nur für das eigene Konto
     lesbar, außerhalb des Projektordners),
   - der **Nutzung** (`ACCESS_MODE`): *Nur auf diesem PC* (Voreinstellung; Anmeldung ohne https über
     `http://localhost:3000`, aus dem Netzwerk nicht erreichbar) oder *im Netzwerk über den https-Reverse-Proxy der
     IT* (fragt nach `TRUSTED_PROXY` – „lokal“, wenn er auf demselben Rechner läuft – und `PUBLIC_URL`),
   - dem **GPU-Modus**: Das Skript erkennt die Grafikkarte und schreibt bei „Ja“
     `COMPOSE_FILE=docker-compose.yml:docker-compose.gpu.yml` (Windows: `;`) in `.env`.

   Danach baut es die Images (beim ersten Mal 15–40 Minuten), bietet an, das erste Administratorkonto anzulegen,
   und öffnet den Browser.
5. **Verwenden:** auf diesem PC unter **http://localhost:3000** (Anmelden dort nur im Modus „nur auf diesem PC“,
   sonst über die https-Adresse des Proxys).

### Tägliche Nutzung (Setup-Skript)

| Aufgabe | Windows | macOS / Linux |
|---|---|---|
| Starten (nach einem Neustart: erst Docker Desktop starten) | Rechtsklick auf `setup.ps1` → „Mit PowerShell ausführen“ | `./setup.sh` |
| Stoppen | `.\setup.ps1 stop` | `./setup.sh stop` |
| Status, Logs, Neustart | `.\setup.ps1 status` / `logs` / `restart` | `./setup.sh status` / `logs` / `restart` |

### Fehlerbehebung

| Problem | Lösung |
|---|---|
| „Docker is not running“ | Docker Desktop starten und warten, bis es „Running“ zeigt |
| „Not enough disk space“ | vor dem Setup mindestens 25 GB freigeben |
| Die Anwendung ist langsam | Transkription auf der CPU ist deutlich langsamer als auf der GPU; die erste Transkription lädt die Modelle; Docker Desktop braucht 8 GB Arbeitsspeicher oder mehr |
| Logs ansehen | `docker compose logs -f` (Beenden mit `Strg+C`) |
| Alles neu aufsetzen | `docker compose down -v`, dann `./setup.sh` bzw. `.\setup.ps1`. Die Daten in `./data` bleiben erhalten; den Ordner nur löschen, wenn wirklich alle Daten weg sollen |

## https und Reverse-Proxy

Anmeldung und Live-Aufnahme gehen nur über https: Browser geben das Mikrofon nur über https (oder auf `localhost`)
frei. Der Reverse-Proxy leitet auf Port 3000 weiter, setzt `X-Forwarded-For` und `X-Forwarded-Proto` und wird in
`.env` als vertrauenswürdig eingetragen:

```bash
TRUSTED_PROXY=10.1.2.3          # Adresse(n) oder Netz(e) des Proxys, kommagetrennt
```

Läuft der Proxy auf demselben Rechner, ist das die Gateway-Adresse des Docker-Netzes der Anwendung:

```bash
docker network inspect protokollierungsassistenz_default --format '{{range .IPAM.Config}}{{.Gateway}}{{end}}'
```

Beispiel nginx:

```nginx
server {
    listen 443 ssl;
    server_name protokoll.example.de;
    ssl_certificate     /etc/ssl/protokoll.crt;   # Zertifikat der eigenen IT
    ssl_certificate_key /etc/ssl/protokoll.key;
    client_max_body_size 2G;                       # Uploads langer Aufnahmen

    location / {
        proxy_pass http://127.0.0.1:3000;          # Frontend-Container
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;  # Anmeldung nur über https
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_buffering off;                       # Live-Fortschritt (Server-Sent Events)
        proxy_request_buffering off;
        proxy_read_timeout 600s;
    }
}
```

Oder Caddy (holt sich das Zertifikat selbst bzw. nutzt mit `tls internal` eine eigene Zertifizierungsstelle; setzt
`X-Forwarded-For`/`-Proto` selbst):

```
protokoll.example.de {
    reverse_proxy 127.0.0.1:3000 {
        flush_interval -1
    }
}
```

Prüfen: `curl -sk https://protokoll.example.de/api/auth/status` zeigt `"https_ok":true`.

- Port 3000 sollte per Firewall nur für den Proxy erreichbar sein; der Backend-Port ist nicht nach außen
  freigegeben (zur Fehlersuche gibt `docker-compose.debug.yml` ihn auf `127.0.0.1:8010` frei).
- Der Proxy sollte zusätzlich `Strict-Transport-Security` setzen. Die übrigen Sicherheits-Header setzt das Frontend
  selbst (`app/frontend/security-headers.conf`).

## Release: Images für andere Rechner

Fertige Images kommen über eine interne Registry auf andere Rechner (Weg A); dort wird nichts gebaut.

```bash
docker login registry.example.intern
scripts/release.sh registry.example.intern/protokoll            # getestete lokale Images hochladen
scripts/release.sh registry.example.intern/protokoll --build    # vorher neu bauen (braucht HF_TOKEN)
```

Das Skript taggt `protokollierungsassistenz-backend:gpu-<version>` und `protokollierungsassistenz-frontend:<version>`
(dazu `gpu-latest` / `latest`), lädt sie hoch und legt unter `release/` ein **Startpaket** ab: Compose-Datei ohne
Build, `.env`-Vorlage mit Registry und Version, Branding, `VERSION.txt` mit Digests und
[`ANLEITUNG.md`](../deploy/ANLEITUNG.md) für den Ziel-PC. Version: Standard `JJJJ.MM.TT-<commit>`, sonst `--version`.
Eine schon veröffentlichte Version wird nur mit `--force` überschrieben; `--no-push` baut nur das Paket. Die Images
enthalten die PyAnnote-Modelle (Nutzungsbedingungen bei Hugging Face) und gehören deshalb nur in eine interne
Registry.

Die Vorlagen liegen in `deploy/`. Auf dem Ziel-PC genügt für eine neue Version: `VERSION` in `.env` ändern,
`docker compose pull && docker compose up -d`.
