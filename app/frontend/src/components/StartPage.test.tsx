import { act, fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ProtocolType, SettingsView } from '../types';
import { authStore } from '../lib/auth';
import { FolderImportNote } from './ProcessingView';
import StartPage from './StartPage';

const { UploadCancelled } = vi.hoisted(() => ({ UploadCancelled: class extends Error {} }));

const createSession = vi.fn(async (..._args: unknown[]) => ({ id: 'new' }));
const createSessionFromFolder = vi.fn(async (..._args: unknown[]) => ({ id: 'ordner' }));
const moveSession = vi.fn(async (..._args: unknown[]) => ({}));
const bau = { id: 'g-bau', name: 'Bauamt', retention_days: 7 };
const jugend = { id: 'g-jugend', name: 'Jugendamt', retention_days: 30 };
let listed: { sessions: unknown[]; groups: unknown[] } = { sessions: [], groups: [bau] };
vi.mock('../api', () => ({
  listSessions: async () => ({ ...listed, retention_days: 7 }),
  deleteSession: vi.fn(),
  createSession: (...args: unknown[]) => createSession(...args),
  createSessionFromFolder: (...args: unknown[]) => createSessionFromFolder(...args),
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

// ----- requirement 46: session folder of the recording software -----

describe('StartPage with a session folder (requirement 46)', () => {
  beforeEach(() => {
    createSession.mockClear();
    createSessionFromFolder.mockClear();
    localStorage.clear();
    listed = { sessions: [], groups: [bau] };
    authStore.reset();
  });

  const ROOT = 'Ausschuss 20261214';
  /** a minute file as the recording software names it, with its path in the folder */
  const minute = (hhmm: string, channel = 'C001') => {
    const path = `${ROOT}/2026_12_14/${hhmm.slice(0, 2)}/${channel}/0815_01_0815_2026_12_14_${hhmm}_d.wma`;
    const file = new File(['x'.repeat(10)], path.split('/').pop()!, { type: 'audio/x-ms-wma' });
    Object.defineProperty(file, 'webkitRelativePath', { value: path });
    return file;
  };
  const other = (name: string) => {
    const file = new File(['x'], name);
    Object.defineProperty(file, 'webkitRelativePath', { value: `${ROOT}/${name}` });
    return file;
  };
  // a test minute at 17:26, then 18:00–18:02 on two channels, plus files that are not sent
  const folderFiles = () => [
    minute('1726'),
    minute('1800'),
    minute('1800', 'C002'),
    minute('1801'),
    minute('1801', 'C002'),
    minute('1802'),
    other('Meeting.dat'),
    other('0815_2026_12_14_1800_d.lev'),
  ];
  const pick = (files: File[]) => fireEvent.change(screen.getByLabelText('Sitzungsordner', { selector: 'input' }), { target: { files } });
  const blockBox = (label: RegExp) => screen.getByRole('checkbox', { name: label }) as HTMLInputElement;
  const uploadButton = () => screen.getByRole('button', { name: /Hochladen und transkribieren/ }) as HTMLButtonElement;

  it('shows the blocks: a single minute is left out, the title is the folder name', async () => {
    await setup();
    pick(folderFiles());
    expect(screen.getByText(`Sitzungsordner „${ROOT}“`)).toBeTruthy();
    expect(blockBox(/14\.12\.2026 17:26, 1 Min/).checked).toBe(false);
    expect(blockBox(/14\.12\.2026 18:00–18:03, 3 Min/).checked).toBe(true);
    expect(screen.getByText('3 von 4 Minuten gewählt')).toBeTruthy();
    expect(screen.getByText(/2 Kanäle; sie werden zu einer Spur zusammengemischt/)).toBeTruthy();
    expect((screen.getByLabelText('Titel') as HTMLInputElement).value).toBe(ROOT);
  });

  it('uploads only the minute files of the chosen blocks, in time order', async () => {
    const onOpen = await setup();
    pick(folderFiles());
    fireEvent.change(screen.getByLabelText('Titel'), { target: { value: 'Ausschusssitzung' } });
    await act(async () => {
      fireEvent.click(uploadButton());
    });
    expect(createSession).not.toHaveBeenCalled();
    const [name, files, invitation, options, upload] = createSessionFromFolder.mock.calls[0]!;
    expect(name).toBe(ROOT);
    expect((files as { path: string }[]).map((f) => f.path.split('_').slice(-2).join('_'))).toEqual([
      '1800_d.wma',
      '1800_d.wma',
      '1801_d.wma',
      '1801_d.wma',
      '1802_d.wma',
    ]);
    expect((files as { path: string }[])[1]!.path).toContain('/C002/');
    expect(invitation).toBeNull();
    expect(options).toMatchObject({ title: 'Ausschusssitzung', groupId: 'g-bau' });
    expect(upload).toMatchObject({ signal: expect.any(AbortSignal) });
    expect(onOpen).toHaveBeenCalledWith('ordner');
  });

  it('without invitation the default type with speaker recognition is suggested, not the dictation', async () => {
    await setup();
    expect((screen.getByLabelText('Protokolltyp') as HTMLSelectElement).value).toBe('diktat');
    pick(folderFiles());
    expect((screen.getByLabelText('Protokolltyp') as HTMLSelectElement).value).toBe('pt-1');
    expect((screen.getByRole('checkbox', { name: /Nur eine Person spricht/ }) as HTMLInputElement).checked).toBe(false);
    await act(async () => {
      fireEvent.click(uploadButton());
    });
    expect(createSessionFromFolder.mock.calls[0]?.[3]).toMatchObject({ protocolTypeId: 'pt-1', singleSpeaker: false });
  });

  it('a block can be added or left out; without any block nothing is uploaded', async () => {
    await setup();
    pick(folderFiles());
    fireEvent.click(blockBox(/17:26/));
    expect(screen.getByText('4 von 4 Minuten gewählt')).toBeTruthy();
    fireEvent.click(blockBox(/17:26/));
    fireEvent.click(blockBox(/18:00/));
    expect(uploadButton().disabled).toBe(true);
    expect(screen.getByText('Bitte mindestens einen Abschnitt wählen.')).toBeTruthy();
  });

  it('a dropped folder is read with all its subfolders', async () => {
    await setup();
    const fileEntry = (f: File) => ({
      isFile: true,
      isDirectory: false,
      name: f.name,
      fullPath: `/${(f as File & { webkitRelativePath: string }).webkitRelativePath}`,
      file: (ok: (f: File) => void) => ok(f),
    });
    const files = folderFiles();
    let read = false;
    const dir = {
      isFile: false,
      isDirectory: true,
      name: ROOT,
      fullPath: `/${ROOT}`,
      createReader: () => ({
        readEntries: (ok: (e: unknown[]) => void) => {
          ok(read ? [] : files.map(fileEntry));
          read = true;
        },
      }),
    };
    const zone = screen.getByText('Aufnahme auswählen oder hierher ziehen');
    await act(async () => {
      fireEvent.drop(zone, { dataTransfer: { files: [], items: [{ webkitGetAsEntry: () => dir }] } });
    });
    expect(screen.getByText(`Sitzungsordner „${ROOT}“`)).toBeTruthy();
    expect(blockBox(/18:00–18:03, 3 Min/).checked).toBe(true);
  });

  it('a folder without minute files is refused', async () => {
    await setup();
    pick([other('Meeting.dat'), other('notizen.txt')]);
    expect(screen.getByText(/keine Minuten-Dateien der Aufnahmesoftware/)).toBeTruthy();
    expect(uploadButton().disabled).toBe(true);
  });

  it('a single file replaces the folder and its title', async () => {
    await setup();
    pick(folderFiles());
    const audio = new File(['x'], 'sitzung.wma', { type: 'audio/x-ms-wma' });
    fireEvent.change(document.querySelector('input[accept*="audio"]')!, { target: { files: [audio] } });
    expect(screen.queryByRole('group', { name: 'Sitzungsordner' })).toBeNull();
    await act(async () => {
      fireEvent.click(uploadButton());
    });
    expect(createSession.mock.calls[0]?.[2]).toMatchObject({ title: '' });
  });

  it('the list names sessions from a folder and the minutes replaced by silence', async () => {
    listed = {
      sessions: [
        {
          id: 'a',
          title: 'Sitzung a',
          created_at: 1_796_000_000,
          updated_at: 1_796_000_000,
          duration_seconds: 180,
          audio_bytes: 1,
          invitation_filename: null,
          transcription: { status: 'completed' },
          active_jobs: [],
          top_count: 0,
          sentence_count: 3,
          lock: null,
          group_id: 'g-bau',
          folder_import: {
            folder: ROOT,
            minutes: 3,
            blocks: [{ start: '2026-12-14T18:00', minutes: 3 }],
            channels: 1,
            silent_minutes: ['2026-12-14T18:01'],
          },
        },
      ],
      groups: [bau],
    };
    await setup();
    expect(screen.getByText(/aus Sitzungsordner/)).toBeTruthy();
    expect(screen.getByText(/1 Min\. unlesbar/).getAttribute('title')).toContain('14.12. 18:01');
  });

  it('the processing view says where the audio came from and which minutes are silent', () => {
    const s = {
      folder_import: {
        folder: ROOT,
        minutes: 177,
        blocks: [{ start: '2026-12-14T18:00', minutes: 177 }],
        channels: 2,
        silent_minutes: ['2026-12-14T18:41', '2026-12-14T18:42'],
      },
    };
    render(<FolderImportNote session={s as never} />);
    expect(screen.getByText(/177 Minuten in 1 Abschnitt, 2 Kanäle zusammengemischt/)).toBeTruthy();
    expect(screen.getByRole('alert').textContent).toMatch(/2 Minuten waren nicht lesbar .* 14\.12\. 18:41, 14\.12\. 18:42/);
  });
});
