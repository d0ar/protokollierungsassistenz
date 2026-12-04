# ADR-0007: Corporate Design als Ordner zur Laufzeit

Status: angenommen (2026-12-04)

## Kontext

Die Anwendung soll im Corporate Design des Betreibers erscheinen (zuerst Landkreis Oder-Spree), ohne dass
eine Installation an ein Design gebunden ist. Ein Design umfasst Farben, Schriften, Logo, Favicon, den Fuß und
das Aussehen des Word-Exports. Images werden lokal gebaut; ein Neubau dauert bis zu 40 Minuten.

## Entscheidung

- Ein Design ist ein Ordner `branding/<name>/` mit `theme.json` und seinen Dateien. `BRANDING` in `.env` wählt
  ihn; Compose bindet ihn schreibgeschützt in Frontend (`/branding/`) und Backend (`BRANDING_DIR`) ein.
  Wechsel ohne Neubau, nur Neustart.
- Das Frontend lädt `theme.json` vor dem ersten Rendern und setzt CSS-Variablen; die Tailwind-Farben
  (`primary-*`, `accent-*`, `surface` …) leiten sich daraus ab (Abstufungen per `color-mix`). Fehlt die Datei
  oder ist sie fehlerhaft, gilt das eingebaute Standard-Design.
- Schriften werden mit dem Design ausgeliefert (keine externen Font-Server, Datenschutz).
- Word-Export: Liegt eine Vorlage im Ordner, wird sie über Platzhalter gefüllt; sonst baut das Backend das
  Dokument nach der `export`-Angabe der `theme.json`.

## Folgen

- Ein neues Design braucht keine Codeänderung, nur einen Ordner.
- Farben der TOP-Markierungen im Transkript bleiben fest (Unterscheidbarkeit geht vor Corporate Design).
- Die Anwendung kann kurz ohne Design aufblitzen, wenn `theme.json` langsam lädt (Zeitlimit 2,5 s).
