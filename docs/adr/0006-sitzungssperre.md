# ADR-0006: Sitzungssperre mit Ablaufzeit statt Anmeldung

Status: angenommen (2026-12-03)

## Kontext

Mehrere Personen können dieselbe Sitzung öffnen. Bisher verhinderte nur der Revisionszähler des
Arbeitsstands stilles Überschreiben – der Konflikt fiel aber erst nach der Arbeit auf. Es gibt keine
Anmeldung und keine Benutzeridentität.

## Entscheidung

- Pro Sitzung höchstens eine bearbeitende Browser-Instanz („Client“, zufällige ID pro Tab; dazu eine
  Browser-ID pro Browser, um eigene Tabs zu erkennen).
- Die Sperre lebt im Speicher des Backends: Herzschlag alle 10 s, Verfall nach 60 s ohne Herzschlag. Nach
  einem Neustart des Backends ist sie weg; der nächste Herzschlag holt sie zurück.
- Alle schreibenden Endpunkte einer Sitzung lehnen Anfragen ab (HTTP 423), wenn ein anderer Client die
  Sperre hält. Ohne Sperre (niemand bearbeitet) sind Schreibzugriffe erlaubt.
- Übernahme: Der neue Client fordert sie an; der bisherige Halter sieht das beim nächsten Herzschlag,
  speichert seinen Stand und gibt frei. Antwortet er nicht innerhalb von 20 s (Tab im Hintergrund,
  Rechner aus), wird die Sperre erzwungen übergeben.
- Angezeigt wird das Gerät (Betriebssystem und Browser aus dem User-Agent, IP aus `X-Forwarded-For`).

## Folgen

- Kein Schutz gegen Absicht: Wer übernehmen will, kann es. Ziel ist, versehentliches paralleles
  Bearbeiten zu verhindern.
- Der Revisionszähler bleibt als zweite Sicherung bestehen.
- *Ergänzt durch ADR-0010:* Mit Anmeldung zeigt die Sperre zusätzlich den Namen der Person; die Sperre bleibt
  pro Tab.
