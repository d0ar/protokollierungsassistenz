import { describe, expect, it } from 'vitest';
import { inputFingerprint, summaryInput } from '../lib/fingerprint';
import { EMPTY_STATE, type SettingsView, type Summary, type WorkState } from '../types';
import { topSummaryInfo } from './useSummaries';

const top = { id: 't', number: '1', title: 'Eröffnung' };
const sentences = [{ id: 's0', speaker: 'SPEAKER_00', text: 'Guten Abend.', start: 0, end: 1 }];
const state: WorkState = { ...EMPTY_STATE, tops: [top], assignments: { s0: 't' }, protocolTypeId: 'standard' };
const fp = inputFingerprint(summaryInput('top', top, sentences, {}));
const settings = {
  default_type_id: 'standard',
  type_prompt_hashes: { standard: { top: 'h-std', generic: 'g' }, kurz: { top: 'h-kurz', generic: 'g' } },
} as unknown as SettingsView;
const summary = (over: Partial<Summary>): Summary =>
  ({ status: 'done', text: 'Text', mode: 'top', prompt_hash: 'h-std', input_fingerprint: fp, protocol_type_id: 'standard', ...over }) as Summary;

describe('summary status with protocol types (requirement 24)', () => {
  it('done when type, prompt and input match', () => {
    expect(topSummaryInfo(top, summary({}), state, sentences, settings).status).toBe('done');
  });

  it('stale with typeChanged when the session switched the type', () => {
    const info = topSummaryInfo(top, summary({}), { ...state, protocolTypeId: 'kurz' }, sentences, settings);
    expect(info.status).toBe('stale');
    expect(info.typeChanged).toBe(true);
    expect(info.promptChanged).toBe(false);
  });

  it('stale with promptChanged when the prompt text of the same type changed', () => {
    const info = topSummaryInfo(top, summary({ prompt_hash: 'old' }), state, sentences, settings);
    expect([info.status, info.promptChanged, info.typeChanged]).toEqual(['stale', true, false]);
  });
});
