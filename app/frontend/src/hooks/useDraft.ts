import { useEffect, useRef, useState } from 'react';

export type SaveState = 'idle' | 'pending' | 'saved' | 'error';

/** Debounced autosave of one text setting. */
export function useDraft(serverValue: string, save: (v: string) => Promise<unknown>) {
  const [draft, setDraft] = useState(serverValue);
  const [status, setStatus] = useState<SaveState>('idle');
  const timer = useRef<number | null>(null);
  const dirty = useRef(false);
  // once edited in this drawer session, the draft is the source of truth: the server
  // normalizes (e.g. drops an empty last line) and must not overwrite while typing
  const touched = useRef(false);
  useEffect(() => {
    if (!dirty.current && !touched.current) setDraft(serverValue);
  }, [serverValue]);
  const change = (v: string) => {
    setDraft(v);
    dirty.current = true;
    touched.current = true;
    setStatus('pending');
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(async () => {
      try {
        await save(v);
        dirty.current = false;
        setStatus('saved');
      } catch {
        setStatus('error');
      }
    }, 700);
  };
  const reset = (v: string) => {
    if (timer.current !== null) window.clearTimeout(timer.current);
    dirty.current = false;
    setDraft(v);
  };
  return { draft, change, status, reset };
}

export const STATUS_TEXT: Record<SaveState, string> = {
  idle: '',
  pending: 'wird gespeichert …',
  saved: 'gespeichert', // DraftStatus puts the check icon in front
  error: 'Speichern fehlgeschlagen',
};
