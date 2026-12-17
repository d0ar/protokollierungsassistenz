import { useState, type FormEvent } from 'react';
import {
  ApiError,
  createGroup,
  deleteGroup,
  retentionPreview,
  setGroupMembers,
  updateGroup,
  type AdminAccount,
  type AdminGroup,
} from '../../api';
import { ChevronDownIcon, ChevronUpIcon } from '../Icons';

const message = (e: unknown) => (e instanceof ApiError || e instanceof Error ? e.message : 'Fehler');
const input = 'px-2 py-1.5 text-sm border border-gray-300 rounded';
const primary = 'px-3 py-1.5 text-sm bg-primary-600 text-white rounded hover:bg-primary-700 disabled:opacity-50';

interface Props {
  groups: AdminGroup[];
  accounts: AdminAccount[];
  retentionDefault: number;
  retentionMax: number;
  reload: () => void;
}

function GroupEditor({ group, accounts, retentionDefault, retentionMax, reload }: Omit<Props, 'groups'> & { group: AdminGroup }) {
  const [name, setName] = useState(group.name);
  const [standard, setStandard] = useState(group.retention_custom === null);
  const [days, setDays] = useState(String(group.retention_custom ?? retentionDefault));
  const [members, setMembers] = useState<string[]>(group.members);
  const [confirmName, setConfirmName] = useState('');
  const [note, setNote] = useState<{ text: string; error?: boolean } | null>(null);
  const membersChanged = [...members].sort().join() !== [...group.members].sort().join();

  const run = async (fn: () => Promise<unknown>, done: string) => {
    setNote(null);
    try {
      await fn();
      setNote({ text: done });
      reload();
    } catch (e) {
      setNote({ text: message(e), error: true });
    }
  };

  const saveRetention = async () => {
    const value = standard ? null : Number(days);
    if (value !== null && !(value >= 1 && value <= retentionMax)) {
      setNote({ text: `Aufbewahrung: 1 bis ${retentionMax} Tage`, error: true });
      return;
    }
    try {
      const preview = await retentionPreview(group.id, value);
      if (
        preview.would_delete > 0 &&
        !window.confirm(
          `Mit ${preview.days} Tagen werden beim nächsten Aufräumen ${preview.would_delete} Sitzung(en) gelöscht:\n` +
            `${preview.titles.join('\n')}\n\nTrotzdem speichern?`,
        )
      )
        return;
    } catch (e) {
      setNote({ text: message(e), error: true });
      return;
    }
    await run(
      () => updateGroup(group.id, value === null ? { standard_retention: true } : { retention_days: value }),
      'Aufbewahrung gespeichert',
    );
  };

  return (
    <div className="space-y-5 border-t border-gray-200 pt-4 mt-3">
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-xs text-gray-600">
          Name
          <input className={`${input} block mt-1 w-64`} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <button className={primary} disabled={!name.trim() || name === group.name} onClick={() => void run(() => updateGroup(group.id, { name }), 'Umbenannt')}>
          Umbenennen
        </button>
      </div>

      <div>
        <h4 className="text-sm font-medium text-gray-800">Aufbewahrung</h4>
        <p className="text-xs text-gray-500 mb-2">
          Sitzungen werden so viele Tage nach ihrer letzten Änderung gelöscht. Standard {retentionDefault} Tage, höchstens{' '}
          {retentionMax} Tage (Server-Konfiguration).
        </p>
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={standard} onChange={(e) => setStandard(e.target.checked)} />
            Standard ({retentionDefault} Tage)
          </label>
          {!standard && (
            <label className="flex items-center gap-2">
              <input
                type="number"
                min={1}
                max={retentionMax}
                className={`${input} w-24`}
                value={days}
                onChange={(e) => setDays(e.target.value)}
                aria-label="Aufbewahrung in Tagen"
              />
              Tage
            </label>
          )}
          <button className={primary} onClick={() => void saveRetention()}>
            Aufbewahrung speichern
          </button>
        </div>
      </div>

      <div>
        <h4 className="text-sm font-medium text-gray-800">Mitglieder ({members.length})</h4>
        <p className="text-xs text-gray-500 mb-2">Mitglieder sehen und bearbeiten alle Sitzungen, Einstellungen und Sprecherprofile der Gruppe.</p>
        <div className="grid grid-cols-2 md:grid-cols-3 gap-1 max-h-60 overflow-y-auto border border-gray-200 rounded p-2">
          {accounts.map((a) => (
            <label key={a.username} className={`flex items-center gap-2 text-sm ${a.disabled ? 'text-gray-400' : ''}`}>
              <input
                type="checkbox"
                checked={members.includes(a.username)}
                onChange={(e) =>
                  setMembers((m) => (e.target.checked ? [...m, a.username] : m.filter((u) => u !== a.username)))
                }
                aria-label={`${a.display_name} ist Mitglied`}
              />
              <span className="truncate">
                {a.display_name} <span className="text-xs text-gray-400">({a.username}{a.disabled ? ', gesperrt' : ''})</span>
              </span>
            </label>
          ))}
        </div>
        <button className={`${primary} mt-2`} disabled={!membersChanged} onClick={() => void run(() => setGroupMembers(group.id, members), 'Mitglieder gespeichert')}>
          Mitglieder speichern
        </button>
      </div>

      <div className="border border-red-200 bg-red-50 rounded p-3">
        <h4 className="text-sm font-medium text-red-800">Gruppe auflösen</h4>
        <p className="text-xs text-red-700 mb-2">
          Löscht die Gruppe mit allen {group.session_count} Sitzung(en), Einstellungen und Sprecherprofilen. Zum Bestätigen den
          Namen der Gruppe eingeben.
        </p>
        <div className="flex gap-2">
          <input
            className={`${input} w-64 bg-white`}
            value={confirmName}
            onChange={(e) => setConfirmName(e.target.value)}
            placeholder={group.name}
            aria-label="Name der Gruppe zum Bestätigen"
          />
          <button
            className="px-3 py-1.5 text-sm bg-red-600 text-white rounded hover:bg-red-700 disabled:opacity-50"
            disabled={confirmName !== group.name}
            onClick={() => void run(() => deleteGroup(group.id, confirmName), 'Gruppe aufgelöst')}
          >
            Endgültig auflösen
          </button>
        </div>
      </div>

      {note && (
        <p role={note.error ? 'alert' : 'status'} className={`text-sm ${note.error ? 'text-red-700' : 'text-green-700'}`}>
          {note.text}
        </p>
      )}
    </div>
  );
}

