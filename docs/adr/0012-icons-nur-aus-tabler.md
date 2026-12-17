# ADR-0012: Icons nur aus Tabler, vergeben über `Icons.tsx`

Status: angenommen (2026-12-17)

## Kontext

Anforderung 42: Die Oberfläche mischte Emojis (📄 🗑 👥 🎙 …), Symbolzeichen (↻ ↶ ✎ ✕ ▲ ▼ ● …) und einzelne eigene
SVGs (Funkeln und Warndreieck aus Anforderung 38, Player, Pfeil der Schrittanzeige). Emojis sehen auf jedem System
anders aus, sind in kleinen Knöpfen zu laut und lassen sich nicht einfärben; Symbolzeichen fehlen in manchen
Schriften. Gewünscht ist ein einheitliches Bild.

## Entscheidung

- Alle Icons stammen aus **Tabler Icons** (MIT), eingebunden über das npm-Paket `@tabler/icons-react` mit fester
  Version. Beim Bauen gelangen nur die benutzten Icons ins Bundle; es gibt kein CDN, die Oberfläche bleibt offline
  und unter der strengen CSP lauffähig.
- Komponenten importieren Icons **nur aus `components/Icons.tsx`**. Dort bekommt jedes Icon einen Namen nach seiner
  Bedeutung (`DeleteIcon`, `RegenerateIcon`, `UndoIcon` …), sodass dieselbe Bedeutung überall dasselbe Symbol hat
  und ein Tausch an einer Stelle möglich ist. Neue Bedeutungen werden dort ergänzt.
- Stil: Linienstil, Strichstärke 2, Farbe der Schrift (`currentColor`), Größe 1 em neben Text; reine Icon-Knöpfe
  16 px, große Platzhalter 40 px. Gefüllt nur, wo die Füllung etwas bedeutet (Aufnahmepunkt, Standard-Stern).
  Icons sind dekorativ (`aria-hidden`); reine Icon-Knöpfe tragen `aria-label` und Tooltip.
- Pfeile, die Teil eines Satzes sind („3 Sätze → TOP 2“, „alt → neu“), bleiben Text.
- Ein Vitest-Test (`src/iconPolicy.test.ts`) schlägt fehl, wenn im Frontend-Code ein Emoji oder Symbolzeichen
  außerhalb der erlaubten Satzpfeile steht, ein eigenes `<svg>` außerhalb von `Icons.tsx` auftaucht oder Tabler an
  anderer Stelle importiert wird.
- Der Lizenzhinweis liegt in `app/frontend/public/third-party-notices.txt` und wird unter `/third-party-notices.txt`
  ausgeliefert.

## Verworfen

- **SVG-Pfade von Hand kopieren** statt des Pakets: keine Abhängigkeit, aber Pflege und Herkunft jedes Pfads
  liegen dann bei uns; das Paket ist reine SVG-Darstellung ohne Laufzeitlogik.
- **Andere Bibliotheken** (Lucide, Heroicons, Material Symbols): ausdrücklich Tabler gewünscht.

## Folgen

- Browsertests finden Knöpfe über ihren Text ohne Symbol; wo der Text allein mehrdeutig ist („Neu generieren“ /
  „Alle veralteten neu generieren“), mit `exact=True`.
- Neue Icons: erst in `Icons.tsx` benennen, dann verwenden.
