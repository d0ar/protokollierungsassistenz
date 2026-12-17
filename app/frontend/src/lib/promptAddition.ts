/**
 * Prompt addition per TOP (requirement 41): extra hints for the LLM that apply to one
 * TOP only. The current text lives in the working state (`promptAdditions`), the text a
 * version was generated with in the summary (`prompt_addition`).
 */

import type { WorkState } from '../types';

/** same limit as the backend (MAX_PROMPT_ADDITION) */
export const MAX_PROMPT_ADDITION = 2000;

/** blank means "no addition" */
export function normalizeAddition(text: string | null | undefined): string {
  return (text ?? '').trim();
}

export function additionFor(state: WorkState, topId: string): string {
  return normalizeAddition(state.promptAdditions?.[topId]);
}

/** Set (or with a blank text: remove) the addition of a TOP. */
export function setAddition(state: WorkState, topId: string, text: string): WorkState {
  const next = { ...(state.promptAdditions ?? {}) };
  if (text.trim()) next[topId] = text;
  else delete next[topId];
  return { ...state, promptAdditions: next };
}

export const PRESETS = {
  shorter: {
    label: 'Kürzer',
    text: 'Fasse diesen TOP deutlich kürzer zusammen (etwa halb so lang) und beschränke dich auf Ergebnisse, Beschlüsse und Aufträge.',
  },
  longer: {
    label: 'Ausführlicher',
    text: 'Fasse diesen TOP ausführlicher zusammen und gib die wesentlichen Argumente der Wortmeldungen wieder.',
  },
} as const;

export type PresetKey = keyof typeof PRESETS;

const OPPOSITE: Record<PresetKey, PresetKey> = { shorter: 'longer', longer: 'shorter' };

/**
 * Insert a preset sentence: appended on a new line; nothing happens if it is already
 * there; the opposite preset is replaced instead of contradicting it.
 */
export function applyPreset(text: string, key: PresetKey): string {
  const sentence = PRESETS[key].text;
  if (text.includes(sentence)) return text;
  const opposite = PRESETS[OPPOSITE[key]].text;
  if (text.includes(opposite)) return text.replace(opposite, sentence);
  const base = text.replace(/\s+$/, '');
  return base ? `${base}\n${sentence}` : sentence;
}
