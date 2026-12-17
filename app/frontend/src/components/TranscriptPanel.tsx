import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type MouseEvent,
  type ReactNode,
} from 'react';
import type { EditOp } from '../lib/edits';
import { useLocalStorage } from '../hooks/useLocalStorage';
import { sentenceAt } from '../lib/transcript';
import type { Sentence } from '../types';
import AudioPlayer, { type AudioPlayerHandle } from './AudioPlayer';
import { useTranscriptSearch } from '../hooks/useTranscriptSearch';
import SearchBar from './SearchBar';
import { EditToolbar, SentenceEditor, type SpeakerOption } from './TranscriptEditTools';
import TranscriptView, { type TranscriptEditing, type TranscriptMode } from './TranscriptView';
import { BackToPlaceIcon, CheckIcon, EditIcon, PlayIcon } from './Icons';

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
  /** transcript corrections (requirements 25/29); missing = no edit mode (e.g. read-only) */
  editing?: PanelEditing;
}

export interface PanelEditing {
  /** the sentences of this panel including deleted ones */
  allSentences: Sentence[];
  speakers: SpeakerOption[];
  onOp: (op: EditOp) => void;
  onModeChange?: (on: boolean) => void;
  /** e.g. undo/redo where the page has none */
  toolbarExtra?: ReactNode;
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
  const [editOn, setEditOn] = useState(false);
  const editing = props.editing;
  const editMode = editOn && !!editing;
  const shown = editMode ? editing.allSentences : sentences;
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [editingId, setEditingId] = useState<string | null>(null);
  const selectAnchor = useRef<string | null>(null);
  const search = useTranscriptSearch(shown);

  const onModeChange = editing?.onModeChange;
  const setEdit = useCallback(
    (on: boolean) => {
      setEditOn(on);
      setSelected(new Set());
      setEditingId(null);
      selectAnchor.current = null;
      onModeChange?.(on);
    },
    [onModeChange],
  );
  // edit mode ends when editing becomes impossible (lock lost)
  const canEdit = !!editing;
  useEffect(() => {
    if (!canEdit && editOn) {
      setEditOn(false);
      setSelected(new Set());
      setEditingId(null);
    }
  }, [canEdit, editOn]);

  const onSelect = useCallback(
    (ids: string[], e: MouseEvent) => {
      const order = shown.map((s) => s.id);
      setEditingId(null);
      setSelected((prev) => {
        if (e.shiftKey && selectAnchor.current && ids.length > 0) {
          const a = order.indexOf(selectAnchor.current);
          const b = order.indexOf(ids[ids.length - 1]!);
          if (a >= 0 && b >= 0) {
            const next = new Set(prev);
            for (const id of order.slice(Math.min(a, b), Math.max(a, b) + 1)) next.add(id);
            return next;
          }
        }
        const next = new Set(prev);
        const allIn = ids.every((id) => next.has(id));
        for (const id of ids) {
          if (allIn) next.delete(id);
          else next.add(id);
        }
        return next;
      });
      selectAnchor.current = ids[ids.length - 1] ?? null;
      window.getSelection()?.removeAllRanges();
    },
    [shown],
  );

  const onOp = editing?.onOp;
  const run = useCallback(
    (op: EditOp) => {
      onOp?.(op);
      // a fresh start after every change: a leftover selection would silently join the next one
      setEditingId(null);
      setSelected(new Set());
      selectAnchor.current = null;
    },
    [onOp],
  );

  const renderEditor = useCallback(
    (s: Sentence) => (
      <SentenceEditor
        key={s.id}
        sentence={s}
        onSave={(text) => run({ kind: 'text', id: s.id, text })}
        onSplit={(before, after) => run({ kind: 'split', id: s.id, before, after })}
        onCancel={() => setEditingId(null)}
      />
    ),
    [run],
  );

