import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Session } from '../types';
import RecordingView from './RecordingView';

vi.mock('../api', () => ({
  appendRecordingChunk: vi.fn(async () => ({})),
  newRecordingPart: vi.fn(async () => ({ part: 0 })),
  finishRecording: vi.fn(),
}));

// ----- fake browser media -----
class FakeTrack {
  onended: (() => void) | null = null;
  stop = vi.fn();
  constructor(readonly kind: 'audio' | 'video') {}
  getSettings = () => ({ deviceId: 'mic-1' });
  /** the person ends the sharing in the browser */
  end() {
    this.onended?.();
  }
}

class FakeStream {
  constructor(private tracks: FakeTrack[]) {}
  getAudioTracks = () => this.tracks.filter((t) => t.kind === 'audio');
  getVideoTracks = () => this.tracks.filter((t) => t.kind === 'video');
  getTracks = () => [...this.tracks];
  removeTrack = (t: FakeTrack) => (this.tracks = this.tracks.filter((x) => x !== t));
}

const mixed = new FakeStream([new FakeTrack('audio')]);
const sources: { stream: FakeStream; disconnect: ReturnType<typeof vi.fn> }[] = [];
class FakeAudioContext {
  state = 'running';
  createAnalyser = () => ({ fftSize: 0, getFloatTimeDomainData: () => undefined });
  createMediaStreamDestination = () => ({ stream: mixed });
  createMediaStreamSource = (stream: FakeStream) => {
    const node = { stream, connect: vi.fn(), disconnect: vi.fn() };
    sources.push(node);
    return node;
  };
  resume = async () => undefined;
  close = async () => undefined;
}

const recorders: FakeRecorder[] = [];
class FakeRecorder {
  static isTypeSupported = () => true;
  state = 'inactive';
  ondataavailable: ((e: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  constructor(readonly stream: FakeStream) {
    recorders.push(this);
  }
  start() {
    this.state = 'recording';
  }
  stop() {
    this.state = 'inactive';
    this.onstop?.();
  }
}

let micStream: FakeStream;
let shared: FakeStream;
let computerTrack: FakeTrack;
const getDisplayMedia = vi.fn(async () => shared);

beforeEach(() => {
  localStorage.clear();
  recorders.length = 0;
  sources.length = 0;
  micStream = new FakeStream([new FakeTrack('audio')]);
  computerTrack = new FakeTrack('audio');
  shared = new FakeStream([new FakeTrack('video'), computerTrack]);
  getDisplayMedia.mockClear();
  Object.defineProperty(window, 'isSecureContext', { value: true, configurable: true });
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: {
      getUserMedia: async () => micStream,
      enumerateDevices: async () => [{ kind: 'audioinput', deviceId: 'mic-1', label: 'Headset' }],
      getDisplayMedia,
    },
  });
  vi.stubGlobal('MediaRecorder', FakeRecorder);
  vi.stubGlobal('AudioContext', FakeAudioContext);
  vi.stubGlobal('requestAnimationFrame', () => 0);
  vi.stubGlobal('cancelAnimationFrame', () => undefined);
});

afterEach(() => vi.unstubAllGlobals());

const session = (singleSpeaker = false) =>
  ({
    id: 's1',
    title: 'Konferenz',
    has_invitation: false,
    options: { protocol_type_id: null, single_speaker: singleSpeaker, speaker_name: null, dictation: true },
    recording: { state: 'recording', started_at: 0, last_chunk_at: null, parts: [] },
  }) as unknown as Session;

async function setup(s = session()) {
  await act(async () => {
    render(<RecordingView session={s} readOnly={false} onSession={vi.fn()} onDiscard={vi.fn()} />);
  });
}

const startButton = () => screen.getByRole('button', { name: /Start/ }) as HTMLButtonElement;

describe('RecordingView: Computer-Ton (requirement 32)', () => {
  it('records the microphone directly by default', async () => {
    await setup();
    expect((screen.getByRole('radio', { name: 'Nur Mikrofon' }) as HTMLInputElement).checked).toBe(true);
    expect(screen.queryByTestId('computer-audio')).toBeNull();
    await act(async () => fireEvent.click(startButton()));
    expect(recorders[0]!.stream).toBe(micStream);
  });

  it('needs the computer sound chosen before starting, then records the mix', async () => {
    await setup();
    fireEvent.click(screen.getByRole('radio', { name: 'Mikrofon + Computer-Ton' }));
    expect(localStorage.getItem('pa.recording.source')).toBe('mic+computer');
    expect(startButton().disabled).toBe(true);
    expect(screen.getByText(/Kopfhörer verwenden/)).toBeTruthy();

    await act(async () => fireEvent.click(screen.getByRole('button', { name: /Computer-Ton auswählen/ })));
    expect(getDisplayMedia).toHaveBeenCalledTimes(1);
    expect(shared.getVideoTracks()).toEqual([]); // the picture is dropped at once
    expect(screen.getByRole('meter', { name: 'Pegel Computer-Ton' })).toBeTruthy();
    expect(startButton().disabled).toBe(false);

    await act(async () => fireEvent.click(startButton()));
    expect(recorders[0]!.stream).toBe(mixed);
    const mixedInputs = sources.filter((s) => s.stream === micStream || s.stream === shared).map((s) => s.stream);
    expect(mixedInputs).toContain(micStream);
    expect(mixedInputs).toContain(shared);
  });

  it('keeps recording with the microphone when the sharing ends and lets it be chosen again', async () => {
    localStorage.setItem('pa.recording.source', 'mic+computer');
    await setup();
    await act(async () => fireEvent.click(screen.getByRole('button', { name: /Computer-Ton auswählen/ })));
    await act(async () => fireEvent.click(startButton()));

    act(() => computerTrack.end());
    expect(recorders[0]!.state).toBe('recording');
    expect(screen.getByRole('alert').textContent).toMatch(/nur noch das Mikrofon/);

    const again = new FakeTrack('audio');
    shared = new FakeStream([new FakeTrack('video'), again]);
    await act(async () => fireEvent.click(screen.getByRole('button', { name: /Computer-Ton wieder auswählen/ })));
    expect(screen.queryByRole('alert')).toBeNull();
    expect(recorders).toHaveLength(1); // same recording, no new part
    expect(sources.some((s) => s.stream === shared)).toBe(true);
  });

  it('explains a share without sound', async () => {
    localStorage.setItem('pa.recording.source', 'mic+computer');
    shared = new FakeStream([new FakeTrack('video')]);
    await setup();
    await act(async () => fireEvent.click(screen.getByRole('button', { name: /Computer-Ton auswählen/ })));
    expect(screen.getByRole('status').textContent).toMatch(/„Audio teilen“/);
    expect(startButton().disabled).toBe(true);
  });

  it('warns that a single-speaker session will not tell the voices apart', async () => {
    localStorage.setItem('pa.recording.source', 'mic+computer');
    await setup(session(true));
    expect(screen.getByText(/Nur eine Person spricht/)).toBeTruthy();
  });

  it('offers no choice where the browser cannot share (phones)', async () => {
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: async () => micStream, enumerateDevices: async () => [] },
    });
    localStorage.setItem('pa.recording.source', 'mic+computer');
    await setup();
    expect(screen.queryByRole('radio')).toBeNull();
    expect(startButton().disabled).toBe(false);
  });
});
