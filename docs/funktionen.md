# Funktionen

Ablauf: **Sitzung anlegen** (Aufnahme + optional Einladung als PDF) → **Transkription** im Hintergrund
(GPU, mit Sprechertrennung) → **Zuordnen** der Sätze zu den Tagesordnungspunkten → **Protokoll** mit
KI-Zusammenfassung pro TOP → **Export**.

## Sitzungen und Tagesordnung

- **Aufnahme hochladen**: MP3, WAV, M4A, WebM, OGG oder WMA (bis 2 GB), per Auswahl oder Ziehen auf das Feld.
  WMA wird beim Hochladen in MP3 umgewandelt.
- **Sitzungsordner der Aufnahmesoftware**: Statt einer Datei lässt sich der ganze Ordner wählen („Ordner wählen“)
  oder auf das Feld ziehen. Die Aufnahmesoftware legt je Minute und Kanal eine WMA-Datei an
  (`…_JJJJ_MM_TT_HHMM_d.wma` in Unterordnern nach Tag, Stunde und Kanal); der Browser sucht diese Dateien in allen
  Unterordnern und schickt nur sie, die übrigen Dateien (Pegel, Marker, Projektdateien) bleiben liegen. Vor dem
  Hochladen zeigt die Seite die **Abschnitte** ohne Lücke (z. B. „14.12.2026 18:00–20:57, 177 Min“); einzelne
  Minuten (meist Probeaufnahmen) sind abgewählt, jeder Abschnitt lässt sich ab- oder zuwählen. Der Titel ist der
  Ordnername; vorgeschlagen wird der Standardtyp der Gruppe mit Sprechererkennung, auch ohne Einladung. Der Server fügt die Minuten in Zeitfolge zu einer MP3 zusammen (Lücken werden geschlossen, mehrere
  Kanäle zusammengemischt) und löscht die WMA-Dateien. Eine unlesbare Minute wird durch 60 s Stille ersetzt und an
  der Sitzung vermerkt; abgelehnt wird der Ordner nur, wenn keine Minute lesbar ist.
- **Sitzungen bleiben erhalten**: Alles liegt auf dem Server (`./data`). Transkription und Zusammenfassungen
  laufen als Jobs weiter, auch wenn der Browser geschlossen ist, und setzen nach einem Neustart automatisch fort.
  Die Startseite listet die letzten Sitzungen; gelöscht wird 7 Tage nach der letzten Änderung (je Gruppe
  einstellbar).
- **Tagesordnung**: wird mit Originalnummern (`1`, `2.1`, `3a`, `Ö 5`), Gremium und Datum aus der Einladung
  gelesen. Auf der Zuordnungsseite lässt sie sich neu einlesen (auch aus einer neuen Einladung) – ein Dialog
  gleicht alte und neue TOPs ab, damit keine Zuordnung verloren geht. TOPs lassen sich hinzufügen, umbenennen,
  verschieben (Ziehen oder Pfeilknöpfe), neu durchnummerieren und löschen; gelöschte TOPs liegen im Papierkorb und
  lassen sich wiederherstellen.
- **Sperre**: Eine Sitzung bearbeitet immer nur ein Browserfenster; andere sehen sie schreibgeschützt (mit Gerät
  und Uhrzeit) und können die Bearbeitung übernehmen.

## Zuordnen

- **Automatische Zuordnung**: Sobald Transkript und Tagesordnung vorliegen, ordnet das Sprachmodell die Sätze
  den TOPs zu (ein Aufruf liefert die Satz-IDs, an denen ein TOP beginnt). Eingetragen wird nur in Sätze ohne
  Zuordnung; jede gesetzte Grenze ist markiert (Warnsymbol = ohne Beleg in der Nähe, bitte prüfen). Gemessen an
  einer Handzuordnung (3:56 h, 1728 Sätze): 99,7–99,9 % in ca. 20 s. Erneut auslösbar über „Automatisch zuordnen“.
