import { describe, expect, it } from 'vitest';
import type { Sentence } from '../types';
import { inputFingerprint, summaryInput } from './fingerprint';

const top = { id: 't', number: '5', title: 'Haushalt' };
const sentences: Sentence[] = [{ id: 's0', speaker: 'SPEAKER_00', text: 'Hallo.', start: 0, end: 1 }];

describe('input fingerprint', () => {
  it('is stable and changes with title, sentences and speaker names', () => {
    const base = inputFingerprint(summaryInput('top', top, sentences, {}));
    expect(inputFingerprint(summaryInput('top', top, sentences, {}))).toBe(base);
    expect(inputFingerprint(summaryInput('top', { ...top, title: 'Haushalt 2027' }, sentences, {}))).not.toBe(base);
    expect(inputFingerprint(summaryInput('top', top, [], {}))).not.toBe(base);
    expect(inputFingerprint(summaryInput('top', top, sentences, { SPEAKER_00: 'Frau Müller' }))).not.toBe(base);
  });

  it('sends the displayed speaker name and no number in generic mode', () => {
    const input = summaryInput('generic', top, sentences, { SPEAKER_00: 'Frau Müller' });
    expect(input).toEqual({ mode: 'generic', top_number: null, top_title: 'Haushalt', lines: [{ speaker: 'Frau Müller', text: 'Hallo.' }] });
  });
});
