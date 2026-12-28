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
- **Modelle nur bei Bedarf** (2026-12-06): Whisper, Alignment und PyAnnote werden nach 5 Minuten ohne
  Transkription freigegeben (`WHISPER_IDLE_UNLOAD_SECONDS`, 0 = immer geladen) und für die nächste neu
  geladen. Gemessen: Grafikspeicher im Leerlauf 3,0 → 0,6 GB, Arbeitsspeicher 1,16 → 1,04 GB, Neuladen
  7–18 s, Spitze während der Transkription 7,8 GB (Batch 8).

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

## Stand der Umsetzung (2026-12-03)

Alle Anforderungen sind umgesetzt (Commits `cd38d13` Block 1, `cd1defb` Block 2, `4e704bb` Block 3,
`3259290` Blöcke 4–6, danach Block 7). Nachweise auf dem Testrechner (RTX 5090, Strata) mit einer echten
Sitzung (3:10 h, 16 Sprecher) und ihrer Einladung:

| # | Nachweis |
|---|---|
| 1 | `scripts/smoke-test-gpu.sh`: torch 2.7.1+cu128 mit `sm_120`, CTranslate2 float16 auf CUDA; 3:10 h in 3:15 min transkribiert |
| 2 | Browser-Test: Einladung auf der Zuordnungsseite hochgeladen, Abgleich-Dialog, 11 TOPs mit Nummern übernommen |
| 3 | Browser-Test: alter Text beim Neu-Generieren sofort leer, Statuszeile mit Warteschlangenposition/Zeit, Live-Text, Wiederherstellen |
| 4 | pytest + Browser-Test: Prompt kurz vor „Neu generieren“ geändert → Ergebnis folgt dem neuen Prompt; Hinweis „Prompt seit Erstellung geändert“ |
| 5 | Browser-Test: Suche „Haushalt“ → 32 Treffer, Enter springt weiter |
| 6 | Vitest + Browser-Test: Löschen → Hinweis „Rückgängig“ → 51 Sätze wiederhergestellt |
| 7 | Vitest + Browser-Test: ▲ verschiebt, Nummer bleibt am TOP; „Neu durchnummerieren“ |
| 8 | Browser-Test: Trennlinie um 200 px verschoben, Breite bleibt gespeichert |
| 9 | Vitest + Browser-Test: Begriffe aus den Einstellungen fett markiert (Teilstring, ohne Groß-/Kleinschreibung) |
| 10 | Vitest + Browser-Test: Ausschnitt → Stopp → derselbe Ausschnitt spielt erneut → anderer Sprecher spielt |
| 11 | pytest + Browser-Test: MP3 pro TOP (64 kbit/s mono), ZIP aller TOPs in 8 s |
| 12 | Neustart und Löschen während laufender Transkription; Job wird automatisch fortgesetzt |
| 13 | Kalibrierung über zwei Hälften der Sitzung (gleiche Person 0,90–0,99, andere ≤ 0,47); API-Test der automatischen Erkennung |
| 14 | Vitest + Browser-Test: erneuter Klick springt zum nächsten Block, Chip „Zurück zur vorherigen Stelle“ |
| 15 | Vitest + Browser-Test: Satzansicht, gemischter Absatz farblich geteilt |
| 16 | Browser-Test: Seitenleiste öffnet sich beim ersten Betreten einmal automatisch |

Bekannte Grenzen:
- Die Schwellen der Sprechererkennung sind an zwei Hälften derselben Sitzung kalibriert; zwischen
  verschiedenen Räumen/Mikrofonen können die Ähnlichkeiten niedriger liegen (dann Vorschlag statt Automatik).
- Bildschirmfotos sind vorerst entfernt; neue brauchen eine Demositzung ohne echte Namen.
- README-Links für den Download zeigen weiterhin auf das `aihpi`-Repository, bis das Ziel-Repository feststeht.

## Erweiterung (2026-12-03): Anforderungen 17–22

Geklärt in einer zweiten Anforderungsrunde. Machbarkeitstest zu 17 an einer Testsitzung
(3:56 h, 1728 Sätze, von Hand zugeordnet): ein LLM-Aufruf mit dem ganzen Transkript traf 99,5 % der
Sätze (12 von 14 Abschnittsanfängen exakt) in 18 s; Abschnitte zu 300 Sätzen 99,7 %, zu 150 Sätzen nur
76,9 % (ein Fehlsprung zog 379 Sätze mit).

### 17. Automatische TOP-Zuordnung
- Läuft automatisch als Backend-Job, sobald Transkript und (aus der Einladung extrahierte) Tagesordnung
  vorliegen; die TOP-Extraktion wird dafür ebenfalls ein Backend-Job direkt nach dem Upload.
- Ergebnis wird direkt eingetragen, beim automatischen Lauf **nur in Sätze ohne Zuordnung**.
- Knopf „Automatisch zuordnen“ mit Rückfrage „Alle ersetzen“ / „Nur Lücken füllen“ (mit Anzahl).
- Ein LLM-Aufruf liefert die Satz-IDs, ab denen ein TOP gilt. Passt das Transkript nicht in den Kontext,
  Abschnitte von mindestens 250 Sätzen; reicht der Kontext dafür nicht: klare Meldung, keine Zuordnung.
  Kontextgröße aus `/v1/models` (Strata, vLLM) oder `LLM_CONTEXT_TOKENS`.
- Plausibilitätsprüfung ohne weiteren LLM-Aufruf: Grenzen ohne TOP-Nummer oder Titelwort in der Nähe
  gelten als „ohne Beleg“.
- Darstellung: Hinweisbalken, 🤖-Marke an jeder Grenze, ⚠ bei unbelegten Grenzen, ▲/▼ zum Durchspringen;
  eine Marke verschwindet, sobald an ihrer Grenze von Hand umgeordnet wird.
- Das Ergebnis trägt die bearbeitende Browsersitzung ein (der Server schreibt nie in den Arbeitsstand);
  ist niemand in der Sitzung, beim nächsten Öffnen.

### 18. Sperre auf Sitzung
- Sperre mit Ablaufzeit (Herzschlag, Verfall nach 60 s ohne Herzschlag).
- Andere sehen die Sitzung schreibgeschützt (Ansehen, Audio, Export; nichts Änderndes, auch kein
  Neu-Generieren); „Bearbeitung übernehmen“ mit Rückfrage; die abgelöste Sitzung speichert vorher.
- Kennzeichnung über das Gerät (Betriebssystem, Browser, IP aus `X-Forwarded-For`); ein zweiter eigener
  Tab wird erkannt („Hier weiterarbeiten“).

### 19. Sprechernamen im Transkript
- Benannte Sprecher erscheinen bereits sofort (kein Fehler). Neu: unbenannte Sprecher in der Seitenleiste
  gelb markiert mit Filter „Nur unbenannte (n)“; im Transkript grau-kursiv, Klick öffnet die Seitenleiste
  bei diesem Sprecher.

### 20. Kopieren auf der Zuordnungsseite
- „Kopieren ▾“: „Transkript dieses TOP“ und „Gesamtes Transkript“; Absätze mit Sprechernamen und
  TOP-Überschriften, nicht Zugeordnetes unter „(ohne TOP)“, ohne Zeitmarken.

### 21. Rückgängig
- ↶/↷ und Strg+Z / Strg+Y (nicht in Eingabefeldern) für alle Änderungen auf der Zuordnungsseite außer
  Sprechernamen, einschließlich automatischer Zuordnung; bis 100 Schritte; Verlauf nur im Browser.

### 22. Standardmäßig Sätze
- Entfällt: Die Ansicht wird bereits pro Seite im Browser gemerkt.

### Stand der Umsetzung 17–21 (2026-12-03)

Umgesetzt in Commit `e9315ae` (Feinschliff danach). Nachweise auf dem Testrechner:

| # | Nachweis |
|---|---|
| 17 | Browser-Test: Upload einer Testsitzung (3:10 h) + Einladung → Extraktion, Transkription und automatische Zuordnung ohne weiteres Zutun; 1588/1597 Sätze, 10 Grenzen. Messung an der Handzuordnung der ersten Testsitzung: 99,7–99,9 % (ein Aufruf), 99,7 % (4 Abschnitte). Doppelte TOP-Nummern (nichtöffentlicher Teil) über eindeutige Referenzen gelöst (an einer weiteren Testsitzung sichtbar geworden). |
| 18 | pytest (Sperre, 423, Übernahme) + Browser-Test mit zwei Browsern: Nur-Ansehen mit Gerät, Übernahme in 5 s, abgelöste Seite mit Hinweis |
| 19 | Vitest + Browser-Test: Klick auf `SPEAKER_16` öffnet die Seitenleiste mit Fokus auf dessen Namensfeld |
| 20 | Vitest + Browser-Test: gesamtes Transkript mit TOP-Überschriften in der Zwischenablage |
| 21 | Vitest + Browser-Test: Strg+Z nimmt die automatische Zuordnung zurück (0/1597), Strg+Y stellt sie her; ↶ für einzelne Klicks |

Hinweis: Sitzungen, die vor diesem Stand angelegt wurden, haben keinen Extraktions-Job; dort startet die
automatische Zuordnung nur über den Knopf „🤖 Automatisch zuordnen“.

## Erweiterung (2026-12-04): Anforderungen 23–24

### 23. Corporate Design
- Austauschbar zur Laufzeit: Ordner `branding/<name>/` mit `theme.json` (Name der Anwendung, Farben,
  Schriften, Logo, Favicon, Fuß, Export) wird eingebunden und per `.env` (`BRANDING`) gewählt. Ohne Ordner gilt
  das eingebaute Standard-Design (bisheriges Aussehen). Mitgeliefert: `standard`; eigene Designs liegen nur lokal (nicht im Repository).
- Ein Design des Betreibers bringt eigene Farben (Textfarben mit Kontrast ≥ 4,5 : 1), frei lizenzierte und lokal
  ausgelieferte Schriften (kein Google-Server), Logo in der Kopfzeile und Favicon mit; Förderlogos (BMFTR,
  KI-Servicezentrum) bleiben im Fuß.
- Word-Export: liegt eine Vorlage (`.docx`) im Branding-Ordner, wird sie gefüllt (Platzhalter `{{gremium}}`,
  `{{datum}}`, `{{ort}}`, `{{titel}}`, `{{protokolltyp}}`, `{{inhalt}}`); sonst Protokoll im Design der
  `theme.json` (Logo oben rechts, Schriften, Farben, Seitenzahlen).

### 24. Protokolltypen
- Ein Protokolltyp hat Name, Beschreibung, Prompt pro TOP und Prompt für das Gesamtgespräch.
- Verwaltung in den Einstellungen: anlegen, umbenennen, kopieren, löschen, „Standard für neue Sitzungen“.
  „Standard“ existiert immer, ist nicht löschbar und lässt sich auf den mitgelieferten Prompt zurücksetzen. Die
  bisherigen Prompts werden zum Inhalt von „Standard“.
- Auswahl pro Sitzung oben auf der Protokollseite; ein Wechsel markiert Zusammenfassungen als veraltet
  („Alle veralteten neu generieren“). Export-Überschrift nennt den Typ („Ergebnisprotokoll: …“), bei
  „Standard“ weiterhin „Niederschrift: …“.

### Stand der Umsetzung 23–24 (2026-12-04)

Nachweise auf dem Testrechner (dort läuft ein eigenes Design des Betreibers):

