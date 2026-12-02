import { forwardRef, memo, useLayoutEffect, useMemo, useRef, type MouseEvent } from 'react';
import { segmentText, termRanges, type Range, type SearchMatch } from '../lib/highlight';
import { displayName, formatTime, toParagraphs, topColor } from '../lib/transcript';
import type { Sentence } from '../types';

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
  /** sentence ids of the clicked unit (one sentence or one paragraph), index of the unit */
  onUnitClick?: (sentenceIds: string[], unitIndex: number, e: MouseEvent) => void;
  onPlay?: (sentence: Sentence) => void;
  emptyText?: string;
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
  const handlers = useRef({ onUnitClick: props.onUnitClick, onPlay: props.onPlay });
  useLayoutEffect(() => {
    handlers.current = { onUnitClick: props.onUnitClick, onPlay: props.onPlay };
  });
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
        const signature = [
          assigned.map((a) => (a === null ? '-' : `${a}@${topIndex[a] ?? -1}`)).join(','),
          searchKey,
          playingHere ? playingSentenceId : '',
          termsKey,
          displayName(unit.speaker, speakerNames),
          unit.showSpeaker ? 1 : 0,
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
            highlightTerms={highlightTerms}
            matchesBySentence={matchesBySentence}
            currentMatch={currentMatch}
            playingSentenceId={playingHere ? playingSentenceId : null}
            handlers={handlers}
            clickable={clickable}
            sentenceMode={mode === 'sentences'}
          />
        );
      })}
    </div>
  );
});

interface RowProps {
  signature: string;
  unit: Unit;
  unitIndex: number;
  assigned: (string | null)[];
  topIndex: Record<string, number>;
  speakerLabel: string;
  highlightTerms: string[];
  matchesBySentence: Map<string, Range[]>;
  currentMatch: SearchMatch | null;
  playingSentenceId: string | null;
  handlers: React.MutableRefObject<Pick<TranscriptViewProps, 'onUnitClick' | 'onPlay'>>;
  clickable: boolean;
  sentenceMode: boolean;
}

const Row = memo(
  function Row({
    unit,
    unitIndex,
    assigned,
    topIndex,
    speakerLabel,
    highlightTerms,
    matchesBySentence,
    currentMatch,
    playingSentenceId,
    handlers,
    clickable,
    sentenceMode,
  }: RowProps) {
    const distinct = new Set(assigned);
    const mixed = distinct.size > 1;
    const single = !mixed ? assigned[0] : null;
    const rowColor = single ? topColor(topIndex[single] ?? 0) : null;
    const first = unit.sentences[0]!;

    return (
      <div
        data-sid={first.id}
        onClick={(e) => handlers.current.onUnitClick?.(unit.sentences.map((s) => s.id), unitIndex, e)}
        onDoubleClick={() => handlers.current.onPlay?.(first)}
        className={`px-3 rounded border-l-4 transition-colors ${sentenceMode ? (unit.showSpeaker ? 'mt-2 py-1' : 'py-0.5') : 'py-2 mb-1'} ${
          clickable ? 'cursor-pointer' : ''
        } ${rowColor ? `${rowColor.bg} ${rowColor.border}` : mixed ? 'border-gray-400 bg-white' : 'border-transparent hover:bg-gray-100'}`}
      >
        {unit.showSpeaker && (
          <span className="font-semibold text-gray-600 mr-1">{speakerLabel}:</span>
        )}
        {unit.sentences.map((s, i) => {
          const a = assigned[i] ?? null;
          const color = mixed && a ? topColor(topIndex[a] ?? 0) : null;
          const segments = segmentText(
            s.text,
            termRanges(s.text, highlightTerms),
            matchesBySentence.get(s.id) ?? [],
            currentMatch?.sentenceId === s.id ? currentMatch.range : null,
          );
          return (
            <span
              key={s.id}
              data-sid={s.id}
              className={`${color ? `${color.bg} rounded px-0.5` : ''} ${
                playingSentenceId === s.id ? 'ring-2 ring-blue-500 rounded bg-blue-50' : ''
              }`}
            >
              {segments.map((seg, j) => (
                <span
                  key={j}
                  className={`${seg.term ? 'font-bold bg-amber-100 rounded-sm' : ''} ${
                    seg.current ? 'bg-orange-400 text-white rounded-sm' : seg.match ? 'bg-yellow-200 rounded-sm' : ''
                  }`}
                >
                  {seg.text}
                </span>
              ))}{' '}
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
  (a, b) => a.signature === b.signature && a.unit === b.unit && a.sentenceMode === b.sentenceMode && a.clickable === b.clickable,
);

export default TranscriptView;
