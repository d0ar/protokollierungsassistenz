import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AudioMixer, computerAudioError, loadSource, NoComputerAudioError, pickComputerAudio, saveSource } from './mixer';

const track = (kind: 'audio' | 'video') => ({ kind, stop: vi.fn() }) as unknown as MediaStreamTrack;

function stream(...tracks: MediaStreamTrack[]) {
  const list = [...tracks];
  return {
    getAudioTracks: () => list.filter((t) => t.kind === 'audio'),
    getVideoTracks: () => list.filter((t) => t.kind === 'video'),
    getTracks: () => [...list],
    removeTrack: (t: MediaStreamTrack) => list.splice(list.indexOf(t), 1),
  } as unknown as MediaStream;
}

describe('pickComputerAudio (requirement 32)', () => {
  it('asks for video and sound and keeps only the sound', async () => {
    const video = track('video');
    const audio = track('audio');
    const getDisplayMedia = vi.fn(async () => stream(video, audio));
    const s = await pickComputerAudio(getDisplayMedia);
    expect(getDisplayMedia).toHaveBeenCalledWith(expect.objectContaining({ video: true, audio: expect.objectContaining({ echoCancellation: false }) }));
    expect(video.stop).toHaveBeenCalled();
    expect(s.getTracks()).toEqual([audio]);
  });

  it('explains a share without sound and stops the picture', async () => {
    const video = track('video');
    await expect(pickComputerAudio(async () => stream(video))).rejects.toBeInstanceOf(NoComputerAudioError);
    expect(video.stop).toHaveBeenCalled();
  });

  it('stays quiet when the choice was cancelled', () => {
    expect(computerAudioError(new DOMException('cancel', 'NotAllowedError'))).toBeNull();
    expect(computerAudioError(new NoComputerAudioError())).toMatch(/Audio teilen/);
    expect(computerAudioError(new Error('kaputt'))).toBe('Computer-Ton nicht verfügbar: kaputt');
  });
});

describe('source choice', () => {
  beforeEach(() => localStorage.clear());

  it('defaults to the microphone and is remembered', () => {
    expect(loadSource()).toBe('mic');
    saveSource('mic+computer');
    expect(loadSource()).toBe('mic+computer');
  });
});

describe('AudioMixer', () => {
  function fakeContext() {
    const dest = { stream: stream(track('audio')) };
    const sources: { stream: MediaStream; connect: ReturnType<typeof vi.fn>; disconnect: ReturnType<typeof vi.fn> }[] = [];
    const ctx = {
      state: 'suspended',
      resume: vi.fn(async () => undefined),
      close: vi.fn(async () => undefined),
      createMediaStreamDestination: () => dest,
      createMediaStreamSource: (s: MediaStream) => {
        const node = { stream: s, connect: vi.fn(), disconnect: vi.fn() };
        sources.push(node);
        return node;
      },
    };
    return { ctx, dest, sources };
  }

  it('connects microphone and computer sound to one stream and swaps the computer sound', async () => {
    const { ctx, dest, sources } = fakeContext();
    const m = new AudioMixer(ctx as unknown as AudioContext);
    const mic = stream(track('audio'));
    const first = stream(track('audio'));
    const second = stream(track('audio'));
    m.setMic(mic);
    m.setComputer(first);
    expect(m.stream).toBe(dest.stream);
    expect(sources.map((s) => s.stream)).toEqual([mic, first]);
    sources.forEach((s) => expect(s.connect).toHaveBeenCalledWith(dest));

    m.setComputer(null); // sharing ended
    expect(sources[1]!.disconnect).toHaveBeenCalled();
    m.setComputer(second); // chosen again during the recording
    expect(sources[2]!.stream).toBe(second);
    expect(sources[0]!.disconnect).not.toHaveBeenCalled();

    await m.resume();
    expect(ctx.resume).toHaveBeenCalled();
    m.close();
    expect(ctx.close).toHaveBeenCalled();
    expect(sources[0]!.disconnect).toHaveBeenCalled();
  });
});
