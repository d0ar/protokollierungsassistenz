import { useEffect, useMemo, useRef, useState } from 'react';
import { cancelSummary, editSummary, exportUrls, restoreSummary } from '../api';
import { useLocalStorage } from '../hooks/useLocalStorage';
import { topSummaryInfo, type TopStatus, type useSummaries } from '../hooks/useSummaries';
import { longerText, newerJob } from '../lib/jobs';
import { additionFor, setAddition } from '../lib/promptAddition';
import { sentencesForTop, topColor } from '../lib/transcript';
import type { EditOp } from '../lib/edits';
import type { Job, Sentence, Session, SettingsView, WorkState } from '../types';
import SplitColumns from './SplitColumns';
import SummaryPanel from './SummaryPanel';
import type { SpeakerOption } from './TranscriptEditTools';
import type { ToastMessage } from './Toast';
import TranscriptPanel, { type TranscriptPanelHandle } from './TranscriptPanel';
import { BackIcon, DownloadIcon, RedoIcon, UndoIcon, WordIcon } from './Icons';

interface ProtocolPageProps {
  session: Session;
  sentences: Sentence[];
  audioSrc: string;
  state: WorkState;
  setState: (update: (prev: WorkState) => WorkState) => void;
  settings: SettingsView | null;
  summaries: ReturnType<typeof useSummaries>;
  jobs: Record<string, Job>;
  texts: Record<string, string>;
  toast: (t: ToastMessage) => void;
  /** save pending state changes (exports read the stored state) */
  flush: () => Promise<void>;
  /** session locked by another tab (requirement 18): view and export only */
  readOnly: boolean;
  onBack: () => void;
  /** requirements 25/29: corrections of the transcript, also from the protocol page */
  editSentences: Sentence[];
  speakerOptions: SpeakerOption[];
  onEditOp: (op: EditOp) => void;
  onEditModeChange: (on: boolean) => Promise<void> | void;
  undo: () => void;
  redo: () => void;
  undoLabel: string | null;
  redoLabel: string | null;
}

const STATUS_DOT: Record<TopStatus, string> = {
  empty: 'bg-gray-300',
  'no-lines': 'bg-gray-200',
  generating: 'border-2 border-primary-500 border-t-transparent animate-spin',
  done: 'bg-green-500',
  failed: 'bg-red-500',
  stale: 'bg-amber-400',
};

const STATUS_LABEL: Record<TopStatus, string> = {
  empty: 'noch keine Zusammenfassung',
  'no-lines': 'keine Sätze zugeordnet',
  generating: 'wird generiert',
  done: 'fertig',
  failed: 'fehlgeschlagen',
  stale: 'veraltet',
};

