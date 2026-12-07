/**
 * Corrections of the transcript (requirements 25 and 29, ADR-0008).
 *
 * transcript.json stays the untouched result of the transcription. The working state
 * carries an overlay: per original sentence id the list of its parts. An entry exists
 * only for changed sentences; a single part with the original text, speaker and not
 * deleted is no change and is removed again (normalize).
 *
 * The first part keeps the original id (so TOP assignments survive), further parts of a
 * split get `<id>~<n>`. Split parts carry estimated times; everything else uses the
 * times of the original sentence.
 */

import type { Sentence, SentencePart, WorkState } from '../types';

export type TranscriptEdits = Record<string, SentencePart[]>;

export const MANUAL_PREFIX = 'MANUELL_';

export function originalId(id: string): string {
  const i = id.indexOf('~');
  return i < 0 ? id : id.slice(0, i);
}

/**
 * The sentences as they are after the corrections. Unchanged sentences are the raw
 * objects (stable identity for memoized rows); deleted ones only with keepDeleted.
 */
export function applyEdits(raw: Sentence[], edits: TranscriptEdits | undefined, keepDeleted = false): Sentence[] {
  if (!edits || Object.keys(edits).length === 0) return raw;
  const out: Sentence[] = [];
  for (const s of raw) {
    const parts = edits[s.id];
    if (!parts) {
      out.push(s);
      continue;
    }
    for (const p of parts) {
      if (p.deleted && !keepDeleted) continue;
      out.push({
        id: p.id,
        speaker: p.speaker ?? s.speaker,
        text: p.text,
        start: p.start ?? s.start,
        end: p.end ?? s.end,
        original: { text: s.text, speaker: s.speaker },
        ...(p.deleted ? { deleted: true } : {}),
      });
    }
  }
  return out;
}

function partsOf(s: Sentence, edits: TranscriptEdits): SentencePart[] {
  return edits[s.id] ?? [{ id: s.id, text: s.text }];
}

function normalize(s: Sentence, parts: SentencePart[]): SentencePart[] | null {
  const clean = parts.map((p) => {
    const q: SentencePart = { id: p.id, text: p.text };
    if (p.speaker !== undefined && p.speaker !== s.speaker) q.speaker = p.speaker;
    if (p.deleted) q.deleted = true;
    if (p.start !== undefined) q.start = p.start;
    if (p.end !== undefined) q.end = p.end;
    return q;
  });
  const only = clean[0];
  if (clean.length === 1 && only && only.id === s.id && only.text === s.text && only.speaker === undefined && !only.deleted) {
    return null;
  }
  return clean;
}

/** Apply `change` to the parts with the given (effective) ids, grouped by original sentence. */
function changeParts(
  state: WorkState,
  raw: Sentence[],
  ids: string[],
  change: (part: SentencePart) => SentencePart,
): WorkState {
  const wanted = new Set(ids);
  const origs = new Set(ids.map(originalId));
  const edits: TranscriptEdits = { ...(state.transcriptEdits ?? {}) };
  let changed = false;
  for (const s of raw) {
    if (!origs.has(s.id)) continue;
    const before = partsOf(s, edits);
    const after = normalize(
      s,
      before.map((p) => (wanted.has(p.id) ? change(p) : p)),
    );
    if (JSON.stringify(after) === JSON.stringify(edits[s.id] ?? null)) continue;
    changed = true;
    if (after) edits[s.id] = after;
    else delete edits[s.id];
  }
  return changed ? { ...state, transcriptEdits: edits } : state;
}

export function setSpeaker(state: WorkState, raw: Sentence[], ids: string[], speaker: string): WorkState {
  return changeParts(state, raw, ids, (p) => ({ ...p, speaker }));
}

/** Next free label for a speaker added by hand: MANUELL_01, MANUELL_02 … */
export function nextManualLabel(state: WorkState, raw: Sentence[]): string {
  let max = 0;
  const seen = (label: string | undefined) => {
    const m = label?.match(/^MANUELL_(\d+)$/);
    if (m) max = Math.max(max, Number(m[1]));
  };
  Object.keys(state.speakerNames).forEach(seen);
  raw.forEach((s) => seen(s.speaker));
  for (const parts of Object.values(state.transcriptEdits ?? {})) parts.forEach((p) => seen(p.speaker));
  return `${MANUAL_PREFIX}${String(max + 1).padStart(2, '0')}`;
}

/** Give the sentences a new speaker with this name (requirement 25). */
export function newSpeaker(state: WorkState, raw: Sentence[], ids: string[], name: string): { state: WorkState; label: string } {
  const label = nextManualLabel(state, raw);
  const named = { ...state, speakerNames: { ...state.speakerNames, [label]: name.trim() } };
  return { state: setSpeaker(named, raw, ids, label), label };
}