| # | Nachweis |
|---|---|
| 23 | Vitest (Theme laden/anwenden) + pytest (Word im Theme-Stil, Vorlage mit Platzhaltern) + Browser-Test: Logo, Favicon, Primärfarbe, Hausschriften geladen, Förderlogos im Fuß; Word-Export mit Logo im Kopf, Überschriftenfarbe, Hausschrift und Seitenzahlen |
| 24 | pytest (Typen-Verwaltung, Übernahme der bisherigen Prompts in „Standard“, Erzeugung mit Typ-Prompt, Export-Überschrift) + Vitest (veraltet bei Typwechsel) + Browser-Test: Typ in den Einstellungen angelegt, Wechsel auf der Protokollseite markiert 5 Zusammenfassungen veraltet, neu erzeugt mit dem Typ-Prompt, Word-Überschrift „E2E Ergebnisprotokoll: …“ |

Regression unter dem neuen Design: `browser_flow.py` und `features_17_21.py` laufen vollständig durch.

## Erweiterung (2026-12-07): Anforderungen 25, 27, 29

### 25. Sprecher hinzufügen
- Im Bearbeitungsmodus des Transkripts (siehe 29) bekommen markierte Sätze über „Sprecher ändern“ einen
  vorhandenen oder einen **neuen Sprecher** (Name Pflicht, internes Label `MANUELL_01` …). Die Erkennung wird
  nicht neu gestartet.
- Neue und veränderte Sprecher lassen sich als Sprecherprofil speichern: der Stimm-Fingerabdruck wird aus den
  Audiostellen ihrer *aktuellen* Sätze berechnet (nie die Mischstimme des ursprünglichen Labels). Beim Verlassen
  des Bearbeitungsmodus rechnet ein kurzer GPU-Job die Fingerabdrücke geänderter Sprecher neu, damit die
  Profil-Vorschläge stimmen. Unter etwa 10 s Sprechzeit gibt es einen Hinweis.

### 27. Beim Anhören in die Zeile springen
- Der offene Sprecher-Drawer macht rechts Platz, statt das Transkript zu verdecken (unter 1100 px Breite liegt er
  weiter darüber).
- „Ausschnitt anhören“ / „↻ anderer“ scrollt das Transkript zum Absatz und rahmt ihn ein; während der Wiedergabe
  läuft die Satz-Hervorhebung mit.

### 29. Bearbeiten im Transkript
- Schalter „✎ Bearbeiten“ im Transkriptkopf, auf Zuordnungs- und Protokollseite. Im Modus markiert ein Klick Sätze
  (auch einzelne Sätze im Absatz, Umschalt-Klick für Bereiche) statt TOPs zuzuordnen.
- Text eines Satzes ändern, **Satz teilen** an der Schreibmarke (beide Teile behalten TOP und Sprecher, Zeiten
  anteilig nach Textlänge geschätzt), **Satz löschen** (ausgeblendet, wiederherstellbar). Kein Zusammenführen,
  keine Zeitstempel von Hand.
- Das Original (`transcript.json`) bleibt unverändert; die Korrekturen liegen als Überlagerung im Arbeitsstand
  und gelten überall (Anzeige, Suche, Kopieren, Zusammenfassung, automatische Zuordnung, Fingerabdruck). Geänderte
  Sätze tragen ✎ (Original im Tooltip), „Original wiederherstellen“ pro Satz, ↶/↷ für alle Änderungen.

### Stand der Umsetzung 25, 27, 29 (2026-12-07)

Nachweise auf dem Testrechner (RTX 5090, `features_25_29.py` mit einem 10-Minuten-Ausschnitt einer echten Sitzung):

| # | Nachweis |
|---|---|
| 25 | Vitest (Sprecher ändern, `MANUELL_01` anlegen) + pytest (Fingerabdruck nur für geänderte Sprecher neu, Profil erst danach, Wiedererkennung in der Folgesitzung) + Browser-Test: Satz bekommt neuen Sprecher, Job rechnet `MANUELL_01`, `SPEAKER_00`, `SPEAKER_01` in ca. 1 s neu, „Als Profil speichern“ wird freigegeben, Hinweis bei 1 s Sprechzeit. Messung: aus den Sätzen berechneter Fingerabdruck vs. Diarisierung Kosinus 0,99 (fremde Sprecher ≈ 0,2) |
| 27 | Vitest (Hörprobe meldet ihren Satz) + Browser-Test: Transkript endet links vom Drawer, Hörprobe eines Sprechers scrollt seinen Absatz ins Bild und rahmt ihn ein |
| 29 | Vitest (Überlagerung, Teilen mit Zeitschätzung, Löschen, Original, Rückgängig; Bedienung im Modus) + pytest (automatische Zuordnung liest korrigierten Text) + Browser-Test: Text ändern mit ✎, Satz teilen, löschen, ↶/↷, auf der Protokollseite ändern und mit ↶ zurück |

Regression: `features_17_21.py` läuft vollständig durch, Backend-Tests im GPU-Image 81/81.

## Erweiterung (2026-12-07): Anforderung 30

### 30. Live-Aufnahme und Aufbereitung
- „🎙 Live aufnehmen“ auf der Startseite: Aufnahme im Browser mit Pegel, Laufzeit, Pause/Weiter, Stopp und
  Mikrofon-Auswahl; danach Transkription (kein Echtzeit-Mitlesen). Titel und Einladung optional.
- Die Aufnahme geht alle paar Sekunden stückweise an den Server; Abbrüche hinterlassen eine „Aufnahme
  unterbrochen“ zum Fortsetzen oder Abschließen (ADR-0009). Upload nimmt zusätzlich WebM, OGG und Opus.
- „Nur eine Person spricht“ (ohne Einladung voreingestellt): keine Sprechererkennung, optional ein Name.
- Ohne Einladung (aufgenommen oder hochgeladen) gilt der Diktat-Ablauf: ohne Tagesordnung, sofort
  zusammengefasst, Start auf der Protokollseite. Protokolltyp schon beim Start wählbar; mitgeliefert wird der Typ
  „Diktat“ (Vermerk: Anliegen, Kernaussagen, nächste Schritte), anpassbar, zurücksetzbar, löschbar.
- Mikrofon nur über https: dafür sorgt ein Reverse-Proxy des Betreibers (README); über http erklärt die App das.
- Handy: die Aufnahmeansicht ist dafür ausgelegt, der Bildschirm bleibt während der Aufnahme an; die übrige
  Anwendung ist am Handy nur lesbar.

### Stand der Umsetzung 30 (2026-12-07)

| Nachweis | |
|---|---|
| pytest | Aufnahme in Abschnitten (Reihenfolge, doppelte Abschnitte, Lücke → 409, Fortsetzen, verspäteter letzter Abschnitt, leere Aufnahme), Zusammenfügen mit echtem ffmpeg, eine Person ohne Sprechererkennung und ohne Fingerabdruck, Optionen beim Start, Typ „Diktat“ (einmal mitgeliefert, zurücksetzbar, gelöscht bleibt gelöscht) – 88/88 im GPU-Image |
| Vitest | Übertragung mit Wiederholung bei Netzfehlern, Überspringen bereits gespeicherter Abschnitte, Abbruch bei Sperre; Startseite (Vorschläge je nach Einladung, Optionen im Upload, Hinweis über http) |
| Browser-Test (`features_30.py`, Chromium mit eingespieltem Mikrofon auf dem Testrechner) | Aufnahme mit Pause, Verlassen der Seite → „Aufnahme unterbrochen“, Fortsetzen als zweiter Abschnitt, Stopp → 28 s MP3, ein Sprecher mit Namen, Zusammenfassung mit „Diktat“, Start auf der Protokollseite |

Regression: `features_25_29.py` und `features_23_24.py` laufen vollständig durch.

## Erweiterung (2026-12-08): Anforderung 31

Geklärt in einer Anforderungsrunde („grill-me“). Einsatz: etwa 20 Personen, nur internes Netz bzw. VPN.
Tragende Entscheidungen: [ADR-0010](adr/0010-anmeldung-mit-gruppen-als-arbeitsbereiche.md).

### 31. Anmeldung und Gruppen
- **Gruppen als Arbeitsbereiche:** Jede Sitzung gehört einer Gruppe; nur deren Mitglieder sehen und bearbeiten
  sie. Gruppenwahl beim Anlegen (entfällt bei nur einer Gruppe); Sitzungsliste nach Gruppe filterbar.
- **Rollen:** Administrator (Konten, Gruppen, Mitgliedschaften, Aufbewahrung je Gruppe, Sitzungen verschieben,
  sieht alle Sitzungen) und Nutzer.
- **Pro Gruppe:** Protokolltypen und Hervorhebungsbegriffe (von allen Mitgliedern pflegbar; neue Gruppe mit Kopien
  der mitgelieferten Typen), Sprecherprofile (nicht verschiebbar), Aufbewahrungsfrist (≤ `SESSION_RETENTION_DAYS_MAX`,
  Warnung vor dem Verkürzen).
- **Gruppe auflösen** löscht alles darin nach Eintippen des Namens. **Umstieg:** Bestehendes kommt in „Allgemein“.
- **Konten** in der Anwendung, Benutzername = Windows-Anmeldename; Passwortprüfung austauschbar (später LDAP/AD).
  Sperren statt Löschen.
- **Passwörter:** mindestens 8 Zeichen, Groß-/Kleinbuchstaben, Ziffer, Ablauf nach 365 Tagen; Sperrliste häufiger
  Passwörter; nicht gleich dem bisherigen; Argon2id. Erst- und Ersatzpasswort als Einmalpasswort vom Administrator
  (7 Tage gültig). Ab dem 5. Fehlversuch wachsende Wartezeit bis 15 min, keine Sperre.
- **Erster Administrator / Notfall:** `docker compose exec backend python -m auth admin <name>`.
- **Anmeldung:** serverseitig, Cookie `HttpOnly`/`Secure`/`SameSite=Strict`. Ohne „Angemeldet bleiben“ bis zum
  Schließen des Browsers (serverseitig 12 h ohne Anfrage), mit höchstens 30 Tage (verkürzbar, standardmäßig aus).
  „Meine Anmeldungen“ mit Beenden; Sperre oder Passwortwechsel beendet alle. Abgelaufene Anmeldung → Anmeldefenster
  über der Seite, Arbeit und Live-Aufnahme bleiben erhalten.
- **Durchsetzung im Backend** an jedem Endpunkt außer `/health` und Anmeldung; Port `8010` nicht mehr
  veröffentlicht; https über den Reverse-Proxy der IT (`TRUSTED_PROXY`), Anmeldung nur über https.
- **Änderungsprotokoll** der Sicherheitsereignisse inkl. Zugriffen von Administratoren auf fremde Gruppen; keine
  Lesezugriffe; nur für Administratoren; 12 Monate.
- **Betrieb (README):** `./data` und Backups verschlüsselt ablegen; Port 3000 per Firewall nur für den Proxy;
  Personalrat und Datenschutzbeauftragte beteiligen.

Umsetzung in Blöcken: (1) Konten und Anmeldung, (2) Gruppen und Datenumzug, (3) Gruppeneinstellungen und
Sprecherprofile pro Gruppe, (4) Verwaltungsoberfläche und Änderungsprotokoll.

### Stand der Umsetzung 31, Block 1: Konten und Anmeldung (2026-12-08)

Umgesetzt: Konten mit Rollen (`auth.py`), Anmeldungen auf dem Server mit Cookie, Prüfung an jedem Endpunkt
(`auth_api.py`), Passwortregeln, Einmalpasswörter, wachsende Wartezeit, Befehl `python -m auth admin`,
Änderungsprotokoll (`audit.py`; bisher Anmeldungen, Konten, Sitzungen, Sprecherprofile, Protokolltypen),
Kontenverwaltung als API (Oberfläche folgt in Block 4), Backend-Port nicht mehr veröffentlicht, Proxy-Erkennung
über `TRUSTED_PROXY`. Frontend: Anmeldeseite, erster Passwortwechsel, Anmeldefenster bei abgelaufener Anmeldung
(wartende Anfragen laufen danach weiter), Menü mit „Passwort ändern“, „Meine Anmeldungen“, „Abmelden“; Sperrbanner
mit Namen. Gruppen folgen in Block 2; bis dahin sieht jede angemeldete Person alle Sitzungen.