export default function GroupsTab({ groups, accounts, retentionDefault, retentionMax, reload }: Props) {
  const [open, setOpen] = useState<string | null>(null);
  const [name, setName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const displayName = (u: string) => accounts.find((a) => a.username === u)?.display_name ?? u;

  const create = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const g = await createGroup({ name });
      setName('');
      setOpen(g.id);
      reload();
    } catch (err) {
      setError(message(err));
    }
  };

  return (
    <div className="space-y-4">
      <form onSubmit={create} className="flex flex-wrap items-end gap-3 bg-gray-50 border border-gray-200 rounded-lg p-3">
        <label className="text-xs text-gray-600">
          Neue Gruppe
          <input className={`${input} block mt-1 w-72`} value={name} onChange={(e) => setName(e.target.value)} placeholder="z. B. Gremienbüro Kreistag" />
        </label>
        <button type="submit" className={primary} disabled={!name.trim()}>
          Gruppe anlegen
        </button>
        <p className="text-xs text-gray-500 basis-full">
          Eine neue Gruppe bekommt die mitgelieferten Protokolltypen, keine Hervorhebungsbegriffe und keine Sprecherprofile.
        </p>
      </form>
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}
      {groups.length === 0 && <p className="text-sm text-gray-500">Noch keine Gruppen.</p>}
      <ul className="space-y-2">
        {groups.map((g) => (
          <li key={g.id} className="border border-gray-200 rounded-lg p-3">
            <button className="w-full flex items-center gap-4 text-left" onClick={() => setOpen(open === g.id ? null : g.id)} aria-expanded={open === g.id}>
              <span className="font-medium text-gray-900 flex-1">{g.name}</span>
              <span className="text-xs text-gray-500">{g.members.length} Mitglieder</span>
              <span className="text-xs text-gray-500">{g.session_count} Sitzungen</span>
              <span className="text-xs text-gray-500">
                {g.retention_days} Tage{g.retention_custom === null ? ' (Standard)' : ''}
              </span>
              <span className="text-gray-400">{open === g.id ? <ChevronUpIcon /> : <ChevronDownIcon />}</span>
            </button>
            {open !== g.id && g.members.length > 0 && (
              <p className="text-xs text-gray-500 mt-1 truncate">{g.members.map(displayName).join(', ')}</p>
            )}
            {open === g.id && (
              <GroupEditor
                key={g.id}
                group={g}
                accounts={accounts}
                retentionDefault={retentionDefault}
                retentionMax={retentionMax}
                reload={reload}
              />
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
