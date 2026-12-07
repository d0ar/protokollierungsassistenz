import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, getState as fetchState, putState } from '../api';
import { EMPTY_STATE, type WorkState } from '../types';

const SAVE_DELAY_MS = 800;

export type SaveStatus = 'idle' | 'pending' | 'saving' | 'saved' | 'error' | 'conflict' | 'locked';

/**
 * The session's working state (ADR-0002): loaded from the backend, saved with a short
 * delay after every change. A 409 means another tab/window saved in between; saving
 * stops and the user is asked to reload instead of silently overwriting.
 *
 * readOnly (session locked by another tab, ADR-0006): changes are refused and
 * reload() refreshes the state from the server. A 423 while saving means the lock
 * was lost; saving stops until the next reload().
 */
export function useWorkState(sessionId: string | null, readOnly = false) {
  const [state, setStateRaw] = useState<WorkState | null>(null);
  const [status, setStatus] = useState<SaveStatus>('idle');
  const revision = useRef(0);
  const latest = useRef<WorkState | null>(null);
  const dirty = useRef(false);
  const timer = useRef<number | null>(null);
  const saving = useRef(false);
  const conflict = useRef(false);
  const readOnlyRef = useRef(readOnly);
  useEffect(() => {
    readOnlyRef.current = readOnly;
  }, [readOnly]);

  useEffect(() => {
    let cancelled = false;
    setStateRaw(null);
    setStatus('idle');
    conflict.current = false;
    if (!sessionId) return;
    fetchState(sessionId)
      .then((r) => {
        if (cancelled) return;
        revision.current = r.revision;
        const loaded = { ...EMPTY_STATE, ...(r.state ?? {}) } as WorkState;
        latest.current = loaded;
        setStateRaw(loaded);
      })
      .catch(() => !cancelled && setStatus('error'));
    return () => {
      cancelled = true;
    };
  }, [sessionId]);

  const flush = useCallback(
    async (keepalive = false) => {
      if (!sessionId || !dirty.current || saving.current || conflict.current || !latest.current) return;
      saving.current = true;
      dirty.current = false;
      setStatus('saving');
      try {
        const r = await putState(sessionId, revision.current, latest.current, keepalive);
        revision.current = r.revision;
        setStatus(dirty.current ? 'pending' : 'saved');
      } catch (e) {
        if (e instanceof ApiError && e.status === 409) {
          conflict.current = true;
          setStatus('conflict');
        } else if (e instanceof ApiError && e.status === 423) {
          conflict.current = true;
          setStatus('locked');
        } else {
          dirty.current = true;
          setStatus('error');
        }
      } finally {
        saving.current = false;
      }
      if (dirty.current && !conflict.current) {
        timer.current = window.setTimeout(() => void flush(), SAVE_DELAY_MS);
      }
    },
    [sessionId],
  );

  // Updates apply to `latest` synchronously, so several updates in one event handler
  // compose, and getState()/flush() right after an update already see it.
  const setState = useCallback(
    (update: WorkState | ((prev: WorkState) => WorkState)) => {
      const prev = latest.current;
      if (!prev || readOnlyRef.current) return;
      const next = typeof update === 'function' ? update(prev) : update;
      if (next === prev) return;
      latest.current = next;
      dirty.current = true;
      setStateRaw(next);
      setStatus('pending');
      if (timer.current !== null) window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => void flush(), SAVE_DELAY_MS);
    },
    [flush],
  );

  const getState = useCallback(() => latest.current, []);

  /** Fetch the stored state again (read-only viewers, after getting the lock). */
  const reload = useCallback(async () => {
    if (!sessionId || dirty.current) return;
    try {
      const r = await fetchState(sessionId);
      if (dirty.current) return;
      revision.current = r.revision;
      conflict.current = false;
      const loaded = { ...EMPTY_STATE, ...(r.state ?? {}) } as WorkState;
      latest.current = loaded;
      setStateRaw(loaded);
      setStatus((s) => (s === 'conflict' || s === 'locked' ? 'idle' : s));
    } catch {
      /* keep the current view */
    }
  }, [sessionId]);
  const flushNow = useCallback(async () => {
    if (timer.current !== null) window.clearTimeout(timer.current);
    await flush();
  }, [flush]);

  /** Wait until every change is stored (also one already being saved); false on conflict/error. */
  const settle = useCallback(async () => {
    for (let i = 0; i < 100; i++) {
      if (conflict.current) return false;
      if (!dirty.current && !saving.current) return true;
      if (dirty.current && !saving.current) {
        if (timer.current !== null) window.clearTimeout(timer.current);
        await flush();
      } else {
        await new Promise((r) => window.setTimeout(r, 100));
      }
    }
    return false;
  }, [flush]);

  // save immediately when the page is hidden / closed
  useEffect(() => {
    const onHide = () => {
      if (document.visibilityState === 'hidden') void flush(true);
    };
    const onUnload = () => void flush(true);
    document.addEventListener('visibilitychange', onHide);
    window.addEventListener('pagehide', onUnload);
    return () => {
      document.removeEventListener('visibilitychange', onHide);
      window.removeEventListener('pagehide', onUnload);
      if (timer.current !== null) window.clearTimeout(timer.current);
      void flush(true);
    };
  }, [flush]);

  return { state, setState, saveStatus: status, getState, flush: flushNow, settle, reload };
}
