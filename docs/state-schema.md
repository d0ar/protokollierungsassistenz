# Arbeitsstand einer Sitzung (`state.json`)

Der Arbeitsstand gehört dem Frontend. Es speichert ihn verzögert über
`PUT /api/sessions/{id}/state` mit Revisionszähler (409 bei veralteter Revision).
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
  "speakerNames": { "SPEAKER_03": "Frau Müller" },
  "autoNamed": { "SPEAKER_03": "profile-id" }, // automatisch aus Sprecherprofil eingetragen
  "meta": { "committee": "…", "date": "03.11.2026", "location": "…" },   //         [Backend: Export]
  "invitationTops": [ { "number", "title" } ], // zuletzt extrahierte Tagesordnung
  "ui": { "speakerOverlaySeen": true }
}
```

Zusammenfassungen liegen **nicht** im Arbeitsstand, sondern in `summaries.json` und
werden über `/api/sessions/{id}/summaries` gelesen und geändert (siehe `summaries.py`).
