import { act, render } from '@testing-library/react';
import { createRef } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import AudioPlayer, { type AudioPlayerHandle } from './AudioPlayer';

/**
 * Requirement 10: "Ausschnitt anhören" must play every time, also for the same
 * speaker after pressing stop, and stop by itself at the end of the sample.
 */
describe('AudioPlayer.playSegment', () => {
  let play: ReturnType<typeof vi.fn>;
  let pause: ReturnType<typeof vi.fn>;
  let time = 0;
  let frames: FrameRequestCallback[] = [];

  beforeEach(() => {
    time = 0;
    frames = [];
    play = vi.fn(() => Promise.resolve());
    pause = vi.fn(function (this: HTMLMediaElement) {
      this.dispatchEvent(new Event('pause'));
    });
    vi.spyOn(window.HTMLMediaElement.prototype, 'play').mockImplementation(play as never);
    vi.spyOn(window.HTMLMediaElement.prototype, 'pause').mockImplementation(pause as never);
    vi.spyOn(window.HTMLMediaElement.prototype, 'load').mockImplementation(() => undefined);
    Object.defineProperty(window.HTMLMediaElement.prototype, 'readyState', { configurable: true, get: () => 4 });
    Object.defineProperty(window.HTMLMediaElement.prototype, 'currentTime', {
      configurable: true,
      get: () => time,
      set: (v: number) => {
        time = v;
      },
    });
    vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => {
      frames.push(cb);
      return frames.length;
    });
    vi.stubGlobal('cancelAnimationFrame', () => undefined);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  const runFrame = () => {
    const pending = frames;
    frames = [];
    pending.forEach((cb) => cb(0));
  };

  it('plays the same segment again after stop', async () => {
    const ref = createRef<AudioPlayerHandle>();
    const onEnd = vi.fn();
    render(<AudioPlayer ref={ref} src="/a.mp3" onSegmentEnd={onEnd} />);

    await act(async () => ref.current!.playSegment(10, 18));
    expect(play).toHaveBeenCalledTimes(1);
    expect(time).toBe(10);

    await act(async () => ref.current!.stop());
    expect(onEnd).toHaveBeenCalledTimes(1);

    time = 42; // user moved on meanwhile
    await act(async () => ref.current!.playSegment(10, 18));
    expect(play).toHaveBeenCalledTimes(2);
    expect(time).toBe(10);
  });

  it('stops automatically at the end of the segment', async () => {
    const ref = createRef<AudioPlayerHandle>();
    const onEnd = vi.fn();
    render(<AudioPlayer ref={ref} src="/a.mp3" onSegmentEnd={onEnd} />);
    await act(async () => ref.current!.playSegment(10, 18));
    time = 12;
    act(runFrame);
    expect(pause).not.toHaveBeenCalled();
    time = 18.05;
    act(runFrame);
    expect(pause).toHaveBeenCalledTimes(1);
    expect(onEnd).toHaveBeenCalledTimes(1);
  });

  it('switching speakers replaces the segment without reporting its end', async () => {
    const ref = createRef<AudioPlayerHandle>();
    const onEnd = vi.fn();
    render(<AudioPlayer ref={ref} src="/a.mp3" onSegmentEnd={onEnd} />);
    await act(async () => ref.current!.playSegment(10, 18));
    await act(async () => ref.current!.playSegment(100, 108));
    expect(time).toBe(100);
    expect(onEnd).not.toHaveBeenCalled();
    expect(play).toHaveBeenCalledTimes(2);
  });
});

describe('AudioPlayer controls', () => {
  it('names the skip buttons and shows the speed in German', () => {
    const { getByRole } = render(<AudioPlayer src="/a.mp3" />);
    expect(getByRole('button', { name: '10 Sekunden zurück' })).toBeTruthy();
    expect(getByRole('button', { name: '10 Sekunden vor' })).toBeTruthy();
    const speed = getByRole('button', { name: '1×' });
    act(() => speed.click());
    expect(speed.textContent).toBe('1,25×');
  });
});
