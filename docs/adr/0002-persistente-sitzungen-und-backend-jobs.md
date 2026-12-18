# ADR-0002: Persistente Sitzungen und Backend-Jobs

Status: angenommen (2026-12-02) · Speicherung teilweise abgelöst durch ADR-0013 (SQLite statt JSON-Dateien)

## Kontext

Bisher lagen Jobs nur im Arbeitsspeicher des Backends (Ablauf nach 2 h, Verlust bei
Neustart) und der gesamte Arbeitsstand nur im React-State (Verlust bei Neuladen). Die
Zusammenfassungen steuerte der Browser in einer Schleife; ein geschlossener Tab stoppte
die Erzeugung.

## Entscheidung

- Eine **Sitzung** wird unter `./data/sessions/<id>/` gespeichert: Audio, Einladung,
  Transkript (Sätze), Arbeitsstand (Tagesordnung, Papierkorb, Zuordnungen,
  Sprechernamen, Zusammenfassungen mit Fingerabdruck und Vorversion).
- Das Frontend speichert seinen Arbeitsstand laufend und leicht verzögert; die Sitzungs-ID
  steht in der URL. Die Startseite listet die letzten Sitzungen.
- Transkription und Zusammenfassungen sind **Jobs**, die gespeichert werden, in zwei
  Warteschlangen: GPU (Parallelität 1) und LLM (Parallelität 2, konfigurierbar). Der
  Browser verfolgt Fortschritt und Text per SSE.
- Nach einem Neustart werden unterbrochene Jobs automatisch neu eingereiht (eine
  Transkription beginnt von vorn, ein abgebrochener TOP wird neu erzeugt).
- Aufbewahrung standardmäßig 7 Tage, konfigurierbar.
- Keine Datenbank: JSON-Dateien mit atomarem Schreiben (temp + rename) reichen für eine
  Instanz mit einem Nutzer.
  *Abgelöst durch ADR-0013:* strukturierte Daten in SQLite (`data/protokoll.db`), Ton und Einladungen
  bleiben Dateien.

## Folgen

- `./data` muss als Volume gemountet sein.
- Ein einzelner Backend-Prozess (uvicorn ohne mehrere Worker), weil die Warteschlangen im
  Prozess laufen.
- Keine Anmeldung: Wer die Instanz erreicht, sieht alle Sitzungen. *Abgelöst durch ADR-0010:* Sitzungen
  gehören einer Gruppe; die Aufbewahrung gilt pro Gruppe.
