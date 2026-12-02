/**
 * Pure operations on the agenda (Tagesordnung) of the working state:
 * add/rename/move/renumber TOPs, delete into the trash and restore (requirement 6/7),
 * and re-reading a (changed) invitation with a mapping old -> new (requirement 2).
 */

import type { AgendaItem, Top, TrashItem, WorkState } from '../types';

export function newId(prefix = 't'): string {
  const rnd =
    typeof crypto !== 'undefined' && 'randomUUID' in crypto
      ? crypto.randomUUID().replace(/-/g, '').slice(0, 12)
      : Math.random().toString(36).slice(2, 14);
  return `${prefix}-${rnd}`;
}

export function addTop(state: WorkState, title = 'Neuer TOP', afterId?: string): { state: WorkState; top: Top } {
  const top: Top = { id: newId(), number: '', title };
  const tops = [...state.tops];
  const at = afterId ? tops.findIndex((t) => t.id === afterId) + 1 : tops.length;
  tops.splice(at > 0 ? at : tops.length, 0, top);
  top.number = suggestNumber(tops, tops.indexOf(top));
  return { state: { ...state, tops }, top };
}

/** Next free number after the previous TOP ("4" -> "5", "Ö 4" -> "Ö 5", otherwise position). */
function suggestNumber(tops: Top[], index: number): string {
  const prev = tops[index - 1]?.number ?? '';
  const m = prev.match(/^(.*?)(\d+)$/);
  if (m) {
    const candidate = `${m[1]}${Number(m[2]) + 1}`;
    if (!tops.some((t) => t.number === candidate)) return candidate;
  }
  return String(index + 1);
}

export function updateTop(state: WorkState, id: string, patch: Partial<Omit<Top, 'id'>>): WorkState {
  return { ...state, tops: state.tops.map((t) => (t.id === id ? { ...t, ...patch } : t)) };
}

export function moveTop(state: WorkState, from: number, to: number): WorkState {
  if (from === to || from < 0 || from >= state.tops.length) return state;
  const tops = [...state.tops];
  const [top] = tops.splice(from, 1);
  tops.splice(Math.max(0, Math.min(to, tops.length)), 0, top!);
  return { ...state, tops };
}

export function renumber(state: WorkState): WorkState {
  return { ...state, tops: state.tops.map((t, i) => ({ ...t, number: String(i + 1) })) };
}

/** Delete a TOP into the trash; its sentences become unassigned. */
export function deleteTop(state: WorkState, id: string, now = Date.now()): WorkState {
  const index = state.tops.findIndex((t) => t.id === id);
  if (index < 0) return state;
  const top = state.tops[index]!;
  const assignments: Record<string, string> = {};
  const sentenceIds: string[] = [];
  for (const [sid, tid] of Object.entries(state.assignments)) {
    if (tid === id) sentenceIds.push(sid);
    else assignments[sid] = tid;
  }
  const item: TrashItem = { top, previousTopId: state.tops[index - 1]?.id ?? null, sentenceIds, deletedAt: now };
  return {
    ...state,
    tops: state.tops.filter((t) => t.id !== id),
    assignments,
    trash: [item, ...state.trash],
  };
}

/**
 * Restore a TOP from the trash: back after its former predecessor (first position if
 * it was first, the end if the predecessor is gone); only sentences that are still
 * unassigned get their assignment back.
 */
export function restoreTop(
  state: WorkState,
  topId: string,
): { state: WorkState; restored: number; total: number } {
  const item = state.trash.find((t) => t.top.id === topId);
  if (!item) return { state, restored: 0, total: 0 };
  const tops = [...state.tops];
  let at: number;
  if (item.previousTopId === null) at = 0;
  else {
    const prev = tops.findIndex((t) => t.id === item.previousTopId);
    at = prev >= 0 ? prev + 1 : tops.length;
  }
  tops.splice(at, 0, item.top);
  const assignments = { ...state.assignments };
  let restored = 0;
  for (const sid of item.sentenceIds) {
    if (!(sid in assignments)) {
      assignments[sid] = item.top.id;
      restored += 1;
    }
  }
  return {
    state: { ...state, tops, assignments, trash: state.trash.filter((t) => t !== item) },
    restored,
    total: item.sentenceIds.length,
  };
}

