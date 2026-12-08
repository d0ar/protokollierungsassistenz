import { act, fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { SettingsView } from '../types';
import SettingsDrawer from './SettingsDrawer';

const view = (groupId: string, terms: string[]): SettingsView =>
  ({
    group_id: groupId,
    settings: { prompt_top: '', prompt_generic: '', highlight_terms: terms },
    defaults: { prompt_top: '', prompt_generic: '', highlight_terms: [] },
    customized: { prompt_top: false, prompt_generic: false, highlight_terms: false },
    prompt_hashes: { top: 'a', generic: 'b' },
    protocol_types: [
      { id: 'standard', name: 'Standard', description: '', prompt_top: 'p', prompt_generic: 'g', builtin: true, customized: false },
    ],
    default_type_id: 'standard',
    type_prompt_hashes: { standard: { top: 'a', generic: 'b' } },
    llm_model: 'qwen',
  }) as unknown as SettingsView;

const getSettings = vi.fn(async (groupId: string) => view(groupId, groupId === 'g-bau' ? ['Bebauungsplan'] : ['Kindeswohl']));
const listProfiles = vi.fn(async (groupId: string) => ({
  profiles: [{ id: 'p1', name: groupId === 'g-bau' ? 'Bauamtsleiter' : 'Jugendamtsleiterin', sample_count: 2, created_at: 1, updated_at: 1, last_used_at: null }],
}));
vi.mock('../api', () => ({
  listGroups: async () => ({
    groups: [
      { id: 'g-bau', name: 'Bauamt', retention_days: 7 },
      { id: 'g-jugend', name: 'Jugendamt', retention_days: 30 },
    ],
  }),
  getSettings: (g: string) => getSettings(g),
  putSettings: vi.fn(),
  listProfiles: (g: string) => listProfiles(g),
  renameProfile: vi.fn(),
  deleteProfile: vi.fn(),
  mergeProfiles: vi.fn(),
  createProtocolType: vi.fn(),
  updateProtocolType: vi.fn(),
  deleteProtocolType: vi.fn(),
  resetProtocolType: vi.fn(),
  setDefaultProtocolType: vi.fn(),
}));

describe('SettingsDrawer (ADR-0010)', () => {
  beforeEach(() => vi.clearAllMocks());

  it('shows the settings and profiles of one group at a time', async () => {
    await act(async () => {
      render(<SettingsDrawer open onClose={() => undefined} initialGroup="g-jugend" onChanged={() => undefined} />);
    });
    const terms = screen.getByLabelText('Hervorhebungsbegriffe') as HTMLTextAreaElement;
    expect(terms.value).toBe('Kindeswohl');
    expect(screen.getByText('Jugendamtsleiterin')).toBeTruthy();
    expect(screen.getByText(/alle Mitglieder der Gruppe „Jugendamt“/)).toBeTruthy();

    await act(async () => {
      fireEvent.change(screen.getByLabelText('Gruppe der Einstellungen'), { target: { value: 'g-bau' } });
    });
    expect((screen.getByLabelText('Hervorhebungsbegriffe') as HTMLTextAreaElement).value).toBe('Bebauungsplan');
    expect(screen.getByText('Bauamtsleiter')).toBeTruthy();
    expect(listProfiles).toHaveBeenLastCalledWith('g-bau');
    expect(getSettings).toHaveBeenLastCalledWith('g-bau');
  });
});
