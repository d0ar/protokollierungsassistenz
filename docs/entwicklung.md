# Entwicklung

Ablauf in der Anwendung:

1. **Hochladen** – Sitzung mit Aufnahme und optional der Einladung als PDF anlegen
2. **Transkribieren** – dauerhafter GPU-Job: WhisperX (Sätze mit Zeitstempeln) + PyAnnote (Sprecher, Stimm-Embeddings)
3. **Zuordnen** – Sätze den Tagesordnungspunkten (TOPs) zuordnen
4. **Zusammenfassen** – dauerhafte LLM-Jobs pro TOP, live an den Browser gestreamt
5. **Exportieren** – Protokoll (DOCX/MD/TXT) und Audio pro TOP

Fachbegriffe: [`CONTEXT.md`](../CONTEXT.md). Entscheidungen: [`docs/adr/`](adr/). Anforderungen des Ausbaus
2026-12: [`anforderungen-ausbau.md`](anforderungen-ausbau.md). Arbeitsstand des Frontends:
[`state-schema.md`](state-schema.md).

## Projektstruktur

```
protokollierungsassistenz/
├── app/
│   ├── frontend/          # React + TypeScript-Webanwendung (src/lib: reine Logik, getestet)
│   └── backend/           # FastAPI-Backend (Sitzungen, Jobs, Transkription, Zusammenfassungen, Exporte)
│       ├── constraints.txt   # exakte, auf der RTX 5090 geprüfte Versionen der Abhängigkeiten
│       └── tests/            # pytest, ohne ML-Stack
├── bench/                 # Modellvergleich: misst Sprachmodelle auf der Pipeline der App (docs/modellvergleich.md)
├── scripts/
│   ├── release.sh         # veröffentlicht die Images in einer Registry und baut das Startpaket
│   ├── smoke-test-gpu.sh  # prüft, ob die Transkription wirklich auf der GPU läuft
│   └── e2e/               # Browser-Tests des ganzen Ablaufs (Playwright)
├── branding/              # Corporate Designs (theme.json, Logo, Schriften, optionale Word-Vorlage)
├── deploy/                # Vorlagen für das Startpaket (Compose-Datei, .env-Vorlage, Anleitung)
├── docs/                  # Doku (Installation, Betrieb, Sprachmodell, Funktionen), ADRs, Anforderungen
├── .github/workflows/     # Tests (Backend, Modellvergleich, Frontend)
└── docker-compose.yml     # lokal bauen und starten (+ docker-compose.gpu.yml)
```

## Tests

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

```bash
# Modellvergleich (Python >= 3.11, ohne Server: ausgedachter Testfall, nachgemachtes LLM)
pip install -r bench/requirements.txt && python -m pytest -q bench/tests
```

## Abhängigkeiten aktualisieren

Beide Images installieren das Backend mit `-c constraints.txt`, also mit genau den Versionen, die auf der
Ziel-GPU geprüft wurden. Zum Aktualisieren: Versionen in `pyproject.toml` lockern oder anheben, ohne Constraints
bauen, `scripts/smoke-test-gpu.sh` und die Tests ausführen, dann `constraints.txt` aus
`docker compose exec backend python -m pip freeze` erneuern (ohne torch, torchaudio, `nvidia-*`, triton, pip,
uv, setuptools, wheel) und `uv lock` ausführen.

## Entwicklungsumgebung

### 1. LLM-Endpunkt

Jeder OpenAI-kompatible Server geht (Ollama, vLLM, Strata …). `LLM_BASE_URL`, `LLM_MODEL` und `LLM_API_KEY`
setzen (siehe `app/backend/.env.example` und [Sprachmodell](sprachmodell.md)).

### 2. Backend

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

### 3. Frontend

```bash
cd app/frontend

# Abhängigkeiten installieren
npm install

# Entwicklungsserver starten
npm run dev
```

Das Frontend läuft auf `http://localhost:5173`.

## Docker-Images lokal bauen

Das Hugging-Face-Token wird als BuildKit-Secret übergeben und nie im Image gespeichert:

```bash
set -a; . ~/.config/protokollierungsassistenz/secrets.env; set +a
docker compose build                                                    # CPU
docker compose -f docker-compose.yml -f docker-compose.gpu.yml build    # GPU (CUDA 12.8, torch cu128)
```

## Umgebungsvariablen

Alle Einstellungen: [Betrieb → Einstellungen](betrieb.md#einstellungen), die des Sprachmodells:
[Sprachmodell → Einstellungen](sprachmodell.md#einstellungen). Die mitgelieferten Prompts liegen in
`app/backend/prompt_*.txt`.

## API-Endpunkte

Sitzungen, Jobs und Einstellungen liegen in der Datenbank `DATA_DIR/protokoll.db`, Aufnahmen und Einladungen unter
`DATA_DIR/sessions/<id>/` (siehe [ADR-0002](adr/0002-persistente-sitzungen-und-backend-jobs.md), [0005](adr/0005-zentrale-einstellungen.md), [0010](adr/0010-anmeldung-mit-gruppen-als-arbeitsbereiche.md) und [0013](adr/0013-strukturierte-daten-in-sqlite.md)). Mitglieder (und Administratoren)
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

## Technik

**Frontend:**
- React 19 mit TypeScript
- Vite
- Tailwind CSS
- Vitest + Testing Library, typescript-eslint

**Backend:**
- FastAPI (Server-Sent Events für Job-Fortschritt und gestreamten Text)
- WhisperX `large-v3-turbo` (Spracherkennung, Satzgrenzen, Zeitstempel pro Wort)
- PyAnnote 3 (Sprechertrennung und Stimm-Embeddings)
- Externes OpenAI-kompatibles Sprachmodell (Tagesordnung lesen, Zuordnung, Zusammenfassungen; empfohlen: qwen3.8-flash-next)
- ffmpeg (Audio-Export), python-docx (Word-Export)
- Speicherung: SQLite (`DATA_DIR/protokoll.db`) über SQLAlchemy Core, Schema-Versionen mit Alembic; Aufnahmen als Dateien