Nachweise auf dem Testrechner (https über einen Caddy-Testproxy `pa-https-proxy` auf Port 3443):

| Nachweis | |
|---|---|
| pytest | 119/119 im GPU-Image, davon 31 neu (`test_auth.py`): Passwortregeln, Einmalpasswort und Ablauf, 365 Tage, Wartezeit auch für unbekannte Namen, Cookie-Attribute, 12 h / 30 Tage, Passwortwechsel beendet andere Anmeldungen, Sperren/Zurücksetzen, letzter Administrator, Löschen nur gesperrt und ohne Protokolleinträge, Origin-Prüfung, nur https, Proxy-Kopfzeilen nur vom `TRUSTED_PROXY`, offener SSE-Strom endet mit der Anmeldung, Kommandozeile |
| Vitest | 81/81, davon 10 neu: wartende Anfrage wird nach erneuter Anmeldung wiederholt, Anmeldeseite, Einrichtungshinweis, http-Hinweis, Einmalpasswort ersetzen, Anmeldefenster über der App |
| Netz | Port 8310 geschlossen; über `http://…:3300` `https_ok: false`, auch mit gefälschtem `X-Forwarded-Proto`; über den Proxy `true`; ohne Cookie 401 (auch Audio) |
| Smoke-Test | `scripts/smoke-test-gpu.sh` meldet sich im Container mit einem eigenen, danach gesperrten Konto an; bestanden |
| Browser-Test (`feature_31_block1.py`) | http verweigert, falsches Passwort, Einmalpasswort → „Sommer2026“ abgelehnt → eigenes Passwort, Menü, Meine Anmeldungen, Konto über die API angelegt, Cookie `HttpOnly`/`Secure`/`Strict` mit 30 Tagen, Sperrbanner „E2E Admin · Linux, Chrome · …“, beendete Anmeldung → Fenster über der Seite → angemeldet → Einstellungen laden weiter, Änderungsprotokoll, Wartezeit nach 5 Fehlversuchen, Abmelden |
| Browser-Test (`check_media_31.py`) | Audio (MP3, 2:54 h), Markdown-Download und SSE mit dem Cookie |

Nicht erneut gelaufen: die älteren Browser-Tests (`browser_flow.py`, `features_*.py`); sie rufen die API ohne
Anmeldung auf und müssen dafür angepasst werden.

### Stand der Umsetzung 31, Block 2: Gruppen und Datenumzug (2026-12-08)

Umgesetzt: Gruppen mit Mitgliedern und eigener Aufbewahrung (`groups.py`), jede Sitzung trägt `group_id`; Zugriff
nur für Mitglieder (fremde Sitzungen und deren Jobs: 404), Administratoren sehen alle, das Öffnen einer fremden
Gruppe wird einmal pro Anmeldung protokolliert. Beim Start kommen Sitzungen ohne Gruppe nach „Allgemein“.
Gruppenverwaltung als API (anlegen, umbenennen, Mitglieder, Aufbewahrung mit Vorschau, auflösen mit Namensbestätigung;
Oberfläche in Block 4); Administratoren verschieben Sitzungen. Frontend: Gruppenwahl beim Anlegen (nur bei mehreren
Gruppen), Hinweis ohne Gruppe, Filter und Gruppe in der Sitzungsliste, Aufbewahrung je Gruppe, Verschieben für
Administratoren, Gruppe neben dem Sitzungstitel. Protokolltypen, Hervorhebungsbegriffe und Sprecherprofile sind noch
zentral (Block 3).

| Nachweis | |
|---|---|
| pytest | 131/131 im GPU-Image, davon 12 neu (`test_groups.py`): Sichtbarkeit und 404 für alle Sitzungs-Endpunkte, Gruppenwahl, Filter, Protokoll fremder Zugriffe (einmal), Verschieben ohne neue Frist, Aufbewahrung pro Gruppe mit Höchstwert und Vorschau, Mitglieder, Auflösen, Konto löschen, Datenumzug, Ereignisstrom endet ohne Mitgliedschaft |
| Vitest | 85/85, davon 4 neu (Gruppenwahl, ohne Gruppe, Filter und Aufbewahrungstext, Verschieben) |
| Datenumzug | Testrechner: 6 Sitzungen nach „Allgemein“, Zeitstempel unverändert |
| Smoke-Test | bestanden (Konto `smoketest` in eigener Gruppe „Smoke-Test“, Aufbewahrung 1 Tag) |
| Browser-Test (`feature_31_block2.py`) | eine Gruppe: keine Auswahl, Sitzung landet dort; zwei Gruppen: Auswahl Pflicht, Filter, „je nach Gruppe 3–7 Tage“; fremde Sitzung „nicht gefunden“, Audio 404; Administrator sieht alle, verschiebt, Zugriff protokolliert; Auflösen löscht die Testsitzungen |
| Gegenprobe | `feature_31_block1.py` und `check_media_31.py` laufen weiter durch |

### Stand der Umsetzung 31, Block 3: Gruppeneinstellungen und Sprecherprofile (2026-12-08)

Umgesetzt: Protokolltypen, Hervorhebungsbegriffe und Sprecherprofile liegen pro Gruppe unter `./data/groups/<id>/`
(`group_data.py`) und werden über `/api/groups/<id>/…` angesprochen; nur Mitglieder (und Administratoren) erreichen
sie, sonst 404. Eine neue Gruppe bekommt die mitgelieferten Protokolltypen und keine Begriffe. Sitzungen nutzen die
Typen und Profile ihrer Gruppe (Anlegen, Zusammenfassung, Export, Wiedererkennung, „zu Profil hinzufügen“). Beim
Start wandern die bisherige zentrale `settings.json` und `speakers/profiles.json` nach „Allgemein“; das Auflösen einer
Gruppe löscht auch ihre Einstellungen und Profile. Frontend: Einstellungen mit Gruppenauswahl (bei mehreren Gruppen),
Startseite zeigt die Protokolltypen der gewählten Gruppe, Sitzungen die ihrer eigenen. Entfallen: die einmalige
Übernahme alter Browser-Prompts (ADR-0005).

| Nachweis | |
|---|---|
| pytest | 136/136 im GPU-Image, davon 5 neu: eigene Einstellungen je Gruppe, 404 für fremde Gruppen, Sitzungen nutzen die Typen ihrer Gruppe (Prompt bei der Erzeugung), Profile bleiben in der Gruppe (keine Wiedererkennung, kein Hinzufügen über Gruppen hinweg), Auflösen löscht den Ordner, Umzug der zentralen Dateien |
| Vitest | 86/86, davon 1 neu (Einstellungsfenster wechselt Begriffe und Profile mit der Gruppe) |
| Datenumzug | Testrechner: `settings.json` und 16 Sprecherprofile byte-gleich nach „Allgemein“ (Sicherung unter `~/workspace/pa-backup-block3`) |
| Smoke-Test | bestanden |
| Browser-Test (`feature_31_block3.py`) | Einstellungen der zweiten Gruppe wählen, Begriffe speichern, Typ anlegen; Startseite zeigt Typen der gewählten Gruppe; Person mit einer Gruppe sieht nur deren Einstellungen, fremde Gruppen und Profile 404; 16 Profile nur in „Allgemein“ |
| Gegenprobe | `feature_31_block1.py`, `feature_31_block2.py` laufen weiter durch |

### Stand der Umsetzung 31, Block 4: Verwaltung und Änderungsprotokoll (2026-12-08)

Umgesetzt: Seite „Verwaltung“ für Administratoren (Personenmenü, Adresse `?verwaltung=konten|gruppen|protokoll`).
*Konten*: anlegen mit einmal angezeigtem Einmalpasswort, Name und Rolle, Passwort zurücksetzen, sperren/entsperren,
aktive Anmeldungen ansehen und beenden, gesperrte Konten löschen (nur ohne Protokolleinträge); Status zeigt offenes
Einmalpasswort, abgelaufenes Passwort, Wartezeit und fehlende Gruppe. *Gruppen*: anlegen, umbenennen, Mitglieder per
Auswahl, Aufbewahrung mit Warnung samt Titeln der Sitzungen, die eine kürzere Frist löschen würde, Auflösen nach
Eingabe des Namens. *Änderungsprotokoll*: lesbare Ereignisse mit Namen statt IDs, Filter nach Person (handelnd oder
betroffen), Gruppe, Ereignis und Zeitraum, Warnereignisse hervorgehoben, ältere Einträge nachladen. Backend: Filter
`group` und `until`, Kennzeichen `more`.

| Nachweis | |
|---|---|
| pytest | 137/137 im GPU-Image, davon 1 neu (Filter des Änderungsprotokolls) |
| Vitest | 93/93, davon 7 neu (Texte des Änderungsprotokolls; Verwaltung: nur Administratoren, Konto anlegen mit Einmalpasswort, Sperren mit Rückfrage, Mitglieder, Warnung vor kürzerer Aufbewahrung, Auflösen erst nach Name, Protokoll mit Namen und Filtern) |
| Browser-Test (`feature_31_block4.py`) | alles über die Oberfläche: Verwaltung über das Menü, Konto anlegen und Einmalpasswort ablesen, Gruppe anlegen, Mitglied eintragen, neue Person meldet sich an und arbeitet in der Gruppe, sieht keine Verwaltung, Aufbewahrung 2 Tage, Sperren meldet ab, Protokoll nach Person und Ereignis gefiltert, Gruppe aufgelöst |
| Gegenprobe | Smoke-Test, `feature_31_block1–3.py` und `check_media_31.py` laufen weiter durch |

Damit ist Anforderung 31 vollständig umgesetzt.

## Erweiterung (2026-12-11): Anforderung 32

Anlass: Man soll eine Videokonferenz vollständig mitschneiden können, also auch die Stimmen der anderen, die
nur aus dem Lautsprecher kommen. Tragende Entscheidungen: [ADR-0011](adr/0011-computer-ton-ueber-bildschirmfreigabe.md).

### 32. Computer-Ton mitschneiden
- In der Live-Aufnahme gibt es vor dem Start die **Tonquelle**: „Nur Mikrofon“ (wie bisher, voreingestellt) oder
  „Mikrofon + Computer-Ton“. Die Wahl merkt sich der Browser. Die Auswahl erscheint nur, wenn der Browser
  Bildschirmfreigabe kann (nicht am Handy).
- „Computer-Ton auswählen …“ öffnet die Freigabe-Auswahl des Browsers: einen Tab (z. B. Teams-Web, Meet, Jitsi),
  ein Fenster oder den ganzen Bildschirm, jeweils mit „Audio teilen“. Das Bild wird sofort verworfen, nur der Ton
  wird verwendet. Wurde ohne Ton geteilt, erklärt die App, was zu tun ist (Haken setzen, Chrome oder Edge).
- Mikrofon und Computer-Ton werden im Browser zu **einer** Tonspur gemischt; Abschnitte, Übertragung,
  Fortsetzen, Transkription und Sprechererkennung bleiben unverändert. Zwei Pegel zeigen beide Quellen.
- Endet die Freigabe während der Aufnahme („Freigabe beenden“, Fenster zu), läuft die Aufnahme mit dem Mikrofon
  weiter; ein Hinweis bietet an, den Computer-Ton neu zu wählen, ohne die Aufnahme zu unterbrechen.
