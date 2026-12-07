/**
 * Pure helpers on the sentence-level transcript (ADR-0003).
 */

import type { Paragraph, Sentence, TopColor } from '../types';

export function formatTime(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  const mm = h > 0 ? String(m).padStart(2, '0') : String(m);
  return `${h > 0 ? `${h}:` : ''}${mm}:${String(sec).padStart(2, '0')}`;
}

export function formatDuration(seconds: number | null | undefined): string {
  if (!seconds) return '–';
  const m = Math.round(seconds / 60);
  return m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${m} min`;
}

/** Paragraphs: consecutive sentences of the same speaker. */
export function toParagraphs(sentences: Sentence[]): Paragraph[] {
  const paragraphs: Paragraph[] = [];
  for (const s of sentences) {
    const last = paragraphs[paragraphs.length - 1];
    if (last && last.speaker === s.speaker) {
      last.sentences.push(s);
      last.end = s.end;
    } else {
      paragraphs.push({ speaker: s.speaker, sentences: [s], start: s.start, end: s.end });
    }
  }
  return paragraphs;
}

/** Blocks: contiguous runs (in transcript order) of sentences assigned to topId; as sentence index ranges. */
export function blocksForTop(
  sentences: Sentence[],
  assignments: Record<string, string>,
  topId: string,
): { first: number; last: number }[] {
  const blocks: { first: number; last: number }[] = [];
  sentences.forEach((s, i) => {
    if (assignments[s.id] !== topId) return;
    const last = blocks[blocks.length - 1];
    if (last && last.last === i - 1) last.last = i;
    else blocks.push({ first: i, last: i });
  });
  return blocks;
}

/**
 * Jump target when a TOP is clicked (requirement 14): the first block on the first
 * click, the next block (cyclic) on every further click of the same TOP.
 */
export function nextJumpBlock(blockCount: number, alreadySelected: boolean, lastBlock: number | null): number | null {
  if (blockCount === 0) return null;
  if (!alreadySelected || lastBlock === null) return 0;
  return (lastBlock + 1) % blockCount;
}

export function sentencesForTop(sentences: Sentence[], assignments: Record<string, string>, topId: string): Sentence[] {
  return sentences.filter((s) => assignments[s.id] === topId);
}

export function displayName(speaker: string, names: Record<string, string>): string {
  return names[speaker]?.trim() || speaker;
}

/** Index of the sentence playing at `time` (binary search over start times), -1 if none. */
export function sentenceAt(sentences: Sentence[], time: number): number {
  let lo = 0;
  let hi = sentences.length - 1;
  let found = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (sentences[mid]!.start <= time) {
      found = mid;
      lo = mid + 1;
    } else hi = mid - 1;
  }
  if (found >= 0 && time <= sentences[found]!.end + 0.5) return found;
  return -1;
}

export interface SpeakerStat {
  speaker: string;
  seconds: number;
  turns: number;
  /** speaker turns (paragraphs), longest first: candidates for a voice sample */
  samples: { start: number; end: number; text: string; sentenceId: string }[];
}

export const SAMPLE_SECONDS = 8;

/** Talk time, number of turns and voice-sample candidates per speaker (requirement 10/16). */
export function speakerStats(sentences: Sentence[]): SpeakerStat[] {
  const stats = new Map<string, SpeakerStat>();
  for (const p of toParagraphs(sentences)) {
    let st = stats.get(p.speaker);
    if (!st) {
      st = { speaker: p.speaker, seconds: 0, turns: 0, samples: [] };
      stats.set(p.speaker, st);
    }
    st.turns += 1;
    st.seconds += p.sentences.reduce((sum, s) => sum + (s.end - s.start), 0);
    st.samples.push({
      start: p.start,
      end: Math.min(p.end, p.start + SAMPLE_SECONDS),
      text: p.sentences.map((s) => s.text).join(' '),
      sentenceId: p.sentences[0]!.id,
    });
  }
  for (const st of stats.values()) {
    st.samples.sort((a, b) => b.end - b.start - (a.end - a.start) || a.start - b.start);
  }
  return [...stats.values()].sort((a, b) => b.seconds - a.seconds);
}

const TOP_COLORS: TopColor[] = [
  { bg: 'bg-blue-100', border: 'border-blue-400', text: 'text-blue-800', dot: 'bg-blue-500' },
  { bg: 'bg-green-100', border: 'border-green-400', text: 'text-green-800', dot: 'bg-green-500' },
  { bg: 'bg-yellow-100', border: 'border-yellow-400', text: 'text-yellow-800', dot: 'bg-yellow-500' },
  { bg: 'bg-purple-100', border: 'border-purple-400', text: 'text-purple-800', dot: 'bg-purple-500' },
  { bg: 'bg-pink-100', border: 'border-pink-400', text: 'text-pink-800', dot: 'bg-pink-500' },
  { bg: 'bg-indigo-100', border: 'border-indigo-400', text: 'text-indigo-800', dot: 'bg-indigo-500' },
  { bg: 'bg-red-100', border: 'border-red-400', text: 'text-red-800', dot: 'bg-red-500' },
  { bg: 'bg-orange-100', border: 'border-orange-400', text: 'text-orange-800', dot: 'bg-orange-500' },
  { bg: 'bg-teal-100', border: 'border-teal-400', text: 'text-teal-800', dot: 'bg-teal-500' },
  { bg: 'bg-lime-100', border: 'border-lime-400', text: 'text-lime-800', dot: 'bg-lime-500' },
];

export function topColor(index: number): TopColor {
  return TOP_COLORS[((index % TOP_COLORS.length) + TOP_COLORS.length) % TOP_COLORS.length]!;
}
