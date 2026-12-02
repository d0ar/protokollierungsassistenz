import { describe, expect, it } from 'vitest';
import type { Sentence } from '../types';
import { blocksForTop, formatTime, nextJumpBlock, sentenceAt, speakerStats, toParagraphs } from './transcript';

const S = (id: string, speaker: string, start: number, end: number, text = id): Sentence => ({ id, speaker, start, end, text });
const sentences = [S('s0', 'A', 0, 2), S('s1', 'A', 2, 4), S('s2', 'B', 4, 30), S('s3', 'A', 31, 33), S('s4', 'B', 34, 36)];

describe('transcript helpers', () => {
  it('derives paragraphs from consecutive speakers', () => {
    expect(toParagraphs(sentences).map((p) => p.sentences.map((s) => s.id))).toEqual([['s0', 's1'], ['s2'], ['s3'], ['s4']]);
  });

  it('finds blocks and cycles jumps (requirement 14)', () => {
    const assignments = { s0: 't', s1: 't', s3: 't' };
    expect(blocksForTop(sentences, assignments, 't')).toEqual([
      { first: 0, last: 1 },
      { first: 3, last: 3 },
    ]);
    expect(nextJumpBlock(2, false, 1)).toBe(0); // newly selected: first block
    expect(nextJumpBlock(2, true, 0)).toBe(1); // clicked again: next block
    expect(nextJumpBlock(2, true, 1)).toBe(0); // wraps around
    expect(nextJumpBlock(0, true, null)).toBeNull();
  });

  it('locates the playing sentence', () => {
    expect(sentenceAt(sentences, 3)).toBe(1);
    expect(sentenceAt(sentences, 30.2)).toBe(2);
    expect(sentenceAt(sentences, 100)).toBe(-1);
  });

  it('speaker stats: talk time order and longest turn first, capped at 8 s (requirement 10)', () => {
    const stats = speakerStats(sentences);
    expect(stats.map((s) => s.speaker)).toEqual(['B', 'A']);
    const b = stats[0]!;
    expect(b.turns).toBe(2);
    expect(b.samples[0]).toMatchObject({ start: 4, end: 12 });
    expect(b.samples[1]).toMatchObject({ start: 34, end: 36 });
  });

  it('formats times', () => {
    expect(formatTime(65)).toBe('1:05');
    expect(formatTime(3725)).toBe('1:02:05');
  });
});
