// Small shared test data (only imported by tests).
import type { Sentence, Top } from '../types';

const s = (id: string, speaker: string, text: string): Sentence => ({ id, speaker, text, start: 0, end: 1 });

export const copyTextsFixture = {
  tops: [
    { id: 'a', number: '1', title: 'Eröffnung' },
    { id: 'b', number: '2', title: 'Haushalt' },
  ] as Top[],
  sentences: [
    s('s0', 'SPEAKER_00', 'Test.'),
    s('s1', 'SPEAKER_00', 'Guten Abend.'),
    s('s2', 'SPEAKER_00', 'Ich eröffne.'),
    s('s3', 'SPEAKER_01', 'Danke.'),
    s('s4', 'SPEAKER_00', 'Zum Haushalt.'),
  ],
  assignments: { s1: 'a', s2: 'a', s3: 'a', s4: 'b' } as Record<string, string>,
  names: { SPEAKER_00: 'Herr Meyer' } as Record<string, string>,
};
