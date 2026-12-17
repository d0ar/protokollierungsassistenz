import { forwardRef, memo, useLayoutEffect, useMemo, useRef, type MouseEvent, type ReactNode } from 'react';
import { segmentText, termRanges, type Range, type SearchMatch } from '../lib/highlight';
import { displayName, formatTime, toParagraphs, topColor } from '../lib/transcript';
import type { Sentence } from '../types';
import { EditIcon, SparklesIcon, WarningIcon } from './Icons';

export type TranscriptMode = 'paragraphs' | 'sentences';

export interface TranscriptViewProps {
  sentences: Sentence[];
  mode: TranscriptMode;
  assignments: Record<string, string>;
  /** TOP id -> position (for colors) */
  topIndex: Record<string, number>;
  speakerNames: Record<string, string>;
  highlightTerms: string[];
  matches: SearchMatch[];
  currentMatch: SearchMatch | null;
  playingSentenceId: string | null;
  /** the unit containing this sentence gets a frame (voice sample from the speaker drawer) */
  framedSentenceId?: string | null;
  /** sentence ids of the clicked unit (one sentence or one paragraph), index of the unit */
  onUnitClick?: (sentenceIds: string[], unitIndex: number, e: MouseEvent) => void;
  onPlay?: (sentence: Sentence) => void;
  /** click on the name of an unnamed speaker (requirement 19) */
  onSpeakerClick?: (speaker: string) => void;
  /** markers of automatically set TOP boundaries: sentence id -> label (requirement 17) */
  boundaryMarks?: Record<string, { label: string; evidenced: boolean }>;
  emptyText?: string;
  /** edit mode (requirements 25/29): clicks select sentences instead of assigning TOPs */
  editing?: TranscriptEditing;
}

export interface TranscriptEditing {
  selected: ReadonlySet<string>;
  editingId: string | null;
  /** click on a sentence (one id) or on a speaker label (all sentences of the row) */
  onSelect: (sentenceIds: string[], e: MouseEvent) => void;
  onStartEdit: (sentenceId: string) => void;
  renderEditor: (sentence: Sentence) => ReactNode;
}

/** Changed by hand (text, speaker or split), for the pencil marker. */
function editNote(s: Sentence): string | null {
  const o = s.original;
  if (!o || (o.text === s.text && o.speaker === s.speaker)) return null;
  const parts = [];
  if (o.speaker !== s.speaker) parts.push(`Sprecher ursprünglich ${o.speaker}`);
  if (o.text !== s.text) parts.push(`Original: „${o.text}“`);
  return `Von Hand bearbeitet – ${parts.join(' · ')}`;
}

interface Unit {
  key: string;
  speaker: string;
  showSpeaker: boolean;
  sentences: Sentence[];
}

/**
 * Transcript in paragraph or sentence view (requirement 15). Rows and sentence spans
 * carry data-sid attributes so callers can scroll to a sentence.
 */
