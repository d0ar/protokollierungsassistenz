import { describe, expect, it } from 'vitest';
import { megabytes, remainingText } from './upload';

describe('upload texts (requirement 39)', () => {
  const state = (loaded: number, total: number, seconds: number) => ({ loaded, total, startedAt: 0, at: seconds * 1000 });

  it('names the remaining time only once the speed is known', () => {
    expect(remainingText(state(10e6, 100e6, 1))).toBe('');
    expect(remainingText(state(50e6, 100e6, 60))).toBe('noch etwa 1 Minute');
    expect(remainingText(state(10e6, 100e6, 60))).toBe('noch etwa 9 Minuten');
    expect(remainingText(state(80e6, 100e6, 100))).toBe('noch etwa 30 Sekunden');
    expect(remainingText(state(99e6, 100e6, 100))).toBe('noch wenige Sekunden');
    expect(remainingText(state(100e6, 100e6, 100))).toBe('');
  });

  it('writes megabytes the German way', () => {
    expect(megabytes(180_400_000, 430e6)).toBe('180');
    expect(megabytes(4_240_000, 8e6)).toBe('4,2');
  });
});
