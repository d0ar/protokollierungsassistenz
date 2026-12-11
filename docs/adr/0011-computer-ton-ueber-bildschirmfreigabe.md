# ADR-0011: Computer-Ton über die Bildschirmfreigabe des Browsers, gemischt zu einer Tonspur

Status: angenommen (2026-12-11)

## Kontext

Anforderung 32: Eine Videokonferenz soll vollständig aufgenommen werden, also auch die Stimmen, die nur aus dem
Lautsprecher des Rechners kommen. `getUserMedia` liefert nur Eingabegeräte (Mikrofone). Bisher blieb nur ein
virtuelles Loopback-Gerät des Betriebssystems (Stereomix, VB-Cable, BlackHole) oder das Hochladen einer fertigen
Datei, beides ist für die Nutzer zu umständlich. Die Anwendung läuft ausschließlich im Browser.

## Entscheidung

- Der Computer-Ton kommt über `getDisplayMedia` (dieselbe Auswahl wie beim Bildschirm teilen) mit Ton. Das
  Videobild wird sofort beendet. Es gibt kein Hilfsprogramm auf dem Arbeitsplatz.
- Mikrofon und Computer-Ton werden im Browser mit Web Audio (`MediaStreamAudioDestinationNode`) zu einer Tonspur
  gemischt und wie bisher mit `MediaRecorder` in Abschnitten übertragen (ADR-0009). Backend und Transkription
  ändern sich nicht.
- Das Mischen läuft nur bei „Mikrofon + Computer-Ton“; „Nur Mikrofon“ nimmt den Mikrofon-Stream wie bisher direkt
  auf. Da die gemischte Spur nicht endet, wenn eine Quelle wegfällt, kann der Computer-Ton während der Aufnahme
  neu gewählt werden, ohne einen neuen Abschnitt zu beginnen.

## Verworfen

- **Getrennte Spuren** (Mikrofon und Computer-Ton) für eine bessere Sprechererkennung: bräuchte zwei Abschnittsfolgen,
  Synchronisierung und eine geänderte Transkription; der Nutzen ist ohne Messung unklar.
- **Desktop-Hilfsprogramm** für den Systemton auf allen Plattformen: Verteilung und Pflege auf verwalteten
  Arbeitsplätzen stehen in keinem Verhältnis.

## Folgen

- Computer-Ton nur in Chrome und Edge; Firefox und Safari geben bei der Bildschirmfreigabe keinen Ton weiter. Den
  Ton anderer Programme (Teams- oder Zoom-App) gibt es sicher nur unter Windows (ganzer Bildschirm), sonst Tab-Ton.
- Ohne Kopfhörer nimmt das Mikrofon die Lautsprecher mit auf; die anderen sind dann doppelt und leicht versetzt zu
  hören. Die Ansicht weist darauf hin.
