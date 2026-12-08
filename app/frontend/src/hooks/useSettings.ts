import { useCallback, useEffect, useState } from 'react';
import { getSettings, putSettings } from '../api';
import type { Settings, SettingsView } from '../types';

/**
 * Settings of a group: protocol types and highlight terms (ADR-0005, ADR-0010).
 * `view` is only ever the one of `groupId` (null while it loads or without a group).
 */
export function useSettings(groupId: string | null) {
  const [view, setView] = useState<SettingsView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    if (!groupId) return;
    let alive = true;
    getSettings(groupId)
      .then((v) => alive && setView(v))
      .catch((e: Error) => alive && setError(e.message));
    return () => {
      alive = false;
    };
  }, [groupId, nonce]);

  const update = useCallback(
    async (changes: Partial<Settings> & { reset?: (keyof Settings)[] }) => {
      if (!groupId) throw new Error('Keine Gruppe gewählt');
      const v = await putSettings(groupId, changes);
      setView(v);
      return v;
    },
    [groupId],
  );

  const reload = useCallback(() => setNonce((n) => n + 1), []);

  return { view: view && view.group_id === groupId ? view : null, error, update, replace: setView, reload };
}
