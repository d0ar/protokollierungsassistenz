# ADR-0003: Satz als Zuordnungseinheit, TOPs mit fester ID und eigener Nummer

Status: angenommen (2026-12-02)

## Kontext

Bisher wurden WhisperX-Segmente pro Sprecherwechsel zu einer Zeile verschmolzen, und eine
Zuordnung war `assignments[zeile] = position_in_tops`. Damit ließ sich ein TOP-Wechsel
mitten in einem Redebeitrag nicht markieren, und Löschen, Verschieben oder Neu-Einlesen
von TOPs hätten Zuordnungen stillschweigend verschoben. Die TOP-Nummer war implizit
`index + 1`.

## Entscheidung

- Das Transkript wird als Liste von **Sätzen** gespeichert (WhisperX-Segmente nach dem
  Alignment, mit Zeitstempeln). **Absätze** werden nur abgeleitet.
- Eine **Zuordnung** bildet Satz → TOP-ID ab. Die Absatzansicht ist eine Darstellung;
  gemischte Absätze sind erlaubt.
- Ein **TOP** hat eine unveränderliche ID, eine editierbare **Nummer** (Text) und einen
  Titel. Die Nummer wird bei der Extraktion mitgeliefert und folgt dem TOP beim
  Verschieben; „Neu durchnummerieren“ setzt sie gleich der Position.
- Zusammenfassungen, Papierkorb und Audio-Export hängen an der TOP-ID.

## Folgen

- Prompt und Audio-Export arbeiten auf Satzebene; der Prompt verschmilzt weiterhin
  aufeinanderfolgende Sätze desselben Sprechers.
- Das Extraktions-Prompt muss Nummer und Titel getrennt liefern.
