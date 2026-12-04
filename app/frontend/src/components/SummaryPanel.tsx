import { useEffect, useState } from 'react';
import { formatTime } from '../lib/transcript';
import type { TopSummaryInfo } from '../hooks/useSummaries';
import type { Job, Top } from '../types';

interface SummaryPanelProps {
  top: Top | null;
  info: TopSummaryInfo | null;
  liveText: string;
  job: Job | null;
  onRegenerate: () => void;
  onRestore: () => void;
  onCancel: () => void;
  onSave: (text: string) => Promise<void>;
  readOnly?: boolean;
}

function useElapsed(running: boolean, since: number | null): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!running) return;
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [running]);
  return running && since ? Math.max(0, (now - since) / 1000) : 0;
}

/** Summary of the selected TOP with live generation status (requirement 3). */
export default function SummaryPanel({ top, info, liveText, job, onRegenerate, onRestore, onCancel, onSave, readOnly }: SummaryPanelProps) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState('');
  const [copied, setCopied] = useState(false);
  const summary = info?.summary ?? null;
  const generating = info?.status === 'generating';
  const [localStart, setLocalStart] = useState<number | null>(null);
  useEffect(() => {
    setLocalStart(generating ? Date.now() : null);
  }, [generating, summary?.job_id]);
  const elapsed = useElapsed(generating, localStart);

  useEffect(() => setEditing(false), [top?.id]);

  if (!top || !info) {
    return <Frame title="Zusammenfassung">{<p className="p-4 text-sm text-gray-400">Kein TOP ausgewählt.</p>}</Frame>;
  }

  const title = `${top.number ? `TOP ${top.number}: ` : ''}${top.title}`;
  const queued = job?.status === 'queued';

  const actions = editing ? (
    <>
      <Btn
        primary
        onClick={async () => {
          await onSave(draft);
          setEditing(false);
        }}
      >
        Speichern
      </Btn>
      <Btn onClick={() => setEditing(false)}>Abbrechen</Btn>
    </>
  ) : (
    <>
      <Btn
        disabled={!summary?.text || generating}
        title="In Zwischenablage kopieren"
        onClick={async () => {
          await navigator.clipboard?.writeText(summary?.text ?? '');
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        }}
      >
        {copied ? '✓ Kopiert' : 'Kopieren'}
      </Btn>
      <Btn
        disabled={generating || readOnly}
        onClick={() => {
          setDraft(summary?.text ?? '');
          setEditing(true);
        }}
      >
        Bearbeiten
      </Btn>
      {generating ? (
        <Btn onClick={onCancel} disabled={readOnly}>Abbrechen</Btn>
      ) : (
        <Btn primary disabled={readOnly || info.lineCount === 0} onClick={onRegenerate} title="Mit dem aktuellen Prompt neu erzeugen">
          ↻ Neu generieren
        </Btn>
      )}
      {summary?.previous && !generating && !readOnly && (
        <Btn onClick={onRestore} title={`Vorherige Fassung (${summary.previous.text.length} Zeichen) wiederherstellen`}>
          ↶ Vorherige Version
        </Btn>
      )}
    </>
  );

  return (
    <Frame title={title} actions={actions}>
      <div className="flex-1 min-h-0 overflow-y-auto p-4 space-y-3">
        {generating && (
          <div className="flex items-center gap-2 text-sm text-primary-700 bg-primary-50 border border-primary-200 rounded-lg px-3 py-2" role="status">
            <span className="inline-block w-3 h-3 border-2 border-primary-600 border-t-transparent rounded-full animate-spin" />
            <span>
              {queued
                ? `Wartet auf das Sprachmodell${job?.queue_position ? ` (Position ${job.queue_position})` : ''} …`
                : job?.message || 'Wird generiert …'}
            </span>
            <span className="ml-auto tabular-nums text-xs">{formatTime(elapsed)}</span>
          </div>
        )}
        {!generating && info.status === 'failed' && (
          <div className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2">
            Erzeugung fehlgeschlagen: {summary?.error}
            {summary?.previous && (
              <button onClick={onRestore} className="ml-2 underline">
                Vorherige Version wiederherstellen
              </button>
            )}
          </div>
        )}
        {!generating && summary?.text && (
          <div className="flex flex-wrap gap-2 text-xs">
            {info.typeChanged && <Hint>Erstellt als „{summary.protocol_type_name}“ – Protokolltyp der Sitzung geändert</Hint>}
            {info.promptChanged && <Hint>Prompt seit Erstellung geändert</Hint>}
            {info.inputChanged && <Hint>Zuordnung oder Sprechernamen geändert</Hint>}
            {summary.truncated && <Hint>Text abgeschnitten (Token-Budget erschöpft)</Hint>}
            {summary.edited && <span className="px-2 py-0.5 rounded bg-gray-100 text-gray-600">von Hand bearbeitet</span>}
          </div>
        )}
        {editing ? (
          <textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            className="w-full h-[50vh] p-3 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 outline-none"
            aria-label="Zusammenfassung bearbeiten"
          />
        ) : generating ? (
          <div className="text-gray-800 whitespace-pre-wrap leading-relaxed">
            {liveText}
            <span className="inline-block w-2 h-4 bg-primary-500 align-text-bottom animate-pulse ml-0.5" />
          </div>
        ) : summary?.text ? (
          <div className="text-gray-800 whitespace-pre-wrap leading-relaxed">{summary.text}</div>
        ) : (
          <p className="text-sm text-gray-400">
            {info.lineCount === 0
              ? 'Diesem TOP sind keine Sätze zugeordnet.'
              : 'Noch keine Zusammenfassung. „Neu generieren“ erzeugt sie mit dem aktuellen Prompt.'}
          </p>
        )}
      </div>
    </Frame>
  );
}

function Frame({ title, actions, children }: { title: string; actions?: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="h-full min-h-0 flex flex-col bg-white rounded-lg border border-gray-200 overflow-hidden">
      <div className="px-3 py-2 border-b border-gray-200 bg-gray-50 flex items-center gap-2 flex-wrap">
        <h3 className="font-medium text-gray-900 text-sm mr-auto line-clamp-2" title={title}>
          {title}
        </h3>
        <div className="flex gap-1 flex-wrap">{actions}</div>
      </div>
      {children}
    </div>
  );
}

function Btn(props: { onClick: () => void; children: React.ReactNode; primary?: boolean; disabled?: boolean; title?: string }) {
  return (
    <button
      onClick={props.onClick}
      disabled={props.disabled}
      title={props.title}
      className={`px-2 py-1 text-xs rounded border disabled:opacity-40 ${
        props.primary ? 'bg-primary-600 text-white border-primary-600 hover:bg-primary-700' : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-100'
      }`}
    >
      {props.children}
    </button>
  );
}

function Hint({ children }: { children: React.ReactNode }) {
  return <span className="px-2 py-0.5 rounded bg-amber-100 text-amber-800">⚠ {children}</span>;
}