- Hinweise in der Ansicht: Kopfhörer verwenden (sonst nimmt das Mikrofon die anderen ein zweites Mal auf),
  Einverständnis aller Teilnehmenden einholen (§ 201 StGB); ist die Sitzung auf „Nur eine Person spricht“ gestellt,
  fehlt die Sprechererkennung.
- Grenzen der Browser (README): Firefox und Safari geben keinen Computer-Ton weiter; Chrome und Edge geben Tab-Ton
  überall, den Ton des ganzen Bildschirms bzw. anderer Programme (Teams- oder Zoom-App) sicher unter Windows.

### Stand der Umsetzung 32 (2026-12-11)

Umgesetzt im Frontend (`lib/mixer.ts`, `RecordingView`), Backend unverändert. Die Tonquelle wird im Browser
gemerkt; „Mikrofon + Computer-Ton“ verlangt vor dem Start eine Freigabe mit Ton und zeigt dann zwei Pegel.

| Nachweis | |
|---|---|
| Vitest | 104/104, davon 11 neu (Freigabe: Bild verworfen, ohne Ton erklärt, Abbruch still; Wahl gemerkt; Mischer verbindet und tauscht den Computer-Ton; Ansicht: Mikrofon direkt aufgenommen, Start erst nach Freigabe, Mischung aufgenommen, Freigabe endet → Hinweis und Neuwahl ohne neuen Abschnitt, Hinweis bei „Nur eine Person spricht“, keine Wahl ohne Bildschirmfreigabe) |
| Browser-Test (`features_32.py`, Chromium, Gruppe „Smoke-Test“) | Mikrofon spricht, danach Computer-Ton (a.mp3), Freigabe endet während der Aufnahme, neue Freigabe (c.mp3), Stopp → 52 s, 3 Sprecher; das Transkript enthält 10/11, 12/14 und 6/6 der nur in je einem Clip vorkommenden Wörter (Referenz: Clips einzeln transkribiert) |
| Handtest (2026-12-11) | Ton eines anderen Tabs über den echten Auswahldialog aufgenommen: funktioniert. Der Test kann den Dialog nicht bedienen (im Testcontainer liefern Tab- und Bildschirmaufnahme keinen Ton, auch nicht mit PulseAudio/Xvfb) und ersetzt deshalb `getDisplayMedia`. Noch nicht von Hand geprüft: ganzer Bildschirm mit Systemaudio für die Teams- oder Zoom-App unter Windows. |

## Erweiterung (2026-12-11): Anforderung 33

### 33. Feinschliff der Oberfläche
- **Letzte Sitzungen**: eigene Spalte „Zuletzt geändert“ („heute, 14:32“, „gestern, 09:10“, sonst Datum mit
  Uhrzeit). Der Tooltip nennt den Tag, an dem die Sitzung ohne weitere Änderung gelöscht wird. Unter dem Titel
  steht jetzt „erstellt …“.
- Gruppe, Änderung und Status stehen in festen Spalten mit Überschriften (ein Raster für alle Zeilen), damit
  unterschiedlich lange Statustexte die Gruppe nicht mehr verschieben.
- **Zuordnungsseite**: „✎ Bearbeiten“ steht direkt neben „Kopieren“ statt ganz rechts.
- **Player**: Symbole statt Emoji (10 s zurück/vor als Kreispfeil mit „10“, Abspielen/Pause), größere runde
  Abspieltaste, schmale Fortschrittsleiste, beides in der Hauptfarbe des Corporate Designs (wie die übrigen Schaltflächen), Geschwindigkeit als „1,25×“.

### Stand der Umsetzung 33 (2026-12-11)

Nur Frontend (`StartPage`, `TranscriptPanel`, `CopyMenu`, `AudioPlayer`, `index.css`).

| Nachweis | |
|---|---|
| Vitest | 107/107, davon 3 neu (Spalten und „heute“ in der Liste, „Bearbeiten“ neben „Kopieren“, Player-Beschriftungen und „1,25×“) |
| Ansicht im Browser (Testhost, Chromium) | Liste mit vielen Sitzungen in vier Gruppen: Spalten bündig; Zuordnungsseite und Sprecher-Fenster mit dem neuen Player geprüft |

## Erweiterung (2026-12-12): Anforderung 34

Anlass: Datenschutz- und IT-Sicherheitsunterlagen für den Einsatz. Beim Abgleich des Berechtigungskonzepts mit dem
Code fielen Lücken im Änderungsprotokoll auf.

### 34. Lücken im Änderungsprotokoll schließen, Datenschutzunterlagen
- Greift ein Administrator auf eine fremde Gruppe zu, wird **jeder** Zugriff festgehalten, nicht nur das Öffnen der
  Sitzung: Ton, Transkript, Export, Jobs usw. einer Sitzung (`admin_session_access`, mit der ersten Anfrage als
  `path`), Einstellungen und Sprecherprofile einer Gruppe (`admin_group_access`) und die Sitzungsliste mit Titeln
  fremder Gruppen (`admin_session_list`). Jeweils einmal pro Anmeldung und Sitzung bzw. Gruppe.
- Das endgültige Löschen eines Kontos wird protokolliert (`account_deleted`).
- Automatische Löschungen stehen im Änderungsprotokoll mit dem Akteur „system“: Sitzungen nach Ablauf der Frist
  (`session_expired`, mit Titel, Gruppe und Frist) und das Löschen alter Monate des Änderungsprotokolls
  (`audit_purged`).
- Der Filter „Gruppe“ im Änderungsprotokoll findet auch Einträge, die mehrere Gruppen nennen.
- Unterlagen in `docs/datenschutz/`: Berechtigungskonzept, Datenschutz-Folgenabschätzung, IT-Sicherheitskonzept
  mit TOMs, Löschkonzept.

### Stand der Umsetzung 34 (2026-12-12)

Backend (`main.py`, `auth_api.py`, `audit.py`, `sessions.py`), Frontend nur Texte (`lib/auditText.ts`).

| Nachweis | |
|---|---|
| pytest | 138 bestanden, davon 3 neu und 2 erweitert (direkter Ton-Abruf, Job, Einstellungen und Sprecherprofile fremder Gruppen je einmal pro Anmeldung, neue Anmeldung erneut; Sitzungsliste einmal und über den Gruppenfilter auffindbar; Kontolöschung; Ablauf der Frist mit Akteur „system“; Löschen alter Monate). Lokal ohne ffmpeg: die 2 Export-Tests, die ffmpeg brauchen, nicht gelaufen. |
| Vitest | 108/108, davon 1 neu (Texte der neuen Ereignisse) |

## Erweiterung (2026-12-12): Anforderung 35

Anlass: offene Maßnahmen aus dem [IT-Sicherheitskonzept](datenschutz/it-sicherheitskonzept.md), Abschnitt 5.

### 35. Sicherheits-Header, kein Browser-Cache, begrenzte Logs, offline im Betrieb
- **S2:** Alle Antworten unter `/api/` tragen `Cache-Control: no-store` (auch 401/403), damit Ton, Transkripte und
  Exporte nicht im Browser-Cache der Arbeitsplätze bleiben. Der Ereignisstrom behält `no-cache, no-transform`.
- **B3:** Der nginx des Frontends setzt für alle Antworten eine strenge `Content-Security-Policy` (nur eigene
  Quellen, keine Inline-Skripte oder -Styles, kein Einbetten in fremde Seiten), `X-Content-Type-Options`,
  `X-Frame-Options`, `Referrer-Policy`, `Cross-Origin-Opener-Policy` und `Permissions-Policy` (Mikrofon und
  Bildschirmfreigabe nur für die eigene Seite); `server_tokens off`. Damit die CSP ohne `'unsafe-inline'` auskommt,
  lädt das Corporate Design seine Schriften über die FontFace-API statt über ein eingefügtes `<style>`.
  HSTS bleibt Sache des Reverse-Proxys (README).
- **S3:** Container-Logs sind begrenzt (`LOG_MAX_SIZE`, Standard 10 MB, `LOG_MAX_FILE`, Standard 3), in
  `docker-compose.yml` und im Startpaket (`deploy/`).
- **N7:** Im Betrieb keine Anfragen ins Internet: `HF_HUB_OFFLINE=1`/`TRANSFORMERS_OFFLINE=1` im Image und in
  Compose (`HF_HUB_OFFLINE=0` nur, um ohne neues Image ein anderes Whisper-Modell zu laden). Dabei aufgefallen:
  WhisperX lud die Daten des NLTK-Satzteilers (`punkt_tab`) bei der ersten Transkription nach jedem Start von
  GitHub; ohne Internetzugang wäre die Transkription gescheitert. Die Daten liegen jetzt im Image.

### Stand der Umsetzung 35 (2026-12-12)

Backend (`auth_api.NoStoreMiddleware`, Dockerfiles), Frontend (`security-headers.conf`, `nginx.conf`, `lib/theme.ts`),
Compose-Dateien, README, `deploy/env.example`.

| Nachweis | |
|---|---|
| pytest | 142 bestanden im Backend-Image auf dem Testhost (mit ffmpeg), davon 1 neu (`no-store` für Liste, Sitzung, Ton auch mit `Range`, Transkript, Export, 401; Ereignisstrom und `/health` unverändert) |
| Vitest | 110/110, davon 2 neu (Schriften als FontFace ohne `<style>`, Browser ohne FontFace) |
| nginx | `nginx -t` mit der Vorlage; Header über den https-Testproxy auf Seite, Skript, `/branding/`, API (200 und 401) und `/health` geprüft |
| Browser-Test `feature_35.py` (Chromium, Testhost) | Startseite mit Corporate Design (PT Sans und Roboto Slab per FontFace geladen, kein `<style>`), Zuordnungsseite, Sprecher-Fenster, Einstellungen, Wiedergabe und Springen im Ton, Protokollseite, Verwaltung mit Änderungsprotokoll: keine CSP-Verletzung, alle API-Antworten `no-store` |
| Regression im Browser | `check_media_31.py` (Ton 206, Download, Ereignisstrom) und `features_32.py` (Live-Aufnahme mit Computer-Ton: 10/11, 12/14, 6/6 Wörter wie bei Anforderung 32) bestanden |
| Offline | Transkription mit Alignment und Sprechererkennung im Backend-Image mit `--network none` (60 s, 13 Sätze); vorher scheiterte das Laden des Satzteilers ohne Netz |
| Betrieb auf dem Testhost | Log-Begrenzung (`json-file`, 10m × 3) und `HF_HUB_OFFLINE=1` in beiden laufenden Containern; Einträge aus Anforderung 34 (Zugriff, Sitzungsliste, Gruppeneinstellungen) im echten Änderungsprotokoll |

## Erweiterung (2026-12-12): Anforderung 36

Anlass: letzte offene Maßnahme der Anwendung im [IT-Sicherheitskonzept](datenschutz/it-sicherheitskonzept.md) (B4).

### 36. Container härten
- Beide Container laufen mit nur lesbarem Dateisystem (`read_only`), ohne Linux-Capabilities (`cap_drop: ALL`) und
  ohne Rechteausweitung (`no-new-privileges`), in `docker-compose.yml` und im Startpaket (`deploy/`).
- Das Frontend läuft ohne root: Image `nginxinc/nginx-unprivileged` (Benutzer `nginx`), im Container Port 8080.
  Beschreibbar sind nur die beim Start erzeugte Konfiguration (`/etc/nginx/conf.d`, tmpfs des Benutzers nginx) und
  `/tmp` (tmpfs).
