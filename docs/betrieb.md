# Betrieb

Für Administratoren und den Betreiber: Daten und Sicherung, Konten, Sicherheit, Corporate Design, Grafikkarte und
alle Einstellungen. Installation und https: [Installation](installation.md). Sprachmodell:
[Sprachmodell](sprachmodell.md).

## Daten und Datensicherung

Alle strukturierten Daten liegen in der Datenbank `./data/protokoll.db` (SQLite, siehe
[ADR-0013](adr/0013-strukturierte-daten-in-sqlite.md)): Konten, Gruppen, Anmeldungen, Sitzungen mit Transkript,
Arbeitsstand und Zusammenfassungen, Einstellungen, Sprecherprofile, Jobs und das Änderungsprotokoll. Aufnahmen und
Einladungen bleiben Dateien unter `./data/sessions/<id>/`.

- **Verschlüsselter Datenträger:** `./data` und Backups gehören auf einen verschlüsselten Datenträger (LUKS,
  BitLocker). Die Anwendung selbst verschlüsselt die gespeicherten Daten nicht.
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
  werden in der Datenbank überschrieben; in den Kopien bleiben sie bis zu deren Löschung
  ([Löschkonzept](datenschutz/loeschkonzept.md)).
- **Aufbewahrung:** Sitzungen werden 7 Tage nach der letzten Änderung gelöscht (`SESSION_RETENTION_DAYS`; je Gruppe
  einstellbar bis `SESSION_RETENTION_DAYS_MAX`), Einträge im Änderungsprotokoll nach 12 Monaten.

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

## Konten und Gruppen

