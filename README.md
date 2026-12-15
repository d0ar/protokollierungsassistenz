# Protokollierungsassistenz

Automatic transcription and meeting minutes generation from audio recordings of German municipal meetings.

Automatische Transkription und Protokollerstellung aus Audioaufnahmen von deutschen Kommunalsitzungen.

## Funktionen / Features

Ablauf: **Sitzung anlegen** (Aufnahme + optional Einladung als PDF) → **Transkription** im Hintergrund
(GPU, mit Sprechertrennung) → **Zuordnen** der Sätze zu den Tagesordnungspunkten → **Protokoll** mit
KI-Zusammenfassung pro TOP → **Export**.

- **Sitzungen bleiben erhalten**: Alles liegt auf dem Server (`./data`). Transkription und Zusammenfassungen
  laufen als Jobs weiter, auch wenn der Browser geschlossen ist, und setzen nach einem Neustart automatisch fort.
  Die Startseite listet die letzten Sitzungen; gelöscht wird 7 Tage nach der letzten Änderung.
- **Tagesordnung**: wird mit Originalnummern (`1`, `2.1`, `3a`, `Ö 5`), Gremium und Datum aus der Einladung
  gelesen. Auf der Zuordnungsseite lässt sie sich neu einlesen (auch aus einer neuen Einladung) – ein Dialog
  gleicht alte und neue TOPs ab, damit keine Zuordnung verloren geht. TOPs lassen sich hinzufügen, umbenennen,
  verschieben (Ziehen oder ▲▼), neu durchnummerieren und löschen; gelöschte TOPs liegen im Papierkorb und lassen
  sich wiederherstellen.
- **Automatische Zuordnung**: Sobald Transkript und Tagesordnung vorliegen, ordnet das Sprachmodell die Sätze
  den TOPs zu (ein Aufruf liefert die Satz-IDs, an denen ein TOP beginnt). Eingetragen wird nur in Sätze ohne
  Zuordnung; jede gesetzte Grenze ist markiert (⚠ = ohne Beleg in der Nähe, bitte prüfen). Gemessen an einer
  Handzuordnung (3:56 h, 1728 Sätze): 99,7–99,9 % in ca. 20 s. Erneut auslösbar über „🤖 Automatisch zuordnen“.
- **Zuordnen**: Ansicht nach Absätzen (Sprecherbeiträgen) oder nach **Sätzen**, damit ein TOP-Wechsel mitten im
  Redebeitrag markiert werden kann. Suche mit Trefferzähler, Hervorhebung von Begriffen (Einstellungen),
  Klick auf einen TOP springt zu seinen Abschnitten, Doppelklick spielt ab. Spaltenbreiten sind verschiebbar.
  ↶/↷ (Strg+Z / Strg+Y) machen Zuordnungen und TOP-Änderungen rückgängig; „Kopieren ▾“ kopiert das Transkript
  eines TOP oder das ganze Transkript.
