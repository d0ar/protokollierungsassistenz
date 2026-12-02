/**
 * Text marking for the transcript views: highlight terms (requirement 9) and search
 * matches (requirement 5). Both are case-insensitive substring matches.
 */

import type { Sentence } from '../types';

export interface Range {
  start: number;
  end: number;
}

export interface Segment {
  text: string;
  term: boolean;
  match: boolean;
  current: boolean;
}

/** All case-insensitive occurrences of needle in haystack (non-overlapping). */
export function findAll(haystack: string, needle: string): Range[] {
  const n = needle.toLocaleLowerCase('de');
  if (!n) return [];
  const h = haystack.toLocaleLowerCase('de');
  // toLocaleLowerCase keeps the length for German text; guard against exotic input
  if (h.length !== haystack.length) return [];
  const ranges: Range[] = [];
  let i = h.indexOf(n);
  while (i >= 0) {
    ranges.push({ start: i, end: i + n.length });
    i = h.indexOf(n, i + n.length);
  }
  return ranges;
}

export function termRanges(text: string, terms: string[]): Range[] {
  const ranges = terms.flatMap((t) => findAll(text, t));
  ranges.sort((a, b) => a.start - b.start || b.end - a.end);
  // merge overlaps ("Haushalt" and "Haushaltssatzung" both present)
  const merged: Range[] = [];
  for (const r of ranges) {
    const last = merged[merged.length - 1];
    if (last && r.start <= last.end) last.end = Math.max(last.end, r.end);
    else merged.push({ ...r });
  }
  return merged;
}

/** Split text at all range boundaries and flag each piece. */
export function segmentText(text: string, terms: Range[], matches: Range[], current: Range | null): Segment[] {
  if (terms.length === 0 && matches.length === 0) {
    return [{ text, term: false, match: false, current: false }];
  }
  const cuts = new Set<number>([0, text.length]);
  for (const r of [...terms, ...matches]) {
    cuts.add(r.start);
    cuts.add(r.end);
  }
  const points = [...cuts].filter((p) => p >= 0 && p <= text.length).sort((a, b) => a - b);
  const inside = (rs: Range[], a: number) => rs.some((r) => r.start <= a && a < r.end);
  const segments: Segment[] = [];
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i]!;
    const b = points[i + 1]!;
    if (a === b) continue;
    segments.push({
      text: text.slice(a, b),
      term: inside(terms, a),
      match: inside(matches, a),
      current: current !== null && current.start <= a && a < current.end,
    });
  }
  return segments;
}

export interface SearchMatch {
  sentenceId: string;
  index: number; // sentence index in the searched list
  range: Range;
}

export function searchSentences(sentences: Sentence[], query: string): SearchMatch[] {
  const q = query.trim();
  if (q.length === 0) return [];
  const out: SearchMatch[] = [];
  sentences.forEach((s, index) => {
    for (const range of findAll(s.text, q)) out.push({ sentenceId: s.id, index, range });
  });
  return out;
}

/** Parse the settings textarea: one term per line, empties dropped. */
export function parseTerms(text: string): string[] {
  return text
    .split('\n')
    .map((t) => t.trim())
    .filter(Boolean);
}
