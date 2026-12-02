import { describe, expect, it } from 'vitest';
import { EMPTY_STATE, type WorkState } from '../types';
import * as agenda from './agenda';

const state = (): WorkState => ({
  ...EMPTY_STATE,
  tops: [
    { id: 'a', number: '1', title: 'Eröffnung' },
    { id: 'b', number: '2', title: 'Haushalt 2027' },
    { id: 'c', number: '3', title: 'Verschiedenes' },
  ],
  assignments: { s1: 'a', s2: 'b', s3: 'b', s4: 'c' },
});

describe('delete and restore (requirement 6)', () => {
  it('moves the TOP into the trash and frees its sentences', () => {
    const s = agenda.deleteTop(state(), 'b', 1);
    expect(s.tops.map((t) => t.id)).toEqual(['a', 'c']);
    expect(s.assignments).toEqual({ s1: 'a', s4: 'c' });
    expect(s.trash[0]).toEqual({ top: state().tops[1], previousTopId: 'a', sentenceIds: ['s2', 's3'], deletedAt: 1 });
  });

  it('restores at the original position with all sentences', () => {
    const deleted = agenda.deleteTop(state(), 'b');
    const r = agenda.restoreTop(deleted, 'b');
    expect(r.state.tops.map((t) => t.id)).toEqual(['a', 'b', 'c']);
    expect(r.state.assignments).toEqual(state().assignments);
    expect(r.state.trash).toEqual([]);
    expect([r.restored, r.total]).toEqual([2, 2]);
  });

  it('does not take back sentences assigned elsewhere in the meantime', () => {
    let s = agenda.deleteTop(state(), 'b');
    s = agenda.assignRange(s, ['s3'], 'c');
    const r = agenda.restoreTop(s, 'b');
    expect(r.state.assignments.s2).toBe('b');
    expect(r.state.assignments.s3).toBe('c');
    expect([r.restored, r.total]).toEqual([1, 2]);
  });

  it('restores a first TOP to the top and goes to the end if the predecessor is gone', () => {
    const first = agenda.restoreTop(agenda.deleteTop(state(), 'a'), 'a');
    expect(first.state.tops[0]!.id).toBe('a');
    let s = agenda.deleteTop(state(), 'b');
    s = agenda.deleteTop(s, 'a');
    const r = agenda.restoreTop(s, 'b');
    expect(r.state.tops.map((t) => t.id)).toEqual(['c', 'b']);
  });
});

describe('move, renumber, add (requirement 7)', () => {
  it('moves and keeps numbers with the TOP', () => {
    const s = agenda.moveTop(state(), 2, 0);
    expect(s.tops.map((t) => `${t.number}:${t.id}`)).toEqual(['3:c', '1:a', '2:b']);
    expect(agenda.renumber(s).tops.map((t) => t.number)).toEqual(['1', '2', '3']);
  });

  it('adds after the selected TOP with the next free number', () => {
    const s = { ...state(), tops: [{ id: 'x', number: 'Ö 4', title: 'A' }] };
    const r = agenda.addTop(s, 'Neu', 'x');
    expect(r.state.tops.map((t) => t.number)).toEqual(['Ö 4', 'Ö 5']);
  });

  it('toggles a paragraph: assign all, click again to unassign', () => {
    let s = agenda.toggleAssignment(state(), ['s1', 's9'], 'b');
    expect([s.assignments.s1, s.assignments.s9]).toEqual(['b', 'b']);
    s = agenda.toggleAssignment(s, ['s1', 's9'], 'b');
    expect('s1' in s.assignments || 's9' in s.assignments).toBe(false);
  });
});

describe('re-read invitation (requirement 2)', () => {
  it('links equal, renamed and moved TOPs and leaves new ones unlinked', () => {
    const items = [
      { number: '1', title: 'Eröffnung' },
      { number: '2', title: 'Haushalt 2027 – 2. Lesung' },
      { number: '3', title: 'Dringlichkeitsantrag Radweg' },
      { number: '4', title: 'Verschiedenes' },
    ];
    expect(agenda.proposeMapping(state().tops, items)).toEqual(['a', 'b', null, 'c']);
  });

  it('applies: linked TOPs keep id and assignments, unlinked old ones go to the trash', () => {
    const items = [
      { number: '1', title: 'Eröffnung' },
      { number: '2', title: 'Neuer Punkt' },
    ];
    const r = agenda.applyReextract(state(), items, ['a', null]);
    expect(r.state.tops[0]).toEqual({ id: 'a', number: '1', title: 'Eröffnung' });
    expect(r.state.tops[1]!.id).not.toMatch(/^[abc]$/);
    expect(r.state.assignments).toEqual({ s1: 'a' });
    expect(r.state.trash.map((t) => t.top.id).sort()).toEqual(['b', 'c']);
    expect([r.removedTops, r.freedSentences]).toEqual([2, 3]);
    expect(r.state.invitationTops).toEqual(items);
  });
});