const TranscriptView = forwardRef<HTMLDivElement, TranscriptViewProps>(function TranscriptView(props, ref) {
  const { sentences, mode, assignments, topIndex, speakerNames, highlightTerms, matches, currentMatch, playingSentenceId } =
    props;

  const units: Unit[] = useMemo(() => {
    if (mode === 'paragraphs') {
      return toParagraphs(sentences).map((p) => ({
        key: p.sentences[0]!.id,
        speaker: p.speaker,
        showSpeaker: true,
        sentences: p.sentences,
      }));
    }
    return sentences.map((s, i) => ({
      key: s.id,
      speaker: s.speaker,
      showSpeaker: i === 0 || sentences[i - 1]!.speaker !== s.speaker,
      sentences: [s],
    }));
  }, [sentences, mode]);

  const matchesBySentence = useMemo(() => {
    const m = new Map<string, Range[]>();
    for (const x of matches) {
      const list = m.get(x.sentenceId);
      if (list) list.push(x.range);
      else m.set(x.sentenceId, [x.range]);
    }
    return m;
  }, [matches]);

  // handlers via ref so memoized rows need not re-render when the parent re-creates them
  const handlers = useRef<Handlers>({
    onUnitClick: props.onUnitClick,
    onPlay: props.onPlay,
    onSpeakerClick: props.onSpeakerClick,
    editing: props.editing,
  });
  useLayoutEffect(() => {
    handlers.current = { onUnitClick: props.onUnitClick, onPlay: props.onPlay, onSpeakerClick: props.onSpeakerClick, editing: props.editing };
  });
  const editing = props.editing;
  const marks = props.boundaryMarks;
  const clickable = !!props.onUnitClick;
  const termsKey = highlightTerms.join('\u0000');

  if (sentences.length === 0) {
    return (
      <div ref={ref} className="flex-1 overflow-y-auto p-4 text-sm text-gray-400 text-center">
        {props.emptyText ?? 'Keine Sätze vorhanden.'}
      </div>
    );
  }

  return (
    <div ref={ref} className="flex-1 overflow-y-auto p-2 text-sm" data-testid="transcript">
      {units.map((unit, unitIndex) => {
        const assigned = unit.sentences.map((s) => assignments[s.id] ?? null);
        const searchKey = unit.sentences
          .map((s) => {
            const r = matchesBySentence.get(s.id);
            if (!r) return '';
            const cur = currentMatch?.sentenceId === s.id ? `${currentMatch.range.start}` : '';
            return `${s.id}:${r.length}:${cur}`;
          })
          .join(',');
        const playingHere = playingSentenceId !== null && unit.sentences.some((s) => s.id === playingSentenceId);
        const framed = !!props.framedSentenceId && unit.sentences.some((s) => s.id === props.framedSentenceId);
        const unitMarks = marks ? unit.sentences.map((s) => marks[s.id]) : [];
        const named = !!speakerNames[unit.speaker]?.trim();
        const signature = [
          unitMarks.map((m) => (m ? `${m.label}${m.evidenced ? '' : '!'}` : '')).join(','),
          named ? 1 : 0,
          assigned.map((a) => (a === null ? '-' : `${a}@${topIndex[a] ?? -1}`)).join(','),
          searchKey,
          playingHere ? playingSentenceId : '',
          termsKey,
          displayName(unit.speaker, speakerNames),
          unit.showSpeaker ? 1 : 0,
          framed ? 1 : 0,
          editing
            ? `E${unit.sentences.map((s) => (editing.selected.has(s.id) ? 1 : 0)).join('')}:${
                unit.sentences.some((s) => s.id === editing.editingId) ? editing.editingId : ''
              }`
            : '',
        ].join('|');
        return (
          <Row
            key={unit.key}
            signature={signature}
            unit={unit}
            unitIndex={unitIndex}
            assigned={assigned}
            topIndex={topIndex}
            speakerLabel={displayName(unit.speaker, speakerNames)}
            speakerNamed={named}
            marks={unitMarks}
            highlightTerms={highlightTerms}
            matchesBySentence={matchesBySentence}
            currentMatch={currentMatch}
            playingSentenceId={playingHere ? playingSentenceId : null}
            handlers={handlers}
            clickable={clickable}
            sentenceMode={mode === 'sentences'}
            framed={framed}
            editMode={!!editing}
            selectedIds={editing?.selected ?? null}
            editingId={editing?.editingId ?? null}
            renderEditor={editing?.renderEditor ?? null}
          />
        );
      })}
    </div>
  );
});

interface RowProps {
  signature: string;
  speakerNamed: boolean;
  marks: ({ label: string; evidenced: boolean } | undefined)[];
  unit: Unit;
  unitIndex: number;
  assigned: (string | null)[];
  topIndex: Record<string, number>;
  speakerLabel: string;
  highlightTerms: string[];
  matchesBySentence: Map<string, Range[]>;
  currentMatch: SearchMatch | null;
  playingSentenceId: string | null;
  handlers: React.MutableRefObject<Handlers>;
  clickable: boolean;
  sentenceMode: boolean;
  framed: boolean;
  editMode: boolean;
  /** not compared: the signature covers selection and editor */
  selectedIds: ReadonlySet<string> | null;
  editingId: string | null;
  renderEditor: ((s: Sentence) => ReactNode) | null;
}

type Handlers = Pick<TranscriptViewProps, 'onUnitClick' | 'onPlay' | 'onSpeakerClick' | 'editing'>;

/** Rows re-render only when their sentences (by identity) or their signature change. */
function sameUnit(a: Unit, b: Unit): boolean {
  if (a === b) return true;
  if (a.key !== b.key || a.speaker !== b.speaker || a.showSpeaker !== b.showSpeaker) return false;
  if (a.sentences.length !== b.sentences.length) return false;
  return a.sentences.every((s, i) => s === b.sentences[i]);
}

