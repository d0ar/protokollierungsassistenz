/**
 * Readable transcript text for the clipboard (requirement 20): paragraphs with speaker
 * names, TOP headings, unassigned parts under "(ohne TOP)", no time stamps.
 */

import type { Sentence, Top } from '../types';
import { displayName, toParagraphs } from './transcript';

const heading = (top: Top | null) => (top ? `${top.number ? `TOP ${top.number}: ` : ''}${top.title}` : '(ohne TOP)');

function paragraphs(sentences: Sentence[], names: Record<string, string>): string {
  return toParagraphs(sentences)
    .map((p) => `${displayName(p.speaker, names)}: ${p.sentences.map((s) => s.text).join(' ')}`)
    .join('\n\n');
}

export function topTranscriptText(
  top: Top,
  sentences: Sentence[],
  assignments: Record<string, string>,
  names: Record<string, string>,
): string {
  const own = sentences.filter((s) => assignments[s.id] === top.id);
  return `${heading(top)}\n\n${paragraphs(own, names)}\n`;
}

/** Whole transcript in recording order, a heading at every change of TOP. */
export function fullTranscriptText(
  tops: Top[],
  sentences: Sentence[],
  assignments: Record<string, string>,
  names: Record<string, string>,
): string {
  const byId = new Map(tops.map((t) => [t.id, t]));
  const sections: { top: Top | null; sentences: Sentence[] }[] = [];
  for (const s of sentences) {
    const top = byId.get(assignments[s.id] ?? '') ?? null;
    const last = sections[sections.length - 1];
    if (last && last.top === top) last.sentences.push(s);
    else sections.push({ top, sentences: [s] });
  }
  return sections.map((sec) => `${heading(sec.top)}\n\n${paragraphs(sec.sentences, names)}`).join('\n\n\n') + '\n';
}
