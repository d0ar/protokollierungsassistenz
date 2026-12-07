# ADR-0008: Transkriptkorrekturen als Überlagerung im Arbeitsstand

Status: angenommen (2026-12-07)

## Kontext

Die automatische Transkription macht Fehler: falsch verstandene Wörter, erfundene Sätze bei Stille
(„Untertitel im Auftrag des ZDF“) und Sprecher, die die Diarisierung nicht trennt. Anforderungen 25 und 29
verlangen, Text und Sprecher im Transkript zu korrigieren, Sätze zu teilen und zu löschen und neue Sprecher
anzulegen. Zuordnungen (Satz → TOP), Zusammenfassungen und Sprecherprofile hängen an Satz-IDs und Sprecher-Labels.

## Entscheidung

- `transcript.json` bleibt unverändert das Ergebnis der Transkription. Korrekturen liegen im Arbeitsstand
  (`state.transcriptEdits`, ADR-0002): pro ursprünglicher Satz-ID die Liste ihrer Teile (Text, optional
  Sprecher, gelöscht, bei Teilung geschätzte Zeiten). Ein Eintrag existiert nur für geänderte Sätze.
- Der erste Teil behält die Satz-ID, damit Zuordnungen erhalten bleiben; weitere Teile heißen `<id>~<n>` und
  erben den TOP. Zeiten geteilter Sätze werden nach Textlänge geschätzt (Wortzeiten werden nicht gespeichert).
- Frontend (`lib/edits.ts`) und Backend (`transcript.apply_edits`) wenden die Überlagerung gleich an. Überall,
  wo Sätze gelesen werden, gilt die korrigierte Fassung: Anzeige, Suche, Kopieren, Zusammenfassung (deren
  Fingerabdruck damit veraltet), automatische Zuordnung, Audio-Export.
- Von Hand angelegte Sprecher heißen `MANUELL_<nn>`. Ändern sich die Zeitbereiche eines Sprechers, gilt sein
  Diarisierungs-Fingerabdruck nicht mehr (er könnte zwei Stimmen mischen); ein GPU-Job berechnet ihn aus den
  aktuellen Sätzen mit dem Embedding-Modell der PyAnnote-Pipeline neu (`speaker_embeddings_edited.json`,
  mit Signatur der Zeitbereiche). Bis dahin gibt es für ihn weder Vorschläge noch ein Profil.

## Folgen

- Das Original ist nie verloren; „Original wiederherstellen“ und ↶/↷ kosten nichts extra, und Speichern,
  Sperre und Konfliktschutz sind dieselben wie für den übrigen Arbeitsstand.
- Jeder Leser der Sätze muss die Überlagerung anwenden; dafür gibt es je eine Funktion in Frontend und
  Backend (`SessionStore.effective_sentences`).
- Gelöschte Sätze bleiben im Audio-Export enthalten, wenn ihre Nachbarn zum selben TOP gehören (der Export
  schneidet zusammenhängende Bereiche).