  const viewEditing: TranscriptEditing | undefined = useMemo(
    () =>
      editMode
        ? {
            selected,
            editingId,
            onSelect,
            onStartEdit: (id: string) => {
              setEditingId(id);
              setSelected(new Set([id]));
            },
            renderEditor,
          }
        : undefined,
    [editMode, selected, editingId, onSelect, renderEditor],
  );
  const selectedSentences = useMemo(() => shown.filter((s) => selected.has(s.id)), [shown, selected]);

  useEffect(() => {
    if (!editMode) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !editingId) setSelected(new Set());
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [editMode, editingId]);

  const scrollToSid = useCallback((sid: string, smooth = true) => {
    const el = list.current?.querySelector<HTMLElement>(`[data-sid="${CSS.escape(sid)}"]`);
    el?.scrollIntoView({ behavior: smooth ? 'smooth' : 'auto', block: 'center' });
  }, []);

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

  // follow playback
  useEffect(() => {
    if (follow && playing) scrollToSid(playing);
  }, [playing, follow, scrollToSid]);

  return (
    <div className="h-full min-h-0 flex flex-col bg-white rounded-lg border border-gray-200 overflow-hidden">
      <div className="px-3 py-2 border-b border-gray-200 bg-gray-50 space-y-2">
        <div className="flex items-center gap-2 flex-wrap pr-6">
          <h3 className="font-medium text-gray-900 text-sm mr-auto">{props.title}</h3>
          {editing && (
            <button
              onClick={() => setEdit(!editOn)}
              aria-pressed={editOn}
              className={`inline-flex items-center gap-1 px-2 py-1 text-xs rounded-lg border ${
                editOn ? 'bg-primary-600 text-white border-primary-600 hover:bg-primary-700' : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-100'
              }`}
              title={editOn ? 'Bearbeitungsmodus beenden' : 'Text, Sprecher und Sätze im Transkript korrigieren'}
            >
              {editOn ? (
                <>
                  <CheckIcon /> Fertig
                </>
              ) : (
                <>
                  <EditIcon /> Bearbeiten
                </>
              )}
            </button>
          )}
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
      {editMode && (
        <EditToolbar
          selected={selectedSentences}
          speakers={editing.speakers}
          onOp={run}
          onEditText={(id) => setEditingId(id)}
          onClear={() => setSelected(new Set())}
          extra={editing.toolbarExtra}
        />
      )}
      {!editMode && props.banner}
      <div className="relative flex-1 min-h-0 flex flex-col">
        {(back !== null || !follow) && (
          <div className="absolute top-2 right-4 z-10 flex gap-2">
            {back !== null && (
              <button
                onClick={() => {
                  if (list.current) list.current.scrollTo({ top: back, behavior: 'smooth' });
                  setBack(null);
                }}
                className="inline-flex items-center gap-1 px-3 py-1 text-xs bg-gray-800 text-white rounded-full shadow hover:bg-gray-700"
              >
                <BackToPlaceIcon /> Zurück zur vorherigen Stelle
              </button>
            )}
            {!follow && playing && (
              <button
                onClick={() => setFollow(true)}
                className="inline-flex items-center gap-1 px-3 py-1 text-xs bg-primary-600 text-white rounded-full shadow hover:bg-primary-700"
              >
                <PlayIcon /> Wiedergabe folgen
              </button>
            )}
          </div>
        )}
        <TranscriptView
          ref={list}
          sentences={shown}
          mode={mode}
          assignments={props.assignments}
          topIndex={props.topIndex}
          speakerNames={props.speakerNames}
          highlightTerms={props.highlightTerms}
          matches={search.matches}
          currentMatch={search.currentMatch}
          playingSentenceId={playing}
          framedSentenceId={framed}
          onUnitClick={props.onUnitClick && !editMode ? (ids, idx, e) => props.onUnitClick!(ids, idx, e, mode) : undefined}
          onPlay={(s) => {
            setFollow(true);
            player.current?.playFrom(s.start);
          }}
          onSpeakerClick={props.onSpeakerClick}
          boundaryMarks={props.boundaryMarks}
          emptyText={props.emptyText}
          editing={viewEditing}
        />
      </div>
    </div>
  );
});

export default TranscriptPanel;
