# Anforderungen: Ausbau Protokollierungsassistenz

Stand: 2026-12-02. Ergebnis der Anforderungsklärung („grill-me“) mit dem Auftraggeber.
Basis: `aihpi/pilotproject-protokollierungsassistenz` `main` @ `d883ae2`. Der Fork
[GremienPilot](https://github.com/Schlafhormon/GremienPilot) dient nur als Nachschlagewerk;
Code wird nicht pauschal übernommen.

Fachbegriffe: siehe [`CONTEXT.md`](../CONTEXT.md). Tragende Entscheidungen: [`docs/adr/`](adr/).

## Rahmen

| Thema | Entscheidung |
|---|---|
| Zielhardware | NVIDIA RTX 50xx (Blackwell, x86_64, sm_120). Testrechner: RTX 5090, 32 GB, Treiber ≥ 570. |
| Images | Ein GPU-Image (CUDA 12.8.1, torch cu128) plus CPU-Image für Entwicklung. Kein separates Image für ältere Karten. |
| LLM | Externer OpenAI-kompatibler Endpunkt (Ollama, vLLM, Strata …) über `LLM_BASE_URL`/`LLM_API_KEY`/`LLM_MODEL`. Nicht Teil dieses Projekts. |
| Entfällt | `k8s/`, Ollama-Service in Compose, Konfiguration „Landtagstil“ (Gemma/LoRA: `prompt_gemma.txt`, `notes_gemma.md`, `UsageNotesDialog`, `GEMMA_MODEL`, `docs/deploy-lora-adapter.md`), Auswahl der Modellkonfiguration, Telemetrie (komplett). |
| Whisper | Standard `large-v3-turbo`, im Image vorinstalliert; `WHISPER_MODEL`/`WHISPER_BATCH_SIZE` bleiben konfigurierbar. |
| Images bauen | Lokal über `build:` in Compose; Image-Namen per `.env` überschreibbar. Kein Pull von `ghcr.io/aihpi`. |
| Secrets | `HF_TOKEN` nur als BuildKit-Secret beim Bauen; `LLM_API_KEY` zur Laufzeit per `env_file`, nie im Browser. Auf dem Testrechner unter `~/.config/protokollierungsassistenz/secrets.env`. |
| Ablage | Lokal auf Branch `d0ar/blackwell-tagesordnung-ausbau`, ein Commit pro Block, kein Push. |

## Anforderungen

### 1. Blackwell
Backend läuft auf RTX 50xx mit Transkription auf der GPU. Nachweis über Smoke-Test
(`nvidia-smi`, `torch.cuda.get_arch_list()` enthält `sm_120`, CTranslate2 sieht CUDA,
Testtranskription mit Zeitmessung). Strata belegt auf dem Testrechner ~24 GB VRAM;
`WHISPER_BATCH_SIZE` wird dort ggf. auf 8 gesenkt.

### 2. Tagesordnung neu einlesen (Zuordnungsseite)
- „Neu extrahieren“ mit der bereits hochgeladenen Einladung (PDF bleibt in der Sitzung gespeichert) und „Neue Einladung hochladen“.
- Danach **Abgleich-Dialog**: alte und neue Liste nebeneinander, gleiche Nummer/Titel automatisch verknüpft; pro neuem TOP per Dropdown „übernimmt Zuordnungen von altem TOP X“ oder „neu“; nicht verknüpfte alte TOPs mit Hinweis „N Sätze werden frei“. Anwenden erst mit „Übernehmen“.

### 3. Status beim Neu-Generieren (Protokollseite)
- Status pro TOP in der Seitenleiste (keine / läuft / fertig / Fehler / veraltet), laufende Zeit.
- Alter Text verschwindet sofort; der neue Text wird **live gestreamt** (SSE).
- Vorherige Version wird aufgehoben → „Vorherige Version wiederherstellen“; bei Fehler automatisch angeboten.
- Rückfrage, wenn der Text manuell bearbeitet wurde.
- Mehrere TOPs dürfen parallel neu generiert werden.

### 4. Aktueller Prompt beim Neu-Generieren
- Zwei bearbeitbare Prompts: „pro TOP“ und „Gesamtgespräch“ (ohne TOPs), je mit „Standard wiederherstellen“.
- Der Prompt wird beim Auslösen gelesen, nicht beim Seitenaufbau.
- Jede Zusammenfassung speichert einen Fingerabdruck von Prompt und Eingabe; weicht der aktuelle Prompt ab → Hinweis „Prompt seit Erstellung geändert“.

### 5. Suche im Transkript
- Auf Zuordnungsseite und im Originaltranskript der Protokollseite (dort nur im gewählten TOP).
- Teilstring, ohne Beachtung der Groß- und Kleinschreibung; Zähler „3 / 17“, ▲/▼, Enter / Shift+Enter, Umlauf am Ende.
- Alle Treffer gelb, aktueller orange, mittig gescrollt; Auto-Scroll der Wiedergabe pausiert.
- Strg+F bleibt Browser-Suche. Kein „Treffer zuordnen“-Knopf.

### 6. TOP löschen rückgängig machen
- Löschen auf der Zuordnungsseite; Sätze werden frei, Zusammenfassung wird mit aufgehoben.
- Papierkorb „Gelöschte TOPs (n)“ unter der Tagesordnung, bleibt für die Sitzung erhalten; zusätzlich Hinweis „TOP gelöscht – Rückgängig“.
- Wiederherstellen an der ursprünglichen Position (nach Vorgänger, sonst Ende); nur Sätze, die inzwischen nicht anderweitig zugeordnet wurden („12 von 15 Sätzen wiederhergestellt“); Zusammenfassung kommt zurück.

### 7. TOPs verschieben
- Ziehen am Griff (⋮⋮) und ▲/▼-Knöpfe.
- **Die Nummer gehört zum TOP** und ist frei editierbar (`3a`, `Ö 5`, `N 2`); sie wird bei der Extraktion mitgeliefert. Reihenfolge von Export und Protokoll folgt der Liste. Knopf „Neu durchnummerieren“.

### 8. Verschiebbare Bereiche
- Zuordnungsseite: `Tagesordnung | Transkript`. Protokollseite: `Tagesordnung | Zusammenfassung | Originaltranskript` (drei Spalten).
- Senkrechte Trennlinien ziehbar, Doppelklick = Standardbreite, Tagesordnung einklappbar, volle Fensterhöhe.
- Unter ~1200 px Breite fällt die Protokollseite auf eine übereinanderliegende Anordnung zurück.
- Breiten pro Seite im `localStorage` (reine Darstellung).

### 9. Hervorhebungsbegriffe
- In den Einstellungen als Textfeld, ein Begriff pro Zeile, zur Laufzeit änderbar, zentral auf dem Server gespeichert.
- Treffer: **Teilstring**, ohne Beachtung der Groß- und Kleinschreibung (`Rat` markiert auch „Beratung“ – bewusst so).
- Darstellung fett mit leichtem Hintergrund, in allen Transkriptansichten.

### 10. Ausschnitt anhören (Sprecherzuordnung)
- Ursache des Fehlers im Fork: Abspielen wird über einen State-Wert ausgelöst; gleicher Wert → kein Effekt; `play()`-Promise ohne Fehlerbehandlung; Ausschnitt endet nie.
- Lösung: imperatives Player-API (`playSegment(start, end)`), jeder Klick wird ausgeführt.
- Gespielt wird der **längste Redebeitrag**, max. **8 s**, automatischer Stopp; „anderer Ausschnitt“ geht die nächstlängeren durch; neuer Klick bricht laufenden Ausschnitt ab; laufender Knopf zeigt „⏸ Stopp“; Text wird angezeigt.

### 11. Audio-Export pro TOP
- Im Export-Bereich der Protokollseite: ⬇ MP3 pro TOP und „Alle als ZIP“.
- Inhalt: nur die zugeordneten Blöcke, aneinandergehängt mit 0,5 s Stille, je 1 s Puffer vorne und hinten.
- MP3, 64 kbit/s, mono. Dateiname `TOP_<Nummer>_<Titel>.mp3`.

### 12. Persistente Sitzungen und Backend-Jobs
- Sitzung (Audio, Einladung, Transkript, Arbeitsstand) liegt unter `./data/sessions/<id>/`; Aufbewahrung standardmäßig **7 Tage**, konfigurierbar.
- Arbeitsstand des Frontends wird laufend und leicht verzögert gespeichert; Sitzungs-ID in der URL.
- Startseite: Liste „Letzte Sitzungen“ mit Datum, Datei, Anzahl TOPs, Fortschritt, Öffnen, Löschen.
- Transkription, „alle erzeugen“ und „TOP neu generieren“ sind Backend-Jobs, die gespeichert werden; zwei Warteschlangen (GPU: 1, LLM: 2, konfigurierbar); Browser schaut per SSE zu und kann jederzeit wieder einsteigen.
- Nach einem Neustart werden unterbrochene Jobs automatisch neu eingereiht.

### 13. Persistente Sprechererkennung
- Stimm-Fingerabdrücke aus der PyAnnote-Diarisierung (`return_embeddings`), lokal unter `./data/speakers/`.
- Profile entstehen **nur ausdrücklich** („Als Profil speichern“).
- Hohe Ähnlichkeit → Name automatisch eingetragen (gekennzeichnet, überschreibbar); mittlere → Vorschlag; darunter nichts. Schwellen konfigurierbar.
- Bestätigungen verfeinern das Profil (bis 10 Proben).
- Profilverwaltung in den Einstellungen: umbenennen, zusammenführen, löschen.
- Hinweis: biometrische Daten nach Art. 9 DSGVO – rechtliche Grundlage liegt beim Betreiber.

### 14. Sprung zur Zuordnung
- Klick auf einen TOP wählt ihn aus und springt zum ersten zugeordneten Block; ein weiterer Klick auf denselben TOP springt zum nächsten Block (Umlauf).
- Nach jedem Sprung Chip „↩ Zurück zur vorherigen Stelle“. Auto-Scroll der Wiedergabe pausiert.

### 15. Transkript nach Sätzen aufteilen
- Gespeichert werden WhisperX-Sätze mit Zeitstempeln; Absätze (Sprecherbeiträge) werden daraus abgeleitet.
- **Der Satz ist die Einheit der Zuordnung.**
- Schalter „Absätze | Sätze“ auf beiden Seiten, Stellung wird gemerkt.
- Absatzansicht: Klick ordnet alle Sätze zu; gemischte Absätze werden farblich geteilt und als „gemischt“ markiert.
- Prompt, Audio-Export und Sprünge arbeiten mit Sätzen.

### 16. Sprecherzuordnung im Overlay
- Seitenleiste von rechts; Transkript bleibt sichtbar und bedienbar.
- Inhalt: ID, Name, Hörprobe (Anforderung 10), Profilfunktionen (13), Redezeit und Anzahl Beiträge, sortiert nach Redezeit, eigener Player.
- Knopf „👥 Sprecher (n, davon m unbenannt)“; öffnet sich beim ersten Betreten einer Sitzung einmal automatisch, wenn es unbenannte Sprecher oder offene Vorschläge gibt.

## Zusätzliche Verbesserungen

- **Kein unnötiges Neu-Erzeugen:** Beim Wechsel Zuordnung → Protokoll werden nur fehlende Zusammenfassungen erzeugt; TOPs mit geänderter Eingabe (Sätze, Sprechernamen, Titel) bekommen den Hinweis „Zuordnung geändert“; Knopf „Alle veralteten neu generieren“.
- **Zentrale Einstellungen** (Prompts, Hervorhebungsbegriffe) in `./data/settings.json` über `GET/PUT /api/settings`; bestehende Prompts aus dem `localStorage` werden einmalig übernommen.
- **TOP hinzufügen und umbenennen** auf der Zuordnungsseite.
- **Export als DOCX und Markdown** zusätzlich zu `.txt`.
- **Streaming bei Upload und Audioauslieferung** statt alles in den Speicher zu lesen.
- **Automatische Tests**: Vitest (Frontend-Logik) und pytest (Backend), in der CI.

## Umsetzung

| Block | Inhalt |
|---|---|
| 1 | Infrastruktur: Blackwell-Image, Compose mit lokalem Build, Aufräumen, Smoke-Test auf der RTX 5090 |
| 2 | Backend-Kern: Sitzungsspeicher, Job-Warteschlangen, Transkript auf Satzebene, Fingerabdrücke, Einstellungen |
| 3 | Backend-Funktionen: Streaming-Zusammenfassung, Extraktion mit Nummern, Audioschnitt/ZIP, DOCX/MD, Sprecherprofile |
| 4 | Frontend-Fundament: TOP-Modell mit IDs, Sitzungsliste, URL, Zuordnung auf Satzebene, Player mit direkter Steuerung |
| 5 | Frontend Zuordnungsseite: Spalten, Suche, Sprünge, TOP-Verwaltung, Papierkorb, Neu-Einlesen, Sprecher-Overlay, Hervorhebung |
| 6 | Frontend Protokollseite: Status pro TOP, Streaming, Wiederherstellen, Hinweise auf Veraltetes, Export inkl. Audio |
| 7 | Tests, CI, README |

Build und Test auf dem Testrechner nach den Blöcken 1, 3 und 7.