- Das Backend schreibt nur nach `./data` und in ein kleines tmpfs `/tmp`. **Temporäre Dateien** mit Inhalten
  (Uploads während der Übertragung, Ton- und Word-Exporte, ausgelesene Einladungen) liegen in `data/tmp` statt in
  der Container-Schicht unter `/var/lib/docker`, also auf dem verschlüsselten Datenträger; der Ordner wird bei jedem
  Start geleert.
- Grenzen für Speicher, CPU und Prozesse setzt die Anwendung nicht; sie hängen von Länge der Sitzungen und GPU ab
  und sind Sache des Betreibers (IT-Sicherheitskonzept B8).

### Stand der Umsetzung 36 (2026-12-12)

Compose-Dateien, Frontend-Image (`Dockerfile`, `nginx.conf`), Backend (`main._use_private_tempdir`), README.

| Nachweis | |
|---|---|
| pytest | lokal 140 bestanden (ohne die 2 ffmpeg-Tests), davon 1 neu (temporäre Dateien in `DATA_DIR/tmp`, Reste beim Start gelöscht, Upload über 1 MB hinterlässt nichts) |
| Testhost, laufende Container | beide `ReadonlyRootfs=true`, `CapDrop=[ALL]`, `no-new-privileges`; Frontend als `nginx` (uid 101), Backend als Nutzer des Hosts; Schreibversuche außerhalb der erlaubten Bereiche: „Read-only file system“ |
| Transkription | im Backend-Image mit `--read-only`, `--cap-drop ALL`, `no-new-privileges` und ohne Netz (60 s, 13 Sätze, Sprechererkennung) |
| Browser-Tests (Chromium, Testhost) | `feature_35.py` (Ansichten, CSP, `no-store`), `check_media_31.py` (Ton 206, Download, Ereignisstrom), `features_23_24.py` (Corporate Design mit Schriften, Upload mit Einladung, Zuordnung, Zusammenfassung, Word-Export), `features_32.py` (Live-Aufnahme mit Computer-Ton: 11/11, 12/14, 6/6 Wörter) bestanden; Ton-ZIP-Export über die API (200, `no-store`) |
| Backend-Log | keine Schreib- oder Rechtefehler; in `data/tmp` nach den Tests nur Caches von Matplotlib und Torch (keine Inhalte) |

## Erweiterung (2026-12-14): Anforderungen 37–39

Die Nummern 34–36 waren schon vergeben; die drei Wünsche vom 14.12. laufen deshalb als 37–39.

### 37. Transkript als Word herunterladen
- Auf der Protokollseite steht unter „Protokoll:“ eine eigene Zeile `Transkript: [📄 Word (.docx)]  ☑ mit Zeitmarken`
  (grauer Button; nur Word, nur auf dieser Seite – für Klartext gibt es „Kopieren“ auf der Zuordnungsseite).
- Aufbau wie „Kopieren → Gesamtes Transkript“: Aufnahmereihenfolge, TOP-Überschrift bei jedem Wechsel (ein TOP, der
  später wieder drankommt, erscheint erneut), nicht zugeordnete Teile unter „(ohne TOP)“, Absätze „Name: Text“.
  Ein Diktat (nur „Gesamtes Gespräch“ bzw. ohne TOP) hat keine Überschriften.
- Grundlage ist das korrigierte Transkript (Korrekturen, Sprecherwechsel, ohne gelöschte Sätze) mit den vergebenen
  Sprechernamen.
- „mit Zeitmarken“ (voreingestellt an, im Browser gemerkt): jeder Absatz beginnt mit „[1:23:45]“ in Grau. Gilt nur
  für den Download; „Kopieren“ bleibt ohne Zeitmarken.
- Gestaltung im Export-Stil des Corporate Designs (Logo, Schriften, Farbe der Überschriften, Seitenzahlen), aber nie
  in der Word-Vorlage des Protokolls. Kopf „Transkript: <Gremium bzw. Titel>“ mit Datum und Ort, Dateiname
  `Transkript_<Gremium bzw. Titel>.docx`. Zugriffe von Administratoren auf fremde Gruppen hält Anforderung 34 fest.

### Stand der Umsetzung 37 (2026-12-14)

Backend `exports.py` (`transcript_sections`, `transcript_docx`, gemeinsamer `_styled_document` mit dem Protokoll),
`GET /api/sessions/{id}/export/transcript.docx?timestamps=true|false`; Frontend `ProtocolPage` (Export-Bereich).

| Nachweis | |
|---|---|
| pytest | 146/146 im GPU-Image, davon 3 neu und 1 erweitert (Abschnitte in Aufnahmereihenfolge mit wiederholtem TOP und „(ohne TOP)“, Diktat ohne Überschrift, Word mit und ohne Zeitmarken, Endpunkt mit Dateiname und `timestamps=false`) |
| Vitest | 2 neu (Link mit Zeitmarken voreingestellt; abgeschaltet, gemerkt, vorher gespeichert) |
| Browser (Testhost, Chromium) | Sitzung mit Einladung, automatisch zugeordnet, auf der Protokollseite beide Varianten heruntergeladen: Titel, Datum, Logo, Seitenzahlen, TOP-Überschriften, „[0:04] SPEAKER_00: …“ bzw. ohne Zeitmarke |

### 38. Symbol der automatischen Zuordnung
- Statt des Roboterkopfs (🤖) zeigt ein schlichtes Funkel-Symbol (SVG in Schriftfarbe) „vom Sprachmodell erzeugt –
  bitte prüfen“, an allen Stellen: Button „Automatisch zuordnen“ / „läuft …“, Hinweisbalken (läuft, nicht möglich,
  zugeordnet), Marken mit Beleg im Transkript, Meldung „Automatisch zugeordnet: …“.
- Die gelbe Marke ohne Beleg behält das Warndreieck, ebenfalls als SVG (auch im Hinweisbalken „… ohne Beleg“).

### Stand der Umsetzung 38 (2026-12-14)

Frontend `components/Icons.tsx` (`SparklesIcon`, `WarningIcon`); Marken tragen `data-mark="evidenced|unevidenced"`
(Browser-Test `features_17_21.py` zählt sie darüber). Die Meldung (Toast) kann jetzt ein Symbol tragen.

| Nachweis | |
|---|---|
| Vitest | Marken-Test umgestellt (Symbol statt Emoji, Art über `data-mark`, kein 🤖/⚠ mehr im Text) |
| Browser (Testhost, Chromium) | Button, Balken „Automatisch zugeordnet“, zwei Marken und Meldung mit dem neuen Symbol, kein 🤖 mehr auf der Seite |

### 39. Fortschritt beim Upload
- Während des Uploads steht im Feld der Aufnahme ein Ladebalken mit „42 % · 180 von 430 MB · noch etwa 1 Minute“;
  die Restzeit erscheint erst nach einigen Sekunden. Bei 100 % folgt eine Spirale mit „Wird auf dem Server
  gespeichert …“, bis die Sitzung angelegt ist.
- „Abbrechen“ stoppt den Upload; die gewählten Dateien bleiben ausgewählt, auf dem Server entsteht keine Sitzung.
- Verlässt man die Seite während des Uploads, fragt der Browser nach.
- Bricht die Verbindung ab: „Upload abgebrochen – Verbindung unterbrochen. Bitte erneut versuchen.“ Ein
  fortsetzbarer Upload ist ausdrücklich nicht vorgesehen.

### Stand der Umsetzung 39 (2026-12-14)

Frontend: `createSession` lädt über `XMLHttpRequest` hoch (`fetch` meldet keinen Upload-Fortschritt), mit Abbruch
über `AbortSignal` und erneutem Versuch nach abgelaufener Anmeldung wie bei den anderen Anfragen; Texte in
`lib/upload.ts`, Anzeige in `StartPage`. Backend unverändert (die Sitzung entsteht erst nach vollständigem Empfang).

| Nachweis | |
|---|---|
| Vitest | 118/118, davon 6 neu (Restzeit und MB-Angaben; Balken, dann Speichern auf dem Server, dann geöffnet; Nachfrage beim Verlassen; Abbrechen ohne Fehlermeldung mit erhaltener Datei; Verbindungsabbruch erklärt) |
| Browser (Testhost, Chromium, Upload gedrosselt) | 7,2 MB mit 400 kB/s: „27 % · 2,0 von 7,2 MB · noch etwa 20 Sekunden“, Abbrechen → Liste unverändert (28 Sitzungen vorher und nachher); Aufnahme mit Einladung bei 60 kB/s: „Wird auf dem Server gespeichert …“, danach Transkription wie gewohnt |

## Erweiterung (2026-12-16): Anforderung 40

### 40. Schritte als Schaltflächen
- Die Schrittanzeige „Hochladen › Zuordnen › Protokoll & Export“ zeigt jeden Schritt als Schaltfläche mit Rahmen:
  erreichbare Schritte sind weiß mit Schatten, beim Überfahren in der Hauptfarbe und mit Hand-Zeiger; der aktuelle
  Schritt ist ausgefüllt; erledigte Schritte tragen einen grünen Haken. Zwischen den Schritten steht ein Pfeil.
- Noch nicht erreichbare Schritte (vor dem Ende der Transkription) sind blass und gestrichelt; der Tooltip sagt
  „Erst möglich, wenn das Transkript fertig ist“. Erreichbare Schritte nennen im Tooltip, was dort passiert.
- Verhalten unverändert: „Hochladen“ führt zur Startseite, die anderen beiden wechseln die Ansicht.

### Stand der Umsetzung 40 (2026-12-16)

Nur Frontend (`StepIndicator`).

| Nachweis | |
|---|---|
| Vitest | 120/120, davon 2 neu (aktueller Schritt markiert, andere anklickbar; gesperrter Schritt erklärt) |
| Browser (Testhost, Chromium) | während der Transkription, in der Zuordnung, beim Überfahren und auf der Protokollseite angesehen; Wechsel Zuordnen → Protokoll → Zuordnen über die Schritte. Von drei Läufen blieb einer beim letzten Klick auf „Zuordnen“ hängen (Schaltfläche gesperrt), die beiden folgenden liefen durch; die Freigabe der Schritte hat sich nicht geändert. |

## Erweiterung (2026-12-17): Anforderung 41

### 41. Prompt-Ergänzung pro TOP
Manche Zusammenfassungen passen nicht ganz (zu lang, zu kurz, ein Hinweis fehlt). Auf der Protokollseite kann man
deshalb pro TOP eine eigene Ergänzung zum Prompt eintragen und den TOP damit neu generieren lassen.
- **Ort:** In der Spalte „Zusammenfassung“ steht zwischen Werkzeugleiste und Text ein aufklappbares Feld
  „Prompt-Ergänzung für diesen TOP“ (offen, wenn der TOP eine hat; Kennzeichen „aktiv“). Links in der
  Tagesordnung steht bei solchen TOPs „· mit Ergänzung“. In einer gesperrten Sitzung ist das Feld nur lesbar.
- **Bausteine:** „Kürzer“ und „Ausführlicher“ fügen einen vorformulierten, danach frei bearbeitbaren Satz in einer
  neuen Zeile ein: „Fasse diesen TOP deutlich kürzer zusammen (etwa halb so lang) und beschränke dich auf
  Ergebnisse, Beschlüsse und Aufträge.“ bzw. „Fasse diesen TOP ausführlicher zusammen und gib die wesentlichen
  Argumente der Wortmeldungen wieder.“ Steht der Satz schon da, passiert nichts; der gegenteilige wird ersetzt.
- **Grundprompt:** „Prompt des Protokolltyps anzeigen“ klappt den Prompt des aktuellen Protokolltyps nur lesbar
  auf (bearbeitet wird er weiter in den Einstellungen).
