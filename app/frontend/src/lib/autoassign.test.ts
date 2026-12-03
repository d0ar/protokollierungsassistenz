import { describe, expect, it } from 'vitest';
import { EMPTY_STATE, type AutoAssignment, type Sentence, type WorkState } from '../types';
import { applyAutoAssignment, autoAssignCounts, dropTouchedBoundaries } from './autoassign';
import { copyTextsFixture } from './fixtures';
import { fullTranscriptText, topTranscriptText } from './copyText';
import { applyPart, EMPTY_HISTORY, pickUndoable, pushEntry, redoStep, undoStep } from './history';

const S = (id: string, speaker = 'SPEAKER_00', text = id): Sentence => ({ id, speaker, text, start: 0, end: 1 });
const sentences = ['s0', 's1', 's2', 's3', 's4', 's5'].map((id) => S(id));
const state: WorkState = {
  ...EMPTY_STATE,
  tops: [
    { id: 'a', number: '1', title: 'Eröffnung' },
    { id: 'b', number: '2', title: 'Haushalt' },
  ],
  assignments: { s0: 'b' }, // manual work
};
const result: AutoAssignment = {
  job_id: 'j1', created_at: 0, trigger: 'auto', mode: 'fill', top_ids: ['a', 'b', 'gone'],
  assignments: { s0: 'a', s1: 'a', s2: 'b', s3: 'b', s4: 'gone' },
  boundaries: [
    { sentence_id: 's0', top_id: 'a', evidenced: true },
    { sentence_id: 's2', top_id: 'b', evidenced: false },
    { sentence_id: 's4', top_id: 'gone', evidenced: true },
    { sentence_id: 's5', top_id: null, evidenced: true },
  ],
  calls: 1, windows: 1, applied_at: null,
};

describe('applyAutoAssignment', () => {
  it('fill keeps manual assignments and ignores deleted TOPs', () => {
    const r = applyAutoAssignment(state, result, 'fill', 5);
    expect(r.state.assignments).toEqual({ s0: 'b', s1: 'a', s2: 'b', s3: 'b' });
    expect(r.assigned).toBe(3);
    expect(r.state.autoAssign!.boundaries.map((b) => b.sentence_id)).toEqual(['s0', 's2']);
    expect(r.state.autoAssign!.appliedAt).toBe(5);
  });

  it('replace overwrites everything', () => {
    const r = applyAutoAssignment(state, result, 'replace');
    expect(r.state.assignments).toEqual({ s0: 'a', s1: 'a', s2: 'b', s3: 'b' });
  });

  it('counts for the confirmation dialog', () => {
    expect(autoAssignCounts(state, sentences)).toEqual({ assigned: 1, empty: 5 });
  });

  it('a boundary marker disappears when its boundary is rearranged by hand', () => {
    const applied = applyAutoAssignment(state, result, 'fill').state;
    expect(dropTouchedBoundaries(applied, ['s5'], sentences).autoAssign!.boundaries).toHaveLength(2);
    const after = dropTouchedBoundaries(applied, ['s1'], sentences); // sentence before boundary s2
    expect(after.autoAssign!.boundaries.map((b) => b.sentence_id)).toEqual(['s0']);
  });
});

describe('undo history (requirement 21)', () => {
  it('restores only the agenda part and supports redo', () => {
    const before = { ...state, speakerNames: { SPEAKER_00: 'Alt' } };
    const after = { ...before, assignments: { s0: 'a' } };
    let h = pushEntry(EMPTY_HISTORY, { label: '1 Satz → TOP 1', before: pickUndoable(before), after: pickUndoable(after) });
    const renamed = { ...after, speakerNames: { SPEAKER_00: 'Neu' } };
    const u = undoStep(h)!;
    const undone = applyPart(renamed, u.entry.before);
    expect(undone.assignments).toEqual({ s0: 'b' });
    expect(undone.speakerNames).toEqual({ SPEAKER_00: 'Neu' }); // names are not part of the history
    h = u.history;
    const r = redoStep(h)!;
    expect(applyPart(undone, r.entry.after).assignments).toEqual({ s0: 'a' });
    expect(undoStep(EMPTY_HISTORY)).toBeNull();
  });

  it('keeps at most 100 steps and a new step clears redo', () => {
    let h = EMPTY_HISTORY;
    for (let i = 0; i < 120; i++) h = pushEntry(h, { label: String(i), before: pickUndoable(state), after: pickUndoable(state) });
    expect(h.undo).toHaveLength(100);
    h = undoStep(h)!.history;
    expect(h.redo).toHaveLength(1);
    h = pushEntry(h, { label: 'x', before: pickUndoable(state), after: pickUndoable(state) });
    expect(h.redo).toHaveLength(0);
  });
});

describe('copy text (requirement 20)', () => {
  it('TOP transcript and full transcript', () => {
    const { tops, sentences: ss, assignments, names } = copyTextsFixture;
    expect(topTranscriptText(tops[0]!, ss, assignments, names)).toBe(
      'TOP 1: Eröffnung\n\nHerr Meyer: Guten Abend. Ich eröffne.\n\nSPEAKER_01: Danke.\n',
    );
    expect(fullTranscriptText(tops, ss, assignments, names)).toBe(
      '(ohne TOP)\n\nHerr Meyer: Test.\n\n\nTOP 1: Eröffnung\n\nHerr Meyer: Guten Abend. Ich eröffne.\n\nSPEAKER_01: Danke.\n\n\nTOP 2: Haushalt\n\nHerr Meyer: Zum Haushalt.\n',
    );
  });
});
