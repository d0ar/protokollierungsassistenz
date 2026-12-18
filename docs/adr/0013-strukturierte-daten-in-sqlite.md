# ADR-0013: Strukturierte Daten in SQLite

Status: angenommen (2026-12-18) · löst ADR-0002 teilweise ab (Punkt „Keine Datenbank“)

## Kontext

Bis Anforderung 42 lagen alle Daten als JSON-Dateien unter `./data` (ADR-0002): je Sitzung `session.json`,
`state.json`, `transcript.json`, `summaries.json` usw., dazu `auth/accounts.json`, `auth/groups.json`,
`auth/signins.json`, Gruppeneinstellungen und Sprecherprofile je Gruppe, ein JSON je Job und monatliche
Dateien des Änderungsprotokolls. Jede Datei wurde atomar geschrieben, halbe Dateien gab es also nicht. Es fehlte aber:

- **Integrität über Dateigrenzen:** keine Transaktionen über mehrere Dateien (Gruppe auflösen samt Sitzungen,
  Zusammenfassung speichern und Job abschließen), keine Fremdschlüssel (eine Sitzung einer gelöschten Gruppe, ein
  Job einer gelöschten Sitzung blieben möglich).
- **Konsistente Sicherung im laufenden Betrieb:** Eine Dateikopie während des Schreibens kann Dateien verschiedener
  Zeitpunkte mischen.
- **Abfragen:** Alles musste eingelesen und im Code gefiltert werden.

Anforderung 43: Die Daten sollen in einer Datenbank liegen. Verschlüsselung ist ausdrücklich nicht Teil davon
(gehört auf den Datenträger, README → Datenschutz).

## Entscheidung

- **SQLite**, eine Datei `DATA_DIR/protokoll.db`, im Backend-Prozess; WAL-Modus, Fremdschlüssel an,
  `synchronous=FULL`, `secure_delete=ON`. Kein eigener Datenbank-Container.
- Zugriff über **SQLAlchemy Core** (synchron, wie der übrige Code mit Threads), Schema-Versionen mit **Alembic**
  (`app/backend/migrations/`). Das Backend bringt das Schema beim Start auf den neuesten Stand und legt vorher
  eine Kopie der Datenbank an.
- **Gemischt aus Tabellen und Dokumenten:** Stammdaten sind Tabellen mit Fremdschlüsseln (Konten, Anmeldungen,
  Gruppen, Mitgliedschaften, Sitzungen, Zusammenfassungen je TOP, Jobs, Gruppeneinstellungen, Sprecherprofile mit
  Stimmproben, Änderungsprotokoll). Große, vom Frontend verwaltete Dokumente bleiben JSON in einer Spalte
  (Arbeitsstand mit Revision, Transkript, Stimm-Embeddings, Tagesordnungs-Extraktion, automatische Zuordnung).
  API und Frontend bleiben unverändert.
- **Ton und Einladungen bleiben Dateien** unter `DATA_DIR/sessions/<id>/`; die Datenbank verweist darauf.
- Löschen: erst die Zeilen (eine Transaktion, abhängige Zeilen per `ON DELETE CASCADE`), dann der Ordner. Eine
  Unterbrechung hinterlässt höchstens einen Ordner ohne Sitzung, den der nächste Start entfernt; nie eine Sitzung
  ohne ihren Ton. Eine Gruppe mit Sitzungen lässt sich nicht löschen (`RESTRICT`), ihre Sitzungen werden vorher
  entfernt.
- Transaktionen: `db.write()` beginnt sofort mit Schreibsperre (`BEGIN IMMEDIATE`), `db.read()` liest einen
  festen Stand; beide schließen sich innerhalb eines Threads einer offenen Schreib-Transaktion an. Reihenfolge der
  Sperren: erst die Sitzungssperre im Prozess, dann die der Datenbank. Der Abschluss eines Jobs und sein letzter
  Schreibvorgang (z. B. der Text der Zusammenfassung) sind eine Transaktion.
- **Sicherung:** täglich eine Kopie über die Online-Backup-Funktion von SQLite nach `DATA_DIR/backups/`, die letzten
  `DB_BACKUP_KEEP` (7) bleiben; `python -m backup` auf Knopfdruck. Datenbank und Kopien `0600`, Ordner `0700`.
- **Übernahme der JSON-Daten** einmalig mit `python -m migrate_json` bei gestopptem Backend: alle Dateien prüfen
  (Unstimmigkeiten brechen ab, ohne zu schreiben), in einer Transaktion in eine neue Datenbank schreiben, über die
  Stores der Anwendung zurücklesen und Feld für Feld vergleichen, erst dann installieren. Die JSON-Dateien bleiben
  liegen (Rückweg: vorige Version), bis `--remove-json --yes` sie löscht. Das Backend startet nicht, solange
  JSON-Daten vorhanden, aber nicht übernommen sind.

## Wann PostgreSQL

Ein eigener Datenbankserver brächte hier keinen Gewinn bei Integrität, Sicherung oder Abfragen, aber einen
weiteren Dienst, ein Passwort, eine Netzverbindung, eine Startreihenfolge und `pg_dump`-Sicherungen. Er lohnt sich,
sobald eines davon zutrifft:

- mehrere Backend-Instanzen oder -Prozesse (die Warteschlangen laufen heute im Prozess, ADR-0002),
- ein zentraler Server für viele Organisationen mit vielen gleichzeitigen Schreibern,
- Auswertungswerkzeuge sollen sich live mit der Datenbank verbinden,
- der Betreiber betreibt PostgreSQL samt Sicherung ohnehin und verlangt es.

Der Wechsel ist dann im Wesentlichen eine andere `sqlalchemy.url`, das Ersetzen der SQLite-Eigenheiten in `db.py`
(Pragmas, `BEGIN IMMEDIATE`, Upsert über `sqlite.insert`) und eine Datenübernahme.

## Verworfen

- **PostgreSQL jetzt:** siehe oben.
- **Alles normalisieren** (Sätze, TOPs, Zuordnungen als Tabellen): verlangt einen Umbau des Frontends und seines
  revisionierten Speicherns ohne Nutzen für die Ziele; gezielt später, wenn eine Abfrage es braucht.
- **Übernahme still beim Start:** Ein Fehler bliebe unbemerkt im Log; die ausdrückliche Übernahme mit Bericht ist
  nachvollziehbar und lässt sich vorher als Probelauf (`--check`) ausführen.
- **Doppeltes Schreiben (Datenbank und JSON) für eine Übergangszeit:** brächte genau die Inkonsistenzen zurück.

## Folgen

- `./data` enthält `protokoll.db` (mit `-wal`/`-shm` im Betrieb), `backups/`, `sessions/<id>/` mit Ton und
  Einladung und `tmp/`.
- Neue Felder oder Tabellen brauchen eine Alembic-Revision in `app/backend/migrations/versions/`.
- In den täglichen Kopien bleiben gelöschte Sitzungen bis zu 7 Tage erhalten (Löschkonzept D13a).
- Kommandozeilen-Werkzeuge (`python -m auth`, `python -m backup`) dürfen neben dem laufenden Backend arbeiten.
