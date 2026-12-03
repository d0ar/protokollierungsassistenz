/**
 * Applying an automatic assignment (requirement 17) to the working state.
 */

import type { AutoAssignment, Sentence, WorkState } from '../types';

export type AutoMode = 'fill' | 'replace';

/**
 * fill:    only sentences without a TOP get one (the automatic run never overwrites manual work)
 * replace: all assignments are replaced by the result
 * Assignments and boundaries of TOPs that no longer exist are ignored.
 */
export function applyAutoAssignment(
  state: WorkState,
  result: AutoAssignment,
  mode: AutoMode,
  now = Date.now(),
): { state: WorkState; assigned: number } {
  const existing = new Set(state.tops.map((t) => t.id));
  const assignments = mode === 'replace' ? {} : { ...state.assignments };
  let assigned = 0;
  for (const [sid, topId] of Object.entries(result.assignments)) {
    if (!existing.has(topId)) continue;
    if (mode === 'fill' && sid in assignments) continue;
    assignments[sid] = topId;
    assigned += 1;
  }
  const boundaries = result.boundaries.filter((b) => b.top_id !== null && existing.has(b.top_id));
  return {
    state: {
      ...state,
      assignments,
      autoAssign: { jobId: result.job_id, appliedAt: now, mode, assigned, boundaries },
    },
    assigned,
  };
}

/** Number of sentences a "fill" / "replace" run would touch (for the confirmation dialog). */
export function autoAssignCounts(state: WorkState, sentences: Sentence[]): { assigned: number; empty: number } {
  const existing = new Set(state.tops.map((t) => t.id));
  const assigned = sentences.filter((s) => existing.has(state.assignments[s.id] ?? '')).length;
  return { assigned, empty: sentences.length - assigned };
}

/**
 * Remove the marker of every boundary that was rearranged by hand: the boundary
 * sentence itself or the sentence directly before it changed.
 */
export function dropTouchedBoundaries(state: WorkState, changedIds: string[], sentences: Sentence[]): WorkState {
  const auto = state.autoAssign;
  if (!auto || auto.boundaries.length === 0 || changedIds.length === 0) return state;
  const changed = new Set(changedIds);
  const index = new Map(sentences.map((s, i) => [s.id, i]));
  const keep = auto.boundaries.filter((b) => {
    const i = index.get(b.sentence_id);
    if (i === undefined) return false;
    const before = i > 0 ? sentences[i - 1]!.id : null;
    return !changed.has(b.sentence_id) && !(before && changed.has(before));
  });
  if (keep.length === auto.boundaries.length) return state;
  return { ...state, autoAssign: { ...auto, boundaries: keep } };
}
