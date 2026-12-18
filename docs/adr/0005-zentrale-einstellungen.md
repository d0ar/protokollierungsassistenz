# ADR-0005: Zentrale Einstellungen auf dem Server

Status: angenommen (2026-12-02)

## Kontext

Prompts lagen bisher im `localStorage` des Browsers. Neu kommt eine Liste von
Hervorhebungsbegriffen hinzu, die zur Laufzeit änderbar sein soll. Die Instanz wird von
einer Person genutzt.

## Entscheidung

- Prompts (pro TOP, Gesamtgespräch) und Hervorhebungsbegriffe liegen in
  `./data/settings.json`, gelesen und geschrieben über `GET/PUT /api/settings`. *Heute:* je Gruppe
  (ADR-0010) in der Tabelle `group_settings` (ADR-0013).
- Standardwerte kommen aus den Prompt-Dateien im Image; „Standard wiederherstellen“
  setzt darauf zurück.
- Ein im `localStorage` vorhandener, geänderter Prompt wird beim ersten Start einmalig
  übernommen.
- Darstellungsvorlieben (Spaltenbreiten, Ansicht Absätze/Sätze) bleiben im Browser.

## Folgen

- Ohne Anmeldung kann jeder, der die Instanz erreicht, die Einstellungen ändern. *Abgelöst durch ADR-0010:*
  Protokolltypen und Hervorhebungsbegriffe liegen pro Gruppe; ihre Mitglieder ändern sie.
