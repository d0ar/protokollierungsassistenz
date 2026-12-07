import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '../api';
import { ChunkUploader, pickMime, type UploadState } from './recorder';

const blob = (s: string) => new Blob([s]);

describe('pickMime', () => {
  it('prefers WebM/Opus and falls back to MP4 (Safari)', () => {
    expect(pickMime(() => true)).toBe('audio/webm;codecs=opus');
    expect(pickMime((m) => m === 'audio/mp4')).toBe('audio/mp4');
    expect(pickMime(() => false)).toBe('');
  });
});

describe('ChunkUploader', () => {
  it('sends in order and retries after network errors', async () => {
    const sent: string[] = [];
    let fail = 2;
    const states: UploadState[] = [];
    const up = new ChunkUploader(
      async (part, seq) => {
        if (seq === 1 && fail-- > 0) throw new ApiError(0, 'Backend nicht erreichbar');
        sent.push(`${part}:${seq}`);
      },
      (s) => states.push(s),
      async () => undefined,
    );
    up.push(0, 0, blob('a'));
    up.push(0, 1, blob('b'));
    up.push(0, 2, blob('c'));
    expect(await up.drained()).toBe(true);
    expect(sent).toEqual(['0:0', '0:1', '0:2']);
    expect(states.some((s) => s.offline)).toBe(true);
    expect(states[states.length - 1]).toEqual({ pending: 0, offline: false, error: null });
  });

  it('skips chunks the server already stored', async () => {
    const sent: number[] = [];
    const send = vi.fn(async (_part: number, seq: number) => {
      if (seq === 0) throw new ApiError(409, 'Teil der Aufnahme fehlt', { message: 'x', expected: 2 });
      sent.push(seq);
    });
    const up = new ChunkUploader(send, () => undefined, async () => undefined);
    up.push(0, 0, blob('a'));
    up.push(0, 1, blob('b'));
    up.push(0, 2, blob('c'));
    expect(await up.drained()).toBe(true);
    expect(sent).toEqual([2]);
  });

  it('stops for good when the recording is closed or the lock is lost', async () => {
    const onState = vi.fn();
    const up = new ChunkUploader(
      async () => {
        throw new ApiError(423, 'Die Sitzung wird gerade an einem anderen Gerät bearbeitet');
      },
      onState,
      async () => undefined,
    );
    up.push(0, 0, blob('a'));
    expect(await up.drained()).toBe(false);
    expect(onState).toHaveBeenLastCalledWith({ pending: 0, offline: false, error: 'Die Sitzung wird gerade an einem anderen Gerät bearbeitet' });
    up.push(0, 1, blob('b'));
    expect(onState).toHaveBeenCalledTimes(2); // ignored after the error
  });
});
