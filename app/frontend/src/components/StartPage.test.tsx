import { act, fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ProtocolType, SettingsView } from '../types';
import { authStore } from '../lib/auth';
import StartPage from './StartPage';

const createSession = vi.fn(async (..._args: unknown[]) => ({ id: 'new' }));
const moveSession = vi.fn(async (..._args: unknown[]) => ({}));
const bau = { id: 'g-bau', name: 'Bauamt', retention_days: 7 };
const jugend = { id: 'g-jugend', name: 'Jugendamt', retention_days: 30 };
let listed: { sessions: unknown[]; groups: unknown[] } = { sessions: [], groups: [bau] };
vi.mock('../api', () => ({
  listSessions: async () => ({ ...listed, retention_days: 7 }),
  deleteSession: vi.fn(),
  createSession: (...args: unknown[]) => createSession(...args),
  createRecording: vi.fn(),
  moveSession: (...args: unknown[]) => moveSession(...args),
}));

const type = (id: string, name: string): ProtocolType => ({
  id,
  name,
  description: '',
  prompt_top: '',
  prompt_generic: '',
  builtin: id === 'standard',
  customized: false,
});
const settings = {
  group_id: 'g-bau', // settings of the chosen group (ADR-0010)
  protocol_types: [type('standard', 'Standard'), type('diktat', 'Diktat'), type('pt-1', 'Ergebnisprotokoll')],
  default_type_id: 'pt-1',
} as unknown as SettingsView;

async function setup() {
  const onOpen = vi.fn();
  await act(async () => {
    render(<StartPage backendAvailable onOpen={onOpen} settings={settings} />);
  });
  return onOpen;
}

