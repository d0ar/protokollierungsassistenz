# Protokollierungsassistenz

Automatische Transkription und Protokollerstellung aus Audioaufnahmen von deutschen Kommunalsitzungen.

## Funktionen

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
  mitschneiden (Chrome/Edge). Braucht https – siehe [Live aufnehmen](#live-aufnehmen-https).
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

### Datenschutz

Alle Daten bleiben auf diesem Server (`./data`); nur der Text der Zusammenfassungen geht an den konfigurierten
LLM-Endpunkt. Es gibt keine Telemetrie. **Sprecherprofile** speichern Stimmmerkmale und sind damit biometrische
Daten (Art. 9 DSGVO): Sie entstehen nur, wenn jemand „Als Profil speichern“ wählt, gelten nur in der Gruppe, in der
sie angelegt wurden, und lassen sich in den Einstellungen löschen. Die rechtliche Grundlage (z. B. Einwilligung) liegt beim Betreiber.

Die Anwendung verlangt eine **Anmeldung** (siehe [Anmeldung](#anmeldung)). `./data` und Backups gehören auf
einen **verschlüsselten Datenträger** (LUKS, BitLocker): Die Anwendung selbst verschlüsselt die gespeicherten Daten
nicht, und wer Zugriff auf den Server hat, kann sie lesen.

Entwürfe für die Datenschutz- und Sicherheitsunterlagen des Betreibers liegen in `docs/datenschutz/`:
[Berechtigungskonzept](docs/datenschutz/berechtigungskonzept.md),
[Datenschutz-Folgenabschätzung](docs/datenschutz/dsfa.md),
[IT-Sicherheitskonzept mit TOMs](docs/datenschutz/it-sicherheitskonzept.md),
[Löschkonzept](docs/datenschutz/loeschkonzept.md).

---

## Systemanforderungen

| Anforderung | Minimum | Empfohlen |
|-------------|---------|-----------|
| **Speicherplatz** | 30 GB | 50 GB |
| **Arbeitsspeicher** | 8 GB | 16 GB |
| **Internet** | zum Bauen der Images | zum Bauen der Images |
| **Sprachmodell** | ein OpenAI-kompatibler Endpunkt (Ollama, vLLM, Strata …), von diesem Rechner erreichbar | |
| **Betriebssystem** | Windows 10/11, macOS 11+, Linux | – |

### NVIDIA-Grafikkarte (empfohlen, Windows/Linux)

Das GPU-Image ist für NVIDIA Blackwell (RTX 50xx, sm_120) gebaut und läuft auch auf älteren Karten ab Turing
(Turing, Ampere, Ada). Voraussetzung sind **Treiber ≥ 570** (CUDA 12.8) und das NVIDIA Container Toolkit. Ohne
Grafikkarte wird das CPU-Image verwendet, das deutlich langsamer ist.

### Sprachmodell

Die Zusammenfassungen erzeugt ein **externer** OpenAI-kompatibler LLM-Endpunkt (Ollama, vLLM, Strata …). Dieses
Projekt startet keinen eigenen. URL, Modellname und API-Schlüssel stehen in `.env` und in der Secrets-Datei (das
Setup-Skript fragt danach).

---

## Installation

Es gibt drei Wege. Alle laufen in Docker-Containern; sie unterscheiden sich darin, wo die Images gebaut werden
und wer die Einstellungen anlegt.

| Weg | Geeignet für | Gebaut wird | Braucht |
|---|---|---|---|
| [A. Fertige Images aus einer eigenen Registry](#a-fertige-images-aus-einer-eigenen-registry-server) | Server im Betrieb (empfohlen) | nichts, die Images kommen aus einer eigenen internen Registry | Startpaket, Zugang zur Registry |
| [B. Docker Compose aus dem Quellcode](#b-docker-compose-aus-dem-quellcode) | Server, Entwicklung, eigene Anpassungen | auf dem Rechner selbst | Quellcode, Hugging-Face-Token, Internet beim Bauen |
| [C. Setup-Skript](#c-setup-skript-einzelner-pc-mit-docker-desktop) | einzelner PC mit Docker Desktop, zum Ausprobieren | auf dem Rechner selbst, vom Skript | Quellcode, Hugging-Face-Token, Internet beim Bauen |

In allen drei Fällen gilt: Die Anmeldung geht nur über https. Für den Betrieb gehört ein Reverse-Proxy mit
Zertifikat vor das Frontend, und seine Adresse kommt in `TRUSTED_PROXY` (siehe [Anmeldung](#anmeldung)).

### A. Fertige Images aus einer eigenen Registry (Server)

Auf dem Server wird nichts gebaut; Quellcode und Hugging-Face-Token sind nicht nötig. Die Images enthalten alle
Modelle für Transkription und Sprechererkennung. Wie sie in die Registry kommen und wie das Startpaket entsteht,
steht unter [Auf anderen Rechnern betreiben (Release)](#auf-anderen-rechnern-betreiben-release).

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
häufigen Fehlern liegt dem Startpaket bei: [deploy/ANLEITUNG.md](deploy/ANLEITUNG.md).

### B. Docker Compose aus dem Quellcode

Die Images werden auf dem Rechner selbst gebaut, ohne Setup-Skript. Nötig sind Docker Engine oder Docker Desktop
mit Compose, für den GPU-Betrieb zusätzlich NVIDIA-Treiber ≥ 570 und das NVIDIA Container Toolkit (siehe
[GPU-Betrieb](#gpu-betrieb-windowslinux)). Die Befehle sind für eine Bash (Linux, macOS, unter Windows WSL oder Git Bash).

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

- `LLM_BASE_URL` und `LLM_MODEL`: der externe, OpenAI-kompatible LLM-Endpunkt
- `PUID` und `PGID`: Ausgabe von `id -u` und `id -g`, damit `./data` dem eigenen Konto gehört
- `TRUSTED_PROXY`: Adresse des Reverse-Proxys (siehe [Anmeldung](#anmeldung))
- `BRANDING`: optional ein eigenes Corporate Design (siehe [Corporate Design](#corporate-design))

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

**6. https**

Die Anmeldung geht nur über https: Reverse-Proxy mit Zertifikat vor Port 3000 und seine Adresse in
`TRUSTED_PROXY`. Beispiele für nginx und Caddy stehen unter [Live aufnehmen](#live-aufnehmen-https).
Nur zum Ausprobieren auf demselben Rechner ohne Proxy: `AUTH_INSECURE_HTTP=1` und `FRONTEND_BIND=127.0.0.1` in
`.env`, dann `docker compose up -d` und `http://localhost:3000` öffnen. Im Betrieb nie setzen.

**Betrieb**

| Aufgabe | Befehl |
|---|---|
| Starten | Geheimnisse laden (Schritt 3), dann `docker compose up -d` |
| Stoppen | `docker compose down` |
| Status | `docker compose ps` |
| Logs | `docker compose logs -f backend` |
| Neue Version | `git pull`, Geheimnisse laden, `docker compose up -d --build` |
| Nach Änderungen an `.env` | `docker compose up -d` (ein `restart` übernimmt neue Werte nicht) |

Alle Daten liegen in `./data` und bleiben bei Updates erhalten. Bitte auf einem verschlüsselten Datenträger
ablegen und sichern.

### C. Setup-Skript (einzelner PC mit Docker Desktop)

Das Skript prüft die Voraussetzungen, fragt die Einstellungen ab, baut die Images und startet die Anwendung.

#### Schritt 1: Anwendung herunterladen

1. Die Startseite dieses Repositorys auf GitHub öffnen ([Link](../..)) oder das ZIP direkt herunterladen: [main.zip](../../archive/refs/heads/main.zip)
2. Auf den grünen Knopf **„Code“** klicken
3. **„Download ZIP“** wählen
4. Die Datei speichern (z. B. im Ordner „Downloads“)
5. **ZIP-Datei entpacken:**
   - **Windows:** Rechtsklick auf die ZIP-Datei → „Alle extrahieren …“ → Zielordner wählen (z. B. Desktop oder Dokumente)
   - **macOS:** Doppelklick auf die ZIP-Datei

Danach gibt es einen Ordner `protokollierungsassistenz-main` (oder ähnlich).

---

#### Schritt 2: Docker Desktop installieren

Die Anwendung läuft in Docker. Docker Desktop herunterladen und installieren:

| Betriebssystem | Download |
|----------------|----------|
| **Windows** | [Docker Desktop für Windows](https://docs.docker.com/desktop/install/windows-install/) |
| **macOS** | [Docker Desktop für Mac](https://docs.docker.com/desktop/install/mac-install/) |
| **Linux** | [Docker Desktop für Linux](https://docs.docker.com/desktop/install/linux-install/) |

Nach der Installation **Docker Desktop starten** und warten, bis „Docker Desktop is running“ angezeigt wird.

---

#### Schritt 3: Setup-Skript ausführen

##### Windows

1. Den Ordner mit der entpackten Anwendung öffnen
2. Die Datei **`setup.ps1`** suchen
3. **Rechtsklick** darauf → **„Mit PowerShell ausführen“**
4. Den Anweisungen auf dem Bildschirm folgen

Erscheint eine Sicherheitswarnung: „Trotzdem ausführen“ bzw. „Weitere Informationen“ → „Trotzdem ausführen“.

##### macOS / Linux

1. Ein **Terminal** öffnen (macOS: Programme → Dienstprogramme → Terminal)
2. In den Ordner der Anwendung wechseln:
   ```bash
   cd /pfad/zu/protokollierungsassistenz
   ```
3. Das Setup-Skript starten:
   ```bash
   ./setup.sh
   ```
4. Den Anweisungen auf dem Bildschirm folgen

---

#### Schritt 4: Einstellungen und Bauen

Beim ersten Start fragt das Skript nach:

- dem **LLM-Endpunkt** (`LLM_BASE_URL`, z. B. `http://192.168.1.10:8080/v1`) und dem **Modellnamen** → landen in `.env`
- einem **Hugging-Face-Token** (`HF_TOKEN`, nur zum Bauen; das Konto muss die Bedingungen von `pyannote/speaker-diarization-3.1` und `pyannote/segmentation-3.0` akzeptiert haben) und dem **LLM-API-Schlüssel** → landen in `~/.config/protokollierungsassistenz/secrets.env` (nur für das eigene Konto lesbar, außerhalb des Projektordners)

Danach **baut** es die Images lokal (beim ersten Mal 15–40 Minuten). Das Skript zeigt Fortschrittsmeldungen und
öffnet am Ende automatisch den Browser.

Außerdem fragt es einmal, **wie die Anwendung genutzt wird** (landet als `ACCESS_MODE` in `.env`):

1. **Nur auf diesem PC** (Voreinstellung): Die Anmeldung geht ohne https über `http://localhost:3000`
   (`AUTH_INSECURE_HTTP=1`), und die Anwendung ist aus dem Netzwerk nicht erreichbar (`FRONTEND_BIND=127.0.0.1`).
2. **Im Netzwerk über den https-Reverse-Proxy der IT**: Das Skript fragt nach der Adresse des Proxys
   (`TRUSTED_PROXY`; läuft er auf demselben Rechner, „lokal“ eingeben, dann ermittelt das Skript die Adresse nach
   dem Start) und nach der https-Adresse der Anwendung (`PUBLIC_URL`), siehe [Anmeldung](#anmeldung).

Wer den GPU-Modus wählt, behält ihn: Das Skript schreibt `COMPOSE_FILE=docker-compose.yml:docker-compose.gpu.yml`
(Windows: `;`) in `.env`, sodass auch ein einfaches `docker compose …` die GPU-Datei nutzt.

---

#### Schritt 5: Anwendung verwenden

Nach Abschluss des Setups ist die Anwendung auf diesem PC erreichbar unter:

**http://localhost:3000**

Anmelden lässt sich dort nur im Modus „nur auf diesem PC“; sonst über die https-Adresse des Proxys. Beim ersten
Start bietet das Skript an, das erste Administratorkonto anzulegen (Einmalpasswort, siehe [Anmeldung](#anmeldung)).

---

## Tägliche Nutzung

Dieser Abschnitt gilt für das Setup-Skript (Weg C). Die Befehle für Weg A stehen in
[deploy/ANLEITUNG.md](deploy/ANLEITUNG.md), die für Weg B unter [Betrieb](#b-docker-compose-aus-dem-quellcode).

### Anwendung starten

Nach einem Neustart des Rechners muss die Anwendung erneut gestartet werden:

1. **Docker Desktop starten** (falls es nicht läuft)
2. Das Setup-Skript ausführen:
   - **Windows:** Rechtsklick auf `setup.ps1` → „Mit PowerShell ausführen“
   - **macOS/Linux:** Terminal im Ordner der Anwendung öffnen und `./setup.sh` ausführen

Das Skript prüft, ob die Anwendung bereits läuft, und öffnet automatisch den Browser.

### Anwendung stoppen

Um die Anwendung zu stoppen und Ressourcen freizugeben:

- **Windows:** `.\setup.ps1 stop`
- **macOS/Linux:** `./setup.sh stop`

### Weitere Befehle

| Befehl | Beschreibung |
|--------|--------------|
| `./setup.sh status` | Status der Dienste prüfen |
| `./setup.sh logs` | Live-Logs anzeigen |
| `./setup.sh restart` | Anwendung neu starten |

---

## Fehlerbehebung

### „Docker is not running“

Docker Desktop muss gestartet sein und den Status „Running“ zeigen.

### „Not enough disk space“

Vor dem Setup mindestens 25 GB Speicherplatz freigeben.

### Die Anwendung ist langsam

- Transkription auf der CPU ist langsamer als auf der GPU (das ist normal)
- Die erste Transkription dauert länger, weil die Modelle geladen werden
- Docker Desktop braucht genug Arbeitsspeicher (8 GB oder mehr)

### Logs ansehen

```bash
docker compose logs -f
```

Mit `Strg+C` beenden.

### Komplett zurücksetzen

Wenn etwas schiefgeht und alles neu aufgesetzt werden soll:

```bash
docker compose down -v
./setup.sh  # unter Windows: .\setup.ps1
```

Sitzungen, Einstellungen und Sprecherprofile liegen in `./data` und bleiben dabei erhalten. Den Ordner nur
löschen, wenn wirklich alle Daten weg sollen.

---

## Daten und Datensicherung

Alle strukturierten Daten liegen in der Datenbank `./data/protokoll.db` (SQLite, siehe
[ADR-0013](docs/adr/0013-strukturierte-daten-in-sqlite.md)): Konten, Gruppen, Anmeldungen, Sitzungen mit Transkript,
Arbeitsstand und Zusammenfassungen, Einstellungen, Sprecherprofile, Jobs und das Änderungsprotokoll. Aufnahmen und
Einladungen bleiben Dateien unter `./data/sessions/<id>/`.

- **Tägliche Kopie:** Das Backend legt einmal am Tag eine in sich stimmige Kopie der Datenbank unter
  `./data/backups/protokoll-JJJJ-MM-TT.db` an und behält die letzten `DB_BACKUP_KEEP` (7). Eine Kopie auf Knopfdruck:
  `docker compose exec backend python -m backup` (`protokoll-manuell-….db`, wird nicht automatisch gelöscht).
  Vor jeder Änderung des Datenbankschemas beim Start entsteht `protokoll-vor-schema-….db`.
- **Auf einen anderen Rechner kopieren:** Die Kopien liegen auf demselben Datenträger wie die Daten. `./data/backups/`
  und für die Aufnahmen `./data/sessions/` gehören zusätzlich in die normale Datensicherung.
- **Zurückspielen:** Anwendung stoppen, `./data/protokoll.db` durch die gewünschte Kopie ersetzen (die Dateien
  `protokoll.db-wal` und `protokoll.db-shm` daneben löschen), starten. Sitzungen, die nach der Kopie angelegt wurden,
  fehlen dann in der Datenbank; ihre Ordner räumt der Start auf.
- Datenbank und Kopien sind nur für den Benutzer des Backends lesbar (`0600`, Ordner `0700`). Gelöschte Einträge
  werden in der Datenbank überschrieben; in den Kopien bleiben sie bis zu deren Löschung (Löschkonzept).

### Update von einer Version vor der Datenbank (Anforderung 43)

Ältere Versionen speicherten alles in JSON-Dateien unter `./data`. Die neue Version startet erst, wenn diese Daten
übernommen sind (das Log nennt dann den Befehl):

```bash
docker compose stop backend frontend
tar czf ~/pa-daten-vor-datenbank.tgz -C . data          # Sicherung
docker compose run --rm --no-deps backend python -m migrate_json --check   # Probelauf, installiert nichts
docker compose run --rm --no-deps backend python -m migrate_json           # Übernahme mit Prüfung
docker compose up -d
```

Die Übernahme liest jede JSON-Datei, bricht bei Unstimmigkeiten (z. B. ein Job einer gelöschten Sitzung) ab, ohne
etwas zu schreiben, und vergleicht danach jeden Datensatz in der Datenbank Feld für Feld mit dem Original. Die
JSON-Dateien bleiben liegen; zurück geht es mit der alten Version. Sind die Daten in der neuen Version geprüft:
`python -m migrate_json --remove-json` zeigt, was gelöscht würde, `--remove-json --yes` löscht.

---

## Anmeldung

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
gesetzt. `setup.sh` und `setup.ps1` bieten den Schritt beim ersten Start an.

- Passwörter: mindestens 8 Zeichen, Groß- und Kleinbuchstaben, Ziffer, keine häufig verwendeten; Wechsel nach
  365 Tagen. Ab dem 5. Fehlversuch wächst die Wartezeit (bis 15 Minuten), gesperrt wird nie.
- Ohne „Angemeldet bleiben“ gilt die Anmeldung, bis der Browser geschlossen wird (spätestens 12 h ohne Nutzung),
  mit höchstens `AUTH_REMEMBER_DAYS` (30). Unter „👤 Name ▾ → Meine Anmeldungen“ lassen sich Anmeldungen beenden.
- Läuft die Anmeldung ab, erscheint ein Anmeldefenster über der Seite; die Arbeit (auch eine laufende Aufnahme)
  geht nicht verloren.
- Wichtige Ereignisse (Anmeldungen, Fehlversuche, Konten, angelegte und gelöschte Sitzungen, Sprecherprofile,
  Protokolltypen) stehen im Änderungsprotokoll in der Datenbank (12 Monate). Vor dem Einsatz den Personalrat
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

## Auf anderen Rechnern betreiben (Release)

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

## Live aufnehmen (https)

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
vor das Frontend (seine Adresse in `TRUSTED_PROXY`, siehe [Anmeldung](#anmeldung)), z. B. nginx:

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

## Denkmodus des Sprachmodells

Reasoning-Modelle wie Qwen3 „denken“ vor der Antwort. Die Denk-Tokens zählen gegen `LLM_MAX_TOKENS` und
verzögern den ersten sichtbaren Text. Gemessen auf einem Testsystem mit RTX 5090 (Strata,
`qwen3.8-flash-next-iq3_s`, 15 Minuten einer echten Ratssitzung, 128 Sätze):

| Denken | erster Text nach | fertig nach |
|--------|------------------|-------------|
| an     | 27 s             | 29 s        |
| aus    | 2 s              | 6 s         |

Die Zusammenfassungen waren von vergleichbarer Qualität. **Aktuelle Einstellung: Denken aus**, gesetzt in `.env`:

```bash
LLM_EXTRA_BODY='{"chat_template_kwargs": {"enable_thinking": false}}'
```

Die Zeile entfernen (oder leer lassen), damit das Modell wieder denkt. Den Parameter verstehen vLLM, Server auf
Basis von llama.cpp und Strata; andere Server ignorieren ihn möglicherweise.

## GPU-Betrieb (Windows/Linux)

1. NVIDIA-Treiber ≥ 570 und das [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html) installieren
2. Das Setup-Skript ausführen – es erkennt die Grafikkarte (Name, Compute Capability, Treiber)
3. Bei der Frage nach dem GPU-Modus „Ja“ wählen

Prüfen, ob die Transkription wirklich auf der GPU läuft: `scripts/smoke-test-gpu.sh [audiodatei]`.

Teilt sich die Grafikkarte den Speicher mit einem lokalen Sprachmodell und reicht er nicht, `WHISPER_BATCH_SIZE`
in `.env` verringern.

Die Transkriptionsmodelle werden nach `WHISPER_IDLE_UNLOAD_SECONDS` (Standard 300) ohne Transkription
freigegeben und für die nächste wieder geladen (7–20 s). Gemessen auf der RTX 5090 mit `WHISPER_BATCH_SIZE=8`:
3,0 GB Grafikspeicher geladen im Leerlauf, 0,6 GB nach dem Freigeben (CUDA-Laufzeit des Prozesses), bis zu
7,8 GB während einer Transkription. `0` lässt sie geladen.

macOS unterstützt keine NVIDIA-Grafikkarten.

---

## Fehler melden und Feedback

Einen Fehler gefunden oder einen Funktionswunsch? Wir freuen uns über Rückmeldungen.

### Fehler melden

1. Die Seite **Issues** dieses Repositorys öffnen ([Link](../../issues))
2. **„New Issue“** klicken
3. Folgendes angeben:
   - Betriebssystem (Windows/macOS/Linux)
   - Was Sie tun wollten
   - Was passiert ist (Fehlermeldung, wenn möglich ein Screenshot)
   - Schritte, mit denen sich das Problem nachstellen lässt

### Funktionswünsche

Eine Idee, wie die Anwendung besser werden kann? Ein Issue anlegen und beschreiben:
- Welche Funktion Sie sich wünschen
- Wobei sie Ihnen in der Arbeit helfen würde

---

## Für Entwickler

<details>
<summary>Aufklappen für die Entwicklerdokumentation</summary>

### Überblick

Die Anwendung bietet einen webbasierten Ablauf, um aus Audioaufnahmen Sitzungsprotokolle zu erstellen:

1. **Hochladen** – Sitzung mit Aufnahme und optional der Einladung als PDF anlegen
2. **Transkribieren** – dauerhafter GPU-Job: WhisperX (Sätze mit Zeitstempeln) + PyAnnote (Sprecher, Stimm-Embeddings)
3. **Zuordnen** – Sätze den Tagesordnungspunkten (TOPs) zuordnen
4. **Zusammenfassen** – dauerhafte LLM-Jobs pro TOP, live an den Browser gestreamt
5. **Exportieren** – Protokoll (DOCX/MD/TXT) und Audio pro TOP

Fachbegriffe: `CONTEXT.md`. Entscheidungen: `docs/adr/`. Anforderungen des Ausbaus 2026-12:
`docs/anforderungen-ausbau.md`. Arbeitsstand des Frontends: `docs/state-schema.md`.

### Projektstruktur

```
protokollierungsassistenz/
├── app/
│   ├── frontend/          # React + TypeScript-Webanwendung (src/lib: reine Logik, getestet)
│   └── backend/           # FastAPI-Backend (Sitzungen, Jobs, Transkription, Zusammenfassungen, Exporte)
│       ├── constraints.txt   # exakte, auf der RTX 5090 geprüfte Versionen der Abhängigkeiten
│       └── tests/            # pytest, ohne ML-Stack
├── scripts/
│   ├── release.sh         # veröffentlicht die Images in einer Registry und baut das Startpaket
│   ├── smoke-test-gpu.sh  # prüft, ob die Transkription wirklich auf der GPU läuft
│   └── e2e/               # Browser-Tests des ganzen Ablaufs (Playwright)
├── branding/              # Corporate Designs (theme.json, Logo, Schriften, optionale Word-Vorlage)
├── deploy/                # Vorlagen für das Startpaket (Compose-Datei, .env-Vorlage, Anleitung)
├── docs/                  # ADRs, Anforderungen, Schema des Arbeitsstands
├── .github/workflows/     # Tests (Backend, Frontend)
└── docker-compose.yml     # lokal bauen und starten (+ docker-compose.gpu.yml)
```

### Tests

```bash
# Backend (ohne GPU/ML-Stack; ffmpeg wird für die Tests des Audio-Exports gebraucht)
cd app/backend && pip install -r requirements-test.txt && PA_SKIP_MODELS=1 python -m pytest -q

# Frontend
cd app/frontend && npm ci && npm run lint && npm run typecheck && npm test

# GPU-Smoke-Test gegen die laufende Anwendung
scripts/smoke-test-gpu.sh pfad/zur/aufnahme.mp3

# Browser-Tests (Playwright, gegen die https-Adresse; der Kopf jedes Skripts zeigt, wie es läuft)
docker compose exec backend python -m auth admin e2eadmin    # neues Einmalpasswort -> ADMIN_OTP
# Anmeldung und Testgruppe für alle älteren Skripte: scripts/e2e/e2e_signin.py
# danach e2eadmin wieder zurücksetzen, damit das Passwort aus dem Skript nicht aktiv bleibt
```

### Abhängigkeiten aktualisieren

Beide Images installieren das Backend mit `-c constraints.txt`, also mit genau den Versionen, die auf der
Ziel-GPU geprüft wurden. Zum Aktualisieren: Versionen in `pyproject.toml` lockern oder anheben, ohne Constraints
bauen, `scripts/smoke-test-gpu.sh` und die Tests ausführen, dann `constraints.txt` aus
`docker compose exec backend python -m pip freeze` erneuern (ohne torch, torchaudio, `nvidia-*`, triton, pip,
uv, setuptools, wheel) und `uv lock` ausführen.

### Entwicklungsumgebung

#### 1. LLM-Endpunkt

Jeder OpenAI-kompatible Server geht (Ollama, vLLM, Strata …). `LLM_BASE_URL`, `LLM_MODEL` und `LLM_API_KEY`
setzen (siehe `app/backend/.env.example`).

#### 2. Backend

```bash
cd app/backend

# Abhängigkeiten mit uv installieren
uv sync

# Umgebungsvariablen setzen
export HF_TOKEN=dein_huggingface_token

# Entwicklungsserver starten
uv run uvicorn main:app --port 8010
```

Das Backend läuft auf `http://localhost:8010`. Ein Konto anlegen mit `DATA_DIR=data uv run python -m auth admin <name>`;
die Anmeldung über den Entwicklungsserver geht ohne https, weil der Browser das Backend auf `localhost` erreicht.

#### 3. Frontend

```bash
cd app/frontend

# Abhängigkeiten installieren
npm install

# Entwicklungsserver starten
npm run dev
```

Das Frontend läuft auf `http://localhost:5173`.

### Docker-Images lokal bauen

Das Hugging-Face-Token wird als BuildKit-Secret übergeben und nie im Image gespeichert:

```bash
set -a; . ~/.config/protokollierungsassistenz/secrets.env; set +a
docker compose build                                                    # CPU
docker compose -f docker-compose.yml -f docker-compose.gpu.yml build    # GPU (CUDA 12.8, torch cu128)
```

### Umgebungsvariablen

| Variable             | Beschreibung                                        | Standard                    |
| -------------------- | --------------------------------------------------- | --------------------------- |
| `HF_TOKEN`           | Hugging-Face-Token (nur beim Bauen, BuildKit-Secret) | -                          |
| `WHISPER_MODEL`      | Whisper-Modell (beim Bauen ins Image übernommen; ein anderes braucht `HF_HUB_OFFLINE=0`) | `large-v3-turbo`            |
| `WHISPER_DEVICE`     | Gerät für die Inferenz (`cuda`, `cpu`, `auto`)      | `auto`                      |
| `WHISPER_BATCH_SIZE` | Batchgröße der Transkription                        | `16`                        |
| `WHISPER_LANGUAGE`   | Sprachcode                                          | `de`                        |
| `WHISPER_IDLE_UNLOAD_SECONDS` | Transkriptionsmodelle nach dieser Leerlaufzeit freigeben (0 = geladen lassen) | `300` |
| `LLM_BASE_URL`       | Externer LLM-Endpunkt (OpenAI-kompatibel)           | -                           |
| `LLM_MODEL`          | Modellname auf diesem Endpunkt                      | -                           |
| `LLM_API_KEY`        | LLM-Schlüssel (nur auf dem Server, aus der Secrets-Datei) | -                     |

Die mitgelieferten Prompts (Protokolltyp „Standard“) liegen in `app/backend/prompt_*.txt`. Der API-Schlüssel
bleibt auf dem Server und wird nie an den Browser geschickt.

### API-Endpunkte

Sitzungen, Jobs und Einstellungen liegen in der Datenbank `DATA_DIR/protokoll.db`, Aufnahmen und Einladungen unter
`DATA_DIR/sessions/<id>/` (siehe `docs/adr/0002`, `0005`, `0010` und `0013`). Mitglieder (und Administratoren)
erreichen `/api/groups/{g}/…`; alle anderen Gruppen antworten mit 404.

| Endpunkt                                   | Methode    | Beschreibung                                             |
| ------------------------------------------ | ---------- | -------------------------------------------------------- |
| `/health`                                  | GET        | Health-Check (200, sobald die Modelle geladen sind); ohne Anmeldung |
| `/api/auth/status` · `/login` · `/logout`  | GET · POST · POST | Anmeldestatus · anmelden (`username`, `password`, `remember`; nur https) · abmelden. Alle anderen Endpunkte antworten ohne Anmelde-Cookie mit 401 |
| `/api/auth/password`                       | POST       | Eigenes Passwort ändern (`current`, `new`); beendet die anderen Anmeldungen |
| `/api/auth/signins` · `/{id}`              | GET · DELETE | Eigene Anmeldungen · eine beenden                      |
| `/api/admin/accounts` · `/{name}` · `/{name}/reset` | GET, POST · PATCH, DELETE · POST | Konten (Administratoren): auflisten, anlegen (liefert ein Einmalpasswort) · Name, Rolle, sperren, löschen · neues Einmalpasswort |
| `/api/admin/accounts/{name}/signins` · `/api/admin/signins/{id}` | GET · DELETE | Anmeldungen eines Kontos · eine beenden |
| `/api/admin/audit`                         | GET        | Änderungsprotokoll (`actor`, `event`, `group`, `since`, `until`, `limit`; `more`, wenn es ältere Einträge gibt) |
| `/api/groups`                              | GET        | Gruppen der angemeldeten Person (Administratoren: alle, mit `member`) |
| `/api/sessions/{id}/group`                 | POST       | Sitzung in eine andere Gruppe verschieben (Administratoren) |
| `/api/admin/groups` · `/{id}` · `/{id}/members` | GET, POST · PATCH · PUT | Gruppen: auflisten, anlegen · umbenennen, Aufbewahrung (`retention_days`, `standard_retention`) · Mitglieder setzen |
| `/api/admin/groups/{id}/retention-preview?days=` · `/{id}/delete` | GET · POST | Sitzungen, die eine neue Aufbewahrungsfrist löschen würde · mit allen Sitzungen auflösen (`confirm_name`) |
| `/api/sessions`                            | GET / POST | Sitzungen der eigenen Gruppen (`?group=`) / eine anlegen (`audio`, optional `invitation`-PDF, `title`, `protocol_type_id`, `single_speaker`, `speaker_name`, `group_id`) und ihre Transkription einreihen |
| `/api/sessions/{id}`                       | GET / DELETE | Sitzung mit Transkriptionsjob und aktiven Jobs / alles davon löschen |
| `/api/sessions/{id}/transcript`            | GET        | Transkript auf Satzebene (`sentences[]`)                 |
| `/api/sessions/{id}/audio`                 | GET        | Aufnahme (mit Range-Anfragen)                            |
| `/api/sessions/{id}/invitation`            | GET / PUT  | Einladungs-PDF                                           |
| `/api/sessions/{id}/state`                 | GET / PUT  | Arbeitsstand des Frontends mit Revision (409 bei Konflikt) |
| `/api/sessions/{id}/jobs`                  | GET        | Jobs der Sitzung                                         |
| `/api/sessions/{id}/events`                | GET        | Server-Sent Events: Job-Stände und gestreamter Text      |
| `/api/jobs/{id}` · `/api/jobs/{id}/cancel` | GET · POST | Job-Status · abbrechen                                   |
| `/api/groups/{g}/settings`                 | GET / PUT  | Hervorhebungsbegriffe und Protokolltypen einer Gruppe, Prompt-Hashes pro Typ |
| `/api/groups/{g}/protocol-types` · `/{id}` | POST · PATCH, DELETE | Anlegen (optional als Kopie) · umbenennen / Prompts ändern, löschen |
| `/api/groups/{g}/protocol-types/default` · `/{id}/reset` | PUT · POST | Standardtyp für neue Sitzungen · mitgelieferte Prompts wiederherstellen („standard“, „diktat“) |
| `/api/sessions/{id}/extract-tops`          | POST       | Tagesordnung (Nummer + Titel), Gremium und Datum aus der gespeicherten Einladung |
| `/api/sessions/{id}/summaries`             | GET        | Zusammenfassungen pro TOP-ID (mit vorheriger Fassung, Live-Text) |
| `/api/sessions/{id}/summaries/{top}/generate` | POST    | (Neu-)Generierung mit dem aktuellen Prompt einreihen (gestreamt über `/events`) |
| `/api/sessions/{id}/summaries/{top}` · `…/restore` · `…/cancel` | PUT · POST · POST | Bearbeiten · vorherige Fassung wiederherstellen · abbrechen |
| `/api/sessions/{id}/export/audio/{top}`    | GET        | MP3 eines TOP (zugeordnete Abschnitte, 64 kbit/s mono)   |
| `/api/sessions/{id}/export/audio.zip`      | GET        | MP3s aller TOPs                                          |
| `/api/sessions/{id}/export/protocol.{docx,md,txt}` | GET | Protokoll                                                |
| `/api/sessions/{id}/speakers`              | GET        | Pro Sprecher: verknüpftes Profil, bester Profiltreffer, `pending`, solange der Fingerabdruck neu berechnet wird |
| `/api/recordings`                          | POST       | Live-Aufnahme starten (Formular: `mime`, `title`, `invitation`, `protocol_type_id`, `single_speaker`, `speaker_name`) |
| `/api/sessions/{id}/recording/chunks?part=&seq=` | POST | Abschnitt anhängen (roher Body); wiederholte Abschnitte werden ignoriert, eine Lücke antwortet mit 409 und `expected` |
| `/api/sessions/{id}/recording/parts`       | POST       | Neuer Teil nach einer Unterbrechung (eigener Container-Header) |
| `/api/sessions/{id}/recording/finish`      | POST       | Teile zu MP3 zusammenfügen und die Transkription starten |
| `/api/sessions/{id}/speaker-embeddings`    | POST       | Fingerabdrücke von Hand geänderter Sprecher neu berechnen (GPU-Job; `job: null`, wenn keiner nötig) |
| `/api/sessions/{id}/speakers/{spk}/profile` | POST / DELETE | Sprecher als Profil speichern / zu einem Profil hinzufügen · Verknüpfung lösen |
| `/api/groups/{g}/speaker-profiles` · `/{id}` · `/{id}/merge` | GET · PATCH, DELETE · POST | Profilverwaltung einer Gruppe |
| `/api/sessions/{id}/speaker-profiles`      | GET        | Profile der Gruppe der Sitzung                           |
| `/api/sessions/{id}/agenda-extraction`     | GET        | Tagesordnung, die der Backend-Job nach dem Hochladen gelesen hat (oder null) |
| `/api/sessions/{id}/auto-assign`           | POST       | Automatische Zuordnung starten (`mode`: fill / replace)  |
| `/api/sessions/{id}/auto-assignment` · `…/applied` | GET · POST | Letztes Ergebnis (oder null) · als übernommen markieren |
| `/api/sessions/{id}/lock` · `…/lock/release` | POST · POST | Erwerben / Lebenszeichen / Übernahme · freigeben (Sitzungssperre) |
| `/api/extract-tops`                        | POST       | TOPs aus einem hochgeladenen PDF lesen                   |

| Variable                 | Beschreibung                                     | Standard |
| ------------------------ | ------------------------------------------------ | -------- |
| `DATA_DIR`               | Datenbank, Aufnahmen, Einladungen, Kopien der Datenbank | `data`   |
| `DB_BACKUP_KEEP`         | So viele tägliche Kopien der Datenbank behalten  | `7`      |
| `DB_BACKUP_DIR`          | Ordner der Datenbank-Kopien                      | `DATA_DIR/backups` |
| `SESSION_RETENTION_DAYS` | Sitzungen so lange nach der letzten Änderung löschen (Standard für Gruppen) | `7` |
| `SESSION_RETENTION_DAYS_MAX` | Längste Aufbewahrung, die eine Gruppe bekommen kann | = Standard |
| `LLM_CONCURRENCY`        | Parallele LLM-Jobs                               | `2`      |
| `LLM_MAX_TOKENS`         | Budget für die Antwort (Reasoning-Modelle denken innerhalb davon) | `8192` |
| `LLM_EXTRA_BODY`         | JSON, das in LLM-Anfragen übernommen wird, z. B. `{"chat_template_kwargs": {"enable_thinking": false}}` | - |
| `SPEAKER_AUTO_THRESHOLD` / `SPEAKER_SUGGEST_THRESHOLD` | Kosinus-Ähnlichkeit für automatische Benennung / Vorschlag | `0.80` / `0.60` |
| `LLM_CONTEXT_TOKENS`     | Kontextfenster für die automatische Zuordnung (sonst aus `/v1/models` gelesen) | auto / `32768` |
| `PUID` / `PGID`          | Benutzer, unter dem das Backend läuft (Eigentümer von `./data`) | `1000` |
| `BRANDING`               | Ordner unter `branding/`, in Frontend und Backend eingebunden (Compose) | `standard` |
| `ACCESS_MODE`            | Von den Setup-Skripten gesetzt: `local` (nur dieser PC) oder `proxy` (https-Reverse-Proxy) | wird gefragt |
| `FRONTEND_BIND`          | Adresse, auf der der Frontend-Port lauscht, z. B. `127.0.0.1` (leer = alle) | - |
| `PUBLIC_URL`             | https-Adresse hinter dem Proxy, zeigen die Setup-Skripte an | - |
| `COMPOSE_FILE`           | Von den Setup-Skripten im GPU-Modus gesetzt (nimmt `docker-compose.gpu.yml` dazu) | - |
| `TRUSTED_PROXY`          | Reverse-Proxy, dessen `X-Forwarded-For`/`-Proto` geglaubt werden (IPs/Netze, kommagetrennt) | - |
| `AUTH_REMEMBER_DAYS`     | Längstes „Angemeldet bleiben“ (max. 30, 0 = aus) | `30`     |
| `AUTH_INSECURE_HTTP`     | `1`: Anmeldung über unverschlüsseltes http erlauben (nur Entwicklung oder ein einzelner PC mit `FRONTEND_BIND=127.0.0.1`) | `0` |
| `FRONTEND_BIND`          | Adresse, auf der der Frontend-Port lauscht (`127.0.0.1` = nur dieser PC) (Compose) | `0.0.0.0` |
| `PASSWORD_EXTRA_WORDS`   | Lokale Wörter, die kein Passwort sein dürfen (Landkreis, Orte), durch Leerzeichen/Kommas getrennt | - |
| `PASSWORD_MAX_AGE_DAYS`  | Ablauf von Passwörtern (0 = nie)                 | `365`    |
| `AUDIT_RETENTION_DAYS`   | Einträge im Änderungsprotokoll so lange aufbewahren | `365` |
| `LOG_MAX_SIZE` / `LOG_MAX_FILE` | Container-Logs: Größe pro Datei, Anzahl der Dateien (Compose) | `10m` / `3` |
| `HF_HUB_OFFLINE`         | `1`: im Betrieb keine Anfragen an Hugging Face (Modelle sind im Image); `0` nur, um `WHISPER_MODEL` ohne neues Image zu wechseln | `1` |

### Technik

**Frontend:**
- React 19 mit TypeScript
- Vite
- Tailwind CSS
- Vitest + Testing Library, typescript-eslint

**Backend:**
- FastAPI (Server-Sent Events für Job-Fortschritt und gestreamten Text)
- WhisperX `large-v3-turbo` (Spracherkennung, Satzgrenzen, Zeitstempel pro Wort)
- PyAnnote 3 (Sprechertrennung und Stimm-Embeddings)
- Externes OpenAI-kompatibles Sprachmodell (Tagesordnung lesen, Zusammenfassungen)
- ffmpeg (Audio-Export), python-docx (Word-Export)
- Speicherung: SQLite (`DATA_DIR/protokoll.db`) über SQLAlchemy Core, Schema-Versionen mit Alembic; Aufnahmen als Dateien

</details>

---

## Förderung

<a href="http://hpi.de/kisz">
  <img src="app/frontend/public/logos/logo_bmftr_de.png" alt="BMFTR-Logo" width="170">
</a>

Das [KI-Servicezentrum Berlin-Brandenburg](http://hpi.de/kisz) wird vom [Bundesministerium für Forschung, Technologie und Raumfahrt](https://www.bmbf.de/) unter dem Förderkennzeichen 16IS22092 gefördert.
