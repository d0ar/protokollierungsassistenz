import { forwardRef, useCallback, useEffect, useImperativeHandle, useRef, useState, type CSSProperties } from 'react';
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

  const progress = duration ? Math.min(100, (time / duration) * 100) : 0;
  const skipClass =
    'relative w-8 h-8 shrink-0 rounded-full flex items-center justify-center text-gray-500 hover:text-gray-900 hover:bg-gray-100 ' +
    'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-600 transition-colors';

  return (
    <div className={`flex items-center gap-1.5 ${compact ? '' : 'bg-white border border-gray-200 rounded-xl px-2 py-1.5 shadow-sm'}`}>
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
        <button onClick={() => skip(-10)} className={skipClass} title="10 Sekunden zurück" aria-label="10 Sekunden zurück">
          <SkipIcon direction="back" />
        </button>
      )}
      <button
        onClick={toggle}
        className={`${compact ? 'w-8 h-8' : 'w-10 h-10'} shrink-0 rounded-full bg-primary-600 text-white shadow-sm hover:bg-primary-700 hover:shadow active:scale-95 flex items-center justify-center transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-600`}
        title={playing ? 'Pause' : 'Abspielen'}
        aria-label={playing ? 'Pause' : 'Abspielen'}
      >
        {playing ? <PauseIcon /> : <PlayIcon />}
      </button>
      {!compact && (
        <button onClick={() => skip(10)} className={skipClass} title="10 Sekunden vor" aria-label="10 Sekunden vor">
          <SkipIcon direction="forward" />
        </button>
      )}
      <span className="ml-1 text-xs text-gray-600 tabular-nums whitespace-nowrap">
        {formatTime(time)} <span className="text-gray-400">/ {formatTime(duration)}</span>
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
        className="player-range flex-1 min-w-16 mx-1"
        style={{ '--progress': `${progress}%` } as CSSProperties}
        aria-label="Position"
      />
      {!compact && (
        <button
          onClick={cycleRate}
          className="h-7 min-w-12 px-2 shrink-0 text-xs font-medium rounded-full border border-gray-300 text-gray-700 bg-white hover:bg-gray-50 tabular-nums transition-colors"
          title="Wiedergabegeschwindigkeit"
        >
          {rate.toLocaleString('de-DE')}×
        </button>
      )}
    </div>
  );
});

export default AudioPlayer;

function PlayIcon() {
  // nudged right: a triangle looks centred when its centroid is
  return (
    <svg viewBox="0 0 24 24" className="w-4 h-4 ml-0.5" fill="currentColor" aria-hidden="true">
      <path d="M7 4.8v14.4a1 1 0 0 0 1.53.85l11.2-7.2a1 1 0 0 0 0-1.7L8.53 3.95A1 1 0 0 0 7 4.8z" />
    </svg>
  );
}

function PauseIcon() {
  return (
    <svg viewBox="0 0 24 24" className="w-4 h-4" fill="currentColor" aria-hidden="true">
      <rect x="6" y="4.5" width="4" height="15" rx="1.2" />
      <rect x="14" y="4.5" width="4" height="15" rx="1.2" />
    </svg>
  );
}

/** circular arrow with "10" inside */
function SkipIcon({ direction }: { direction: 'back' | 'forward' }) {
  return (
    <svg
      viewBox="0 0 24 24"
      className={`w-6 h-6 ${direction === 'forward' ? '-scale-x-100' : ''}`}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
      <path d="M3 3v5h5" />
      <text
        x="12"
        y="15"
        textAnchor="middle"
        fontSize="8"
        fontWeight="700"
        fill="currentColor"
        stroke="none"
        transform={direction === 'forward' ? 'translate(24 0) scale(-1 1)' : undefined}
      >
        10
      </text>
    </svg>
  );
}
