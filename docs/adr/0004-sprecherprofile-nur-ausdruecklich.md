# ADR-0004: Sprecherprofile nur ausdrücklich, lokal und löschbar

Status: angenommen (2026-12-02)

## Kontext

Sprecher sollen in folgenden Sitzungen automatisch wiedererkannt werden. Die
PyAnnote-Diarisierung kann pro Sprecher einen Stimm-Fingerabdruck liefern. Stimm-Fingerabdrücke
zur Identifizierung sind biometrische Daten nach Art. 9 DSGVO.

## Entscheidung

- Stimm-Fingerabdrücke kommen aus der ohnehin laufenden Diarisierung
  (`return_embeddings=True`); kein zusätzliches Modell.
- Ein **Sprecherprofil** (Name + bis zu 10 Fingerabdrücke) entsteht nur über die Aktion
  „Als Profil speichern“. Nichts wird automatisch angelegt.
- Abgleich per Cosinus-Ähnlichkeit gegen den Mittelwert des Profils: oberhalb einer
  hohen Schwelle wird der Name automatisch eingetragen (gekennzeichnet, überschreibbar),
  in einem mittleren Bereich nur vorgeschlagen. Schwellen konfigurierbar.
- Bestätigte Vorschläge fügen den Fingerabdruck dem Profil hinzu.
- Speicherung lokal unter `./data/speakers/`; Verwaltung mit Umbenennen, Zusammenführen
  und vollständigem Löschen.

## Kalibrierung (2026-12-03)

Echte Sitzung (3:10 h, 16 Sprecher), in zwei Hälften als getrennte Sitzungen
transkribiert: dieselbe Person über die Hälften hinweg 0,90–0,99; bester Fehltreffer
einer anderen Person höchstens 0,47; verschiedene Personen innerhalb einer Sitzung
Median 0,12, Maximum 0,44. Standard daher: automatisch ab 0,80, Vorschlag ab 0,60.
Zwischen verschiedenen Sitzungen (anderer Raum, anderes Mikrofon) können die Werte
niedriger liegen; dann greift eher der Vorschlag.

## Folgen

- Die rechtliche Grundlage (Einwilligung o. Ä.) liegt beim Betreiber und ist im README
  zu erwähnen.
- Die Stimm-Fingerabdrücke einer Sitzung werden mit der Sitzung gelöscht; Profile
  bleiben bis zum ausdrücklichen Löschen.
- *Ergänzt durch ADR-0010:* Sprecherprofile gehören einer Gruppe und sind nicht zwischen Gruppen
  verschiebbar; sie werden mit der Gruppe gelöscht.
