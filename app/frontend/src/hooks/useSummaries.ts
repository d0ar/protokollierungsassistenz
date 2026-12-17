import { useCallback, useEffect, useRef, useState } from 'react';
import { generateSummary, listSummaries } from '../api';
import { inputFingerprint, summaryInput } from '../lib/fingerprint';
import { additionFor, normalizeAddition } from '../lib/promptAddition';
import { sentencesForTop } from '../lib/transcript';
import type { Job, Sentence, SettingsView, Summary, Top, WorkState } from '../types';

export type TopStatus = 'empty' | 'no-lines' | 'generating' | 'done' | 'failed' | 'stale';

export interface TopSummaryInfo {
  summary: Summary | null;
  status: TopStatus;
  promptChanged: boolean;
  /** created with another protocol type than the session's current one */
  typeChanged: boolean;
  inputChanged: boolean;
  /** the TOP's prompt addition differs from the one the shown version was made with
   *  (requirement 41); a hint only, not "stale" */
  additionPending: boolean;
  lineCount: number;
}

/**
 * Summaries of a session (backend-owned) kept in sync with the job events, plus the
 * derived status per TOP (requirements 3, 4 and "nur fehlende / veraltete erzeugen").
 */
export function useSummaries(sessionId: string, jobs: Record<string, Job>) {
  const [summaries, setSummaries] = useState<Record<string, Summary>>({});
  const reloadTimer = useRef<number | null>(null);

  const reload = useCallback(async () => {
    try {
      setSummaries((await listSummaries(sessionId)).summaries);
    } catch {
      /* keep the last known state */
    }
  }, [sessionId]);

  useEffect(() => {
    void reload();
  }, [reload]);

  // a summarize job changed its status -> fetch the stored result (debounced)
  const seen = useRef<Record<string, string>>({});
  useEffect(() => {
    let changed = false;
    for (const job of Object.values(jobs)) {
      if (job.kind !== 'summarize') continue;
      if (seen.current[job.id] !== job.status) {
        seen.current[job.id] = job.status;
        changed = true;
      }
    }
    if (!changed) return;
    if (reloadTimer.current !== null) window.clearTimeout(reloadTimer.current);
    reloadTimer.current = window.setTimeout(() => void reload(), 150);
  }, [jobs, reload]);

  // fallback when the event stream does not get through: poll while generating
  const generating = Object.values(summaries).some((x) => x.status === 'generating');
  useEffect(() => {
    if (!generating) return;
    const t = window.setInterval(() => void reload(), 3000);
    return () => window.clearInterval(t);
  }, [generating, reload]);

  const generate = useCallback(
    async (top: Top, state: WorkState, sentences: Sentence[]) => {
      const mode = state.mode ?? 'top';
      const input = summaryInput(mode, top, sentencesForTop(sentences, state.assignments, top.id), state.speakerNames);
      const entry = await generateSummary(sessionId, top.id, {
        ...input,
        input_fingerprint: inputFingerprint(input),
        protocol_type_id: state.protocolTypeId,
        prompt_addition: additionFor(state, top.id) || undefined,
      });
      setSummaries((prev) => ({ ...prev, [top.id]: entry }));
      return entry;
    },
    [sessionId],
  );

  const replace = useCallback((topId: string, entry: Summary) => {
    setSummaries((prev) => ({ ...prev, [topId]: entry }));
  }, []);

  return { summaries, reload, generate, replace };
}

export function topSummaryInfo(
  top: Top,
  summary: Summary | null,
  state: WorkState,
  sentences: Sentence[],
  settings: SettingsView | null,
): TopSummaryInfo {
  const mode = state.mode ?? 'top';
  const lines = sentencesForTop(sentences, state.assignments, top.id);
  const base = {
    summary,
    lineCount: lines.length,
    promptChanged: false,
    inputChanged: false,
    typeChanged: false,
    additionPending: false,
  };
  if (summary?.status === 'generating') return { ...base, status: 'generating' };
  if (summary?.status === 'failed' && !summary.text) return { ...base, status: 'failed' };
  if (!summary || !summary.text) return { ...base, status: lines.length ? 'empty' : 'no-lines' };
  const typeId = state.protocolTypeId ?? settings?.default_type_id ?? 'standard';
  const typeChanged = !!summary.protocol_type_id && summary.protocol_type_id !== typeId;
  const hashes = settings?.type_prompt_hashes?.[typeId];
  const promptChanged =
    !typeChanged && !!hashes && !!summary.prompt_hash && summary.prompt_hash !== hashes[summary.mode ?? mode];
  const inputChanged =
    !!summary.input_fingerprint &&
    summary.input_fingerprint !== inputFingerprint(summaryInput(mode, top, lines, state.speakerNames));
  const additionPending = additionFor(state, top.id) !== normalizeAddition(summary.prompt_addition);
  return {
    ...base,
    promptChanged,
    inputChanged,
    typeChanged,
    additionPending,
    status: promptChanged || inputChanged || typeChanged ? 'stale' : 'done',
  };
}