/** New text of one sentence; an empty text is refused (use delete instead). */
export function setText(state: WorkState, raw: Sentence[], id: string, text: string): WorkState {
  const t = text.trim().replace(/\s+/g, ' ');
  if (!t) return state;
  return changeParts(state, raw, [id], (p) => ({ ...p, text: t }));
}

export function setDeleted(state: WorkState, raw: Sentence[], ids: string[], deleted: boolean): WorkState {
  return changeParts(state, raw, ids, (p) => ({ ...p, deleted }));
}

/**
 * Split one sentence into `before` and `after`. Both parts keep speaker and TOP; the
 * times are split in proportion to the text length (no word timestamps are stored).
 */
export function splitSentence(state: WorkState, raw: Sentence[], id: string, before: string, after: string): WorkState {
  const a = before.trim().replace(/\s+/g, ' ');
  const b = after.trim().replace(/\s+/g, ' ');
  if (!a || !b) return state;
  const orig = raw.find((s) => s.id === originalId(id));
  if (!orig) return state;
  const edits = state.transcriptEdits ?? {};
  const parts = partsOf(orig, edits);
  const index = parts.findIndex((p) => p.id === id);
  const part = parts[index];
  if (!part) return state;
  const start = part.start ?? orig.start;
  const end = part.end ?? orig.end;
  const cut = Math.round((start + ((end - start) * a.length) / (a.length + b.length)) * 1000) / 1000;
  let n = 0;
  for (const p of parts) n = Math.max(n, Number(p.id.split('~')[1] ?? 0));
  // ids never reused within this sentence, so no stale assignment can attach to a new part
  for (const key of Object.keys(state.assignments)) if (originalId(key) === orig.id) n = Math.max(n, Number(key.split('~')[1] ?? 0));
  const newId = `${orig.id}~${n + 1}`;
  const first: SentencePart = { ...part, text: a, start, end: cut };
  const second: SentencePart = { ...part, id: newId, text: b, start: cut, end };
  const next = [...parts.slice(0, index), first, second, ...parts.slice(index + 1)];
  const normalized = normalize(orig, next)!;
  const assignments = { ...state.assignments };
  const top = assignments[id];
  if (top) assignments[newId] = top;
  else delete assignments[newId];
  return { ...state, transcriptEdits: { ...edits, [orig.id]: normalized }, assignments };
}

/** Back to the transcription for the whole original sentences of these ids (joins splits). */
export function restoreOriginal(state: WorkState, ids: string[]): WorkState {
  const origs = new Set(ids.map(originalId));
  const edits = { ...(state.transcriptEdits ?? {}) };
  let changed = false;
  for (const o of origs) {
    if (edits[o]) {
      delete edits[o];
      changed = true;
    }
  }
  if (!changed) return state;
  const assignments = { ...state.assignments };
  for (const key of Object.keys(assignments)) if (key.includes('~') && origs.has(originalId(key))) delete assignments[key];
  return { ...state, transcriptEdits: edits, assignments };
}

// ----- operations as sent by the transcript panel -----

export type EditOp =
  | { kind: 'speaker'; ids: string[]; speaker: string }
  | { kind: 'newSpeaker'; ids: string[]; name: string }
  | { kind: 'text'; id: string; text: string }
  | { kind: 'split'; id: string; before: string; after: string }
  | { kind: 'delete'; ids: string[]; deleted: boolean }
  | { kind: 'restore'; ids: string[] };

/** The change and its label for the undo history. */
export function applyEditOp(
  state: WorkState,
  raw: Sentence[],
  op: EditOp,
  speakerName: (label: string) => string,
): { state: WorkState; label: string } {
  const n = (ids: string[]) => (ids.length === 1 ? '1 Satz' : `${ids.length} Sätze`);
  switch (op.kind) {
    case 'speaker':
      return { state: setSpeaker(state, raw, op.ids, op.speaker), label: `${n(op.ids)} → ${speakerName(op.speaker)}` };
    case 'newSpeaker': {
      const r = newSpeaker(state, raw, op.ids, op.name);
      return { state: r.state, label: `Neuer Sprecher ${op.name.trim()}` };
    }
    case 'text':
      return { state: setText(state, raw, op.id, op.text), label: 'Text geändert' };
    case 'split':
      return { state: splitSentence(state, raw, op.id, op.before, op.after), label: 'Satz geteilt' };
    case 'delete':
      return {
        state: setDeleted(state, raw, op.ids, op.deleted),
        label: op.deleted ? `${n(op.ids)} gelöscht` : `${n(op.ids)} wiederhergestellt`,
      };
    case 'restore':
      return { state: restoreOriginal(state, op.ids), label: `Original wiederhergestellt (${n(op.ids)})` };
  }
}