- **Prompt:** Die Ergänzung steht in der Nutzernachricht nach dem Transkript, direkt vor „Zusammenfassung:“, unter
  „Zusätzliche Hinweise für diesen TOP (haben Vorrang vor den allgemeinen Vorgaben):“. Der Systemprompt bleibt
  der des Protokolltyps; „Prompt seit Erstellung geändert“ meldet weiter nur Änderungen am Protokolltyp.
- **Speichern:** Die Ergänzung wird beim Tippen mit dem Arbeitsstand gespeichert (`promptAdditions` in
  `state.json`, nicht im Rückgängig-Verlauf). Leer oder nur Leerzeichen heißt „keine Ergänzung“. Höchstens 2000
  Zeichen (das Backend lehnt längere ab).
- **Anwenden:** „Neu generieren“ verwendet die Ergänzung; sie bleibt am TOP und gilt auch für alle späteren
  Erzeugungen („Fehlende erzeugen“, „Alle veralteten neu generieren“), bis man sie leert. Eine geänderte, noch
  nicht angewendete Ergänzung macht die Zusammenfassung **nicht** veraltet: Es erscheint der Hinweis
  „Prompt-Ergänzung geändert – noch nicht angewendet“, und „Neu generieren“ wird hervorgehoben.
- **Herkunft:** Jede Fassung speichert die verwendete Ergänzung (`prompt_addition` in `summaries.json`). Unter dem
  Text steht „Erzeugt mit Prompt-Ergänzung: „…““. „Vorherige Version“ tauscht nur den Text, das Feld bleibt;
  weicht die Ergänzung der gezeigten Fassung ab, übernimmt „Diese Ergänzung übernehmen“ sie ins Feld.
- **Diktat / Gesamtgespräch:** gleiches Feld, gleiche Logik für den einen Abschnitt.
- **TOPs:** Die Ergänzung hängt an der TOP-ID. Sie geht mit in den Papierkorb und kommt mit dem TOP zurück; beim
  erneuten Extrahieren bleibt sie bei TOPs, die ihre ID behalten (ADR-0003). Einen endgültigen Löschweg aus dem
  Papierkorb gibt es nicht, die Ergänzung verschwindet mit der Sitzung.
- **Bestehende Daten:** Sitzungen und Zusammenfassungen ohne die neuen Felder gelten als „ohne Ergänzung“; keine
  Migration.

### Stand der Umsetzung 41 (2026-12-17)

Backend `summarize.py` (`build_messages` mit Ergänzung), `main.py` (`prompt_addition` im Erzeugungsauftrag,
Längenprüfung), `summaries.py` (`prompt_addition` je Fassung); Frontend `lib/promptAddition.ts`, `SummaryPanel`
(Feld, Bausteine, Hinweis, Herkunft), `ProtocolPage` (Kennzeichen in der Tagesordnung), `useSummaries`
(`additionPending`, Ergänzung im Auftrag).

| Nachweis | |
|---|---|
| pytest | 150/150 im GPU-Image, davon 4 neu und 1 erweitert (Ergänzung erreicht das LLM und steht in der Fassung, auch nach „Vorherige Version“; leer zählt als keine; 2000-Zeichen-Grenze; Platz in der Nutzernachricht, Systemprompt unverändert) |
| Vitest | 131/131, davon 11 neu (Speichern und Entfernen, Bausteine einmalig und gegensätzlich; Hinweis ohne „veraltet“, gleiche Ergänzung ohne Hinweis, alte Fassungen ohne Feld; Feld auf- und zugeklappt, Bausteine, Grundprompt, Hinweis, Herkunft übernehmen, Lesemodus) |
| Browser (Testhost, Chromium, `scripts/e2e/feature_41.py`) | an Kopien einer Sitzung mit 11 TOPs und eines Diktats in „Smoke-Test“: Feld zugeklappt, „Kürzer“ zweimal geklickt → Satz einmal, Hinweis „noch nicht angewendet“, TOP bleibt „fertig“ mit „· mit Ergänzung“, Grundprompt aufklappbar; „Neu generieren“ → Fassung mit `prompt_addition`, Herkunftszeile; nach Neuladen „aktiv“ und in `state.json`; „Vorherige Version“ tauscht nur den Text; geleertes Feld per „Diese Ergänzung übernehmen“ wieder gefüllt; Diktat mit Ergänzung („Überschrift Kurzvermerk“) befolgt; keine Seitenfehler |
| Wirkung (qwen3.8-flash-next, längster TOP, 400 Sätze) | ohne Ergänzung 1735–2173 Zeichen (Mittel ≈ 1970, 5 Läufe), mit „Kürzer“ 405–1668 (Mittel ≈ 1170, 5 Läufe), also rund 40 % kürzer bei großer Streuung; die Ergänzung zusätzlich in den Systemprompt zu setzen brachte nichts |

## Erweiterung (2026-12-17): Anforderung 42

### 42. Einheitliche Icons (Tabler)
Die Oberfläche nutzte teils Emojis, teils Symbolzeichen, teils eigene SVGs. Künftig kommen alle Icons aus Tabler
Icons (ADR-0012).
- **Umfang:** alle Emojis; alle Symbole in Knöpfen, Menüs, Marken, Statusanzeigen und Platzhaltern (auch „→“ in
  „Weiter …“-Knöpfen, „✓ gespeichert“, „⚠ …“, „🔒 nur Ansicht“, Passwortregeln ✓/○, ★ beim Standardtyp, große
  Symbole der Upload-Felder, „▾“ an Menüs, „+“ vor „TOP hinzufügen“ und „Neuer Sprecher“) sowie die eigenen SVGs
  (Funkeln, Warndreieck, Player, Pfeil der Schrittanzeige). Pfeile in Sätzen (Meldungen, Änderungsprotokoll,
  Rückgängig-Beschriftungen, Dialog „Neu extrahieren“) bleiben Text. Hinweise, die auf ein Symbol verwiesen („mit ↶
  zurückgehen“), nennen den Knopf beim Namen („mit „Rückgängig““); „Nichts markiert ⓘ“ zeigt ein Info-Icon.
- **Zuordnung:** ↻ Refresh, ↶/↷ ArrowBackUp/ArrowForwardUp, ↩ CornerUpLeft, ✎ Pencil, 🗑 Trash, ✕ X, ▲▼ zum
  Verschieben ArrowUp/ArrowDown, ▲▼▾▴ zum Auf-/Zuklappen und für Treffer ChevronUp/ChevronDown, ←/→
  ArrowLeft/ArrowRight, ✓ Check, ○ Circle, ⚠ AlertTriangle, ⓘ InfoCircle, 🔒 Lock, ⚙ Settings, 👤/👥 User/Users,
  🔍 Search, 📁 Upload, 🎙 Microphone, 📄 FileTypePdf (Einladung) / FileTypeDocx (Word), ⬇ Download, 🖥
  DeviceDesktop, ✂ Scissors, ▶/⏸/❚❚/■ PlayerPlay/PlayerPause/PlayerStop, ● CircleFilled (rot), ★ StarFilled, 🔁
  UserCheck, ⏳ Hourglass, + Plus, ±10 s RewindBackward10/RewindForward10, Schrittpfeil ChevronRight.
- **Stil:** Linienstil, Strichstärke 2, Textfarbe; 1 em neben Text, 16 px in reinen Icon-Knöpfen, 40 px in den
  Upload-Feldern; gefüllt nur Aufnahmepunkt und Standard-Stern. Bedeutungsfarben bleiben (Löschen rot, Warnung
  amber, Haken grün, Aufnahme rot).
- **Aufbau:** nur das Zeichen wird getauscht; Icon + Text bleibt Icon + Text, reine Icon-Knöpfe behalten Tooltip
  und `aria-label` (die Rückgängig/Wiederholen-Knöpfe der Protokollseite haben eins bekommen), keine neuen Icons.
- **Rückfallschutz, Lizenz:** `src/iconPolicy.test.ts`; Tabler-Lizenz unter `/third-party-notices.txt`.

### Stand der Umsetzung 42 (2026-12-17)

Frontend: `@tabler/icons-react` 3.59.0 (fest), `components/Icons.tsx` (alle Icons nach Bedeutung benannt),
`components/DraftStatus.tsx` („gespeichert“ mit Haken), rund 25 Komponenten umgestellt, `public/third-party-notices.txt`,
`nginx.conf` (Hinweis mit `charset utf-8`). Der Hinweistext über der Zuordnung bricht jetzt selbst um, statt die
Knöpfe in eine zweite Zeile zu schieben. Bundle +13 kB (gzip +3 kB). Browsertests finden Knöpfe ohne Symbol
(`exact=True`, wo der Text allein mehrdeutig ist), Anmeldung über `header button[aria-haspopup=menu]`.

| Nachweis | |
|---|---|
| Vitest | 134/134, davon 3 neu (`iconPolicy.test.ts`: Quellen gefunden, keine Emojis/Symbolzeichen außer Satzpfeilen, keine eigenen SVGs und Tabler nur in `Icons.tsx`); 5 Testdateien auf Namen ohne Symbol umgestellt |
| npm audit | Produktionsabhängigkeiten 0 Meldungen (die 21 Meldungen betreffen wie zuvor nur Entwicklungswerkzeuge) |
| Browser (Testhost, Chromium, `scripts/e2e/icons_screens.py`) | 17 Ansichten vorher (main) und nachher (Vorschau-Container) an Wegwerf-Kopien in „Smoke-Test“: Passwortregeln, Start (Upload/Live), Benutzermenü, Aufnahme, Zuordnung, Suche, Papierkorb, Bearbeitungsmodus, Sprecher, Einstellungen, „nur Ansicht“, Protokollseite, Export, Verwaltung (3 Reiter) |
| Browsertests nach dem Einspielen (Testhost) | feature_35, features_30, features_32, features_17_21, features_23_24, features_25_29, feature_41 bestanden. Nebenbei behoben: features_30 wartete per `wait_for_function` (scheitert an der CSP seit Anforderung 35, jetzt abgefragt), features_23_24/browser_flow klicken den ersten der zwei Word-Links (seit Anforderung 37) |

## Erweiterung (2026-12-18): Anforderung 43

### 43. Daten in einer Datenbank
Die JSON-Dateien unter `./data` sind zu flach und zu unsicher: keine Transaktionen über mehrere Dateien, keine
Fremdschlüssel, keine stimmige Sicherung im laufenden Betrieb, keine Abfragen. Die strukturierten Daten kommen in eine
Datenbank (ADR-0013); die Daten der Testumgebung werden geprüft übernommen.
- **Ziele:** Integrität (Transaktionen, Fremdschlüssel), konsistente Sicherung, Abfragen. Verschlüsselung gehört
  nicht dazu (Datenträger, ggf. eigene Anforderung).
- **Datenbank:** SQLite in `data/protokoll.db` im Backend-Prozess (eine Instanz, ein Prozess), WAL, Fremdschlüssel;
  SQLAlchemy Core synchron, Schema-Versionen mit Alembic, Update beim Start mit Kopie vorher. PostgreSQL erst bei
  den in ADR-0013 genannten Kriterien.
- **Inhalt:** Tabellen für Konten, Anmeldungen, Gruppen, Mitgliedschaften, Sitzungen, Zusammenfassungen je TOP
  mit Vorversion, Jobs, Gruppeneinstellungen, Sprecherprofile und das Änderungsprotokoll (nur Einfügen,
  Aufbewahrung per Löschabfrage); Arbeitsstand, Transkript und Embeddings als JSON-Spalte. Ton, PDFs und das
  Corporate Design bleiben Dateien. API und Frontend unverändert. Die Sitzungssperre bleibt im Arbeitsspeicher.
