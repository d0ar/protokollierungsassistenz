import { useState } from 'react';
import type { AppliedAutoAssign, Job, Top } from '../types';
import { ChevronDownIcon, ChevronUpIcon, SparklesIcon, WarningIcon } from './Icons';

interface AutoAssignBannerProps {
  auto: AppliedAutoAssign | null | undefined;
  job: Job | null;
  tops: Top[];
  readOnly: boolean;
  onJump: (sentenceId: string) => void;
  onUndo: () => void;
  onHide: () => void;
}

/** Status and review aid of the automatic assignment (requirement 17). */
export default function AutoAssignBanner({ auto, job, tops, readOnly, onJump, onUndo, onHide }: AutoAssignBannerProps) {
  const [cursor, setCursor] = useState(-1);
  if (job && (job.status === 'queued' || job.status === 'running')) {
    return (
      <div className="px-3 py-2 text-xs bg-primary-50 border-b border-primary-200 text-primary-800 flex items-center gap-2" role="status">
        <span className="inline-block w-3 h-3 border-2 border-primary-600 border-t-transparent rounded-full animate-spin" />
        <SparklesIcon />
        Automatische Zuordnung läuft … {job.status === 'running' ? job.message : 'wartet auf das Sprachmodell'}
      </div>
    );
  }
  if (job && job.status === 'failed') {
    return (
      <div className="px-3 py-2 text-xs bg-red-50 border-b border-red-200 text-red-800 flex items-center gap-2">
        <SparklesIcon />
        Automatische Zuordnung nicht möglich: {job.error}
      </div>
    );
  }
  if (!auto) return null;
  const marks = auto.boundaries;
  const unevidenced = marks.filter((b) => !b.evidenced).length;
  const title = (id: string | null) => {
    const t = tops.find((x) => x.id === id);
    return t ? `TOP ${t.number || '?'}` : '–';
  };
  const go = (delta: number) => {
    if (!marks.length) return;
    const next = (((cursor + delta) % marks.length) + marks.length) % marks.length;
    setCursor(next);
    onJump(marks[next]!.sentence_id);
  };
  return (
    <div className="px-3 py-2 text-xs bg-indigo-50 border-b border-indigo-200 text-indigo-900 flex items-center gap-2 flex-wrap">
      <SparklesIcon />
      <span>
        Automatisch zugeordnet ({auto.assigned} Sätze{auto.mode === 'fill' ? ', nur ohne vorherige Zuordnung' : ''}) – bitte
        prüfen.
      </span>
      {marks.length > 0 && (
        <span className="flex items-center gap-1">
          <span>
            {marks.length} Grenzen
            {unevidenced ? (
              <>
                , {unevidenced} ohne Beleg <WarningIcon className="w-3 h-3 -mt-0.5 text-yellow-700" />
              </>
            ) : (
              ''
            )}
            {cursor >= 0 && marks[cursor] ? ` · ${cursor + 1}/${marks.length}: ${title(marks[cursor]!.top_id)}` : ''}
          </span>
          <button onClick={() => go(-1)} className="px-1 hover:text-indigo-600" aria-label="Vorherige Grenze">
            <ChevronUpIcon />
          </button>
          <button onClick={() => go(1)} className="px-1 hover:text-indigo-600" aria-label="Nächste Grenze">
            <ChevronDownIcon />
          </button>
        </span>
      )}
      <span className="ml-auto flex gap-2">
        {!readOnly && (
          <button onClick={onUndo} className="underline hover:text-indigo-600">
            Rückgängig
          </button>
        )}
        {!readOnly && (
          <button onClick={onHide} className="underline hover:text-indigo-600" title="Marken ausblenden">
            Ausblenden
          </button>
        )}
      </span>
    </div>
  );
}
