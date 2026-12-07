import { describe, expect, it } from 'vitest';
import { EMPTY_STATE, type Sentence, type WorkState } from '../types';
import {
  applyEdits,
  applyEditOp,
  nextManualLabel,
  newSpeaker,
  restoreOriginal,
  setDeleted,
  setSpeaker,
  setText,
  splitSentence,
} from './edits';
import { applyPart, pickUndoable } from './history';

const raw: Sentence[] = [
  { id: 's0', speaker: 'SPEAKER_00', text: 'Ich eröffne die Sitzung.', start: 0, end: 2 },
  { id: 's1', speaker: 'SPEAKER_00', text: 'Gibt es Fragen? Ja, ich hätte eine.', start: 2, end: 6 },
  { id: 's2', speaker: 'SPEAKER_01', text: 'Untertitel im Auftrag des ZDF.', start: 6, end: 8 },
];
const base: WorkState = { ...EMPTY_STATE, assignments: { s0: 't1', s1: 't1', s2: 't1' } };

describe('applyEdits', () => {
  it('returns the raw sentences (same objects) without edits', () => {
    expect(applyEdits(raw, undefined)).toBe(raw);
    const st = setText(base, raw, 's0', 'Ich eröffne die heutige Sitzung.');
    const eff = applyEdits(raw, st.transcriptEdits);
    expect(eff[1]).toBe(raw[1]);
    expect(eff[0]).toMatchObject({ id: 's0', text: 'Ich eröffne die heutige Sitzung.', original: { text: raw[0]!.text } });
  });

  it('hides deleted sentences except in the edit view', () => {
    const st = setDeleted(base, raw, ['s2'], true);
    expect(applyEdits(raw, st.transcriptEdits).map((s) => s.id)).toEqual(['s0', 's1']);
    const all = applyEdits(raw, st.transcriptEdits, true);
    expect(all.map((s) => s.id)).toEqual(['s0', 's1', 's2']);
    expect(all[2]!.deleted).toBe(true);
    expect(setDeleted(st, raw, ['s2'], false).transcriptEdits).toEqual({});
  });
});

describe('speaker changes (requirement 25)', () => {
  it('moves sentences to another speaker and back without leftovers', () => {
    const st = setSpeaker(base, raw, ['s1'], 'SPEAKER_01');
    expect(applyEdits(raw, st.transcriptEdits)[1]!.speaker).toBe('SPEAKER_01');
    expect(setSpeaker(st, raw, ['s1'], 'SPEAKER_00').transcriptEdits).toEqual({});
  });

  it('creates numbered manual speakers with a name', () => {
    const r = newSpeaker(base, raw, ['s1'], '  Frau Schulz ');
    expect(r.label).toBe('MANUELL_01');
    expect(r.state.speakerNames.MANUELL_01).toBe('Frau Schulz');
    expect(applyEdits(raw, r.state.transcriptEdits)[1]!.speaker).toBe('MANUELL_01');
    expect(nextManualLabel(r.state, raw)).toBe('MANUELL_02');
  });
});

describe('text edits (requirement 29)', () => {
  it('refuses an empty text and drops a change back to the original', () => {
    expect(setText(base, raw, 's0', '   ')).toBe(base);
    const st = setText(base, raw, 's0', 'anders');
    expect(setText(st, raw, 's0', 'Ich eröffne die Sitzung.').transcriptEdits).toEqual({});
  });

  it('splits with proportional times; both parts keep speaker and TOP', () => {
    const st = splitSentence(base, raw, 's1', 'Gibt es Fragen?', 'Ja, ich hätte eine.');
    const eff = applyEdits(raw, st.transcriptEdits);
    expect(eff.map((s) => s.id)).toEqual(['s0', 's1', 's1~1', 's2']);
    const [a, b] = [eff[1]!, eff[2]!];
    expect(a.text).toBe('Gibt es Fragen?');
    expect(b.text).toBe('Ja, ich hätte eine.');
    expect(a.start).toBe(2);
    expect(a.end).toBeCloseTo(b.start);
    expect(b.end).toBe(6);
    expect(a.end).toBeCloseTo(2 + (4 * 15) / (15 + 19), 2);
    expect(b.speaker).toBe('SPEAKER_00');
    expect(st.assignments['s1~1']).toBe('t1');
    // the second part gets its own speaker
    const st2 = setSpeaker(st, raw, ['s1~1'], 'SPEAKER_01');
    expect(applyEdits(raw, st2.transcriptEdits).map((s) => s.speaker)).toEqual(['SPEAKER_00', 'SPEAKER_00', 'SPEAKER_01', 'SPEAKER_01']);
  });

  it('splits a part again with fresh ids', () => {
    let st = splitSentence(base, raw, 's1', 'Gibt es Fragen?', 'Ja, ich hätte eine.');
    st = splitSentence(st, raw, 's1~1', 'Ja,', 'ich hätte eine.');
    expect(applyEdits(raw, st.transcriptEdits).map((s) => s.id)).toEqual(['s0', 's1', 's1~1', 's1~2', 's2']);
  });

  it('restoring the original joins a split and drops the part assignments', () => {
    const st = splitSentence(base, raw, 's1', 'Gibt es Fragen?', 'Ja, ich hätte eine.');
    const back = restoreOriginal(st, ['s1~1']);
    expect(back.transcriptEdits).toEqual({});
    expect(back.assignments).toEqual(base.assignments);
    // a later split does not reuse an id whose assignment might linger
    const again = splitSentence({ ...back, assignments: { ...back.assignments, 's1~1': 'old' } }, raw, 's1', 'Gibt es', 'Fragen?');
    expect(again.transcriptEdits!.s1!.map((p) => p.id)).toEqual(['s1', 's1~2']);
  });
});

describe('undo', () => {
  it('corrections are part of the undo history', () => {
    const r = applyEditOp(base, raw, { kind: 'delete', ids: ['s2'], deleted: true }, (l) => l);
    expect(r.label).toBe('1 Satz gelöscht');
    const undone = applyPart(r.state, pickUndoable(base));
    expect(applyEdits(raw, undone.transcriptEdits)).toBe(raw);
  });
});
