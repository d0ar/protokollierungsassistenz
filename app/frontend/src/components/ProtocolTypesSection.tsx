import { useState } from 'react';
import {
  createProtocolType,
  deleteProtocolType,
  resetProtocolType,
  setDefaultProtocolType,
  updateProtocolType,
} from '../api';
import { useDraft } from '../hooks/useDraft';
import DraftStatus from './DraftStatus';
import type { ProtocolType, SettingsView } from '../types';
import { StarIcon } from './Icons';

interface Props {
  view: SettingsView;
  onView: (view: SettingsView) => void;
}

/** Protocol types in the settings (requirement 24). */
export default function ProtocolTypesSection({ view, onView }: Props) {
  const [selected, setSelected] = useState<string>(view.default_type_id);
  const [newName, setNewName] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const types = view.protocol_types;
  const current = types.find((t) => t.id === selected) ?? types[0]!;

  const run = async (fn: () => Promise<SettingsView>) => {
    setError(null);
    try {
      const v = await fn();
      onView(v);
      return v;
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Fehler');
      return null;
    }
  };

  const create = async (name: string, copyFrom: string) => {
    const v = await run(() => createProtocolType(view.group_id, { name, copy_from: copyFrom }));
    if (v && 'created_id' in v) setSelected((v as SettingsView & { created_id: string }).created_id);
    setNewName(null);
  };

  return (
    <section aria-label="Protokolltypen">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-gray-800">Protokolltypen</h3>
        <button onClick={() => setNewName('')} className="text-xs text-primary-700 hover:underline">
          ＋ Neuer Typ
        </button>
      </div>
      <p className="text-xs text-gray-500 mt-1 mb-2">
        Ein Protokolltyp legt fest, wie die Zusammenfassungen geschrieben werden. Er wird auf der Protokollseite pro
        Sitzung gewählt; „Neu generieren“ nutzt immer den aktuellen Text des gewählten Typs.
      </p>
      {newName !== null && (
        <form
          className="flex gap-2 mb-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (newName.trim()) void create(newName.trim(), current.id);
          }}
        >
          <input
            autoFocus
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="Name, z. B. Ergebnisprotokoll"
            aria-label="Name des neuen Protokolltyps"
            className="flex-1 px-2 py-1 text-sm border border-gray-300 rounded"
          />
          <button type="submit" className="px-2 py-1 text-xs bg-primary-600 text-white rounded hover:bg-primary-700">
            Anlegen (Kopie von „{current.name}“)
          </button>
          <button type="button" onClick={() => setNewName(null)} className="px-2 py-1 text-xs text-gray-600">
            Abbrechen
          </button>
        </form>
      )}
      {error && <p className="text-xs text-red-600 mb-2">{error}</p>}
      <ul className="flex flex-wrap gap-1 mb-3" role="tablist">
        {types.map((t) => (
          <li key={t.id}>
            <button
              role="tab"
              aria-selected={t.id === current.id}
              onClick={() => setSelected(t.id)}
              className={`px-2.5 py-1 text-xs rounded-full border ${
                t.id === current.id ? 'bg-primary-600 text-white border-primary-600' : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-50'
              }`}
            >
              {t.name}
              {t.id === view.default_type_id && <StarIcon className="ml-1" />}
            </button>
          </li>
        ))}
      </ul>
      <TypeEditor key={`${view.group_id}:${current.id}`} groupId={view.group_id} type={current} isDefault={current.id === view.default_type_id} run={run} onCopy={() => setNewName(`${current.name} (Kopie)`)} onDeleted={() => setSelected('standard')} />
    </section>
  );
}

function TypeEditor({
  groupId,
  type,
  isDefault,
  run,
  onCopy,
  onDeleted,
}: {
  groupId: string;
  type: ProtocolType;
  isDefault: boolean;
  run: (fn: () => Promise<SettingsView>) => Promise<SettingsView | null>;
  onCopy: () => void;
  onDeleted: () => void;
}) {
  // saving refreshes the settings view, so "Prompt geändert" hints use the new fingerprints at once
  const top = useDraft(type.prompt_top, (v) => run(() => updateProtocolType(groupId, type.id, { prompt_top: v })));
  const generic = useDraft(type.prompt_generic, (v) => run(() => updateProtocolType(groupId, type.id, { prompt_generic: v })));
  const [name, setName] = useState(type.name);
  const [description, setDescription] = useState(type.description);

  return (
    <div className="space-y-3 border border-gray-200 rounded-lg p-3">
      {type.builtin ? (
        <p className="text-xs text-gray-600">
          <strong>Standard</strong> ist immer vorhanden und kann nicht gelöscht werden.
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-2">
          <label className="text-xs text-gray-600">
            Name
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              onBlur={() => name.trim() && name !== type.name && void run(() => updateProtocolType(groupId, type.id, { name }))}
              className="mt-0.5 w-full px-2 py-1 text-sm border border-gray-300 rounded"
            />
          </label>
          <label className="text-xs text-gray-600">
            Beschreibung (erscheint bei der Auswahl)
            <input
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              onBlur={() => description !== type.description && void run(() => updateProtocolType(groupId, type.id, { description }))}
              className="mt-0.5 w-full px-2 py-1 text-sm border border-gray-300 rounded"
            />
          </label>
        </div>
      )}
      <div className="flex flex-wrap gap-2 text-xs">
        {isDefault ? (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-primary-50 text-primary-800 border border-primary-200">
            <StarIcon /> Standard für neue Sitzungen
          </span>
        ) : (
          <button onClick={() => void run(() => setDefaultProtocolType(groupId, type.id))} className="text-primary-700 hover:underline">
            Als Standard für neue Sitzungen
          </button>
        )}
        <button onClick={onCopy} className="text-primary-700 hover:underline">
          Kopieren
        </button>
        {(type.builtin || type.shipped) && type.customized && (
          <button
            onClick={async () => {
              const v = await run(() => resetProtocolType(groupId, type.id));
              const t = v?.protocol_types.find((x) => x.id === type.id);
              if (t) {
                top.reset(t.prompt_top);
                generic.reset(t.prompt_generic);
              }
            }}
            className="text-primary-700 hover:underline"
          >
            Mitgelieferten Prompt wiederherstellen
          </button>
        )}
        {!type.builtin && (
          <button
            onClick={async () => {
              if (!window.confirm(`Protokolltyp „${type.name}“ löschen?`)) return;
              if (await run(() => deleteProtocolType(groupId, type.id))) onDeleted();
            }}
            className="text-red-600 hover:underline ml-auto"
          >
            Löschen
          </button>
        )}
      </div>
      <PromptField label="Prompt pro TOP" hint="Für jeden Tagesordnungspunkt." draft={top} />
      <PromptField label="Prompt für das gesamte Gespräch" hint="Wenn ohne Tagesordnung zusammengefasst wird." draft={generic} />
    </div>
  );
}

function PromptField({ label, hint, draft }: { label: string; hint: string; draft: ReturnType<typeof useDraft> }) {
  return (
    <div>
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-gray-700">{label}</span>
        <DraftStatus status={draft.status} />
      </div>
      <p className="text-[11px] text-gray-500 mb-1">{hint}</p>
      <textarea
        value={draft.draft}
        onChange={(e) => draft.change(e.target.value)}
        rows={10}
        aria-label={label}
        className="w-full px-3 py-2 text-sm border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 outline-none"
      />
    </div>
  );
}