- **Betrieb:** Start verweigert, solange JSON-Daten nicht übernommen sind; tägliche Kopie nach `data/backups/`
  (7 behalten), `python -m backup`; Löschen erst Datenbank, dann Dateien, verwaiste Ordner räumt der Start auf;
  Datenbank und Kopien `0600`, Ordner `0700`.
- **Übernahme:** `python -m migrate_json` als ausdrücklicher, idempotenter Befehl; Unstimmigkeiten brechen ohne
  Schreiben ab und werden einzeln mit Vorschlag vorgelegt; Prüfung Feld für Feld gegen die Originale; JSON-Dateien
  bleiben bis zur Freigabe (`--remove-json --yes`). Kein doppeltes Schreiben, kein Rück-Export.
- **Testumgebung:** Sicherung von `./data`, Generalprobe auf einer Kopie in einem Vorschau-Container mit allen
  Browsertests, Einspielen in einer kurzen Wartungspause nach Rückfrage, danach dieselben Browsertests.

### Stand der Umsetzung 43 (2026-12-18)

Backend: `db.py` (Engine, Tabellen, Transaktionen `read()`/`write()` mit `BEGIN IMMEDIATE`, Startsperre bei nicht
übernommenen JSON-Daten, Schema-Update mit Kopie), `migrations/` (Alembic, `0001_anfangsschema`), `backup.py`
(Online-Kopie, tägliche Rotation, `python -m backup`), `migrate_json.py` (Prüfen, Übernehmen, Feld-für-Feld-Abgleich,
`--check`, `--remove-json --yes`); alle Stores (`auth`, `groups`, `sessions`, `summaries`, `jobs`, `settings_store`,
`speakers`, `audit`) auf der Datenbank. Der Abschluss einer Zusammenfassung und ihres Jobs ist eine Transaktion
(`JobContext.on_success`). Nebenbei behoben: `_session_view` las die Sitzung vor dem Jobstatus und konnte „fertig“
mit veralteten Zahlen melden. Frontend: `auditText.ts` zeigt beim Aufräumen des Änderungsprotokolls die Anzahl.

| Nachweis | |
|---|---|
| pytest | 162 bestanden, 1 übersprungen (lokal ohne die 2 ffmpeg-Tests), davon 15 neu in `test_database.py` (Übernahme mit Abgleich, Unstimmigkeit ohne Schreiben, Abgleichfehler verwirft die Datenbank, Probelauf, Startsperre Backend und Befehl, `--remove-json` nur mit Marker und `--yes`, Neuinstallation, tägliche Kopie stimmig/rotiert/`0600`, manuelle Kopie, Kopie vor Schema-Update, abgebrochenes Löschen beim Start aufgeräumt, viele Waisen bleiben stehen, Gruppe mit Sitzungen nicht löschbar) und 1 in `test_jobs.py` (letzter Schreibvorgang und Abschluss in einer Transaktion) |
| Vitest | `auditText.test.ts` 3/3 (Anzahl „N Einträge“/„1 Eintrag“, alte Dateiliste) |
| Übernahme (Kopie der Testhost-Daten) | 15 Konten, 7 Anmeldungen, 9 Gruppen, 26 Sitzungen (26 Arbeitsstände, 64 Dokumente, 97 TOP-Zusammenfassungen), 6 Gruppeneinstellungen, 24 Sprecherprofile, 225 Jobs, 1134 Protokolleinträge aus 375 JSON-Dateien; genau 1 Fund (fehlgeschlagener Job einer gelöschten Sitzung aus der 401-Störung vom 2026-12-17), ohne ihn Abgleich fehlerfrei, zweiter Lauf ändert nichts |
| Generalprobe (Testhost, Vorschau-Container auf einer Kopie) | `--check` zeigt denselben Fund; Backend verweigert den Start vor der Übernahme mit Hinweis; Übernahme mit Abgleich, `protokoll.db` `0600`, tägliche Kopie angelegt. Browsertests bestanden: feature_35, features_17_21, features_23_24, features_25_29, features_30, features_32, feature_31 Block 1, feature_41 (mit echter Neugenerierung). Auf einer leeren Neuinstallation: Dateien `0600`, Kopienordner `0700`, feature_31 Block 1 und 4 bestanden |
| Vergleich mit der alten Version | feature_31 Block 2–4, feature_41 an der Originalsitzung und browser_flow scheitern auf einer JSON-Kopie mit der alten Version identisch (Annahmen der Skripte über Daten der Umgebung von Anforderung 31 bzw. ein veralteter Text in browser_flow), also keine Folge der Datenbank |
| Einspielen auf dem Testhost (2026-12-18) | Dienste gestoppt, `./data` und Code gesichert, verwaister Job verworfen, `--check` ohne Fund, Übernahme mit Abgleich (224 Jobs, sonst wie oben), Backend gesund, tägliche Kopie angelegt. Browsertests danach bestanden: feature_35, features_17_21, features_23_24, features_25_29, features_30, features_32, feature_31 Block 1, feature_41; keine Fehler im Backend-Log |

## Erweiterung (2026-12-21): Anforderung 44

### 44. „Nur eine Person spricht“ folgt dem Protokolltyp
Eine Aufnahme ohne Einladung, hochgeladen als „Standard“, lief ohne Sprechererkennung: Das Häkchen „Nur eine Person
spricht“ hing an der fehlenden Einladung und blieb beim Wechsel des Protokolltyps stehen.
- Das Häkchen ist voreingestellt, wenn der Typ „Diktat“ gewählt ist, bei jedem anderen Typ nicht; auch mit
  Einladung, wenn dort „Diktat“ gewählt wird.
- Ohne Einladung bleibt „Diktat“ der vorgeschlagene Typ (Anforderung 30); der Ablauf ohne Tagesordnung bleibt.
- Wer das Häkchen selbst setzt oder entfernt, behält diese Wahl beim Wechsel des Typs.

### Stand der Umsetzung 44 (2026-12-21)

Frontend `StartPage.tsx`: der vorgeschlagene Typ hängt an der Einladung, das Häkchen am gewählten Typ.

| Nachweis | |
|---|---|
| Vitest | 137/137, davon 3 neu in `StartPage.test.tsx` (Häkchen folgt dem Typ, auch mit Einladung; Wahl von Hand bleibt beim Typwechsel; Upload ohne Einladung als „Standard“ schickt `single_speaker: false`) |
| Browser (Testhost, Chromium, `scripts/e2e/feature_44.py`, nach dem Einspielen 2026-12-27) | ohne Einladung „Diktat“ mit Häkchen; „Standard“ nimmt es weg, „Diktat“ setzt es; von Hand entferntes Häkchen bleibt beim Typwechsel; Upload als „Standard“ ohne Einladung angelegt mit `single_speaker: false`; keine Seitenfehler; Testsitzung gelöscht |

## Erweiterung (2026-12-22): Anforderung 45

### 45. Modellvergleich
Eine kleine Testsuite, um Sprachmodelle möglichst gleichartig gegeneinander zu testen: unterschiedliche Modelle,
Quantisierungen, Parameter, Kontextfenster und Umgebungen; Kennzahlen Geschwindigkeit, Genauigkeit bei
TOP-Erkennung und TOP-Zuordnung, Genauigkeit von Zahlen, Umfang der Antworten, Halluzinationen. Abgestimmt per
Grill-Me am 2026-12-22 (ADR-0014, Doku: `docs/modellvergleich.md`).
- **Gegenstand:** die Pipeline der App mit ihren Prompts (`extract_tops`, `auto_assign`, Zusammenfassung „Standard“
  pro TOP mit `prompt_llama.txt`); getauscht werden nur Endpunkt, Modell und Parameter. Jede Aufgabe bekommt die
  richtigen Eingaben (Zuordnung die richtige Tagesordnung, Zusammenfassung die richtige Zuordnung). Kein Diktat.
- **Testfälle:** eine echte, eingefrorene Sitzung vom Testrechner (Präsidium, 790 Sätze nach Korrekturen, 10 TOPs)
  außerhalb des Repos; Tagesordnung und Zuordnung so übernommen, wie sie geprüft vorlagen. Im Repo ein ausgedachter
  Testfall mit Musternamen für die Tests. Transkripte werden nicht neu erzeugt.
- **Zahlen und Halluzinationen:** automatischer Belegtest (Zahlen, Daten, Beträge, Personennamen müssen in den Sätzen
  des TOP vorkommen) und von Hand geschriebene Pflichtfakten je TOP (Entwurf von Claude, Prüfung durch das Team).
  Ein LLM als Gutachter erst bei Bedarf, dann lokal.
- **Umgebungen:** andere Server-Software und andere Hardware. Die Suite spricht nur Endpunkte an, startet keine
  Server, hält `/v1/models` und auf Wunsch `nvidia-smi` fest. Last und parallele Anfragen sind kein Gegenstand.
- **Ort:** `bench/` in diesem Repo, eigene kleine Abhängigkeiten (`openai`, `pdfplumber`, Python ≥ 3.11), Tests in
  der CI. Testfälle und Ergebnisse auf dem Testrechner unter `~/workspace/pa-bench/`.
- **Laufdatei:** TOML, ein Server je Datei, Varianten ohne Neustart (`extra_body`, `kontext` für die Planung der
  Zuordnung, `max_tokens`, `temperatur` je Aufgabe); Standard sind die Werte der App; 3 Wiederholungen; API-Schlüssel
  nur aus der Umgebung.
- **Kennzahlen:** Wartezeit je Aufgabe, erster Text, Token/s, Eingabe-Token/s laut Server, Denk-Token, Aufrufe
  (Zeiten als Median über die Wiederholungen nach einer Aufwärm-Anfrage, ohne Aufgaben mit Cache-Treffer; meldet der
  Server nichts zum Cache, nur die 1. Wiederholung; Zusammenfassungen nacheinander). Ursprünglich vereinbart war
  „nur 1. Wiederholung“; der erste Lauf zeigte, dass sie wegen des Aufwärmens zu langsam ist (15 s statt 4,5 s für
  die Zuordnung) und der Cache sich pro Aufruf erkennen lässt, daher am 2026-12-22 geändert; TOP-Erkennung als F1 (Nummer normalisiert, Titel ab 90 %
  Ähnlichkeit) mit fehlend/zu viel/Reihenfolge/Gremium/Datum; Zuordnung nach Sätzen und Redezeit, Abstand der
  Grenzen, verpasste und falsche Wechsel (> 5 Sätze), verfehlte und unbekannte TOPs, Fehler an Abschnittsgrenzen; Umfang in
  Zeichen, Wörtern und im Verhältnis zur Eingabe (ohne Wertung), Vorgaben des Prompts, abgeschnittene Antworten.
- **Ergebnisse:** eine JSON-Datei je Lauf mit allen Antworten (vertraulich); `bench neu-bewerten` rechnet aus den
  Antworten neu; `bench bericht` erzeugt eine Tabelle (Markdown und HTML) nur mit Zahlen, ohne Gesamtnote.

### Stand der Umsetzung 45 (2026-12-22)

`bench/`: `numbers.py` (Zahlen, Daten, Namen normalisiert; Belegtest; Pflichtfakten), `scoring.py` (Bewertung der drei
Aufgaben), `testcase.py`, `runfile.py`, `llm.py` (konfiguriert den LLM-Client der App je Variante und misst jeden
Aufruf: Dauer, erstes Token, erster Text, Token, zwischengespeicherte Token), `run.py` (Lauf, Neubewertung),
`freeze.py` (Sitzung nur lesend einfrieren, Titel gegen die Einladung abgleichen), `report.py`, `__main__.py`
(`einfrieren`, `pruefen`, `lauf`, `neu-bewerten`, `bericht`); ausgedachter Testfall `testfaelle/beispiel/`,
Beispiel-Laufdatei `laeufe/beispiel.toml`. CI: neuer Job `test-bench`. App-Code unverändert.

