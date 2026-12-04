import { useCallback, useEffect, useState } from 'react';
import { getSettings, putSettings } from '../api';
import type { Settings, SettingsView } from '../types';

const LEGACY_KEY = 'llm-settings';
const MIGRATED_KEY = 'llm-settings-migrated';

/**
 * Central settings (ADR-0005). On first load a prompt the user had customised in the
 * old browser-only settings is taken over once, if the server prompt is untouched.
 */
export function useSettings() {
  const [view, setView] = useState<SettingsView | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getSettings()
      .then(async (v) => {
        try {
          if (!localStorage.getItem(MIGRATED_KEY)) {
            const legacy = JSON.parse(localStorage.getItem(LEGACY_KEY) ?? 'null') as
              | { systemPrompt?: string; promptModified?: boolean }
              | null;
            localStorage.setItem(MIGRATED_KEY, '1');
            if (legacy?.promptModified && legacy.systemPrompt?.trim() && !v.customized.prompt_top) {
              v = await putSettings({ prompt_top: legacy.systemPrompt });
            }
          }
        } catch {
          /* storage unavailable or migration failed: keep server settings */
        }
        setView(v);
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  const update = useCallback(async (changes: Partial<Settings> & { reset?: (keyof Settings)[] }) => {
    const v = await putSettings(changes);
    setView(v);
    return v;
  }, []);

  return { view, error, update, replace: setView };
}