Jede Person meldet sich mit einem eigenen Konto an; Benutzername ist der **Windows-Anmeldename**
([ADR-0010](adr/0010-anmeldung-mit-gruppen-als-arbeitsbereiche.md)). Was Nutzer und Administratoren in der App
sehen, beschreibt [Funktionen](funktionen.md#anmeldung-gruppen-und-verwaltung).

**Erstes Administratorkonto** (auch der Notfallzugang, wenn alle Administratoren ihr Passwort vergessen haben):

```bash
docker compose exec backend python -m auth admin mmustermann --name "Max Mustermann"
```

Der Befehl gibt ein **Einmalpasswort** aus (7 Tage gültig); bei der ersten Anmeldung wird ein eigenes Passwort
gesetzt. `setup.sh` und `setup.ps1` bieten den Schritt beim ersten Start an. Sitzungen aus der Zeit vor den Gruppen landen
beim ersten Start in der Gruppe „Allgemein“; Mitglieder trägt ein Administrator ein. Wichtige Ereignisse (Anmeldungen,
Fehlversuche, Konten, angelegte und gelöschte Sitzungen, Sprecherprofile, Protokolltypen) stehen im
Änderungsprotokoll. Vor dem Einsatz den Personalrat beteiligen.

## Sicherheit

- Anmeldung nur über https hinter einem Reverse-Proxy (`TRUSTED_PROXY`), siehe
  [Installation](installation.md#https-und-reverse-proxy).
- Beide Container laufen ohne root, ohne Linux-Capabilities und mit nur lesbarem Dateisystem (`read_only` in den
  Compose-Dateien). Geschrieben wird nur nach `./data`; temporäre Dateien (Uploads während der Übertragung, Exporte)
  liegen in `data/tmp` und damit auf demselben verschlüsselten Datenträger. Das Frontend lauscht im Container auf
  Port 8080 (Image `nginx-unprivileged`); wer es ohne die Compose-Dateien betreibt, muss das berücksichtigen.
- API-Antworten werden nicht im Browser zwischengespeichert, die Container-Logs sind begrenzt (`LOG_MAX_SIZE`,
  `LOG_MAX_FILE`), und das Backend fragt im Betrieb nicht bei Hugging Face an (`HF_HUB_OFFLINE`).
- Entwürfe für die Unterlagen des Betreibers: [Berechtigungskonzept](datenschutz/berechtigungskonzept.md),
  [Datenschutz-Folgenabschätzung](datenschutz/dsfa.md),
  [IT-Sicherheitskonzept mit TOMs](datenschutz/it-sicherheitskonzept.md),
  [Löschkonzept](datenschutz/loeschkonzept.md).

## Corporate Design

Das Aussehen kommt aus einem Ordner unter `branding/`, gewählt in `.env`:

```bash
BRANDING=mein-design   # Ordner unter branding/; Voreinstellung: standard
```

Danach `docker compose up -d` (kein Neubau nötig). Mitgeliefert ist `standard` (blaues Aussehen). Ein eigenes Design:
Ordner kopieren, `theme.json` (Name, Farben, Schriften, Logo, Favicon, Fuß, Word-Export) und Dateien anpassen. Liegt
dort eine `vorlage.docx`, füllt der Word-Export sie (Platzhalter `{{titel}}`, `{{gremium}}`, `{{datum}}`, `{{ort}}`,
`{{protokolltyp}}`, `{{inhalt}}`); sonst baut er das Dokument im Design der `theme.json`. Details:
[`branding/README.md`](../branding/README.md).

## Grafikkarte

Prüfen, ob die Transkription wirklich auf der GPU läuft: `scripts/smoke-test-gpu.sh [audiodatei]` oder
`docker compose logs backend | grep "Using device"` (erwartet: `cuda`).

Teilt sich die Grafikkarte den Speicher mit einem lokalen Sprachmodell und reicht er nicht, `WHISPER_BATCH_SIZE`
in `.env` verringern (8 oder 4). Die Transkriptionsmodelle werden nach `WHISPER_IDLE_UNLOAD_SECONDS` (Standard 300)
ohne Transkription freigegeben und für die nächste wieder geladen (7–20 s). Gemessen auf der RTX 5090 mit
`WHISPER_BATCH_SIZE=8`: 3,0 GB Grafikspeicher geladen im Leerlauf, 0,6 GB nach dem Freigeben (CUDA-Laufzeit des
Prozesses), bis zu 7,8 GB während einer Transkription. `0` lässt sie geladen.

## Einstellungen

Alle Einstellungen stehen in `.env` (Vorlage: `.env.example`), Geheimnisse (`HF_TOKEN`, `LLM_API_KEY`) in der
Secrets-Datei. Nach jeder Änderung `docker compose up -d` (ein `restart` übernimmt neue Werte nicht). Die
Einstellungen des Sprachmodells (`LLM_…`) stehen unter [Sprachmodell](sprachmodell.md#einstellungen).

| Variable | Beschreibung | Standard |
|---|---|---|
| `HF_TOKEN` | Hugging-Face-Token (nur beim Bauen, BuildKit-Secret) | - |
| `WHISPER_MODEL` | Whisper-Modell (beim Bauen ins Image übernommen; ein anderes braucht `HF_HUB_OFFLINE=0`) | `large-v3-turbo` |
| `WHISPER_DEVICE` | Gerät für die Inferenz (`cuda`, `cpu`, `auto`) | `auto` |
| `WHISPER_BATCH_SIZE` | Batchgröße der Transkription | `16` |
| `WHISPER_LANGUAGE` | Sprachcode | `de` |
| `WHISPER_IDLE_UNLOAD_SECONDS` | Transkriptionsmodelle nach dieser Leerlaufzeit freigeben (0 = geladen lassen) | `300` |
| `DATA_DIR` | Datenbank, Aufnahmen, Einladungen, Kopien der Datenbank | `data` |
| `DB_BACKUP_KEEP` | So viele tägliche Kopien der Datenbank behalten | `7` |
| `DB_BACKUP_DIR` | Ordner der Datenbank-Kopien | `DATA_DIR/backups` |
| `SESSION_RETENTION_DAYS` | Sitzungen so lange nach der letzten Änderung löschen (Standard für Gruppen) | `7` |
| `SESSION_RETENTION_DAYS_MAX` | Längste Aufbewahrung, die eine Gruppe bekommen kann | = Standard |
| `SPEAKER_AUTO_THRESHOLD` / `SPEAKER_SUGGEST_THRESHOLD` | Kosinus-Ähnlichkeit für automatische Benennung / Vorschlag | `0.80` / `0.60` |
| `PUID` / `PGID` | Benutzer, unter dem das Backend läuft (Eigentümer von `./data`) | `1000` |
| `BRANDING` | Ordner unter `branding/`, in Frontend und Backend eingebunden (Compose) | `standard` |
| `ACCESS_MODE` | Von den Setup-Skripten gesetzt: `local` (nur dieser PC) oder `proxy` (https-Reverse-Proxy) | wird gefragt |
| `FRONTEND_BIND` | Adresse, auf der der Frontend-Port lauscht (`127.0.0.1` = nur dieser PC) (Compose) | `0.0.0.0` |
| `PUBLIC_URL` | https-Adresse hinter dem Proxy, zeigen die Setup-Skripte an | - |
| `COMPOSE_FILE` | Von den Setup-Skripten im GPU-Modus gesetzt (nimmt `docker-compose.gpu.yml` dazu) | - |
| `TRUSTED_PROXY` | Reverse-Proxy, dessen `X-Forwarded-For`/`-Proto` geglaubt werden (IPs/Netze, kommagetrennt) | - |
| `AUTH_REMEMBER_DAYS` | Längstes „Angemeldet bleiben“ (max. 30, 0 = aus) | `30` |
| `AUTH_INSECURE_HTTP` | `1`: Anmeldung über unverschlüsseltes http erlauben (nur Entwicklung oder ein einzelner PC mit `FRONTEND_BIND=127.0.0.1`) | `0` |
| `PASSWORD_EXTRA_WORDS` | Lokale Wörter, die kein Passwort sein dürfen (Landkreis, Orte), durch Leerzeichen/Kommas getrennt | - |
| `PASSWORD_MAX_AGE_DAYS` | Ablauf von Passwörtern (0 = nie) | `365` |
| `AUDIT_RETENTION_DAYS` | Einträge im Änderungsprotokoll so lange aufbewahren | `365` |
| `LOG_MAX_SIZE` / `LOG_MAX_FILE` | Container-Logs: Größe pro Datei, Anzahl der Dateien (Compose) | `10m` / `3` |
| `HF_HUB_OFFLINE` | `1`: im Betrieb keine Anfragen an Hugging Face (Modelle sind im Image); `0` nur, um `WHISPER_MODEL` ohne neues Image zu wechseln | `1` |
