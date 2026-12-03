import { describe, expect, it } from 'vitest';
import type { Job } from '../types';
import { longerText, newerJob } from './jobs';

const job = (over: Partial<Job>): Job => ({
  id: 'j', session_id: 's', kind: 'transcribe', params: {}, status: 'running', progress: 5, message: '',
  error: null, result: null, created_at: 0, started_at: 0, finished_at: null, attempts: 1, queue_position: null,
  ...over,
});

describe('newerJob', () => {
  it('prefers the snapshot that is further along', () => {
    const stale = job({ progress: 5 });
    const polled = job({ status: 'completed', progress: 100 });
    expect(newerJob(stale, polled)).toBe(polled);
    expect(newerJob(polled, stale)).toBe(polled);
    expect(newerJob(job({ progress: 45 }), job({ progress: 15 }))!.progress).toBe(45);
    expect(newerJob(undefined, stale)).toBe(stale);
  });

  it('a restarted job (more attempts) wins even with less progress', () => {
    const old = job({ status: 'running', progress: 85, attempts: 1 });
    const restarted = job({ status: 'running', progress: 5, attempts: 2 });
    expect(newerJob(old, restarted)).toBe(restarted);
  });

  it('longerText', () => {
    expect(longerText('Die Sitz', 'Die Sitzung')).toBe('Die Sitzung');
    expect(longerText(undefined, '')).toBe('');
  });
});
