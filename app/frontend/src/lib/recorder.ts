/**
 * Live recording in the browser (requirement 30): format choice and the upload of the
 * recording in chunks while it is being made.
 */

import { ApiError } from '../api';

/** Formats in order of preference; Safari only records MP4/AAC. */
const MIME_CANDIDATES = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4', 'audio/webm'];

export function pickMime(isSupported: (mime: string) => boolean = (m) => MediaRecorder.isTypeSupported(m)): string {
  return MIME_CANDIDATES.find((m) => isSupported(m)) ?? '';
}

/** Recording needs a secure context (https:// or localhost) and MediaRecorder. */
export function recordingSupport(): 'ok' | 'insecure' | 'unsupported' {
  if (!window.isSecureContext) return 'insecure';
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') return 'unsupported';
  return 'ok';
}

/** Recording seconds per chunk sent to the server. */
export const CHUNK_SECONDS = 5;

export interface UploadState {
  /** chunks recorded but not yet stored on the server */
  pending: number;
  /** the last send failed for network reasons; retried */
  offline: boolean;
  /** sending stopped (recording closed, lock lost …) */
  error: string | null;
}

interface Chunk {
  part: number;
  seq: number;
  blob: Blob;
}

type Send = (part: number, seq: number, blob: Blob) => Promise<unknown>;

/**
 * Sends chunks one after the other, in order. Network errors are retried with a growing
 * pause (the chunks wait in memory); a chunk the server already has is skipped.
 */
export class ChunkUploader {
  private queue: Chunk[] = [];
  private running = false;
  private state: UploadState = { pending: 0, offline: false, error: null };
  private waiters: (() => void)[] = [];

  constructor(
    private readonly send: Send,
    private readonly onState: (s: UploadState) => void,
    private readonly sleep: (ms: number) => Promise<void> = (ms) => new Promise((r) => window.setTimeout(r, ms)),
  ) {}

  push(part: number, seq: number, blob: Blob): void {
    if (this.state.error) return;
    this.queue.push({ part, seq, blob });
    this.update({});
    void this.pump();
  }

  /** Resolves when everything is sent (true) or sending stopped with an error (false). */
  drained(): Promise<boolean> {
    if (this.queue.length === 0 || this.state.error) return Promise.resolve(!this.state.error);
    return new Promise((resolve) => this.waiters.push(() => resolve(!this.state.error)));
  }

  private update(patch: Partial<UploadState>): void {
    this.state = { ...this.state, ...patch, pending: this.queue.length };
    this.onState(this.state);
    if (this.queue.length === 0 || this.state.error) {
      const waiters = this.waiters;
      this.waiters = [];
      waiters.forEach((w) => w());
    }
  }

  private async pump(): Promise<void> {
    if (this.running) return;
    this.running = true;
    let backoff = 1000;
    while (this.queue.length > 0 && !this.state.error) {
      const chunk = this.queue[0]!;
      try {
        await this.send(chunk.part, chunk.seq, chunk.blob);
        this.queue.shift();
        backoff = 1000;
        this.update({ offline: false });
      } catch (e) {
        const expected = e instanceof ApiError ? (e.detail as { expected?: number } | undefined)?.expected : undefined;
        if (e instanceof ApiError && e.status === 409 && typeof expected === 'number' && expected > chunk.seq) {
          // the server already has these (the answer got lost): skip them
          while (this.queue[0] && this.queue[0].part === chunk.part && this.queue[0].seq < expected) this.queue.shift();
          this.update({});
        } else if (e instanceof ApiError && e.status !== 0 && e.status < 500) {
          this.queue = [];
          this.update({ error: e.message });
        } else {
          this.update({ offline: true });
          await this.sleep(backoff);
          backoff = Math.min(backoff * 2, 15000);
        }
      }
    }
    this.running = false;
  }
}
