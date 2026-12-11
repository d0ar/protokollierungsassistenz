# Corporate Design (Branding)

Ein Unterordner pro Design. Welches aktiv ist, steht in der `.env`:

```bash
BRANDING=mein-design   # Standard: standard
```

Der Ordner wird zur Laufzeit eingebunden (Frontend: `/branding/`, Backend: für den Word-Export). Nach einer
Änderung genügt `docker compose up -d` und ein Neuladen der Seite – kein Neubau.

## Inhalt eines Design-Ordners

| Datei | Zweck |
|---|---|
| `theme.json` | Name der Anwendung, Farben, Schriften, Logo, Favicon, Fuß, Export (alle Felder optional) |
| Logo, Favicon, Schriften | beliebige Dateien; in `theme.json` relativ zum Ordner angegeben (`"logo.png"`), Pfade mit `/` beginnend zeigen auf die mitgelieferten Bilder der Anwendung (`/logos/...`) |
| `vorlage.docx` (optional) | Word-Vorlage für den Protokoll-Export, siehe unten |

### Farben (`colors`)

`primary` (Knöpfe, Auswahl, Überschriften), `primary_dark` (Hover), `accent` (Wiedergabe, Links),
`surface` (Seitenhintergrund), `header`, `header_text`. Hellere Abstufungen berechnet die Anwendung selbst.
Textfarben brauchen auf Weiß einen Kontrast von mindestens 4,5 : 1.

### Schriften (`fonts`)

`heading` und `body` mit `family` und `files` (`.woff2`). Schriften werden aus dem Ordner ausgeliefert, nicht
über Google Fonts. Nur Schriften mit passender Lizenz ablegen (Weitergabe/Web-Einbettung).

### Word-Export (`export`)

Ohne Vorlage erzeugt der Export ein Protokoll mit `logo` (oben rechts, Breite `logo_width_cm`),
`heading_color`, `heading_font` und `body_font`. Word bettet Schriften nicht ein: Ist eine Schrift auf dem
öffnenden Rechner nicht installiert, nimmt Word eine Ersatzschrift.

Mit `"template": "vorlage.docx"` und vorhandener Datei wird stattdessen die Vorlage gefüllt (Briefkopf,
Formatvorlagen und Ränder bleiben erhalten). Platzhalter im Text, in Tabellen, Kopf- und Fußzeilen:

| Platzhalter | Inhalt |
|---|---|
| `{{titel}}` | „Niederschrift“ bzw. Name des Protokolltyps |
| `{{gremium}}`, `{{datum}}`, `{{ort}}` | Angaben aus dem Export-Bereich der Protokollseite |
| `{{protokolltyp}}` | Name des Protokolltyps |
| `{{inhalt}}` | eigener Absatz: hier werden die TOPs eingefügt (fehlt er, ans Ende) |

TOP-Überschriften nutzen die Formatvorlage „Überschrift 1“ (Heading 1) der Vorlage, Aufzählungen „Aufzählungszeichen“
(List Bullet).

## Mitgelieferte Designs

- `standard` – neutrales Aussehen der Anwendung, zugleich Beispiel für eine `theme.json`

Eigene Designs (Logo, Wappen, Hausschriften) werden nicht eingecheckt: `.gitignore` schließt alle Ordner außer
`standard` aus. Sie bleiben lokal liegen, `scripts/release.sh` packt sie trotzdem ins Startpaket (ohne `source/`).
