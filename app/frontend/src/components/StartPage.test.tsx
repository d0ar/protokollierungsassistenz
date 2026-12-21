import { act, fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ProtocolType, SettingsView } from '../types';
import { authStore } from '../lib/auth';
import StartPage from './StartPage';

const { UploadCancelled } = vi.hoisted(() => ({ UploadCancelled: class extends Error {} }));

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
  UploadCancelled,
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

  const onePerson = () => screen.getByRole('checkbox', { name: /Nur eine Person spricht/ }) as HTMLInputElement;
  const chooseType = (id: string) => fireEvent.change(screen.getByLabelText('Protokolltyp'), { target: { value: id } });

  it('"one person speaks" follows the protocol type: only the dictation type presets it', async () => {
    await setup();
    chooseType('standard');
    expect(onePerson().checked).toBe(false);
    chooseType('diktat');
    expect(onePerson().checked).toBe(true);
    const pdf = new File(['%PDF'], 'einladung.pdf', { type: 'application/pdf' });
    fireEvent.change(document.querySelector('input[accept*="pdf"]')!, { target: { files: [pdf] } });
    expect(onePerson().checked).toBe(true); // dictation chosen by hand, with an invitation too
  });

  it('a hand-set "one person speaks" stays when the type changes', async () => {
    await setup();
    fireEvent.click(onePerson()); // off with the dictation type
    chooseType('standard');
    chooseType('diktat');
    expect(onePerson().checked).toBe(false);
    fireEvent.click(onePerson()); // on with another type
    chooseType('pt-1');
    expect(onePerson().checked).toBe(true);
  });

  it('upload without invitation as "Standard" keeps the speaker recognition', async () => {
    await setup();
    chooseType('standard');
    const audio = new File(['x'], 'sitzung.mp3', { type: 'audio/mpeg' });
    fireEvent.change(document.querySelector('input[accept*="audio"]')!, { target: { files: [audio] } });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Hochladen und transkribieren/ }));
    });
    expect(createSession.mock.calls[0]?.[2]).toMatchObject({ protocolTypeId: 'standard', singleSpeaker: false });
  });

  it('sends the choices with the upload', async () => {
    const onOpen = await setup();
    const audio = new File(['x'], 'diktat.webm', { type: 'audio/webm' });
    fireEvent.change(document.querySelector('input[accept*="audio"]')!, { target: { files: [audio] } });
    fireEvent.change(screen.getByLabelText('Name der sprechenden Person'), { target: { value: 'Frau Schulz' } });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Hochladen und transkribieren/ }));
    });
    expect(createSession).toHaveBeenCalledWith(
      audio,
      null,
      {
        title: '',
        protocolTypeId: 'diktat',
        singleSpeaker: true,
        speakerName: 'Frau Schulz',
        groupId: 'g-bau', // the only group
      },
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );
    expect(onOpen).toHaveBeenCalledWith('new');
  });

  it('recording over plain http explains why it is not possible', async () => {
    await setup();
    fireEvent.click(screen.getByRole('tab', { name: 'Live aufnehmen' }));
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

  // ----- requirement 39: upload progress -----

  type Upload = { onProgress: (p: { loaded: number; total: number }) => void; signal: AbortSignal };
  const startUpload = async () => {
    let upload: Upload | null = null;
    let finish: (v: { id: string }) => void = () => undefined;
    let fail: (e: unknown) => void = () => undefined;
    createSession.mockImplementationOnce(async (...args: unknown[]) => {
      upload = args[3] as Upload;
      upload.signal.addEventListener('abort', () => fail(new UploadCancelled()));
      return new Promise((resolve, reject) => {
        finish = resolve;
        fail = reject;
      });
    });
    const onOpen = await setup();
    const audio = new File(['x'.repeat(1000)], 'sitzung.mp3', { type: 'audio/mpeg' });
    fireEvent.change(document.querySelector('input[accept*="audio"]')!, { target: { files: [audio] } });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Hochladen und transkribieren/ }));
    });
    return { upload: () => upload!, finish: (v: { id: string }) => finish(v), fail: (e: unknown) => fail(e), onOpen };
  };

  it('shows the progress, then the saving on the server', async () => {
    const { upload, finish, onOpen } = await startUpload();
    act(() => upload().onProgress({ loaded: 420, total: 1000 }));
    expect(screen.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('42');
    expect(screen.getByText(/42 % · 0,0 von 0,0 MB/)).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Wird hochgeladen …' })).toBeTruthy();
    act(() => upload().onProgress({ loaded: 1000, total: 1000 }));
    expect(screen.queryByRole('progressbar')).toBeNull();
    expect(screen.getByText('Wird auf dem Server gespeichert …')).toBeTruthy();
    await act(async () => finish({ id: 'neu' }));
    expect(onOpen).toHaveBeenCalledWith('neu');
  });

  it('asks before leaving the page while uploading', async () => {
    await startUpload();
    const event = new Event('beforeunload', { cancelable: true });
    window.dispatchEvent(event);
    expect(event.defaultPrevented).toBe(true);
  });

  it('cancels and keeps the chosen file', async () => {
    const { upload } = await startUpload();
    act(() => upload().onProgress({ loaded: 100, total: 1000 }));
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Abbrechen' }));
    });
    expect(upload().signal.aborted).toBe(true);
    expect(screen.queryByRole('progressbar')).toBeNull();
    expect(screen.getByText('sitzung.mp3')).toBeTruthy();
    expect(screen.queryByText(/abgebrochen/)).toBeNull(); // cancelling needs no error
    expect((screen.getByRole('button', { name: /Hochladen und transkribieren/ }) as HTMLButtonElement).disabled).toBe(false);
  });

  it('explains a lost connection', async () => {
    const { fail } = await startUpload();
    await act(async () => fail(new Error('Upload abgebrochen – Verbindung unterbrochen. Bitte erneut versuchen.')));
    expect(screen.getByText(/Verbindung unterbrochen/)).toBeTruthy();
    expect(screen.getByText('sitzung.mp3')).toBeTruthy();
  });
});
