import { describe, expect, it } from 'vitest';
import { findAll, parseTerms, searchSentences, segmentText, termRanges } from './highlight';

describe('highlight terms (requirement 9)', () => {
  it('matches case-insensitively inside words', () => {
    expect(findAll('Die Beratung im Rat', 'rat')).toEqual([
      { start: 6, end: 9 },
      { start: 16, end: 19 },
    ]);
  });

  it('merges overlapping terms', () => {
    expect(termRanges('Haushaltssatzung', ['Haushalt', 'haushaltssatzung'])).toEqual([{ start: 0, end: 16 }]);
  });

  it('splits text into flagged segments', () => {
    const segs = segmentText('Der Haushalt 2027', [{ start: 4, end: 12 }], [{ start: 13, end: 17 }], { start: 13, end: 17 });
    expect(segs.map((s) => [s.text, s.term, s.match, s.current])).toEqual([
      ['Der ', false, false, false],
      ['Haushalt', true, false, false],
      [' ', false, false, false],
      ['2027', false, true, true],
    ]);
  });

  it('parses one term per line', () => {
    expect(parseTerms(' Haushalt \n\nFrau Müller\n')).toEqual(['Haushalt', 'Frau Müller']);
  });
});

describe('search (requirement 5)', () => {
  it('finds all hits in order', () => {
    const sentences = [
      { id: 's1', speaker: 'A', text: 'Radweg und Radverkehr', start: 0, end: 1 },
      { id: 's2', speaker: 'B', text: 'Kein Treffer', start: 1, end: 2 },
      { id: 's3', speaker: 'A', text: 'RADWEG', start: 2, end: 3 },
    ];
    expect(searchSentences(sentences, 'rad').map((m) => `${m.sentenceId}@${m.range.start}`)).toEqual(['s1@0', 's1@11', 's3@0']);
    expect(searchSentences(sentences, '   ')).toEqual([]);
  });
});
