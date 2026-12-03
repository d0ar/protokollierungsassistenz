import type { Job } from '../types';

const STAGE: Record<Job['status'], number> = { queued: 0, running: 1, completed: 2, failed: 2, cancelled: 2 };

/**
 * The more recent of two snapshots of the same job. Job snapshots arrive both via
 * Server-Sent Events and via polling (fallback when the event stream is held back
 * on the way); whichever is further along wins.
 */
export function newerJob(a: Job | null | undefined, b: Job | null | undefined): Job | null {
  if (!a) return b ?? null;
  if (!b) return a;
  if (a.attempts !== b.attempts) return a.attempts > b.attempts ? a : b;
  if (STAGE[a.status] !== STAGE[b.status]) return STAGE[a.status] > STAGE[b.status] ? a : b;
  return b.progress > a.progress ? b : a;
}

/** Longer of two versions of a streamed text (SSE deltas vs. polled snapshot). */
export function longerText(a: string | undefined, b: string | undefined): string {
  const x = a ?? '';
  const y = b ?? '';
  return y.length > x.length ? y : x;
}