- **Von Hand**: Ansicht nach Absätzen (Sprecherbeiträgen) oder nach **Sätzen**, damit ein TOP-Wechsel mitten im
  Redebeitrag markiert werden kann. Suche mit Trefferzähler, Hervorhebung von Begriffen (Einstellungen),
  Klick auf einen TOP springt zu seinen Abschnitten, Doppelklick spielt ab. Spaltenbreiten sind verschiebbar.
  „Rückgängig“ und „Wiederholen“ (Strg+Z / Strg+Y) gelten für Zuordnungen und TOP-Änderungen; „Kopieren“ kopiert
  das Transkript eines TOP oder das ganze Transkript.

## Transkript und Sprecher

- **Transkript bearbeiten**: „Bearbeiten“ im Transkriptkopf (Zuordnungs- und Protokollseite). Klick markiert
  Sätze, auch einzelne innerhalb eines Absatzes (Umschalt-Klick: Bereich). Markierte Sätze bekommen einen
  anderen oder einen **neuen Sprecher**, Doppelklick ändert den Text, „Hier teilen“ trennt einen Satz an der
  Schreibmarke, „Löschen“ blendet erfundene Sätze aus. Das Original bleibt erhalten (das Stift-Symbol zeigt es,
  „Original wiederherstellen“), alles lässt sich rückgängig machen. Die Korrekturen gelten für Zusammenfassung,
  Kopie, automatische Zuordnung und Export.
- **Sprecher**: Seitenleiste mit Namen, Hörprobe pro Sprecher und Redezeit; unbenannte Sprecher sind markiert und
  im Transkript anklickbar. Eine Hörprobe springt im Transkript an ihre Stelle und rahmt sie ein, damit man aus dem
  Zusammenhang erkennt, wer spricht. Stimmen können als **Sprecherprofil** gespeichert und in späteren Sitzungen
  automatisch erkannt werden. Das sind biometrische Daten (Art. 9 DSGVO): Profile entstehen nur, wenn jemand „Als
  Profil speichern“ wählt, gelten nur in ihrer Gruppe und lassen sich in den Einstellungen löschen
  ([ADR-0004](adr/0004-sprecherprofile-nur-ausdruecklich.md)). Bei von Hand geänderten oder neuen Sprechern wird
  der Stimm-Fingerabdruck nach dem Bearbeiten aus ihren aktuellen Sätzen neu berechnet (kurzer GPU-Job).

## Protokoll und Export

- **Protokoll**: Zusammenfassungen erscheinen live, Status pro TOP, „Neu generieren“ nutzt immer den aktuellen
  Prompt, die vorherige Fassung lässt sich wiederherstellen. Veraltete Zusammenfassungen (Prompt, Zuordnung
  oder Protokolltyp geändert) werden markiert. Pro TOP lässt sich eine **Prompt-Ergänzung** angeben (frei oder mit
  Bausteinen wie „Kürzer“ und „Ausführlicher“).
- **Protokolltypen**: In den Einstellungen lassen sich mehrere benannte Typen (z. B. „Ergebnisprotokoll“) mit
  eigenen Prompts anlegen; ausgewählt wird pro Sitzung oben auf der Protokollseite. „Standard“ ist immer da.