| Nachweis | |
|---|---|
| pytest `bench/tests` | 41 bestanden (lokal Python 3.11, Testrechner 3.13): Zahlwörter, Ordinalzahlen, Beträge mit Multiplikator, Daten in allen Schreibweisen, Namen ohne Funktionsbezeichnungen, Belegtest, gesprochene Jahreszahlen („für 24 und 25“), aber kein anderes Jahr im Datum, Pflichtfakten mit Alternativen; TOP-Abgleich mit Schreibvarianten, fehlend/zu viel/Titel falsch, Gremium mit vollem Namen; Zuordnung mit verschobener Grenze, um einen Satz zu frühem Beginn, falschem Wechsel, verfehltem TOP, Fehlern an Abschnittsgrenzen; Vorgaben des Prompts; Lauf Ende zu Ende mit nachgemachtem Server (Prompts der App, Temperatur je Variante, `extra_body`, Neubewertung identisch, Bericht ohne Sitzungstext); zu großer bzw. zu kleiner Kontext; Prüfung der Laufdatei; Zeiten als Median ohne Aufgaben mit Cache-Treffer, Rückfall ohne Cache-Signal |
| Einfrieren (Testrechner) | Sitzung des Präsidiums: 790 Sätze, 789 zugeordnet, 10 TOPs, alle 10 Titel wörtlich in der Einladung; TOP 1 ohne Sätze (die ersten 27 Sätze sind gelöscht); 40 Pflichtfakten (Entwurf von Claude, vom Team ohne Änderung übernommen), 39 in den Sätzen ihres TOP belegt (beim Protokoll-TOP ist der Fakt anders formuliert als im Transkript) |
| Vergleichsbasis (Testrechner 2026-12-22, Strata, qwen3.8-flash-next IQ3_S, Denken aus, 3 Wiederholungen, Planungs-Kontext 128k/16k/12k) | Tagesordnung 2,7 s, F1 100 % (Gremium, Datum, Reihenfolge richtig); Zuordnung 128k: 4,5 s in 1 Aufruf (25 225 Eingabe-Token, ≈ 6900 Eingabe-Token/s), 99,9 % der Sätze richtig (nur der eine Satz vor Sitzungsbeginn); 16k: 5,6 s in 3 Aufrufen, **76,3 %** (ein TOP-Wechsel im 1. Abschnitt verpasst, 184 Sätze bleiben beim vorigen TOP, in allen 3 Wiederholungen gleich); 12k: 6,8 s in 4 Aufrufen, 99,9 %; 9 Zusammenfassungen ≈ 40 s, erster Text nach 0,9 s, ≈ 104 Token/s; 0 unbelegte Angaben; Pflichtfakten 75–79 %, Zahlenfakten 39–45 % (stichprobenartig geprüft: die fehlenden stehen wirklich nicht im Text); Vorgaben in 96–100 % der TOPs eingehalten; ≈ 1950 Wörter. Der erste Lauf ohne Aufwärmen brauchte für die erste Zuordnung 15 s statt 4,5 s (daher die Aufwärm-Anfrage); dass sie auch einen Server nach langem Leerlauf auffängt, ist noch nicht gemessen |
| Weitere Modelle (Testrechner 2026-12-27, je 3 Wiederholungen, Varianten Denken aus mit großem/16k/12k Kontext und Denken an) | Alle: Tagesordnung F1 100 %. **nemochonk-ultra** (Strata, 64k): Zuordnung 99,8 %/96,2 %/95,5 %, mit Denken 99,6 % in 61 s; Vorgaben ohne Denken nur 41–59 %, mit Denken 100 % (Zusammenfassungen 86 s, ≈ 27 600 Denk-Token). **kolibri-1.1** (llama.cpp, IQ2_XS): ohne Denken für die Zuordnung unbrauchbar (16,6 %/42,3 %/37,5 %, nur 2 Wechsel, dann reguläres Ende), mit Denken 99,7 % in 128–493 s, eine Wiederholung gescheitert; Zusammenfassungen 12 s, Vorgaben 22–37 %. **qwen4-35b-a3b** (Strata, Balanced, 256k): ≈ 235 Token/s, Tagesordnung 0,8 s, Zuordnung 3–4 s mit 96 % in allen drei Kontexten (derselbe Wechsel 26 Sätze zu früh, kein Einbruch bei 16k), mit Denken 99,6 % in 19 s; Zusammenfassungen 20 s; Pflichtfakten 78–83 %, mit Denken 94 % (Zahlenfakten 85 %); Vorgaben 74–82 %; 2 echte unbelegte Angaben in 12 Läufen (falsches Jahr in einem Datum, Name mit dem folgenden Wort verklebt). Dabei zwei Fehlalarme des Prüfers gefunden und behoben, alle Ergebnisse neu bewertet: gesprochene Jahreszahlen („für 24 und 25“) galten als unbelegt; ein Gremium mit vollem Namen galt als falsch |
| Befunde für die App (nicht in diesem Zweig geändert) | (1) In Abschnitten kann die Zuordnung einen TOP-Wechsel mit schwachem Hinweis verpassen, der im ganzen Transkript erkannt wird (16k); (2) `plan_windows` hängt einen winzigen letzten Abschnitt an (16k: 2 Sätze, 12k: 1 Satz), der einen eigenen Aufruf kostet und bei 16k als „kein TOP“ zurückkam; Kandidat für eine eigene Anforderung (Rest an den vorletzten Abschnitt hängen) |

## Erweiterung (2026-12-27): Anforderung 46

### 46. Sitzungsordner der Aufnahmesoftware verarbeiten
Die Aufnahmesoftware des Sitzungssaals legt eine Sitzung als Ordner ab: je Minute und Kanal eine WMA-Datei
(`<Ordner>/<JJJJ_MM_TT>/<HH>/C001/…_JJJJ_MM_TT_HHMM_d.wma`, wmav2, 44,1 kHz, mono), daneben Pegeldateien (`.lev`) und
verschlüsselte Projekt- und Markerdateien. Diese Aufnahmen sollen sich ohne Umweg verarbeiten lassen. Abgestimmt per
Grill-Me am 2026-12-27 (kein ADR).
- **Eingang:** Im Reiter „Datei hochladen“ nimmt das Ablagefeld auch einen ganzen Ordner an, dazu gibt es einen Knopf
  „Ordner wählen“. Der Browser sucht in allen Unterordnern die Minuten-Dateien und schickt nur diese.
- **Vor dem Hochladen:** Abschnitte lückenloser Minuten mit Datum, Uhrzeit und Länge, einzeln abwählbar; Abschnitte von
  höchstens einer Minute (Probeaufnahmen) sind abgewählt. Der Titel ist mit dem Ordnernamen vorbelegt. Bei mehreren
  Kanälen (C001, C002 …) der Hinweis, dass sie zusammengemischt werden.
- **Hochladen:** eine Anfrage mit allen gewählten Minuten, mit Fortschritt und „Abbrechen“ wie bei einer Datei;
  Einladung, Protokolltyp, „Nur eine Person spricht“ und Gruppe wie bisher; nur schlägt die Seite für einen Ordner
  auch ohne Einladung den Standardtyp der Gruppe vor (mit Sprechererkennung) statt „Diktat“, denn aus dem
  Sitzungssaal kommen Sitzungen mit mehreren Personen (nach dem Browser-Test am 2026-12-28 ergänzt).
- **Server:** prüft jede Minute mit ffprobe, sortiert nach Zeit, mischt die Kanäle einer Minute und fügt alles ohne
  Stille für die Lücken zu einer MP3 zusammen; die WMA-Dateien werden gelöscht. Eine unlesbare Minute wird zu 60 s
  Stille und an der Sitzung vermerkt (Hinweis während der Transkription und in der Liste); abgelehnt wird nur, wenn
  keine Minute lesbar ist.
- **Außerdem:** einzelne WMA-Dateien werden angenommen und als MP3 gespeichert; das Änderungsprotokoll vermerkt bei
  `session_created` Ordner, Minuten, Abschnitte und stille Minuten. Marker werden nicht ausgewertet; die Benennung
  bleibt neutral („Sitzungsordner der Aufnahmesoftware“).

### Stand der Umsetzung 46 (2026-12-28)

Backend: `session_folder.py` (Minuten aus dem Dateinamen, Abschnitte, Prüfung mit ffprobe, ein ffmpeg-Aufruf mit
`amix`/`concat`, Stille per `anullsrc`, jede Minute auf 60 s Samples geschnitten), Endpunkt `POST /api/sessions/folder` in `main.py`, WMA-Umwandlung in
`sessions.py`. Frontend: `lib/sessionFolder.ts` (Ordner lesen, auch gezogen über `webkitGetAsEntry`), Ordnerauswahl und
Abschnittsliste in `StartPage.tsx`, Hinweis in `ProcessingView.tsx`, `FolderIcon`.

| Nachweis | |
|---|---|
| pytest | 171 bestanden, davon 6 neu in `test_session_folder.py` mit erzeugtem Ordner (wmav2): Dateinamen und Abschnitte; Zusammenfügen über eine Lücke, zwei Kanäle gemischt, unlesbare Minute als Stille (Dauer ≈ 180 s); Ablehnung ohne lesbare Minute und ohne Minuten; Hochladen über die API (Titel, MP3, keine WMA-Reste, keine temporären Ordner, Transkription läuft, Änderungsprotokoll); fremde Dateien abgelehnt ohne angelegte Sitzung; einzelne WMA als MP3 |
| Vitest | 153/153, davon 7 neu in `sessionFolder.test.ts` und 9 neu in `StartPage.test.tsx` (Abschnitte, einzelne Minute abgewählt, Titel; ohne Einladung Standardtyp statt „Diktat“; nur gewählte Minuten in Zeitfolge; ohne Abschnitt kein Hochladen; gezogener Ordner; Ordner ohne Minuten-Dateien; Datei ersetzt den Ordner; Vermerk in der Liste; Hinweis in der Verarbeitung) |
| Browser (Testhost, Chromium, `scripts/e2e/feature_46.py`, echter Sitzungsordner in der Gruppe „Smoke-Test“, 2026-12-28) | Ordner über „Ordner wählen“ gelesen, Titel = Ordnername; ohne Einladung Standardtyp der Gruppe vorgeschlagen, „Nur eine Person spricht“ aus (Sitzung mit `single_speaker: false` angelegt); zwei Abschnitte (1 Min abgewählt, 177 Min gewählt); hochgeladen und zusammengefügt zu einer MP3 von 10 620 s (= 177 × 60 s), 1 Kanal, keine stillen Minuten; Hinweis in der Verarbeitung; Transkription läuft; Änderungsprotokoll `session_created` mit 177 Minuten, 1 Abschnitt, 0 stillen Minuten; keine Seitenfehler; Testsitzung gelöscht, keine temporären Ordner übrig |
| Befund beim ersten Lauf | Die MP3 war 7 s zu lang (10 627 s): ffmpeg 4.4 im Backend-Image schneidet `atrim=duration=60` nach den Zeitstempeln, die die Aufnahmesoftware in Millisekunden schreibt (≈ 25 ms je Minute zu viel); mit ffmpeg 7.1 und mit erzeugten Dateien trat das nicht auf. Jetzt wird nach Samples geschnitten (`atrim=end_sample`), mit ffmpeg 4.4 und 7.1 exakt |

