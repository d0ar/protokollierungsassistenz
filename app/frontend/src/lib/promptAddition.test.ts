import { describe, expect, it } from 'vitest';
import { EMPTY_STATE } from '../types';
import { PRESETS, additionFor, applyPreset, setAddition } from './promptAddition';

/** Requirement 41: prompt addition per TOP. */
describe('prompt addition', () => {
  it('stores the raw text per TOP and removes blank ones', () => {
    let state = setAddition(EMPTY_STATE, 't1', 'Nur Beschlüsse. ');
    expect(state.promptAdditions).toEqual({ t1: 'Nur Beschlüsse. ' });
    expect(additionFor(state, 't1')).toBe('Nur Beschlüsse.');
    expect(additionFor(state, 't2')).toBe('');
    state = setAddition(state, 't1', '  \n');
    expect(state.promptAdditions).toEqual({});
  });

  it('appends a preset on a new line, once', () => {
    const once = applyPreset('Nenne Zahlen.', 'shorter');
    expect(once).toBe(`Nenne Zahlen.\n${PRESETS.shorter.text}`);
    expect(applyPreset(once, 'shorter')).toBe(once);
    expect(applyPreset('', 'longer')).toBe(PRESETS.longer.text);
  });

  it('replaces the opposite preset instead of contradicting it', () => {
    const text = `Nenne Zahlen.\n${PRESETS.longer.text}`;
    expect(applyPreset(text, 'shorter')).toBe(`Nenne Zahlen.\n${PRESETS.shorter.text}`);
  });
});
