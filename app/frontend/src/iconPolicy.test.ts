import { describe, expect, it } from 'vitest';

/**
 * Requirement 42 / ADR-0012: icons come only from Tabler via components/Icons.tsx. No emoji,
 * no symbol characters as icons, no own SVGs. Arrows that are part of a sentence ("3 Sätze
 * → TOP 2", "alt → neu") stay text; they are allowed only in the files listed here.
 */
const sources = import.meta.glob(['./**/*.{ts,tsx}', '!./**/*.test.{ts,tsx}'], {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>;

// emoji, dingbats, arrows, geometric shapes, technical symbols, enclosed characters
// (code point ranges; plus the emoji variation selector FE0F)
const SYMBOL_RANGES: [number, number][] = [
  [0x2190, 0x21ff],
  [0x2300, 0x23ff],
  [0x2460, 0x24ff],
  [0x25a0, 0x27bf],
  [0x2b00, 0x2bff],
  [0x1f000, 0x1faff],
  [0xfe0f, 0xfe0f],
];
const isSymbol = (ch: string) => SYMBOL_RANGES.some(([lo, hi]) => ch.codePointAt(0)! >= lo && ch.codePointAt(0)! <= hi);

const ALLOWED: Record<string, string[]> = {
  '→': ['./lib/edits.ts', './lib/auditText.ts', './components/AssignmentPage.tsx', './components/ReextractDialog.tsx'],
};

describe('icon policy (requirement 42)', () => {
  it('finds the sources', () => {
    expect(Object.keys(sources).length).toBeGreaterThan(40);
    expect(sources['./components/Icons.tsx']).toContain('@tabler/icons-react');
  });

  it('uses no emoji or symbol characters as icons', () => {
    const found: string[] = [];
    for (const [file, text] of Object.entries(sources)) {
      text.split('\n').forEach((line, i) => {
        for (const ch of line) {
          if (isSymbol(ch) && !ALLOWED[ch]?.includes(file)) found.push(`${file}:${i + 1} ${ch}`);
        }
      });
    }
    expect(found).toEqual([]);
  });

  it('has no own SVG icons outside Icons.tsx and imports Tabler only there', () => {
    const offenders = Object.entries(sources)
      .filter(([file, text]) => file !== './components/Icons.tsx' && (/<svg[\s>]/.test(text) || text.includes('@tabler/')))
      .map(([file]) => file);
    expect(offenders).toEqual([]);
  });
});
