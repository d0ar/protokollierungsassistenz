import { forwardRef, useCallback, useEffect, useImperativeHandle, useRef, useState } from 'react';
import { formatTime } from '../lib/transcript';

export interface AudioPlayerHandle {
  /** Jump to time and start playing (until paused). */
  playFrom: (time: number) => void;
  /** Play [start, end] and stop automatically; every call restarts, even for the same segment. */
  playSegment: (start: number, end: number) => void;
  stop: () => void;
}

interface AudioPlayerProps {
  src: string;
  onTimeUpdate?: (time: number) => void;
  /** Fires when a segment started with playSegment ends or is interrupted. */
  onSegmentEnd?: () => void;
  compact?: boolean;
}

const RATES = [0.75, 1, 1.25, 1.5, 2] as const;

/**
 * Audio player controlled imperatively (requirement 10). The old player reacted to a
 * changed `currentTime` prop, so asking for the same position twice (e.g. the same
 * speaker sample after pressing stop) did nothing. Here every call acts.
 */
const AudioPlayer = forwardRef<AudioPlayerHandle, AudioPlayerProps>(function AudioPlayer(
  { src, onTimeUpdate, onSegmentEnd, compact = false },
  ref,
) {
  const audio = useRef<HTMLAudioElement>(null);
  const stopAt = useRef<number | null>(null);
  const raf = useRef<number | null>(null);
  // every start() bumps the generation; late play() promises of older calls are ignored
  const generation = useRef(0);
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [rate, setRate] = useState(1);
  const onSegmentEndRef = useRef(onSegmentEnd);
  useEffect(() => {
    onSegmentEndRef.current = onSegmentEnd;
  });

  const endSegment = useCallback(() => {
    if (stopAt.current === null) return;
    stopAt.current = null;
    if (raf.current !== null) cancelAnimationFrame(raf.current);
    raf.current = null;
    onSegmentEndRef.current?.();
  }, []);

  // precise stop: check every frame while a segment plays (timeupdate is only ~4 Hz)
  const watch = useCallback(() => {
    const tick = () => {
      const el = audio.current;
      if (!el || stopAt.current === null) return;
      if (el.currentTime >= stopAt.current) {
        el.pause();
        endSegment();
        return;
      }
      raf.current = requestAnimationFrame(tick);
    };
    tick();
  }, [endSegment]);

  const start = useCallback(
    (from: number, until: number | null) => {
      const el = audio.current;
      if (!el) return;
      // replace a running segment silently: the caller already knows what plays next
      stopAt.current = null;
      if (raf.current !== null) cancelAnimationFrame(raf.current);
      raf.current = null;
      const gen = ++generation.current;
      const go = () => {
        if (gen !== generation.current) return;
        el.currentTime = from;
        stopAt.current = until;
        el.play()
          .then(() => {
            if (gen === generation.current && stopAt.current !== null) watch();
          })
          .catch(() => {
            // blocked or interrupted; only relevant if no newer call took over
            if (gen === generation.current) endSegment();
          });
      };
      if (el.readyState >= 1) go();
      else {
        el.addEventListener('loadedmetadata', go, { once: true });
        el.load();
      }
    },
    [endSegment, watch],
  );

  useImperativeHandle(
    ref,
    () => ({
      playFrom: (t) => start(t, null),
      playSegment: (s, e) => start(s, e),
      stop: () => {
        audio.current?.pause();
        endSegment();
      },
    }),
    [start, endSegment],
  );

  useEffect(() => () => {
    if (raf.current !== null) cancelAnimationFrame(raf.current);
  }, []);

  const toggle = () => {
    const el = audio.current;
    if (!el) return;
    if (el.paused) void el.play().catch(() => undefined);
    else {
      el.pause();
      endSegment();
    }
  };

  const skip = (delta: number) => {
    const el = audio.current;
    if (el) el.currentTime = Math.max(0, Math.min(el.duration || 0, el.currentTime + delta));
  };

  const cycleRate = () => {
    const next = RATES[(RATES.indexOf(rate as (typeof RATES)[number]) + 1) % RATES.length] ?? 1;
    setRate(next);
    if (audio.current) audio.current.playbackRate = next;
  };

  return (
    <div className={`flex items-center gap-2 ${compact ? '' : 'bg-gray-100 rounded-lg p-2'}`}>
      <audio
        ref={audio}
        src={src}
        preload="metadata"
        onTimeUpdate={(e) => {
          const t = e.currentTarget.currentTime;
          setTime(t);
          onTimeUpdate?.(t);
        }}
        onLoadedMetadata={(e) => setDuration(e.currentTarget.duration)}
        onPlay={() => setPlaying(true)}
        onPause={() => {
          setPlaying(false);
          endSegment();
        }}
        onEnded={() => {
          setPlaying(false);
          endSegment();
        }}
      />
      {!compact && (
        <button onClick={() => skip(-10)} className="p-1.5 hover:bg-gray-200 rounded-full text-gray-600" title="10 Sekunden zurück">
          ⏪
        </button>
      )}
      <button
        onClick={toggle}
        className="w-9 h-9 shrink-0 bg-accent-600 text-white rounded-full hover:bg-accent-700 flex items-center justify-center"
        title={playing ? 'Pause' : 'Abspielen'}
        aria-label={playing ? 'Pause' : 'Abspielen'}
      >
        {playing ? '❚❚' : '▶'}
      </button>
      {!compact && (
        <button onClick={() => skip(10)} className="p-1.5 hover:bg-gray-200 rounded-full text-gray-600" title="10 Sekunden vor">
          ⏩
        </button>
      )}
      <span className="text-xs text-gray-600 tabular-nums whitespace-nowrap">
        {formatTime(time)} / {formatTime(duration)}
      </span>
      <input
        type="range"
        min={0}
        max={duration || 0}
        step={0.1}
        value={time}
        onChange={(e) => {
          const t = parseFloat(e.target.value);
          if (audio.current) audio.current.currentTime = t;
          setTime(t);
        }}
        className="flex-1 min-w-16 h-2 accent-accent-600 cursor-pointer"
        aria-label="Position"
      />
      {!compact && (
        <button onClick={cycleRate} className="px-2 py-1 text-xs bg-gray-200 rounded hover:bg-gray-300 tabular-nums" title="Wiedergabegeschwindigkeit">
          {rate}×
        </button>
      )}
    </div>
  );
});

export default AudioPlayer;
