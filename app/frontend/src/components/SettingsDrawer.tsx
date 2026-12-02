import { useCallback, useEffect, useRef, useState } from 'react';
import { deleteProfile, listProfiles, mergeProfiles, renameProfile } from '../api';
import { parseTerms } from '../lib/highlight';
import type { Settings, SettingsView, SpeakerProfile } from '../types';

interface SettingsDrawerProps {
  open: boolean;
  onClose: () => void;
  view: SettingsView | null;
  update: (changes: Partial<Settings> & { reset?: (keyof Settings)[] }) => Promise<SettingsView>;
}

type SaveState = 'idle' | 'pending' | 'saved' | 'error';

/** Debounced autosave of one text setting. */
function useDraft(serverValue: string, save: (v: string) => Promise<unknown>) {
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

const STATUS_TEXT: Record<SaveState, string> = {
  idle: '',
  pending: 'wird gespeichert …',
  saved: '✓ gespeichert',
  error: 'Speichern fehlgeschlagen',
};

export default function SettingsDrawer({ open, onClose, view, update }: SettingsDrawerProps) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  return (
    <>
      {open && <div className="fixed inset-0 bg-black/20 z-40" onClick={onClose} />}
      <aside
        aria-label="Einstellungen"
        aria-hidden={!open}
        className={`fixed right-0 top-0 h-full w-[34rem] max-w-full bg-white shadow-xl z-50 flex flex-col transition-transform duration-200 ${
          open ? 'translate-x-0' : 'translate-x-full'
        }`}
      >
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200">
          <h2 className="text-lg font-semibold text-gray-900">Einstellungen</h2>
          <button onClick={onClose} className="p-1 text-gray-400 hover:text-gray-700" aria-label="Schließen">
            ✕
          </button>
        </div>
        {!view ? (
          <p className="p-6 text-sm text-gray-500">Einstellungen werden geladen …</p>
        ) : (
          open && <SettingsContent view={view} update={update} />
        )}
        <div className="px-6 py-3 border-t border-gray-200 bg-gray-50 text-xs text-gray-500">
          Einstellungen gelten für alle, die diese Instanz nutzen, und werden sofort gespeichert.
        </div>
      </aside>
    </>
  );
}

function SettingsContent({ view, update }: { view: SettingsView; update: SettingsDrawerProps['update'] }) {
  const promptTop = useDraft(view.settings.prompt_top, (v) => update({ prompt_top: v }));
  const promptGeneric = useDraft(view.settings.prompt_generic, (v) => update({ prompt_generic: v }));
  const terms = useDraft(view.settings.highlight_terms.join('\n'), (v) => update({ highlight_terms: parseTerms(v) }));

  const resetPrompt = async (key: 'prompt_top' | 'prompt_generic', draft: ReturnType<typeof useDraft>) => {
    const v = await update({ reset: [key] });
    draft.reset(v.settings[key]);
  };

  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-8">
      <section>
        <h3 className="text-sm font-semibold text-gray-800">Sprachmodell</h3>
        <p className="text-sm text-gray-600 mt-1">
          <span className="font-mono">{view.llm_model}</span> (festgelegt in der Server-Konfiguration)
        </p>
      </section>

      <PromptEditor
        title="Prompt pro TOP"
        hint="Wird für jeden Tagesordnungspunkt verwendet. „Neu generieren“ nutzt immer den hier stehenden Prompt."
        draft={promptTop}
        customized={view.settings.prompt_top !== view.defaults.prompt_top}
        onReset={() => resetPrompt('prompt_top', promptTop)}
      />
      <PromptEditor
        title="Prompt für das gesamte Gespräch"
        hint="Wird verwendet, wenn ohne Tagesordnung zusammengefasst wird."
        draft={promptGeneric}
        customized={view.settings.prompt_generic !== view.defaults.prompt_generic}
        onReset={() => resetPrompt('prompt_generic', promptGeneric)}
      />

      <section>
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-gray-800">Hervorhebungen im Transkript</h3>
          <span className="text-xs text-gray-500">{STATUS_TEXT[terms.status]}</span>
        </div>
        <p className="text-xs text-gray-500 mt-1 mb-2">
          Ein Begriff pro Zeile. Treffer werden in allen Transkriptansichten fett markiert, unabhängig von Groß- und
          Kleinschreibung und auch innerhalb von Wörtern („Rat“ markiert auch „Beratung“).
        </p>
        <textarea
          value={terms.draft}
          onChange={(e) => terms.change(e.target.value)}
          rows={8}
          placeholder={'Haushalt\nBebauungsplan\nFrau Müller'}
          className="w-full px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 outline-none font-mono"
          aria-label="Hervorhebungsbegriffe"
        />
        <p className="text-xs text-gray-500">{parseTerms(terms.draft).length} Begriffe</p>
      </section>

      <ProfilesSection />
    </div>
  );
}

