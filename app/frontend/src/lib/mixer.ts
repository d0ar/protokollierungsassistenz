/**
 * Computer-Ton (requirement 32, ADR-0011): the sound of a shared tab, window or screen,
 * mixed with the microphone into the one track that is recorded.
 */

export type AudioSource = 'mic' | 'mic+computer';

const SOURCE_KEY = 'pa.recording.source';

/** The browser can share a tab/window/screen (not on phones). Whether it hands over sound shows only afterwards. */
export function computerAudioSupport(): boolean {
  return typeof navigator !== 'undefined' && typeof navigator.mediaDevices?.getDisplayMedia === 'function';
}

export function loadSource(): AudioSource {
  try {
    return localStorage.getItem(SOURCE_KEY) === 'mic+computer' ? 'mic+computer' : 'mic';
  } catch {
    return 'mic';
  }
}

export function saveSource(source: AudioSource): void {
  try {
    localStorage.setItem(SOURCE_KEY, source);
  } catch {
    // remembering is a convenience only
  }
}

/**
 * Options for getDisplayMedia. Video must be asked for (Chrome refuses audio alone); it is
 * stopped right away. The sound stays unprocessed: echo cancellation and noise suppression
 * are meant for microphones and would damage the voices of the other participants.
 */
export const DISPLAY_MEDIA_OPTIONS = {
  video: true,
  audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
  // Chrome/Edge hints, ignored elsewhere: offer system audio, hide this tab, allow switching tabs
  systemAudio: 'include',
  selfBrowserSurface: 'exclude',
  surfaceSwitching: 'include',
} as DisplayMediaStreamOptions;

export class NoComputerAudioError extends Error {
  constructor() {
    super(
      'Es wurde ohne Ton geteilt. Bitte erneut auswählen und dabei „Audio teilen“ bzw. „Systemaudio teilen“ einschalten. ' +
        'Firefox und Safari können keinen Computer-Ton weitergeben – dafür Chrome oder Edge verwenden.',
    );
    this.name = 'NoComputerAudioError';
  }
}

/**
 * Asks the browser for a tab/window/screen with sound and keeps only the sound.
 * Must run in a click handler. Throws NoComputerAudioError if no sound was shared;
 * a cancelled choice throws the browser's NotAllowedError.
 */
export async function pickComputerAudio(
  getDisplayMedia: (o: DisplayMediaStreamOptions) => Promise<MediaStream> = (o) => navigator.mediaDevices.getDisplayMedia(o),
): Promise<MediaStream> {
  const shared = await getDisplayMedia(DISPLAY_MEDIA_OPTIONS);
  shared.getVideoTracks().forEach((t) => {
    t.stop();
    shared.removeTrack(t);
  });
  if (shared.getAudioTracks().length === 0) throw new NoComputerAudioError();
  return shared;
}

/** Explains a failed choice; null when the person just cancelled the browser's dialog. */
export function computerAudioError(e: unknown): string | null {
  if (e instanceof NoComputerAudioError) return e.message;
  if (e instanceof DOMException && (e.name === 'NotAllowedError' || e.name === 'AbortError')) return null;
  return `Computer-Ton nicht verfügbar: ${e instanceof Error ? e.message : String(e)}`;
}

/**
 * Mixes microphone and computer sound into one stream for MediaRecorder. The mixed track
 * keeps running when a source goes away, so the computer sound can be chosen again during a
 * recording without starting a new part.
 */
export class AudioMixer {
  private readonly dest: MediaStreamAudioDestinationNode;
  private mic: MediaStreamAudioSourceNode | null = null;
  private computer: MediaStreamAudioSourceNode | null = null;

  constructor(private readonly ctx: AudioContext = new AudioContext()) {
    this.dest = ctx.createMediaStreamDestination();
  }

  /** The mixed stream to record. */
  get stream(): MediaStream {
    return this.dest.stream;
  }

  setMic(stream: MediaStream | null): void {
    this.mic?.disconnect();
    this.mic = stream ? this.connect(stream) : null;
  }

  setComputer(stream: MediaStream | null): void {
    this.computer?.disconnect();
    this.computer = stream ? this.connect(stream) : null;
  }

  /** Called from the start click: a context made outside a click may start suspended. */
  async resume(): Promise<void> {
    if (this.ctx.state === 'suspended') await this.ctx.resume();
  }

  close(): void {
    this.mic?.disconnect();
    this.computer?.disconnect();
    this.mic = this.computer = null;
    void this.ctx.close().catch(() => undefined);
  }

  private connect(stream: MediaStream): MediaStreamAudioSourceNode {
    const source = this.ctx.createMediaStreamSource(stream);
    source.connect(this.dest);
    return source;
  }
}