describe('StartPage (requirement 30)', () => {
  beforeEach(() => {
    createSession.mockClear();
    moveSession.mockClear();
    localStorage.clear();
    listed = { sessions: [], groups: [bau] };
    authStore.reset();
  });

  it('without invitation: one speaker and the dictation type are suggested', async () => {
    await setup();
    expect((screen.getByRole('checkbox', { name: /Nur eine Person spricht/ }) as HTMLInputElement).checked).toBe(true);
    expect((screen.getByLabelText('Protokolltyp') as HTMLSelectElement).value).toBe('diktat');
  });

  it('with an invitation: several speakers and the default type', async () => {
    await setup();
    const pdf = new File(['%PDF'], 'einladung.pdf', { type: 'application/pdf' });
    fireEvent.change(document.querySelector('input[accept*="pdf"]')!, { target: { files: [pdf] } });
    expect((screen.getByRole('checkbox', { name: /Nur eine Person spricht/ }) as HTMLInputElement).checked).toBe(false);
    expect((screen.getByLabelText('Protokolltyp') as HTMLSelectElement).value).toBe('pt-1');
  });

  it('sends the choices with the upload', async () => {
    const onOpen = await setup();
    const audio = new File(['x'], 'diktat.webm', { type: 'audio/webm' });
    fireEvent.change(document.querySelector('input[accept*="audio"]')!, { target: { files: [audio] } });
    fireEvent.change(screen.getByLabelText('Name der sprechenden Person'), { target: { value: 'Frau Schulz' } });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Hochladen und transkribieren/ }));
    });
    expect(createSession).toHaveBeenCalledWith(audio, null, {
      title: '',
      protocolTypeId: 'diktat',
      singleSpeaker: true,
      speakerName: 'Frau Schulz',
      groupId: 'g-bau', // the only group
    });
    expect(onOpen).toHaveBeenCalledWith('new');
  });

  it('recording over plain http explains why it is not possible', async () => {
    await setup();
    fireEvent.click(screen.getByRole('tab', { name: '🎙 Live aufnehmen' }));
    expect(screen.getByRole('alert').textContent).toMatch(/https:\/\//);
    expect((screen.getByRole('button', { name: /Weiter zur Aufnahme/ }) as HTMLButtonElement).disabled).toBe(true);
  });

  // ----- groups (ADR-0010) -----

  const session = (id: string, group: { id: string; name: string }) => ({
    id,
    title: `Sitzung ${id}`,
    created_at: 1_796_000_000,
    updated_at: 1_796_000_000,
    duration_seconds: 60,
    audio_bytes: 1,
    invitation_filename: null,
    transcription: { status: 'completed' },
    active_jobs: [],
    top_count: 0,
    sentence_count: 3,
    lock: null,
    group_id: group.id,
    group_name: group.name,
  });

  it('asks for the group when the person works in several', async () => {
    listed = { sessions: [], groups: [bau, jugend] };
    await setup();
    const audio = new File(['x'], 'sitzung.mp3', { type: 'audio/mpeg' });
    fireEvent.change(document.querySelector('input[type=file]')!, { target: { files: [audio] } });
    const button = screen.getByRole('button', { name: /Hochladen und transkribieren/ }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    expect((screen.getByLabelText('Protokolltyp') as HTMLSelectElement).textContent).toBe('erst Gruppe wählen');
    fireEvent.change(screen.getByLabelText('Gruppe der neuen Sitzung'), { target: { value: 'g-jugend' } });
    expect(button.disabled).toBe(false);
    await act(async () => {
      fireEvent.click(button);
    });
    expect(createSession.mock.calls[0]?.[2]).toMatchObject({ groupId: 'g-jugend' });
  });

  it('without a group nothing can be created', async () => {
    listed = { sessions: [], groups: [] };
    await setup();
    expect(screen.getByText(/noch keiner Gruppe zugeordnet/)).toBeTruthy();
  });

  it('filters the list by group and names the retention', async () => {
    listed = { sessions: [session('a', bau), session('b', jugend)], groups: [bau, jugend] };
    await setup();
    expect(screen.getByText('werden je nach Gruppe 7–30 Tage nach der letzten Änderung gelöscht')).toBeTruthy();
    expect(screen.getByText('Sitzung a')).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Nach Gruppe filtern'), { target: { value: 'g-jugend' } });
    expect(screen.queryByText('Sitzung a')).toBeNull();
    expect(screen.getByText('Sitzung b')).toBeTruthy();
    expect(screen.getByText('werden 30 Tage nach der letzten Änderung gelöscht')).toBeTruthy();
    expect(screen.queryByLabelText('Gruppe von Sitzung b')).toBeNull(); // only administrators move
  });

  it('administrators move a session to another group', async () => {
    authStore.set({
      signed_in: true,
      remember_days: 30,
      https_ok: true,
      account: { username: 'admin', display_name: 'Admin', role: 'admin', password_change: null },
      password_change: null,
    });
    listed = { sessions: [session('a', bau)], groups: [bau, { ...jugend, member: false }] };
    await setup();
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    await act(async () => {
      fireEvent.change(screen.getByLabelText('Gruppe von Sitzung a'), { target: { value: 'g-jugend' } });
    });
    expect(moveSession).toHaveBeenCalledWith('a', 'g-jugend');
  });

  it('shows the last change in its own column, the group in one column', async () => {
    const now = Date.now() / 1000;
    listed = {
      sessions: [
        { ...session('a', bau), updated_at: now, transcription: { status: 'queued', queue_position: 2 } },
        { ...session('b', jugend), updated_at: now - 86_400 * 30 },
      ],
      groups: [bau, jugend],
    };
    await setup();
    const rows = screen.getAllByRole('listitem');
    expect(rows[0]!.textContent).toMatch(/heute, \d\d:\d\d/);
    expect(rows[1]!.textContent).toMatch(/\d\d\.\d\d\.\d{4}, \d\d:\d\d/);
    // same order of cells in every row: title, group, last change, status
    for (const row of rows) {
      const cells = [...row.children].map((c) => c.textContent ?? '');
      expect(cells[1]).toMatch(/^(Bauamt|Jugendamt)$/);
      expect(cells[2]).toMatch(/\d\d:\d\d$/);
    }
    expect(screen.getByText(/heute/).getAttribute('title')).toMatch(/gelöscht/);
  });
});