- **Live aufnehmen**: Aufnahme direkt im Browser (auch am Handy), laufend auf dem Server gesichert, mit Pause und
  Fortsetzen nach einer Unterbrechung. Ohne Einladung wird sie als **Diktat** behandelt: Protokolltyp „Diktat“
  (Vermerk mit Anliegen, Kernaussagen, nächsten Schritten), sofort zusammengefasst. „Nur eine Person spricht“
  lässt die Sprechererkennung weg. Mit „Mikrofon + Computer-Ton“ lässt sich eine Videokonferenz vollständig
  mitschneiden (Chrome/Edge). Braucht https – siehe [Live aufnehmen](#live-aufnehmen--live-recording-https).
- **Transkript bearbeiten**: „✎ Bearbeiten“ im Transkriptkopf (Zuordnungs- und Protokollseite). Klick markiert
  Sätze, auch einzelne innerhalb eines Absatzes (Umschalt-Klick: Bereich). Markierte Sätze bekommen einen
  anderen oder einen **neuen Sprecher**, Doppelklick ändert den Text, „✂ Hier teilen“ trennt einen Satz an der
  Schreibmarke, „Löschen“ blendet erfundene Sätze aus. Das Original bleibt erhalten (✎ zeigt es, „Original
  wiederherstellen“), alles lässt sich mit ↶ zurücknehmen. Die Korrekturen gelten für Zusammenfassung, Kopie,
  automatische Zuordnung und Export.
- **Sperre**: Eine Sitzung bearbeitet immer nur ein Browserfenster; andere sehen sie schreibgeschützt (mit Gerät
  und Uhrzeit) und können die Bearbeitung übernehmen.
- **Sprecher**: Seitenleiste mit Namen, Hörprobe pro Sprecher und Redezeit; unbenannte Sprecher sind markiert und
  im Transkript anklickbar. Die Seitenleiste schiebt das Transkript zur Seite; eine Hörprobe springt im
  Transkript an ihre Stelle und rahmt sie ein, damit man aus dem Zusammenhang erkennt, wer spricht. Stimmen können als
  **Sprecherprofil** gespeichert und in späteren Sitzungen automatisch erkannt werden (biometrische Daten –
  siehe unten). Bei von Hand geänderten oder neuen Sprechern wird der Stimm-Fingerabdruck nach dem Bearbeiten
  aus ihren aktuellen Sätzen neu berechnet (kurzer GPU-Job).
- **Protokoll**: Zusammenfassungen erscheinen live, Status pro TOP, „Neu generieren“ nutzt immer den aktuellen
  Prompt, die vorherige Fassung lässt sich wiederherstellen. Veraltete Zusammenfassungen (Prompt, Zuordnung
  oder Protokolltyp geändert) werden markiert.
- **Protokolltypen**: In den Einstellungen lassen sich mehrere benannte Typen (z. B. „Ergebnisprotokoll“) mit
  eigenen Prompts anlegen; ausgewählt wird pro Sitzung oben auf der Protokollseite. „Standard“ ist immer da.
- **Export**: Protokoll als Word, Markdown oder Text; **Audio pro TOP** als MP3 (nur die zugeordneten Abschnitte)
  einzeln oder als ZIP. Word nutzt das Corporate Design oder eine eigene Vorlage.
- **Corporate Design**: Logo, Farben, Schriften, Name und Word-Vorlage kommen aus `branding/<name>/` und werden
  über `BRANDING` in `.env` gewählt (siehe [Corporate Design](#corporate-design)).

### Datenschutz / Privacy

Alle Daten bleiben auf diesem Server (`./data`); nur der Text der Zusammenfassungen geht an den konfigurierten
LLM-Endpunkt. Es gibt keine Telemetrie. **Sprecherprofile** speichern Stimmmerkmale und sind damit biometrische
Daten (Art. 9 DSGVO): Sie entstehen nur, wenn jemand „Als Profil speichern“ wählt, gelten nur in der Gruppe, in der
sie angelegt wurden, und lassen sich in den Einstellungen löschen. Die rechtliche Grundlage (z. B. Einwilligung) liegt beim Betreiber.

Die Anwendung verlangt eine **Anmeldung** (siehe [Anmeldung](#anmeldung--sign-in)). `./data` und Backups gehören auf
einen **verschlüsselten Datenträger** (LUKS, BitLocker): Die Anwendung selbst verschlüsselt die gespeicherten Daten
nicht, und wer Zugriff auf den Server hat, kann sie lesen.

Entwürfe für die Datenschutz- und Sicherheitsunterlagen des Betreibers liegen in `docs/datenschutz/`:
[Berechtigungskonzept](docs/datenschutz/berechtigungskonzept.md),
[Datenschutz-Folgenabschätzung](docs/datenschutz/dsfa.md),
[IT-Sicherheitskonzept mit TOMs](docs/datenschutz/it-sicherheitskonzept.md),
[Löschkonzept](docs/datenschutz/loeschkonzept.md).

---

## System Requirements / Systemanforderungen

| Requirement | Minimum | Recommended |
|-------------|---------|-------------|
| **Disk Space** | 30 GB | 50 GB |
| **RAM** | 8 GB | 16 GB |
| **Internet** | Required for building the images | Required for building the images |
| **LLM** | An OpenAI-compatible endpoint (Ollama, vLLM, Strata, …) reachable from this machine | |
| **Operating System** | Windows 10/11, macOS 11+, Linux | - |

### NVIDIA GPU (recommended, Windows/Linux)

The GPU image targets NVIDIA Blackwell (RTX 50xx, sm_120) and also runs on Turing/Ampere/Ada cards. It needs **driver ≥ 570** (CUDA 12.8) and the NVIDIA Container Toolkit. Without a GPU the CPU image is used (much slower).

Das GPU-Image ist fuer NVIDIA Blackwell (RTX 50xx) gebaut und laeuft auch auf aelteren Karten ab Turing. Voraussetzung: **Treiber ≥ 570** und das NVIDIA Container Toolkit.

### Language model / Sprachmodell

The summaries are generated by an **external** OpenAI-compatible LLM endpoint (Ollama, vLLM, Strata, …). This project does not start one. The setup script asks for its URL, model name and API key.

Die Zusammenfassungen erzeugt ein **externer** OpenAI-kompatibler LLM-Endpunkt. Das Setup fragt nach URL, Modellname und API-Schluessel.

---

## Installation

### Step 1: Download the Application

Download the application from GitHub:

Laden Sie die Anwendung von GitHub herunter:

1. Go to the start page of this repository on GitHub ([link](../..)), or download the ZIP directly: [main.zip](../../archive/refs/heads/main.zip)
2. Click the green **"Code"** button
3. Click **"Download ZIP"**
4. Save the file to your computer (e.g., Downloads folder)
5. **Extract the ZIP file:**
   - **Windows:** Right-click the ZIP file → "Extract All..." → Choose a location (e.g., Desktop or Documents)
   - **macOS:** Double-click the ZIP file to extract it

You should now have a folder called `protokollierungsassistenz-main` (or similar).

Sie sollten jetzt einen Ordner namens `protokollierungsassistenz-main` (oder ähnlich) haben.

---

### Step 2: Install Docker Desktop

Docker is required to run the application. Download and install Docker Desktop:

Docker wird benötigt, um die Anwendung auszuführen. Laden Sie Docker Desktop herunter und installieren Sie es:

| Operating System | Download Link |
|------------------|---------------|
| **Windows** | [Download Docker Desktop for Windows](https://docs.docker.com/desktop/install/windows-install/) |
| **macOS** | [Download Docker Desktop for Mac](https://docs.docker.com/desktop/install/mac-install/) |
| **Linux** | [Download Docker Desktop for Linux](https://docs.docker.com/desktop/install/linux-install/) |

After installation, **start Docker Desktop** and wait until it shows "Docker Desktop is running".

Nach der Installation **starten Sie Docker Desktop** und warten Sie, bis "Docker Desktop is running" angezeigt wird.

---

### Step 3: Run the Setup Script

#### Windows

1. Open the folder where you downloaded/extracted the application
2. Find the file **`setup.ps1`**
3. **Right-click** on it and select **"Run with PowerShell"**
4. Follow the on-screen instructions

If you see a security warning, click "Run anyway" or "More info" → "Run anyway".

#### macOS / Linux

1. Open **Terminal** (macOS: Applications → Utilities → Terminal)
2. Navigate to the application folder:
   ```bash
   cd /path/to/protokollierungsassistenz
   ```
3. Run the setup script:
   ```bash
   ./setup.sh
   ```
4. Follow the on-screen instructions

---

### Step 4: Configuration and build

On first start the script asks for

- the **LLM endpoint** (`LLM_BASE_URL`, e.g. `http://192.168.1.10:8080/v1`) and **model name** → stored in `.env`
- a **Hugging Face token** (`HF_TOKEN`, only used while building; the account must have accepted the terms of `pyannote/speaker-diarization-3.1` and `pyannote/segmentation-3.0`) and the **LLM API key** → stored in `~/.config/protokollierungsassistenz/secrets.env` (readable only by you, outside the project folder)

It then **builds** the images locally (15–40 minutes the first time).

Beim ersten Start fragt das Skript nach LLM-Endpunkt und Modell (landet in `.env`) sowie nach Hugging-Face-Token und LLM-API-Schluessel (landen in `~/.config/protokollierungsassistenz/secrets.env`). Danach werden die Images lokal gebaut (beim ersten Mal 15–40 Minuten).

You will see progress messages. When complete, your browser will open automatically.

Sie sehen Fortschrittsmeldungen. Nach Abschluss öffnet sich Ihr Browser automatisch.

---

### Step 5: Start Using the Application

Once setup is complete, the application is available at:

Nach Abschluss des Setups ist die Anwendung verfügbar unter:

**http://localhost:3000**

---

## Daily Usage / Tägliche Nutzung

### Starting the Application

If you restart your computer, you need to start the application again:

Wenn Sie Ihren Computer neu starten, müssen Sie die Anwendung erneut starten:

1. **Start Docker Desktop** (if not running)
2. Run the setup script:
   - **Windows:** Right-click `setup.ps1` → "Run with PowerShell"
   - **macOS/Linux:** Open Terminal in the application folder and run `./setup.sh`

The script will check if the application is already running and open your browser automatically.

Das Skript prüft, ob die Anwendung bereits läuft und öffnet automatisch Ihren Browser.

### Stopping the Application

To stop the application and free up resources:

Um die Anwendung zu stoppen und Ressourcen freizugeben:

- **Windows:** `.\setup.ps1 stop`
- **macOS/Linux:** `./setup.sh stop`

### Other Commands / Weitere Befehle

| Command | Description |
|---------|-------------|
| `./setup.sh status` | Check if services are running / Status der Dienste prüfen |
| `./setup.sh logs` | View live logs / Live-Logs anzeigen |
| `./setup.sh restart` | Restart the application / Anwendung neu starten |

---

## Troubleshooting / Fehlerbehebung

### "Docker is not running"

Make sure Docker Desktop is started and shows "Running" status.

Stellen Sie sicher, dass Docker Desktop gestartet ist und den Status "Running" zeigt.

### "Not enough disk space"

Free up at least 25 GB of disk space before running setup.

Geben Sie mindestens 25 GB Speicherplatz frei, bevor Sie das Setup ausführen.

### Application is slow

- Transcription on CPU is slower than GPU (this is normal)
- First transcription may take longer due to model loading
- Ensure Docker Desktop has enough memory allocated (8 GB+)

### View Logs

To see what's happening:

```bash
docker compose logs -f
```

Press `Ctrl+C` to stop viewing logs.

### Complete Reset

If something goes wrong and you want to start fresh:

```bash
docker compose down -v
./setup.sh  # or .\setup.ps1 on Windows
```

Sessions, settings and speaker profiles live in `./data` and survive this. Delete that
folder only if you really want to remove all data.

Sitzungen, Einstellungen und Sprecherprofile liegen in `./data` und bleiben dabei erhalten.

---

## Anmeldung / Sign-in

Jede Person meldet sich mit einem eigenen Konto an; Benutzername ist der **Windows-Anmeldename**
(Entscheidungen: [`docs/adr/0010`](docs/adr/0010-anmeldung-mit-gruppen-als-arbeitsbereiche.md)).

**Gruppen:** Jede Sitzung gehört einer Gruppe (z. B. „Gremienbüro Kreistag“); nur deren Mitglieder sehen sie,
Administratoren sehen alle (das Öffnen einer fremden Gruppe wird protokolliert). Wer in mehreren Gruppen ist, wählt
die Gruppe beim Anlegen. Jede Gruppe kann eine eigene Aufbewahrungsfrist haben, höchstens
`SESSION_RETENTION_DAYS_MAX`. Sitzungen aus der Zeit vor den Gruppen landen beim ersten Start in der Gruppe
„Allgemein“; Mitglieder trägt ein Administrator ein.

**Verwaltung** (für Administratoren: „👤 Name ▾ → Verwaltung“):
- *Konten*: anlegen (zeigt einmal das Einmalpasswort), Name und Rolle ändern, Passwort zurücksetzen, sperren und
  entsperren, aktive Anmeldungen ansehen und beenden; gesperrte Konten ohne Einträge im Änderungsprotokoll löschen.
- *Gruppen*: anlegen, umbenennen, Mitglieder, Aufbewahrung (warnt mit den betroffenen Sitzungen, bevor eine kürzere
  Frist Sitzungen löscht), auflösen nach Eingabe des Namens.
- *Änderungsprotokoll*: filtern nach Person, Gruppe, Ereignis und Zeitraum.

**Erstes Administratorkonto** (auch der Notfallzugang, wenn alle Administratoren ihr Passwort vergessen haben):

```bash
docker compose exec backend python -m auth admin mmustermann --name "Max Mustermann"
```

Der Befehl gibt ein **Einmalpasswort** aus (7 Tage gültig); bei der ersten Anmeldung wird ein eigenes Passwort
gesetzt. `setup.sh` bietet den Schritt beim ersten Start an.

- Passwörter: mindestens 8 Zeichen, Groß- und Kleinbuchstaben, Ziffer, keine häufig verwendeten; Wechsel nach
  365 Tagen. Ab dem 5. Fehlversuch wächst die Wartezeit (bis 15 Minuten), gesperrt wird nie.
- Ohne „Angemeldet bleiben“ gilt die Anmeldung, bis der Browser geschlossen wird (spätestens 12 h ohne Nutzung),
  mit höchstens `AUTH_REMEMBER_DAYS` (30). Unter „👤 Name ▾ → Meine Anmeldungen“ lassen sich Anmeldungen beenden.
- Läuft die Anmeldung ab, erscheint ein Anmeldefenster über der Seite; die Arbeit (auch eine laufende Aufnahme)
  geht nicht verloren.
- Wichtige Ereignisse (Anmeldungen, Fehlversuche, Konten, angelegte und gelöschte Sitzungen, Sprecherprofile,
  Protokolltypen) stehen im Änderungsprotokoll unter `./data/audit/` (12 Monate). Vor dem Einsatz den Personalrat
  beteiligen.

**Anmelden geht nur über https.** Den Reverse-Proxy (siehe unten) in `.env` als vertrauenswürdig eintragen, damit
die Anwendung dessen Angaben zu Client-Adresse und https glaubt:

```bash
TRUSTED_PROXY=10.1.2.3          # Adresse(n) oder Netz(e) des Proxys, kommagetrennt
```

Läuft der Proxy auf demselben Rechner, ist das die Gateway-Adresse des Docker-Netzes der Anwendung
(`docker network inspect protokollierungsassistenz_default`, Feld `Gateway`). Der Backend-Port ist nicht mehr nach außen freigegeben; Port 3000 sollte per
Firewall nur für den Proxy erreichbar sein. Zur Fehlersuche gibt `docker-compose.debug.yml` das Backend auf
`127.0.0.1:8010` frei.

Der Proxy sollte zusätzlich `Strict-Transport-Security` setzen. Die übrigen Sicherheits-Header (Content-Security-Policy
u. a.) setzt das Frontend selbst (`app/frontend/security-headers.conf`), API-Antworten werden nicht im Browser
zwischengespeichert, die Container-Logs sind begrenzt (`LOG_MAX_SIZE`, `LOG_MAX_FILE`), und das Backend fragt im
Betrieb nicht bei Hugging Face an (`HF_HUB_OFFLINE`).

Beide Container laufen ohne root, ohne Linux-Capabilities und mit nur lesbarem Dateisystem (`read_only` in den
Compose-Dateien). Geschrieben wird nur nach `./data`; temporäre Dateien (Uploads während der Übertragung, Exporte)
liegen in `data/tmp` und damit auf demselben verschlüsselten Datenträger. Das Frontend lauscht im Container auf
Port 8080 (Image `nginx-unprivileged`); wer es ohne die Compose-Dateien betreibt, muss das berücksichtigen.

---

## Auf anderen Rechnern betreiben / Release

Fertige Images kommen über eine interne Registry auf andere Rechner; dort wird nichts gebaut.

```bash
docker login registry.example.intern
scripts/release.sh registry.example.intern/protokoll            # getestete lokale Images hochladen
scripts/release.sh registry.example.intern/protokoll --build    # vorher neu bauen (braucht HF_TOKEN)
```

Das Skript taggt `protokollierungsassistenz-backend:gpu-<version>` und `protokollierungsassistenz-frontend:<version>`
(dazu `gpu-latest` / `latest`), lädt sie hoch und legt unter `release/` ein **Startpaket** ab: Compose-Datei ohne
Build, `.env`-Vorlage mit Registry und Version, Branding, `VERSION.txt` mit Digests und
[`ANLEITUNG.md`](deploy/ANLEITUNG.md) für den Ziel-PC. Version: Standard `JJJJ.MM.TT-<commit>`, sonst `--version`.
Eine schon veröffentlichte Version wird nur mit `--force` überschrieben; `--no-push` baut nur das Paket. Die Images
enthalten die PyAnnote-Modelle (Nutzungsbedingungen bei Hugging Face) und gehören deshalb nur in eine interne Registry.

Die Vorlagen liegen in `deploy/`. Auf dem Ziel-PC genügt für eine neue Version: `VERSION` in `.env` ändern,
`docker compose pull && docker compose up -d`.

---

## Live aufnehmen / Live recording (https)

„🎙 Live aufnehmen“ auf der Startseite nimmt direkt im Browser auf (Pegel, Pause, Mikrofon-Auswahl). Die Aufnahme
wird alle 5 Sekunden auf den Server übertragen; bricht etwas ab (Tab geschlossen, WLAN weg, Handy gesperrt),
steht die Sitzung als „Aufnahme unterbrochen“ in der Liste und lässt sich fortsetzen oder abschließen. Nach dem
Stopp wird transkribiert – ohne Einladung als **Diktat**: sofort zusammengefasst (Protokolltyp „Diktat“), die
Sitzung öffnet auf der Protokollseite. „Nur eine Person spricht“ schaltet die Sprechererkennung ab.

**Videokonferenzen mitschneiden (Computer-Ton):** Mit der Tonquelle „Mikrofon + Computer-Ton“ nimmt die App
zusätzlich auf, was der Rechner abspielt, also die Stimmen der anderen Teilnehmenden. „Computer-Ton auswählen …“
öffnet die Freigabe-Auswahl des Browsers: den Tab der Konferenz (Teams im Browser, Meet, Jitsi …) oder – für
die Teams- oder Zoom-App – den ganzen Bildschirm, jeweils mit eingeschaltetem „Audio teilen“. Das Bild wird nicht
verwendet; Mikrofon und Computer-Ton werden zu einer Tonspur gemischt. Endet die Freigabe während der Aufnahme,
läuft sie mit dem Mikrofon weiter, und der Computer-Ton kann neu gewählt werden.

| Browser | Computer-Ton |
|---|---|
| Chrome, Edge unter Windows | Tab, Fenster oder ganzer Bildschirm (auch Teams- und Zoom-App) |
| Chrome, Edge unter macOS und Linux | sicher nur der Ton eines Browser-Tabs |
| Firefox, Safari, Handy | nicht möglich – dort nur „Nur Mikrofon“ |

Kopfhörer verwenden, sonst nimmt das Mikrofon die anderen ein zweites Mal auf. Alle Teilnehmenden müssen mit der
Aufnahme einverstanden sein (§ 201 StGB).

Browser geben das Mikrofon **nur über https** (oder auf `localhost`) frei. Über `http://<server>:3000` erscheint
statt des Aufnahmeknopfs ein Hinweis. Für die Anmeldung und die Aufnahme gehört ein Reverse-Proxy mit Zertifikat
vor das Frontend (seine Adresse in `TRUSTED_PROXY`, siehe [Anmeldung](#anmeldung--sign-in)), z. B. nginx:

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

oder Caddy (holt sich das Zertifikat selbst bzw. nutzt mit `tls internal` eine eigene Zertifizierungsstelle;
setzt `X-Forwarded-For`/`-Proto` selbst):

```
protokoll.example.de {
    reverse_proxy 127.0.0.1:3000 {
        flush_interval -1
    }
}
```

---

## Corporate Design

Das Aussehen kommt aus einem Ordner unter `branding/`, gewählt in `.env`:

```bash
BRANDING=mein-design   # Ordner unter branding/; Voreinstellung: standard
```

Danach `docker compose up -d` (kein Neubau nötig). Mitgeliefert ist `standard` (bisheriges blaues Aussehen). Ein
eigenes Design: Ordner kopieren, `theme.json` (Name, Farben, Schriften, Logo,
Favicon, Fuß, Word-Export) und Dateien anpassen. Liegt dort eine `vorlage.docx`, füllt der Word-Export sie
(Platzhalter `{{titel}}`, `{{gremium}}`, `{{datum}}`, `{{ort}}`, `{{protokolltyp}}`, `{{inhalt}}`); sonst baut er
das Dokument im Design der `theme.json`. Details: [`branding/README.md`](branding/README.md).

## Denkmodus des Sprachmodells / LLM thinking mode

Reasoning models such as Qwen3 "think" before answering. The thinking tokens count
against `LLM_MAX_TOKENS` and delay the first visible text. Measured on an RTX 5090
test setup (Strata, `qwen3.8-flash-next-iq3_s`, 15 minutes of a real council session,
128 sentences):

| Thinking | first text after | finished after |
|----------|------------------|----------------|
| on       | 27 s             | 29 s           |
| off      | 2 s              | 6 s            |

The summaries were of comparable quality. **Current setting: thinking off**, set in `.env`:

```bash
LLM_EXTRA_BODY='{"chat_template_kwargs": {"enable_thinking": false}}'
```

Remove the line (or leave it empty) to let the model think again. The parameter is
understood by vLLM, llama.cpp-based servers and Strata; other servers may ignore it.

Reasoning-Modelle wie Qwen3 „denken“ vor der Antwort. Auf dem Testsystem ist das
Denken **ausgeschaltet** (siehe oben): erster Text nach 2 s statt 27 s bei vergleichbarer
Qualität. Zum Wieder-Einschalten die Zeile `LLM_EXTRA_BODY` aus der `.env` entfernen.

## GPU Mode (Windows/Linux)

1. Install NVIDIA driver ≥ 570 and the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html)
2. Run the setup script - it detects the GPU (name, compute capability, driver)
3. Choose "Yes" when asked about GPU mode

Check that transcription really runs on the GPU: `scripts/smoke-test-gpu.sh [audio-file]`.

If the GPU is shared with a local LLM and runs out of memory, lower `WHISPER_BATCH_SIZE` in `.env`.

The transcription models are freed after `WHISPER_IDLE_UNLOAD_SECONDS` (default 300) without a
transcription and loaded again for the next one (7–20 s). Measured on the RTX 5090 with
`WHISPER_BATCH_SIZE=8`: 3.0 GB GPU memory while loaded and idle, 0.6 GB after freeing (CUDA runtime of
the process), up to 7.8 GB during a transcription. `0` keeps them loaded.

macOS does not support NVIDIA GPUs.

---

## Reporting Issues & Feedback

Found a bug? Have a feature request? We'd love to hear from you!

Haben Sie einen Fehler gefunden? Haben Sie einen Funktionswunsch? Wir freuen uns über Ihr Feedback!

### How to Report an Issue

1. Go to the **Issues** page of this repository ([link](../../issues))
2. Click **"New Issue"**
3. Include the following information:
   - Your operating system (Windows/macOS/Linux)
   - What you were trying to do
   - What happened (error message, screenshot if possible)
   - Steps to reproduce the problem

### Feature Requests

Have an idea for improving the application? Create an issue and describe:
- What feature you'd like to see
- Why it would be helpful for your work

---

## For Developers

<details>
<summary>Click to expand developer documentation</summary>

### Overview

This application provides a web-based workflow for generating meeting minutes (Sitzungsprotokolle) from audio recordings:

1. **Upload** - create a session with the recording and optionally the invitation PDF
2. **Transcribe** - persistent GPU job: WhisperX (sentences with timestamps) + PyAnnote (speakers, voice embeddings)
3. **Assign** - assign sentences to agenda items (TOPs)
4. **Summarize** - persistent LLM jobs per TOP, streamed to the browser
5. **Export** - protocol (DOCX/MD/TXT) and audio per TOP

Domain terms: `CONTEXT.md`. Decisions: `docs/adr/`. Requirements of the 2026-12 expansion:
`docs/anforderungen-ausbau.md`. Frontend working state: `docs/state-schema.md`.

### Project Structure

```
protokollierungsassistenz/
├── app/
│   ├── frontend/          # React + TypeScript web application (src/lib: pure logic, tested)
│   └── backend/           # FastAPI backend (sessions, jobs, transcription, summaries, exports)
│       ├── constraints.txt   # exact dependency versions verified on the RTX 5090
│       └── tests/            # pytest, no ML stack needed
├── scripts/
│   ├── release.sh         # publishes the images to a registry and builds the start bundle
│   ├── smoke-test-gpu.sh  # checks that transcription really runs on the GPU
│   └── e2e/               # browser tests of the whole workflow (Playwright)
├── branding/              # corporate designs (theme.json, logo, fonts, optional Word template)
├── docs/                  # ADRs, requirements, state schema
├── .github/workflows/     # tests (backend, frontend)
└── docker-compose.yml     # local build and run (+ docker-compose.gpu.yml)
```

### Tests

```bash
# Backend (no GPU/ML stack needed; ffmpeg required for the audio export tests)
cd app/backend && pip install -r requirements-test.txt && PA_SKIP_MODELS=1 python -m pytest -q

# Frontend
cd app/frontend && npm ci && npm run lint && npm run typecheck && npm test

# GPU smoke test against the running stack
scripts/smoke-test-gpu.sh path/to/recording.mp3

# Browser tests (Playwright, against the https address; each script header shows how to run it)
docker compose exec backend python -m auth admin e2eadmin    # fresh one-time password -> ADMIN_OTP
# sign-in and test group for all older scripts: scripts/e2e/e2e_signin.py
# afterwards reset e2eadmin again, so the scripted password does not stay active
```

### Updating dependencies

Both images install the backend with `-c constraints.txt`, i.e. the exact versions that
were verified on the target GPU. To update: relax/raise versions in `pyproject.toml`,
build without constraints, run `scripts/smoke-test-gpu.sh` and the tests, then refresh
`constraints.txt` from `docker compose exec backend python -m pip freeze` (without
torch, torchaudio, `nvidia-*`, triton, pip, uv, setuptools, wheel) and `uv lock`.

### Development Setup

#### 1. LLM endpoint

Any OpenAI-compatible server works (Ollama, vLLM, Strata, …). Set `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY` (see `app/backend/.env.example`).

#### 2. Backend

```bash
cd app/backend

# Install dependencies with uv
uv sync

# Set environment variables
export HF_TOKEN=your_huggingface_token

# Run development server
uv run uvicorn main:app --port 8010
```

The backend runs on `http://localhost:8010`. Create an account with `DATA_DIR=data uv run python -m auth admin <name>`;
signing in from the dev server works without https because the browser talks to the backend on `localhost`.

#### 3. Frontend

```bash
cd app/frontend

# Install dependencies
npm install

# Run development server
npm run dev
```

The frontend runs on `http://localhost:5173`.

### Building Docker Images Locally

The HuggingFace token is passed as a BuildKit secret and never stored in the image:

```bash
set -a; . ~/.config/protokollierungsassistenz/secrets.env; set +a
docker compose build                                                    # CPU
docker compose -f docker-compose.yml -f docker-compose.gpu.yml build    # GPU (CUDA 12.8, torch cu128)
```

### Environment Variables

| Variable             | Description                                         | Default                     |
| -------------------- | --------------------------------------------------- | --------------------------- |
| `HF_TOKEN`           | HuggingFace token (build only, BuildKit secret)     | -                           |
| `WHISPER_MODEL`      | Whisper model (baked into the image at build time; another one needs `HF_HUB_OFFLINE=0`) | `large-v3-turbo`            |
| `WHISPER_DEVICE`     | Device for inference (`cuda`, `cpu`, `auto`)        | `auto`                      |
| `WHISPER_BATCH_SIZE` | Batch size for transcription                        | `16`                        |
| `WHISPER_LANGUAGE`   | Language code                                       | `de`                        |
| `WHISPER_IDLE_UNLOAD_SECONDS` | Free the transcription models after this idle time (0 = keep loaded) | `300` |
| `LLM_BASE_URL`       | External LLM endpoint (OpenAI-compatible)           | -                           |
| `LLM_MODEL`          | Model name on that endpoint                         | -                           |
| `LLM_API_KEY`        | LLM key (server-side only, from the secrets file)   | -                           |

The shipped prompts (protocol type „Standard“) live in `app/backend/prompt_*.txt`. The API key is held server-side and is never sent to the browser.

### API Endpoints

Sessions, jobs and settings are stored under `DATA_DIR` (`./data`, see `docs/adr/0002`, `0005` and `0010`); settings and
speaker profiles of a group under `./data/groups/<id>/`. Members (and administrators) reach `/api/groups/{g}/…`; all
other groups answer 404.

| Endpoint                                   | Method     | Description                                              |
| ------------------------------------------ | ---------- | -------------------------------------------------------- |
| `/health`                                  | GET        | Health check (200 once the models are loaded); no sign-in needed |
| `/api/auth/status` · `/login` · `/logout`  | GET · POST · POST | Sign-in state · sign in (`username`, `password`, `remember`; https only) · sign out. All other endpoints answer 401 without the sign-in cookie |
| `/api/auth/password`                       | POST       | Change own password (`current`, `new`); ends the other sign-ins |
| `/api/auth/signins` · `/{id}`              | GET · DELETE | Own sign-ins · end one                                  |
| `/api/admin/accounts` · `/{name}` · `/{name}/reset` | GET, POST · PATCH, DELETE · POST | Accounts (administrators): list, create (returns a one-time password) · name, role, lock, delete · new one-time password |
| `/api/admin/accounts/{name}/signins` · `/api/admin/signins/{id}` | GET · DELETE | Sign-ins of an account · end one |
| `/api/admin/audit`                         | GET        | Audit log (`actor`, `event`, `group`, `since`, `until`, `limit`; `more` if there are older entries) |
| `/api/groups`                              | GET        | Groups of the signed-in person (administrators: all, with `member`) |
| `/api/sessions/{id}/group`                 | POST       | Move a session to another group (administrators)         |
| `/api/admin/groups` · `/{id}` · `/{id}/members` | GET, POST · PATCH · PUT | Groups: list, create · rename, retention (`retention_days`, `standard_retention`) · set members |
| `/api/admin/groups/{id}/retention-preview?days=` · `/{id}/delete` | GET · POST | Sessions a new retention would delete · dissolve with all sessions (`confirm_name`) |
| `/api/sessions`                            | GET / POST | Sessions of one's groups (`?group=`) / create one (`audio`, optional `invitation` PDF, `title`, `protocol_type_id`, `single_speaker`, `speaker_name`, `group_id`) and queue its transcription |
| `/api/sessions/{id}`                       | GET / DELETE | Session with transcription job and active jobs / delete everything of it |
| `/api/sessions/{id}/transcript`            | GET        | Sentence-level transcript (`sentences[]`)                |
| `/api/sessions/{id}/audio`                 | GET        | Recording (supports Range requests)                      |
| `/api/sessions/{id}/invitation`            | GET / PUT  | Invitation PDF                                           |
| `/api/sessions/{id}/state`                 | GET / PUT  | Frontend working state with revision (409 on conflict)   |
| `/api/sessions/{id}/jobs`                  | GET        | Jobs of the session                                      |
| `/api/sessions/{id}/events`                | GET        | Server-Sent Events: job snapshots and streamed text      |
| `/api/jobs/{id}` · `/api/jobs/{id}/cancel` | GET · POST | Job status · cancel                                      |
| `/api/groups/{g}/settings`                 | GET / PUT  | Highlight terms and protocol types of a group, prompt hashes per type |
| `/api/groups/{g}/protocol-types` · `/{id}` | POST · PATCH, DELETE | Create (optionally as copy) · rename / change prompts, delete |
| `/api/groups/{g}/protocol-types/default` · `/{id}/reset` | PUT · POST | Default type for new sessions · restore the shipped prompts ("standard", "diktat") |
| `/api/sessions/{id}/extract-tops`          | POST       | Agenda (number + title), committee and date from the stored invitation |
| `/api/sessions/{id}/summaries`             | GET        | Summaries per TOP-ID (incl. previous version, live text) |
| `/api/sessions/{id}/summaries/{top}/generate` | POST    | Queue a (re)generation with the current prompt (streamed via `/events`) |
| `/api/sessions/{id}/summaries/{top}` · `…/restore` · `…/cancel` | PUT · POST · POST | Edit · restore previous version · cancel |
| `/api/sessions/{id}/export/audio/{top}`    | GET        | MP3 of one TOP (assigned blocks, 64 kbit/s mono)         |
| `/api/sessions/{id}/export/audio.zip`      | GET        | MP3s of all TOPs                                         |
| `/api/sessions/{id}/export/protocol.{docx,md,txt}` | GET | Protocol                                                 |
| `/api/sessions/{id}/speakers`              | GET        | Per speaker: linked profile, best profile match, `pending` while the fingerprint is recomputed |
| `/api/recordings`                          | POST       | Start a live recording (form: `mime`, `title`, `invitation`, `protocol_type_id`, `single_speaker`, `speaker_name`) |
| `/api/sessions/{id}/recording/chunks?part=&seq=` | POST | Append a chunk (raw body); repeated chunks are ignored, a gap answers 409 with `expected` |
| `/api/sessions/{id}/recording/parts`       | POST       | New part after an interruption (own container header) |
| `/api/sessions/{id}/recording/finish`      | POST       | Join the parts into MP3 and start the transcription |
| `/api/sessions/{id}/speaker-embeddings`    | POST       | Recompute fingerprints of speakers changed by hand (GPU job; `job: null` if none) |
| `/api/sessions/{id}/speakers/{spk}/profile` | POST / DELETE | Save speaker as / add to a profile · unlink           |
| `/api/groups/{g}/speaker-profiles` · `/{id}` · `/{id}/merge` | GET · PATCH, DELETE · POST | Profile management of a group |
| `/api/sessions/{id}/speaker-profiles`      | GET        | Profiles of the session's group                          |
| `/api/sessions/{id}/agenda-extraction`     | GET        | Agenda extracted by the backend job after the upload (or null) |
| `/api/sessions/{id}/auto-assign`           | POST       | Start an automatic assignment (`mode`: fill / replace)   |
| `/api/sessions/{id}/auto-assignment` · `…/applied` | GET · POST | Latest result (or null) · mark as applied        |
| `/api/sessions/{id}/lock` · `…/lock/release` | POST · POST | Acquire / heartbeat / takeover · release (session lock) |
| `/api/extract-tops`                        | POST       | Extract TOPs from an uploaded PDF                        |

| Variable                 | Description                                      | Default |
| ------------------------ | ------------------------------------------------ | ------- |
| `DATA_DIR`               | Sessions, jobs, settings                         | `data`  |
| `SESSION_RETENTION_DAYS` | Delete sessions this long after their last change (standard for groups) | `7`     |
| `SESSION_RETENTION_DAYS_MAX` | Longest retention a group may get            | = standard |
| `LLM_CONCURRENCY`        | Parallel LLM jobs                                | `2`     |
| `LLM_MAX_TOKENS`         | Completion budget (reasoning models think within it) | `8192` |
| `LLM_EXTRA_BODY`         | JSON merged into LLM requests, e.g. `{"chat_template_kwargs": {"enable_thinking": false}}` | - |
| `SPEAKER_AUTO_THRESHOLD` / `SPEAKER_SUGGEST_THRESHOLD` | Cosine similarity for automatic naming / suggestion | `0.80` / `0.60` |
| `LLM_CONTEXT_TOKENS`     | Context window for the automatic assignment (else read from `/v1/models`) | auto / `32768` |
| `PUID` / `PGID`          | User the backend runs as (owner of `./data`)     | `1000`  |
| `BRANDING`               | Folder under `branding/` mounted into frontend and backend (compose) | `standard` |
| `TRUSTED_PROXY`          | Reverse proxy whose `X-Forwarded-For`/`-Proto` are believed (IPs/networks, comma-separated) | - |
| `AUTH_REMEMBER_DAYS`     | Longest "angemeldet bleiben" (max. 30, 0 = off)  | `30`    |
| `AUTH_INSECURE_HTTP`     | `1`: allow signing in over plain http (development only) | `0` |
| `PASSWORD_EXTRA_WORDS`   | Local words that are no password (district, towns), spaces/commas | - |
| `PASSWORD_MAX_AGE_DAYS`  | Password expiry (0 = never)                      | `365`   |
| `AUDIT_RETENTION_DAYS`   | Keep audit log entries this long                 | `365`   |
| `LOG_MAX_SIZE` / `LOG_MAX_FILE` | Container logs: size per file, number of files (compose) | `10m` / `3` |
| `HF_HUB_OFFLINE`         | `1`: no requests to Hugging Face at runtime (models are in the image); `0` only to change `WHISPER_MODEL` without a new image | `1` |

### Technology Stack

**Frontend:**
- React 19 with TypeScript
- Vite
- Tailwind CSS
- Vitest + Testing Library, typescript-eslint

**Backend:**
- FastAPI (Server-Sent Events for job progress and streamed text)
- WhisperX `large-v3-turbo` (speech-to-text, sentence segmentation, word timestamps)
- PyAnnote 3 (speaker diarization and voice embeddings)
- External OpenAI-compatible LLM (agenda extraction, summaries)
- ffmpeg (audio export), python-docx (Word export)
- Persistence: JSON files under `DATA_DIR` (no database)

</details>

---

## Acknowledgements

<a href="http://hpi.de/kisz">
  <img src="app/frontend/public/logos/logo_bmftr_de.png" alt="BMFTR Logo" width="170">
</a>

The [AI Service Centre Berlin Brandenburg](http://hpi.de/kisz) is funded by the [Federal Ministry of Research, Technology and Space](https://www.bmbf.de/) under the funding code 16IS22092.