const Row = memo(
  function Row({
    unit,
    unitIndex,
    assigned,
    topIndex,
    speakerLabel,
    speakerNamed,
    marks,
    highlightTerms,
    matchesBySentence,
    currentMatch,
    playingSentenceId,
    handlers,
    clickable,
    sentenceMode,
    framed,
    editMode,
    selectedIds,
    editingId,
    renderEditor,
  }: RowProps) {
    const distinct = new Set(assigned);
    const mixed = distinct.size > 1;
    const single = !mixed ? assigned[0] : null;
    const rowColor = single ? topColor(topIndex[single] ?? 0) : null;
    const first = unit.sentences[0]!;

    return (
      <div
        data-sid={first.id}
        onClick={(e) => {
          if (!editMode) handlers.current.onUnitClick?.(unit.sentences.map((s) => s.id), unitIndex, e);
        }}
        onDoubleClick={() => {
          if (!editMode) handlers.current.onPlay?.(first);
        }}
        className={`px-3 rounded border-l-4 transition-colors ${sentenceMode ? (unit.showSpeaker ? 'mt-2 py-1' : 'py-0.5') : 'py-2 mb-1'} ${
          clickable && !editMode ? 'cursor-pointer' : ''
        } ${rowColor ? `${rowColor.bg} ${rowColor.border}` : mixed ? 'border-gray-400 bg-white' : 'border-transparent hover:bg-gray-100'} ${
          framed ? 'ring-2 ring-primary-500 ring-offset-1' : ''
        }`}
      >
        {unit.showSpeaker &&
          (editMode ? (
            <button
              type="button"
              onClick={(e) => handlers.current.editing?.onSelect(unit.sentences.map((s) => s.id), e)}
              className={`mr-1 hover:text-primary-700 hover:underline ${speakerNamed ? 'font-semibold text-gray-600' : 'italic text-gray-400'}`}
              title="Alle Sätze dieser Zeile markieren"
            >
              {speakerLabel}:
            </button>
          ) : speakerNamed ? (
            <span className="font-semibold text-gray-600 mr-1">{speakerLabel}:</span>
          ) : (
            <button
              type="button"
              onClick={(e) => {
                // name the speaker instead of assigning the row
                e.stopPropagation();
                handlers.current.onSpeakerClick?.(unit.speaker);
              }}
              onDoubleClick={(e) => e.stopPropagation()}
              className="italic text-gray-400 mr-1 hover:text-primary-700 hover:underline"
              title="Sprecher ohne Namen – klicken, um ihn zu benennen"
            >
              {speakerLabel}:
            </button>
          ))}
        {unit.sentences.map((s, i) => {
          const a = assigned[i] ?? null;
          const color = mixed && a ? topColor(topIndex[a] ?? 0) : null;
          const segments = segmentText(
            s.text,
            termRanges(s.text, highlightTerms),
            matchesBySentence.get(s.id) ?? [],
            currentMatch?.sentenceId === s.id ? currentMatch.range : null,
          );
          const mark = marks[i];
          if (editMode && renderEditor && editingId === s.id) {
            return (
              <span key={s.id} data-sid={s.id} className="block my-1" onClick={(e) => e.stopPropagation()}>
                {renderEditor(s)}
              </span>
            );
          }
          const selected = editMode && !!selectedIds?.has(s.id);
          const note = editNote(s);
          return (
            <span
              key={s.id}
              data-sid={s.id}
              data-selected={selected || undefined}
              onClick={
                editMode
                  ? (e) => {
                      e.stopPropagation();
                      handlers.current.editing?.onSelect([s.id], e);
                    }
                  : undefined
              }
              onDoubleClick={
                editMode
                  ? (e) => {
                      e.stopPropagation();
                      handlers.current.editing?.onStartEdit(s.id);
                    }
                  : undefined
              }
              className={`${color ? `${color.bg} rounded px-0.5` : ''} ${
                playingSentenceId === s.id ? 'ring-2 ring-accent-500 rounded bg-accent-50' : ''
              } ${editMode ? 'cursor-pointer rounded hover:bg-primary-50' : ''} ${
                selected ? 'bg-primary-100 ring-1 ring-primary-400' : ''
              } ${s.deleted ? 'line-through text-gray-400' : ''}`}
            >
              {mark && (
                <span
                  data-mark={mark.evidenced ? 'evidenced' : 'unevidenced'}
                  className={`inline-block mr-1 px-1 text-[10px] rounded border align-middle ${
                    mark.evidenced ? 'bg-white border-primary-300 text-primary-700' : 'bg-yellow-100 border-yellow-400 text-yellow-800'
                  }`}
                  title={
                    mark.evidenced
                      ? 'Hier beginnt laut automatischer Zuordnung ein TOP'
                      : 'Automatisch gesetzte Grenze ohne Beleg (keine TOP-Nummer, kein Titelwort in der Nähe) – bitte prüfen'
                  }
                >
                  {mark.evidenced ? <SparklesIcon className="w-2.5 h-2.5 -mt-px" /> : <WarningIcon className="w-2.5 h-2.5 -mt-px" />}{' '}
                  {mark.label}
                </span>
              )}
              {segments.map((seg, j) => (
                <span
                  key={j}
                  className={`${seg.term ? 'font-bold bg-amber-100 rounded-sm' : ''} ${
                    seg.current ? 'bg-orange-400 text-white rounded-sm' : seg.match ? 'bg-yellow-200 rounded-sm' : ''
                  }`}
                >
                  {seg.text}
                </span>
              ))}
              {note && (
                <span className="ml-0.5 text-[10px] text-gray-400 align-super" title={note} aria-label={note}>
                  <EditIcon className="w-2.5 h-2.5" />
                </span>
              )}{' '}
            </span>
          );
        })}
        <span className="ml-1 text-xs text-gray-400 tabular-nums">[{formatTime(first.start)}]</span>
        {mixed && (
          <span className="ml-2 text-[10px] uppercase tracking-wide text-gray-500 bg-gray-100 border border-gray-300 rounded px-1" title="Die Sätze dieses Absatzes gehören zu verschiedenen TOPs – Feinzuordnung in der Satzansicht">
            gemischt
          </span>
        )}
      </div>
    );
  },
  (a, b) =>
    a.signature === b.signature &&
    sameUnit(a.unit, b.unit) &&
    a.sentenceMode === b.sentenceMode &&
    a.clickable === b.clickable &&
    a.editMode === b.editMode,
);

export default TranscriptView;
