# ADR-0009: Live-Aufnahme als Sitzung mit laufend übertragenen Abschnitten

Status: angenommen (2026-12-07)

## Kontext

Anforderung 30: Man soll direkt im Browser aufnehmen können, meist ein Diktat einer Person, manchmal den
Mitschnitt einer Sitzung. Ein Abbruch (Tab zu, WLAN weg, Handy gesperrt) darf eine lange Aufnahme nicht
vernichten. Ein Echtzeit-Transkript ist nicht verlangt. Browser geben das Mikrofon nur in einer sicheren
Umgebung (https, localhost) frei; die Installation läuft bisher über http.

## Entscheidung

- Eine Live-Aufnahme ist von Anfang an eine Sitzung (`POST /api/recordings`) mit `recording.state = recording`.
  Damit gelten Sperre, Liste, Aufbewahrung und Löschen wie für jede Sitzung.
- Der Browser nimmt mit `MediaRecorder` auf (WebM/Opus, Safari MP4) und schickt alle 5 s einen Abschnitt mit
  fortlaufender Nummer. Der Server hängt ihn an die Datei des **Abschnitts** an; doppelte Nummern werden
  ignoriert, eine Lücke beantwortet er mit 409 und der erwarteten Nummer. Netzfehler puffert der Browser und
  wiederholt.
- „Fortsetzen“ nach einer Unterbrechung beginnt einen neuen Abschnitt (eigener Container-Kopf). „Abschließen“
  fügt die Abschnitte mit ffmpeg zu `audio.mp3` (mono, 64 kbit/s) zusammen und startet die Transkription; ab dann
  ist die Sitzung nicht von einer hochgeladenen zu unterscheiden.
- https stellt der Betreiber über einen Reverse-Proxy bereit (README); der Container bleibt bei http. Über http
  erklärt die App, warum nicht aufgenommen werden kann.
- Ohne Einladung ist eine Sitzung ein **Diktat**: Modus ohne Tagesordnung, Zusammenfassung sofort, Start auf der
  Protokollseite. „Nur eine Person spricht“ überspringt die Sprechererkennung (keine Stimm-Fingerabdrücke).

## Folgen

- Bei einem Abbruch gehen höchstens die letzten Sekunden verloren; das Übrige liegt auf dem Server.
- Für die Live-Aufnahme braucht es https; ohne Proxy bleibt nur das Hochladen fertiger Dateien.
- Die Abschnittsdateien liegen bis zum Abschließen im Sitzungsordner und zählen zum Speicherbedarf.
