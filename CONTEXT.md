# CONTEXT

Glossar der Fachbegriffe für Backend und Frontend. Code, Issues, Tests und Commits
verwenden diese Begriffe.

| Begriff | Bedeutung | Nicht verwenden |
|---|---|---|
| **Sitzung** | Eine bearbeitete Gremiensitzung: Audio, Einladung, Transkript, Tagesordnung, Zuordnungen, Zusammenfassungen. Wird im Backend gespeichert und hat eine ID in der URL. | Session (im UI), Projekt |
| **Einladung** | Das PDF mit der Tagesordnung, aus dem TOPs extrahiert werden. Gehört zur Sitzung. | Agenda-PDF |
| **TOP** | Tagesordnungspunkt. Hat eine feste **ID** (intern, unveränderlich), eine **Nummer** (Text, editierbar, z. B. `3a`, `Ö 5`) und einen **Titel**. Die Position in der Liste ist unabhängig von der Nummer. | Index als Identität |
| **Tagesordnung** | Die geordnete Liste der aktiven TOPs einer Sitzung. | |
| **Papierkorb** | Gelöschte TOPs einer Sitzung, samt ursprünglicher Position, früheren Sätzen und Zusammenfassung; wiederherstellbar. | |
| **Satz** | Kleinste Einheit des Transkripts (WhisperX-Segment nach dem Alignment) mit Sprecher, Text, Start und Ende. **Einheit der Zuordnung.** | Zeile, Segment (im UI) |
| **Absatz** | Aufeinanderfolgende Sätze desselben Sprechers. Nur abgeleitet, nie gespeichert. | Zeile |
| **Zuordnung** | Abbildung Satz → TOP-ID (oder keine). | Assignment-Index |
| **Block** | Zusammenhängende Folge von Sätzen desselben TOP. Grundlage für Sprünge und Audio-Export. | |
| **Zusammenfassung** | Vom LLM erzeugter (und ggf. von Hand bearbeiteter) Protokolltext zu einem TOP. Speichert den Fingerabdruck seiner Eingabe. | Summary (im UI), Protokollentwurf |
| **Fingerabdruck (Eingabe)** | Hash aus Prompt, TOP-Nummer/-Titel und den Sätzen mit Sprechernamen, aus denen eine Zusammenfassung erzeugt wurde. Weicht er vom aktuellen ab, ist die Zusammenfassung **veraltet**. | |
| **Prompt pro TOP / Prompt Gesamtgespräch** | Die beiden bearbeitbaren System-Prompts eines Protokolltyps; der zweite gilt, wenn keine TOPs angegeben wurden. | |
| **Prompt-Ergänzung** | Zusätzliche Hinweise für die Zusammenfassung **eines** TOP (z. B. „kürzer“), auf der Protokollseite eingetragen. Ergänzt den Prompt des Protokolltyps, ersetzt ihn nicht; gilt für jede weitere Erzeugung dieses TOP, bis man sie leert. Eine geänderte Ergänzung macht die Zusammenfassung nicht **veraltet**, sie wird mit „Neu generieren“ angewendet. | Prompt-Zusatz, TOP-Prompt |
| **Protokolltyp** | Benannter Satz aus Beschreibung, Prompt pro TOP und Prompt Gesamtgespräch (z. B. „Ergebnisprotokoll“). „Standard“ gibt es immer. Jede Sitzung hat einen Protokolltyp; ein Wechsel macht ihre Zusammenfassungen **veraltet**. | Prompt-Vorlage, Template |
| **Corporate Design** | Aussehen einer Installation: Name, Farben, Schriften, Logo, Favicon, Fuß und Word-Export aus `branding/<name>/theme.json`, gewählt über `BRANDING`. | Theme (im UI), Skin |
| **Live-Aufnahme** | Im Browser aufgenommene Sitzung. Der Ton kommt in **Abschnitten** (je einer pro Start bzw. „Fortsetzen“) laufend beim Server an und wird beim Abschließen zu einer MP3-Datei zusammengefügt. | Stream |
| **Sitzungsordner** | Ordner, in dem die Aufnahmesoftware des Sitzungssaals eine Sitzung ablegt: je Minute und Kanal eine **Minuten-Datei** (`…_JJJJ_MM_TT_HHMM_d.wma`), daneben Pegel-, Marker- und Projektdateien, die nicht verwendet werden. Lückenlose Folgen von Minuten heißen **Abschnitte**; beim Hochladen werden die gewählten Abschnitte zu einer MP3-Datei zusammengefügt. | Projektordner, Export der Anlage |
| **Computer-Ton** | Was der Rechner abspielt (z. B. die anderen in einer Videokonferenz), über die Bildschirmfreigabe des Browsers geteilt und in der Live-Aufnahme mit dem Mikrofon zu einer Tonspur gemischt. **Tonquelle** einer Live-Aufnahme: „Nur Mikrofon“ oder „Mikrofon + Computer-Ton“. | Systemton, Loopback (im UI) |
| **Diktat** | Sitzung ohne Einladung: wird nach der Transkription als Ganzes zusammengefasst und öffnet auf der Protokollseite. Auch der mitgelieferte Protokolltyp „Diktat“ (Vermerk statt Gesprächszusammenfassung). | |
| **Sprecher** | Von der Diarisierung erkannte Stimme innerhalb einer Sitzung (`SPEAKER_07`) oder von Hand angelegt (`MANUELL_01`), optional mit Namen. | |
| **Korrektur** | Von Hand geänderter Satz: anderer Sprecher, anderer Text, geteilt oder gelöscht. Liegt als Überlagerung im Arbeitsstand; das Transkript selbst bleibt das Original der Transkription. | Bearbeitetes Transkript (als eigene Datei) |
| **Bearbeitungsmodus** | Zustand der Transkriptansicht, in dem ein Klick Sätze markiert (statt sie einem TOP zuzuordnen) und Korrekturen möglich sind. | Editiermodus |
| **Stimm-Fingerabdruck** | Embedding-Vektor eines Sprechers aus der PyAnnote-Diarisierung, nach Korrekturen aus den aktuellen Sätzen des Sprechers neu berechnet. Biometrisches Datum. | Embedding (im UI) |
| **Sprecherprofil** | Sitzungsübergreifend gespeicherter Name plus bis zu 10 Stimm-Fingerabdrücke. Entsteht nur ausdrücklich und gehört einer Gruppe. | |
| **Hörprobe** | Kurzer Audioausschnitt (max. 8 s) eines Sprechers zum Erkennen der Stimme. | Ausschnitt (intern) |
| **Hervorhebungsbegriffe** | Zentral gespeicherte Liste von Begriffen, die in Transkriptansichten markiert werden. | Keywords |
| **Job** | Gespeicherte Hintergrundarbeit im Backend (Transkription, Zusammenfassung). Läuft in einer **Warteschlange** (GPU oder LLM) und übersteht Neustarts. | Task |
| **Einstellungen** | Protokolltypen und Hervorhebungsbegriffe einer **Gruppe**, auf dem Server gespeichert. Darstellungsvorlieben (Spaltenbreiten, Ansicht Absätze/Sätze) gehören nicht dazu, sie liegen im Browser. | |
| **Konto** | Zugang einer Person: Benutzername (= Windows-Anmeldename), Anzeigename, Rolle, Gruppen. Wird gesperrt, nicht gelöscht. | Benutzer, User |
| **Gruppe** | Arbeitsbereich, dem jede Sitzung, jedes Sprecherprofil und ein Satz Einstellungen gehört; ihre Mitglieder sehen und bearbeiten alles darin. Hat eine eigene Aufbewahrungsfrist. | Team, Mandant |
| **Administrator** | Rolle, die Konten, Gruppen und Mitgliedschaften verwaltet und alle Sitzungen sieht. Gegenstück: **Nutzer**. | Admin (im UI) |
| **Anmeldung** | Technische Login-Session eines Kontos auf einem Gerät (Cookie, serverseitig gespeichert, einzeln beendbar). | Sitzung, Session |
| **Einmalpasswort** | Vom Administrator erzeugtes Passwort für die erste Anmeldung oder nach dem Zurücksetzen; muss sofort ersetzt werden. | Startpasswort |
| **Änderungsprotokoll** | Liste der Sicherheitsereignisse (Anmeldungen, Konten, Gruppen, Löschungen auch durch Fristablauf, Zugriffe von Administratoren auf fremde Gruppen); nur für Administratoren, 12 Monate. | Audit-Log (im UI), Logbuch |
| **Datenbank** | Die SQLite-Datei `data/protokoll.db` mit allen strukturierten Daten (Konten, Gruppen, Sitzungen, Arbeitsstände, Zusammenfassungen, Jobs, Einstellungen, Sprecherprofile, Änderungsprotokoll). Ton und Einladungen liegen daneben als Dateien. | JSON-Ablage (seit Anforderung 43) |
| **Datenbank-Kopie** | In sich stimmige Kopie der Datenbank unter `data/backups/`: täglich (die letzten 7), von Hand (`python -m backup`) oder vor einem Schema-Update. | Backup (für die Datensicherung von `./data` insgesamt) |
| **Übernahme** | Einmaliges, geprüftes Überführen der JSON-Dateien einer älteren Installation in die Datenbank (`python -m migrate_json`). Ein **Fund** ist eine Unstimmigkeit, die die Übernahme stoppt. | Migration (im UI) |
| **Modellvergleich** | Testsuite `bench/`, die Sprachmodelle auf der Pipeline der App misst (Tagesordnung, Zuordnung, Zusammenfassung; ADR-0014). | Benchmark (im Text), Eval |
| **Testfall** | Eingefrorene Sitzung für den Modellvergleich: Einladungstext, Sätze mit Korrekturen, Sprechernamen, richtige Tagesordnung und Zuordnung, Pflichtfakten. Liegt außerhalb des Repos, außer dem ausgedachten Beispiel. | Testdaten, Fixture |
| **Laufdatei / Lauf / Variante** | Eine Laufdatei beschreibt **einen** laufenden Server (Endpunkt, Modell, Wiederholungen); ihre **Varianten** sind Einstellungen ohne Neustart (Denkmodus, Planungs-Kontext, Token-Budget, Temperatur). Ein **Lauf** misst alle Varianten gegen einen Testfall und schreibt eine Ergebnisdatei. | Konfiguration, Experiment |
| **Pflichtfakt** | Aussage, die in der Zusammenfassung eines TOP stehen muss; mit Zahl oder Datum ein **Zahlenfakt**. | Ground Truth (im Text) |
| **Unbelegte Angabe** | Zahl, Datum oder Personenname einer Zusammenfassung, der in den Sätzen des TOP nicht vorkommt; Maß für Halluzinationen. | Halluzination (als Messwert) |
