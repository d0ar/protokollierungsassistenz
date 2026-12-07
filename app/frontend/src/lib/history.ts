/**
 * Undo/redo (requirement 21). Only the agenda-related part of the working state and the
 * transcript corrections (requirements 25/29) are restored; speaker names and protocol
 * metadata are not part of the history.
 */

import type { WorkState } from '../types';

export const MAX_HISTORY = 100;

const UNDOABLE = ['tops', 'trash', 'assignments', 'invitationTops', 'mode', 'autoAssign', 'transcriptEdits'] as const;
export type UndoablePart = Pick<WorkState, (typeof UNDOABLE)[number]>;

export interface HistoryEntry {
  label: string;
  before: UndoablePart;
  after: UndoablePart;
}

export function pickUndoable(state: WorkState): UndoablePart {
  const out = {} as Record<string, unknown>;
  for (const key of UNDOABLE) out[key] = state[key];
  return out as UndoablePart;
}

export function applyPart(state: WorkState, part: UndoablePart): WorkState {
  return { ...state, ...part };
}

export interface History {
  undo: HistoryEntry[];
  redo: HistoryEntry[];
}

export const EMPTY_HISTORY: History = { undo: [], redo: [] };

export function pushEntry(history: History, entry: HistoryEntry): History {
  return { undo: [...history.undo, entry].slice(-MAX_HISTORY), redo: [] };
}

export function undoStep(history: History): { history: History; entry: HistoryEntry } | null {
  const entry = history.undo[history.undo.length - 1];
  if (!entry) return null;
  return { history: { undo: history.undo.slice(0, -1), redo: [...history.redo, entry] }, entry };
}

export function redoStep(history: History): { history: History; entry: HistoryEntry } | null {
  const entry = history.redo[history.redo.length - 1];
  if (!entry) return null;
  return { history: { undo: [...history.undo, entry], redo: history.redo.slice(0, -1) }, entry };
}