function PromptEditor(props: {
  title: string;
  hint: string;
  draft: ReturnType<typeof useDraft>;
  customized: boolean;
  onReset: () => void;
}) {
  return (
    <section>
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-gray-800">{props.title}</h3>
        <span className="text-xs text-gray-500">{STATUS_TEXT[props.draft.status]}</span>
        {props.customized && (
          <button onClick={props.onReset} className="text-xs text-blue-600 hover:underline ml-auto">
            Standard wiederherstellen
          </button>
        )}
      </div>
      <p className="text-xs text-gray-500 mt-1 mb-2">{props.hint}</p>
      <textarea
        value={props.draft.draft}
        onChange={(e) => props.draft.change(e.target.value)}
        rows={12}
        className="w-full px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 outline-none"
        aria-label={props.title}
      />
    </section>
  );
}

function ProfilesSection() {
  const [profiles, setProfiles] = useState<SpeakerProfile[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(async () => {
    try {
      setProfiles((await listProfiles()).profiles);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Fehler');
    }
  }, []);
  useEffect(() => {
    void reload();
  }, [reload]);
  const act = async (fn: () => Promise<unknown>) => {
    try {
      await fn();
      await reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Fehler');
    }
  };
  return (
    <section>
      <h3 className="text-sm font-semibold text-gray-800">Sprecherprofile</h3>
      <p className="text-xs text-gray-500 mt-1 mb-2">
        Gespeicherte Stimmen werden in neuen Sitzungen automatisch erkannt. Sie enthalten biometrische Merkmale und
        bleiben bis zum Löschen auf diesem Server.
      </p>
      {error && <p className="text-xs text-red-600">{error}</p>}
      {profiles === null ? (
        <p className="text-sm text-gray-400">Wird geladen …</p>
      ) : profiles.length === 0 ? (
        <p className="text-sm text-gray-400">Noch keine Profile. Profile entstehen in der Sprecherzuordnung über „Als Profil speichern“.</p>
      ) : (
        <ul className="divide-y divide-gray-100 border border-gray-200 rounded-lg">
          {profiles.map((p) => (
            <li key={p.id} className="px-3 py-2 flex items-center gap-2 text-sm">
              <span className="flex-1 min-w-0 truncate">{p.name}</span>
              <span className="text-xs text-gray-400 whitespace-nowrap">{p.sample_count} Proben</span>
              <button
                className="text-xs text-blue-600 hover:underline"
                onClick={() => {
                  const name = window.prompt('Neuer Name', p.name);
                  if (name?.trim()) void act(() => renameProfile(p.id, name));
                }}
              >
                umbenennen
              </button>
              {profiles.length > 1 && (
                <select
                  value=""
                  onChange={(e) => {
                    const source = profiles.find((x) => x.id === e.target.value);
                    if (source && window.confirm(`„${source.name}“ in „${p.name}“ zusammenführen?`)) {
                      void act(() => mergeProfiles(p.id, source.id));
                    }
                  }}
                  className="text-xs border border-gray-200 rounded max-w-[8rem]"
                  aria-label={`Profil mit ${p.name} zusammenführen`}
                >
                  <option value="">zusammenführen …</option>
                  {profiles
                    .filter((x) => x.id !== p.id)
                    .map((x) => (
                      <option key={x.id} value={x.id}>
                        {x.name} hierher
                      </option>
                    ))}
                </select>
              )}
              <button
                className="text-xs text-red-600 hover:underline"
                onClick={() => window.confirm(`Profil „${p.name}“ endgültig löschen?`) && void act(() => deleteProfile(p.id))}
              >
                löschen
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
