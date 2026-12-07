import { forwardRef, useCallback, useEffect, useImperativeHandle, useLayoutEffect, useRef, useState, type MouseEvent, type ReactNode } from 'react';
import { useLocalStorage } from '../hooks/useLocalStorage';
import { sentenceAt } from '../lib/transcript';
import type { Sentence } from '../types';
import AudioPlayer, { type AudioPlayerHandle } from './AudioPlayer';
import { useTranscriptSearch } from '../hooks/useTranscriptSearch';
import SearchBar from './SearchBar';
import TranscriptView, { type TranscriptMode } from './TranscriptView';

export interface TranscriptPanelHandle {
  /** Scroll to a sentence; with remember=true a "back" chip returns to the old position. */
  jumpTo: (sentenceId: string, remember?: boolean) => void;
  playFrom: (time: number) => void;
  /** a voice sample from the speaker drawer starts here: scroll to it and frame its paragraph (requirement 27) */
  showSample: (sentenceId: string) => void;
  /** playback position of another player (speaker drawer), null when it stops */
  externalPlayback: (time: number | null) => void;
}

interface TranscriptPanelProps {
  title: ReactNode;
  audioSrc: string;
  sentences: Sentence[];
  assignments: Record<string, string>;
  topIndex: Record<string, number>;
  speakerNames: Record<string, string>;
  highlightTerms: string[];
  /** localStorage key for the paragraph/sentence switch */
  modeKey: string;
  onUnitClick?: (sentenceIds: string[], unitIndex: number, e: MouseEvent, mode: TranscriptMode) => void;
  headerExtra?: ReactNode;
  /** banner between toolbar and transcript (e.g. automatic assignment) */
  banner?: ReactNode;
  onSpeakerClick?: (speaker: string) => void;
  boundaryMarks?: Record<string, { label: string; evidenced: boolean }>;
  emptyText?: string;
}

const TranscriptPanel = forwardRef<TranscriptPanelHandle, TranscriptPanelProps>(function TranscriptPanel(props, ref) {
  const { sentences } = props;
  const [mode, setMode] = useLocalStorage<TranscriptMode>(props.modeKey, 'paragraphs');
  const [playing, setPlaying] = useState<string | null>(null);
  const [follow, setFollow] = useState(true);
  const [back, setBack] = useState<number | null>(null);
  const [framed, setFramed] = useState<string | null>(null);
  const unframe = useRef<number | null>(null);
  const list = useRef<HTMLDivElement>(null);
  const player = useRef<AudioPlayerHandle>(null);
  const search = useTranscriptSearch(sentences);

  const scrollToSid = useCallback((sid: string, smooth = true) => {
    const el = list.current?.querySelector<HTMLElement>(`[data-sid="${CSS.escape(sid)}"]`);
    el?.scrollIntoView({ behavior: smooth ? 'smooth' : 'auto', block: 'center' });
  }, []);

  useImperativeHandle(
    ref,
    () => ({
      jumpTo: (sid, remember = false) => {
        if (remember && list.current) setBack(list.current.scrollTop);
        setFollow(false);
        scrollToSid(sid);
      },
      playFrom: (t) => player.current?.playFrom(t),
      showSample: (sid) => {
        if (unframe.current !== null) window.clearTimeout(unframe.current);
        setFramed(sid);
        setFollow(true);
        scrollToSid(sid);
      },
      externalPlayback: (t) => {
        if (t !== null) {
          onTimeRef.current(t);
          return;
        }
        setPlaying(null);
        if (unframe.current !== null) window.clearTimeout(unframe.current);
        unframe.current = window.setTimeout(() => setFramed(null), 1500);
      },
    }),
    [scrollToSid],
  );
  useEffect(() => () => {
    if (unframe.current !== null) window.clearTimeout(unframe.current);
  }, []);

  // current search hit into view
  const { currentMatch } = search;
  const navRequested = useRef(false);
  useEffect(() => {
    if (currentMatch && navRequested.current) {
      setFollow(false);
      scrollToSid(currentMatch.sentenceId);
    }
  }, [currentMatch, scrollToSid]);

  const onTime = useCallback(
    (t: number) => {
      const i = sentenceAt(sentences, t);
      const sid = i >= 0 ? sentences[i]!.id : null;
      setPlaying((prev) => (prev === sid ? prev : sid));
    },
    [sentences],
  );
  const onTimeRef = useRef(onTime);
  useLayoutEffect(() => {
    onTimeRef.current = onTime;
  });

  // follow playback
  useEffect(() => {
    if (follow && playing) scrollToSid(playing);
  }, [playing, follow, scrollToSid]);

  return (
    <div className="h-full min-h-0 flex flex-col bg-white rounded-lg border border-gray-200 overflow-hidden">
      <div className="px-3 py-2 border-b border-gray-200 bg-gray-50 space-y-2">
        <div className="flex items-center gap-2 flex-wrap pr-6">
          <h3 className="font-medium text-gray-900 text-sm mr-auto">{props.title}</h3>
          {props.headerExtra}
          <div className="flex rounded-lg border border-gray-300 overflow-hidden text-xs" role="group" aria-label="Ansicht">
            {(['paragraphs', 'sentences'] as const).map((m) => (
              <button
                key={m}
                onClick={() => setMode(m)}
                className={`px-2 py-1 ${mode === m ? 'bg-primary-600 text-white' : 'bg-white text-gray-600 hover:bg-gray-100'}`}
                aria-pressed={mode === m}
              >
                {m === 'paragraphs' ? 'Absätze' : 'Sätze'}
              </button>
            ))}
          </div>
          <SearchBar search={search} onNavigate={() => (navRequested.current = true)} />
        </div>
        <AudioPlayer ref={player} src={props.audioSrc} onTimeUpdate={onTime} />
      </div>
      {props.banner}
      <div className="relative flex-1 min-h-0 flex flex-col">
        {(back !== null || !follow) && (
          <div className="absolute top-2 right-4 z-10 flex gap-2">
            {back !== null && (
              <button
                onClick={() => {
                  if (list.current) list.current.scrollTo({ top: back, behavior: 'smooth' });
                  setBack(null);
                }}
                className="px-3 py-1 text-xs bg-gray-800 text-white rounded-full shadow hover:bg-gray-700"
              >
                ↩ Zurück zur vorherigen Stelle
              </button>
            )}
            {!follow && playing && (
              <button
                onClick={() => setFollow(true)}
                className="px-3 py-1 text-xs bg-primary-600 text-white rounded-full shadow hover:bg-primary-700"
              >
                ▶ Wiedergabe folgen
              </button>
            )}
          </div>
        )}
        <TranscriptView
          ref={list}
          sentences={sentences}
          mode={mode}
          assignments={props.assignments}
          topIndex={props.topIndex}
          speakerNames={props.speakerNames}
          highlightTerms={props.highlightTerms}
          matches={search.matches}
          currentMatch={search.currentMatch}
          playingSentenceId={playing}
          framedSentenceId={framed}
          onUnitClick={props.onUnitClick ? (ids, idx, e) => props.onUnitClick!(ids, idx, e, mode) : undefined}
          onPlay={(s) => {
            setFollow(true);
            player.current?.playFrom(s.start);
          }}
          onSpeakerClick={props.onSpeakerClick}
          boundaryMarks={props.boundaryMarks}
          emptyText={props.emptyText}
        />
      </div>
    </div>
  );
});

export default TranscriptPanel;
