/**
 * Input fingerprint of a summary: what the LLM saw (mode, TOP number and title, the
 * sentences with their displayed speaker names). If it differs from the fingerprint
 * stored with the summary, the summary is stale ("Zuordnung geändert").
 *
 * Not cryptographic: crypto.subtle is unavailable on plain-http LAN hosts, and change
 * detection only needs a stable, well-distributed hash (cyrb53, 53 bit).
 */

import type { Sentence, SummaryMode, Top } from '../types';
import { displayName } from './transcript';

export function cyrb53(str: string, seed = 0): string {
  let h1 = 0xdeadbeef ^ seed;
  let h2 = 0x41c6ce57 ^ seed;
  for (let i = 0; i < str.length; i++) {
    const ch = str.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761);
    h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(16).padStart(14, '0');
}

export interface SummaryInput {
  mode: SummaryMode;
  top_number: string | null;
  top_title: string;
  lines: { speaker: string; text: string }[];
}

export function summaryInput(
  mode: SummaryMode,
  top: Top,
  sentences: Sentence[],
  speakerNames: Record<string, string>,
): SummaryInput {
  return {
    mode,
    top_number: mode === 'generic' ? null : top.number.trim() || null,
    top_title: top.title,
    lines: sentences.map((s) => ({ speaker: displayName(s.speaker, speakerNames), text: s.text })),
  };
}

export function inputFingerprint(input: SummaryInput): string {
  return cyrb53(JSON.stringify([input.mode, input.top_number, input.top_title, input.lines]));
}
