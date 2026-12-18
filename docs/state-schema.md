# Arbeitsstand einer Sitzung

Der Arbeitsstand gehört dem Frontend. Es speichert ihn verzögert über
`PUT /api/sessions/{id}/state` mit Revisionszähler (409 bei veralteter Revision).
Das Backend legt ihn als JSON-Dokument in der Tabelle `session_states` ab (ADR-0013;
bis Anforderung 43 die Datei `state.json` im Sitzungsordner).
Das Backend liest daraus nur die unten markierten Felder (Exporte); alles andere ist
für das Backend undurchsichtig.

```jsonc
{
  "version": 1,
  "tops": [                                   // aktive Tagesordnung in Protokoll-Reihenfolge  [Backend: Export]
    { "id": "t-…", "number": "Ö 5", "title": "…" }
  ],
  "trash": [                                  // Papierkorb (Anforderung 6)
    { "top": { "id", "number", "title" }, "previousTopId": "t-…" | null,
      "sentenceIds": ["s00012", …], "deletedAt": 1796250000 }
  ],
  "assignments": { "s00012": "t-…" },         // Satz -> TOP-ID                              [Backend: Export]
  "speakerNames": { "SPEAKER_03": "Frau Müller", "MANUELL_01": "Herr Schulz" },
  "autoNamed": { "SPEAKER_03": "profile-id" }, // automatisch aus Sprecherprofil eingetragen
  "meta": { "committee": "…", "date": "03.11.2026", "location": "…" },   //         [Backend: Export]
  "invitationTops": [ { "number", "title" } ], // zuletzt extrahierte Tagesordnung
  "transcriptEdits": {                        // Korrekturen (Anf. 25/29, ADR-0008)  [Backend: Export, Zuordnung, Fingerabdruck]
    "s00012": [                               // ursprüngliche Satz-ID -> ihre Teile
      { "id": "s00012", "text": "…", "start": 12.0, "end": 13.4 },        // erster Teil behält die ID
      { "id": "s00012~1", "text": "…", "speaker": "MANUELL_01",           // weitere Teile nach dem Teilen
        "start": 13.4, "end": 15.0 }
    ],
    "s00040": [ { "id": "s00040", "text": "…", "deleted": true } ]        // gelöscht (wiederherstellbar)
  },
  "promptAdditions": {                       // Prompt-Ergänzung pro TOP (Anf. 41); fehlt = keine
    "t-…": "Fasse diesen TOP deutlich kürzer zusammen …"   // leere Einträge werden entfernt
  },
  "ui": { "speakerOverlaySeen": true }
}
```

Zusammenfassungen liegen **nicht** im Arbeitsstand, sondern in der Tabelle `summaries` (eine Zeile je TOP) und
werden über `/api/sessions/{id}/summaries` gelesen und geändert (siehe `summaries.py`).
Jede Fassung dort hält in `prompt_addition` fest, mit welcher Prompt-Ergänzung sie erzeugt wurde; die
aktuelle Ergänzung steht in `promptAdditions` oben.