/** Assign (or, if all already belong to topId, unassign) the given sentences. */
export function toggleAssignment(state: WorkState, sentenceIds: string[], topId: string): WorkState {
  const assignments = { ...state.assignments };
  const allSelected = sentenceIds.length > 0 && sentenceIds.every((sid) => assignments[sid] === topId);
  for (const sid of sentenceIds) {
    if (allSelected) delete assignments[sid];
    else assignments[sid] = topId;
  }
  return { ...state, assignments };
}

export function assignRange(state: WorkState, sentenceIds: string[], topId: string): WorkState {
  const assignments = { ...state.assignments };
  for (const sid of sentenceIds) assignments[sid] = topId;
  return { ...state, assignments };
}

// ----- Re-reading the invitation (requirement 2) -----

export function normalizeTitle(title: string): string {
  return title
    .toLocaleLowerCase('de')
    .replace(/[–—-]/g, ' ')
    .replace(/[^\p{L}\p{N} ]/gu, '')
    .replace(/\s+/g, ' ')
    .trim();
}

function bigrams(s: string): Map<string, number> {
  const m = new Map<string, number>();
  for (let i = 0; i < s.length - 1; i++) {
    const g = s.slice(i, i + 2);
    m.set(g, (m.get(g) ?? 0) + 1);
  }
  return m;
}

/** Dice coefficient on character bigrams of the normalized titles (0..1). */
export function titleSimilarity(a: string, b: string): number {
  const x = normalizeTitle(a);
  const y = normalizeTitle(b);
  if (x === y) return 1;
  if (x.length < 2 || y.length < 2) return 0;
  const bx = bigrams(x);
  const by = bigrams(y);
  let overlap = 0;
  for (const [g, n] of bx) overlap += Math.min(n, by.get(g) ?? 0);
  return (2 * overlap) / (x.length - 1 + (y.length - 1));
}

/**
 * Proposal for the re-read dialog: for each new agenda item the old TOP whose
 * assignments it takes over, or null for "new". Each old TOP is used at most once.
 * Equal titles win; then the same number with a similar title (renamed TOP);
 * then a very similar title anywhere (moved TOP).
 */
export function proposeMapping(oldTops: Top[], items: AgendaItem[]): (string | null)[] {
  const mapping: (string | null)[] = items.map(() => null);
  const used = new Set<string>();
  const link = (pred: (old: Top, item: AgendaItem) => boolean) => {
    items.forEach((item, i) => {
      if (mapping[i] !== null) return;
      const old = oldTops.find((t) => !used.has(t.id) && pred(t, item));
      if (old) {
        mapping[i] = old.id;
        used.add(old.id);
      }
    });
  };
  link((o, n) => normalizeTitle(o.title) === normalizeTitle(n.title));
  link((o, n) => o.number.trim() === n.number.trim() && titleSimilarity(o.title, n.title) >= 0.5);
  link((o, n) => titleSimilarity(o.title, n.title) >= 0.8);
  return mapping;
}

/**
 * Apply a re-read agenda. Linked TOPs keep their id (and thus assignments and
 * summaries) but take the new number and title; unlinked old TOPs go to the trash
 * (their sentences become free) so the change can be undone there.
 */
export function applyReextract(
  state: WorkState,
  items: AgendaItem[],
  mapping: (string | null)[],
  now = Date.now(),
): { state: WorkState; freedSentences: number; removedTops: number } {
  const linked = new Set(mapping.filter((m): m is string => m !== null));
  let next: WorkState = state;
  let freedSentences = 0;
  let removedTops = 0;
  for (const old of state.tops) {
    if (linked.has(old.id)) continue;
    freedSentences += Object.values(next.assignments).filter((t) => t === old.id).length;
    next = deleteTop(next, old.id, now);
    removedTops += 1;
  }
  const tops: Top[] = items.map((item, i) => ({
    id: mapping[i] ?? newId(),
    number: item.number,
    title: item.title,
  }));
  return { state: { ...next, tops, invitationTops: items }, freedSentences, removedTops };
}