export default function ProtocolPage(props: ProtocolPageProps) {
  const { session, sentences, state, setState, settings, summaries, jobs, texts, toast, readOnly } = props;
  const currentType =
    settings?.protocol_types.find((t) => t.id === state.protocolTypeId) ??
    settings?.protocol_types.find((t) => t.id === settings.default_type_id) ??
    null;
  const [selected, setSelected] = useState<string | null>(state.tops[0]?.id ?? null);
  const transcript = useRef<TranscriptPanelHandle>(null);

  useEffect(() => {
    if (!selected || !state.tops.some((t) => t.id === selected)) setSelected(state.tops[0]?.id ?? null);
  }, [state.tops, selected]);

  const infos = useMemo(
    () =>
      Object.fromEntries(
        state.tops.map((t) => [t.id, topSummaryInfo(t, summaries.summaries[t.id] ?? null, state, sentences, settings)]),
      ),
    [state, sentences, settings, summaries.summaries],
  );

  const top = state.tops.find((t) => t.id === selected) ?? null;
  const info = top ? infos[top.id]! : null;
  const summary = info?.summary ?? null;
  const job = summary?.job_id ? newerJob(jobs[summary.job_id], summary.job) : null;
  const liveText = summary?.job_id ? longerText(texts[summary.job_id], summary.live_text) : '';
  const topSentences = useMemo(
    () => (top ? sentencesForTop(sentences, state.assignments, top.id) : []),
    [top, sentences, state.assignments],
  );
  const topIndex = useMemo(() => Object.fromEntries(state.tops.map((t, i) => [t.id, i])), [state.tops]);
  const topEditSentences = useMemo(
    () => (top ? sentencesForTop(props.editSentences, state.assignments, top.id) : []),
    [top, props.editSentences, state.assignments],
  );
  const undoButton = 'inline-flex items-center px-2 py-1 rounded border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-40';

  const regenerate = async (topId: string, confirmEdited = true) => {
    const t = state.tops.find((x) => x.id === topId);
    const i = infos[topId];
    if (!t || !i) return;
    if (confirmEdited && i.summary?.edited && !window.confirm('Diese Zusammenfassung wurde von Hand bearbeitet. Trotzdem neu generieren? (Die jetzige Fassung bleibt als vorherige Version erhalten.)')) {
      return;
    }
    try {
      await summaries.generate(t, state, sentences);
    } catch (e) {
      toast({ text: `Neu generieren fehlgeschlagen: ${e instanceof Error ? e.message : e}`, duration: 8000 });
    }
  };

  const missing = state.tops.filter((t) => infos[t.id]?.status === 'empty' || infos[t.id]?.status === 'failed');
  const stale = state.tops.filter((t) => infos[t.id]?.status === 'stale');

  const regenerateStale = async () => {
    const edited = stale.filter((t) => infos[t.id]?.summary?.edited).length;
    if (edited && !window.confirm(`${edited} der veralteten Zusammenfassungen wurden von Hand bearbeitet. Trotzdem alle neu generieren?`)) return;
    for (const t of stale) await regenerate(t.id, false);
  };

  const agendaColumn = (
    <div className="h-full min-h-0 flex flex-col bg-white rounded-lg border border-gray-200 overflow-hidden">
      <div className="px-3 py-2 border-b border-gray-200 bg-gray-50 pr-8">
        <h3 className="font-medium text-gray-900 text-sm">Tagesordnung</h3>
      </div>
      <div className="flex-1 overflow-y-auto p-2 space-y-1">
        {state.tops.map((t, index) => {
          const i = infos[t.id]!;
          const isSel = t.id === selected;
          const color = topColor(index);
          return (
            <button
              key={t.id}
              onClick={() => setSelected(t.id)}
              className={`w-full text-left px-2 py-2 rounded-lg border-2 ${isSel ? `${color.bg} ${color.border}` : 'border-transparent hover:bg-gray-50'}`}
              title={`${t.title} – ${STATUS_LABEL[i.status]}`}
            >
              <div className="flex items-start gap-2">
                <span className={`w-3 h-3 mt-1 rounded-full shrink-0 ${STATUS_DOT[i.status]}`} aria-label={STATUS_LABEL[i.status]} />
                <div className="min-w-0">
                  <div className="text-sm font-medium text-gray-800 line-clamp-2">
                    {t.number && `${t.number}. `}
                    {t.title}
                  </div>
                  <div className="text-xs text-gray-500">
                    {i.lineCount} Sätze · {STATUS_LABEL[i.status]}
                    {i.summary?.edited ? ' · bearbeitet' : ''}
                    {additionFor(state, t.id) && (
                      <span className="text-primary-700" title={`Prompt-Ergänzung: ${additionFor(state, t.id)}`}>
                        {' · mit Ergänzung'}
                      </span>
                    )}
                  </div>
                </div>
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 flex-wrap">
        <button onClick={props.onBack} className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm text-gray-600 hover:bg-gray-100 rounded-lg">
          <BackIcon /> Zurück zur Zuordnung
        </button>
        {settings && settings.protocol_types.length > 0 && (
          <label className="flex items-center gap-2 text-sm text-gray-700" title={currentType?.description || undefined}>
            Protokolltyp
            <select
              value={currentType?.id ?? ''}
              disabled={readOnly}
              onChange={(e) => {
                const next = settings.protocol_types.find((t) => t.id === e.target.value);
                setState((prev) => ({ ...prev, protocolTypeId: e.target.value }));
                const existing = state.tops.filter((t) => infos[t.id]?.summary?.text).length;
                if (next && existing) {
                  toast({
                    text: `Protokolltyp „${next.name}“ – ${existing} vorhandene Zusammenfassung(en) sind jetzt veraltet`,
                    duration: 6000,
                  });
                }
              }}
              className="px-2 py-1 text-sm border border-gray-300 rounded-lg bg-white disabled:opacity-60"
              aria-label="Protokolltyp"
            >
              {settings.protocol_types.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
            {currentType?.description && <span className="text-xs text-gray-500 max-w-xs truncate">{currentType.description}</span>}
          </label>
        )}
        <div className="ml-auto flex gap-2">
          {!readOnly && missing.length > 0 && (
            <button
              onClick={async () => {
                for (const t of missing) await regenerate(t.id, false);
              }}
              className="px-3 py-1.5 text-sm bg-primary-600 text-white rounded-lg hover:bg-primary-700"
            >
              Fehlende erzeugen ({missing.length})
            </button>
          )}
          {!readOnly && stale.length > 0 && (
            <button onClick={regenerateStale} className="px-3 py-1.5 text-sm bg-amber-500 text-white rounded-lg hover:bg-amber-600">
              Alle veralteten neu generieren ({stale.length})
            </button>
          )}
        </div>
      </div>
      <div className="h-[calc(100vh-15rem)] min-h-[28rem]">
        <SplitColumns
          storageKey="protocol"
          collapsibleFirst
          stackBelowPx={1200}
          columns={[
            { id: 'agenda', title: 'Tagesordnung', initial: 0.2, minPx: 200, content: agendaColumn },
            {
              id: 'summary',
              title: 'Zusammenfassung',
              initial: 0.42,
              minPx: 320,
              content: (
                <SummaryPanel
                  readOnly={readOnly}
                  top={top}
                  info={info}
                  liveText={liveText}
                  job={job}
                  onRegenerate={() => top && void regenerate(top.id)}
                  addition={top ? (state.promptAdditions?.[top.id] ?? '') : ''}
                  onAdditionChange={(text) => top && setState((prev) => setAddition(prev, top.id, text))}
                  basePrompt={currentType ? currentType[(state.mode ?? 'top') === 'generic' ? 'prompt_generic' : 'prompt_top'] : null}
                  onRestore={async () => {
                    if (!top) return;
                    try {
                      summaries.replace(top.id, await restoreSummary(session.id, top.id));
                    } catch (e) {
                      toast({ text: e instanceof Error ? e.message : 'Fehler', duration: 6000 });
                    }
                  }}
                  onCancel={async () => {
                    if (!top) return;
                    await cancelSummary(session.id, top.id).catch(() => undefined);
                    void summaries.reload();
                  }}
                  onSave={async (text) => {
                    if (!top) return;
                    summaries.replace(top.id, await editSummary(session.id, top.id, text));
                  }}
                />
              ),
            },
            {
              id: 'transcript',
              title: 'Originaltranskript',
              initial: 0.38,
              minPx: 320,
              content: (
                <TranscriptPanel
                  ref={transcript}
                  title={`Transkript (${topSentences.length} Sätze)`}
                  audioSrc={props.audioSrc}
                  sentences={topSentences}
                  assignments={state.assignments}
                  topIndex={topIndex}
                  speakerNames={state.speakerNames}
                  highlightTerms={settings?.settings.highlight_terms ?? []}
                  modeKey="view:protocol"
                  emptyText="Diesem TOP sind keine Sätze zugeordnet."
                  editing={
                    readOnly
                      ? undefined
                      : {
                          allSentences: topEditSentences,
                          speakers: props.speakerOptions,
                          onOp: props.onEditOp,
                          onModeChange: props.onEditModeChange,
                          toolbarExtra: (
                            <>
                              <button
                                type="button"
                                className={undoButton}
                                disabled={!props.undoLabel}
                                onClick={props.undo}
                                title={props.undoLabel ? `Rückgängig: ${props.undoLabel}` : 'Nichts rückgängig zu machen'}
                                aria-label="Rückgängig"
                              >
                                <UndoIcon className="w-3.5 h-3.5" />
                              </button>
                              <button
                                type="button"
                                className={undoButton}
                                disabled={!props.redoLabel}
                                onClick={props.redo}
                                title={props.redoLabel ? `Wiederholen: ${props.redoLabel}` : 'Nichts zu wiederholen'}
                                aria-label="Wiederholen"
                              >
                                <RedoIcon className="w-3.5 h-3.5" />
                              </button>
                            </>
                          ),
                        }
                  }
                />
              ),
            },
          ]}
        />
      </div>
      <ExportSection {...props} />
    </div>
  );
}

export function ExportSection({ session, state, setState, sentences, flush, readOnly }: ProtocolPageProps) {
  const urls = exportUrls(session.id);
  const [timestamps, setTimestamps] = useLocalStorage<boolean>('export:transcript-timestamps', true);
  // exports are built from the stored state: save pending edits (e.g. the header) first
  const download = (url: string) => async (e: React.MouseEvent) => {
    e.preventDefault();
    await flush();
    window.location.href = url;
  };
  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    for (const tid of Object.values(state.assignments)) c[tid] = (c[tid] ?? 0) + 1;
    return c;
  }, [state.assignments]);
  const meta = state.meta;
  const setMeta = (key: keyof typeof meta, value: string) =>
    setState((prev) => ({ ...prev, meta: { ...prev.meta, [key]: value } }));
  const withAudio = state.tops.filter((t) => (counts[t.id] ?? 0) > 0);
  return (
    <section className="bg-white rounded-lg border border-gray-200 p-4 space-y-4" aria-label="Export">
      <h3 className="font-medium text-gray-900">Export</h3>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {(
          [
            ['committee', 'Gremium'],
            ['date', 'Datum'],
            ['location', 'Ort'],
          ] as const
        ).map(([key, label]) => (
          <label key={key} className="text-sm text-gray-600">
            {label}
            <input
              value={meta[key] ?? ''}
              onChange={(e) => setMeta(key, e.target.value)}
              disabled={readOnly}
              className="mt-1 w-full px-2 py-1 text-sm border border-gray-300 rounded focus:ring-2 focus:ring-primary-500 outline-none"
            />
          </label>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-gray-600 w-24">Protokoll:</span>
        <a href={urls.protocol('docx')} onClick={download(urls.protocol('docx'))} download className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm bg-primary-600 text-white rounded-lg hover:bg-primary-700">
          <WordIcon /> Word (.docx)
        </a>
        <a href={urls.protocol('md')} onClick={download(urls.protocol('md'))} download className="px-3 py-1.5 text-sm bg-gray-100 rounded-lg hover:bg-gray-200">
          Markdown (.md)
        </a>
        <a href={urls.protocol('txt')} onClick={download(urls.protocol('txt'))} download className="px-3 py-1.5 text-sm bg-gray-100 rounded-lg hover:bg-gray-200">
          Text (.txt)
        </a>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-gray-600 w-24">Transkript:</span>
        <a
          href={urls.transcript(timestamps)}
          onClick={download(urls.transcript(timestamps))}
          download
          className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm bg-gray-100 rounded-lg hover:bg-gray-200"
        >
          <WordIcon /> Word (.docx)
        </a>
        <label className="ml-1 flex items-center gap-1.5 text-sm text-gray-600" title="Jeder Absatz beginnt mit der Stelle in der Aufnahme, z. B. [1:23:45]">
          <input type="checkbox" checked={timestamps} onChange={(e) => setTimestamps(e.target.checked)} />
          mit Zeitmarken
        </label>
      </div>
      <div>
        <div className="flex items-center gap-3 mb-2">
          <span className="text-sm text-gray-600">Audio pro TOP (MP3, nur die zugeordneten Abschnitte):</span>
          {withAudio.length > 0 && (
            <a href={urls.audioZip} onClick={download(urls.audioZip)} download className="inline-flex items-center gap-1.5 px-3 py-1 text-sm bg-gray-100 rounded-lg hover:bg-gray-200" title="Die Erstellung dauert einige Sekunden">
              <DownloadIcon /> Alle als ZIP
            </a>
          )}
        </div>
        <ul className="md:columns-2 gap-x-6 space-y-1">
          {state.tops.map((t) => {
            const n = counts[t.id] ?? 0;
            return (
              <li key={t.id} className="flex items-center gap-2 text-sm break-inside-avoid">
                <span className="flex-1 min-w-0 truncate text-gray-700" title={t.title}>
                  {t.number && `${t.number}. `}
                  {t.title}
                </span>
                {n > 0 ? (
                  <a href={urls.topAudio(t.id)} onClick={download(urls.topAudio(t.id))} download className="inline-flex items-center gap-1 text-primary-600 hover:underline whitespace-nowrap">
                    <DownloadIcon /> MP3
                  </a>
                ) : (
                  <span className="text-xs text-gray-400 whitespace-nowrap">keine Sätze</span>
                )}
              </li>
            );
          })}
        </ul>
        {sentences.length > 0 && withAudio.length === 0 && (
          <p className="text-xs text-gray-400">Noch keinem TOP sind Sätze zugeordnet.</p>
        )}
      </div>
    </section>
  );
}
