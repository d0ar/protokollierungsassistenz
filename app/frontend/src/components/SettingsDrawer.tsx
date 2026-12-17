import { useCallback, useEffect, useState } from 'react';
import { deleteProfile, listGroups, listProfiles, mergeProfiles, renameProfile } from '../api';
import { parseTerms } from '../lib/highlight';
import { useDraft } from '../hooks/useDraft';
import DraftStatus from './DraftStatus';
import { useSettings } from '../hooks/useSettings';
import type { Group, Settings, SettingsView, SpeakerProfile } from '../types';
import ProtocolTypesSection from './ProtocolTypesSection';
import { CloseIcon } from './Icons';

interface SettingsDrawerProps {
  open: boolean;
  onClose: () => void;
  /** group shown first: the open session's, or the one chosen for a new session */
  initialGroup: string | null;
  /** settings of this group were changed (the app reloads them if it uses that group) */
  onChanged: (groupId: string) => void;
}

/** Settings of a group (ADR-0010): protocol types, highlight terms, speaker profiles. */
export default function SettingsDrawer({ open, onClose, initialGroup, onChanged }: SettingsDrawerProps) {
  const [groups, setGroups] = useState<Group[] | null>(null);
  const [chosen, setChosen] = useState<string | null>(null);
  useEffect(() => {
    if (!open) return;
    setChosen(null); // start with the app's current group each time
    listGroups()
      .then((r) => setGroups(r.groups))
      .catch(() => setGroups([]));
  }, [open]);
  const groupId =
    chosen ?? (groups?.some((g) => g.id === initialGroup) ? initialGroup : (groups?.find((g) => g.member !== false)?.id ?? groups?.[0]?.id ?? null));
  const group = groups?.find((g) => g.id === groupId) ?? null;
  const settings = useSettings(open ? groupId : null);
  const view = settings.view;
  const update = async (changes: Partial<Settings> & { reset?: (keyof Settings)[] }) => {
    const v = await settings.update(changes);
    onChanged(v.group_id);
    return v;
  };
  const onView = (v: SettingsView) => {
    settings.replace(v);
    onChanged(v.group_id);
  };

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
            <CloseIcon className="w-5 h-5" />
          </button>
        </div>
        {groups && groups.length > 1 && (
          <div className="px-6 pt-4">
            <label className="text-xs text-gray-600">
              Gruppe
              <select
                value={groupId ?? ''}
                onChange={(e) => setChosen(e.target.value)}
                aria-label="Gruppe der Einstellungen"
                className="mt-1 block w-full px-2 py-1.5 text-sm border border-gray-300 rounded bg-white"
              >
                {groups.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name}
                    {g.member === false ? ' (nicht Mitglied)' : ''}
                  </option>
                ))}
              </select>
            </label>
          </div>
        )}
        {groups !== null && groups.length === 0 ? (
          <p className="p-6 text-sm text-gray-500">Sie sind noch keiner Gruppe zugeordnet.</p>
        ) : !view ? (
          <p className="p-6 text-sm text-gray-500">Einstellungen werden geladen …</p>
        ) : (
          open && <SettingsContent key={view.group_id} view={view} update={update} onView={onView} />
        )}
        <div className="px-6 py-3 border-t border-gray-200 bg-gray-50 text-xs text-gray-500">
          {group
            ? `Einstellungen gelten für alle Mitglieder der Gruppe „${group.name}“ und werden sofort gespeichert.`
            : 'Einstellungen werden sofort gespeichert.'}
        </div>
      </aside>
    </>
  );
}

function SettingsContent({
  view,
  update,
  onView,
}: {
  view: SettingsView;
  update: (changes: Partial<Settings> & { reset?: (keyof Settings)[] }) => Promise<SettingsView>;
  onView: (view: SettingsView) => void;
}) {
  const terms = useDraft(view.settings.highlight_terms.join('\n'), (v) => update({ highlight_terms: parseTerms(v) }));

  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-8">
      <section>
        <h3 className="text-sm font-semibold text-gray-800">Sprachmodell</h3>
        <p className="text-sm text-gray-600 mt-1">
          <span className="font-mono">{view.llm_model}</span> (festgelegt in der Server-Konfiguration)
        </p>
      </section>

      <ProtocolTypesSection view={view} onView={onView} />

      <section>
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-gray-800">Hervorhebungen im Transkript</h3>
          <DraftStatus status={terms.status} />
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
          className="w-full px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 outline-none font-mono"
          aria-label="Hervorhebungsbegriffe"
        />
        <p className="text-xs text-gray-500">{parseTerms(terms.draft).length} Begriffe</p>
      </section>

      <ProfilesSection groupId={view.group_id} />
    </div>
  );
}

function ProfilesSection({ groupId }: { groupId: string }) {
  const [profiles, setProfiles] = useState<SpeakerProfile[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(async () => {
    try {
      setProfiles((await listProfiles(groupId)).profiles);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Fehler');
    }
  }, [groupId]);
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
        Gespeicherte Stimmen werden in neuen Sitzungen dieser Gruppe automatisch erkannt. Sie enthalten biometrische
        Merkmale, gelten nur in dieser Gruppe und bleiben bis zum Löschen auf diesem Server.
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
                className="text-xs text-primary-600 hover:underline"
                onClick={() => {
                  const name = window.prompt('Neuer Name', p.name);
                  if (name?.trim()) void act(() => renameProfile(groupId, p.id, name));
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
                      void act(() => mergeProfiles(groupId, p.id, source.id));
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
                onClick={() => window.confirm(`Profil „${p.name}“ endgültig löschen?`) && void act(() => deleteProfile(groupId, p.id))}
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