- **Export**: Protokoll als Word, Markdown oder Text; **Audio pro TOP** als MP3 (nur die zugeordneten Abschnitte)
  einzeln oder als ZIP. Word nutzt das Corporate Design oder eine eigene Vorlage
  ([Betrieb](betrieb.md#corporate-design)).

## Live aufnehmen

„Live aufnehmen“ auf der Startseite nimmt direkt im Browser auf (auch am Handy; Pegel, Pause, Mikrofon-Auswahl). Die
Aufnahme wird alle 5 Sekunden auf den Server übertragen; bricht etwas ab (Tab geschlossen, WLAN weg, Handy
gesperrt), steht die Sitzung als „Aufnahme unterbrochen“ in der Liste und lässt sich fortsetzen oder abschließen.
Nach dem Stopp wird transkribiert – ohne Einladung als **Diktat**: sofort zusammengefasst (Protokolltyp „Diktat“:
Vermerk mit Anliegen, Kernaussagen, nächsten Schritten), die Sitzung öffnet auf der Protokollseite. „Nur eine
Person spricht“ schaltet die Sprechererkennung ab; das Häkchen ist beim Typ „Diktat“ voreingestellt, bei
allen anderen Typen nicht (gilt auch beim Hochladen).

Browser geben das Mikrofon **nur über https** (oder auf `localhost`) frei; über `http://<server>:3000` erscheint
statt des Aufnahmeknopfs ein Hinweis ([https einrichten](installation.md#https-und-reverse-proxy)).

**Videokonferenzen mitschneiden (Computer-Ton):** Mit der Tonquelle „Mikrofon + Computer-Ton“ nimmt die App
zusätzlich auf, was der Rechner abspielt, also die Stimmen der anderen Teilnehmenden. „Computer-Ton auswählen …“
öffnet die Freigabe-Auswahl des Browsers: den Tab der Konferenz (Teams im Browser, Meet, Jitsi …) oder – für
die Teams- oder Zoom-App – den ganzen Bildschirm, jeweils mit eingeschaltetem „Audio teilen“. Das Bild wird nicht
verwendet; Mikrofon und Computer-Ton werden zu einer Tonspur gemischt. Endet die Freigabe während der Aufnahme,
läuft sie mit dem Mikrofon weiter, und der Computer-Ton kann neu gewählt werden.

| Browser | Computer-Ton |
|---|---|
| Chrome, Edge unter Windows | Tab, Fenster oder ganzer Bildschirm (auch Teams- und Zoom-App) |
| Chrome, Edge unter macOS und Linux | sicher nur der Ton eines Browser-Tabs |
| Firefox, Safari, Handy | nicht möglich – dort nur „Nur Mikrofon“ |

Kopfhörer verwenden, sonst nimmt das Mikrofon die anderen ein zweites Mal auf. Alle Teilnehmenden müssen mit der
Aufnahme einverstanden sein (§ 201 StGB).

## Anmeldung, Gruppen und Verwaltung

- **Gruppen:** Jede Sitzung gehört einer Gruppe (z. B. „Gremienbüro Kreistag“); nur deren Mitglieder sehen sie,
  Administratoren sehen alle (das Öffnen einer fremden Gruppe wird protokolliert). Wer in mehreren Gruppen ist,
  wählt die Gruppe beim Anlegen. Jede Gruppe kann eine eigene Aufbewahrungsfrist haben.
- **Verwaltung** (für Administratoren, im Benutzermenü oben rechts):
  - *Konten*: anlegen (zeigt einmal das Einmalpasswort), Name und Rolle ändern, Passwort zurücksetzen, sperren und
    entsperren, aktive Anmeldungen ansehen und beenden; gesperrte Konten ohne Einträge im Änderungsprotokoll
    löschen.
  - *Gruppen*: anlegen, umbenennen, Mitglieder, Aufbewahrung (warnt mit den betroffenen Sitzungen, bevor eine
    kürzere Frist Sitzungen löscht), auflösen nach Eingabe des Namens.
  - *Änderungsprotokoll*: filtern nach Person, Gruppe, Ereignis und Zeitraum.
- **Passwörter:** mindestens 8 Zeichen, Groß- und Kleinbuchstaben, Ziffer, keine häufig verwendeten; Wechsel nach
  365 Tagen. Ab dem 5. Fehlversuch wächst die Wartezeit (bis 15 Minuten), gesperrt wird nie.
- **Anmeldedauer:** Ohne „Angemeldet bleiben“ gilt die Anmeldung, bis der Browser geschlossen wird (spätestens 12 h
  ohne Nutzung), mit „Angemeldet bleiben“ höchstens 30 Tage. Unter „Meine Anmeldungen“ im Benutzermenü lassen sich Anmeldungen beenden.
  Läuft die Anmeldung ab, erscheint ein Anmeldefenster über der Seite; die Arbeit (auch eine laufende Aufnahme)
  geht nicht verloren.

Das erste Administratorkonto und den Notfallzugang beschreibt [Betrieb](betrieb.md#konten-und-gruppen).
