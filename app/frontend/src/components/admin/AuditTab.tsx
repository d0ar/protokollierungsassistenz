import { useEffect, useMemo, useState } from 'react';
import { ApiError, listAudit, type AdminAccount, type AdminGroup, type AuditEntry } from '../../api';
import { describeDetails, EVENT_LABELS, eventLabel, WARNING_EVENTS } from '../../lib/auditText';

const dateFmt = new Intl.DateTimeFormat('de-DE', { dateStyle: 'short', timeStyle: 'medium' });
const select = 'px-2 py-1.5 text-sm border border-gray-300 rounded bg-white';
const PAGE = 200;

/** yyyy-mm-dd of the date input -> seconds (start or end of that day, local time). */
function dayBound(value: string, end: boolean): number | undefined {
  if (!value) return undefined;
  const d = new Date(`${value}T${end ? '23:59:59' : '00:00:00'}`);
  return Number.isNaN(d.getTime()) ? undefined : d.getTime() / 1000;
}

interface Props {
  accounts: AdminAccount[];
  groups: AdminGroup[];
}

/** Änderungsprotokoll (ADR-0010): security events of the last 12 months. */
export default function AuditTab({ accounts, groups }: Props) {
  const [actor, setActor] = useState('');
  const [event, setEvent] = useState('');
  const [group, setGroup] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [limit, setLimit] = useState(PAGE);
  const [result, setResult] = useState<{ entries: AuditEntry[]; more: boolean } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const names = useMemo(
    () => ({
      groups: Object.fromEntries(groups.map((g) => [g.id, g.name])),
      accounts: Object.fromEntries(accounts.map((a) => [a.username, a.display_name])),
    }),
    [groups, accounts],
  );

  useEffect(() => {
    let alive = true;
    listAudit({ actor, event, group, since: dayBound(from, false), until: dayBound(to, true), limit })
      .then((r) => alive && (setResult(r), setError(null)))
      .catch((e) => alive && setError(e instanceof ApiError ? e.message : 'Fehler'));
    return () => {
      alive = false;
    };
  }, [actor, event, group, from, to, limit]);

  const resetLimit = <T,>(set: (v: T) => void) => (v: T) => {
    setLimit(PAGE);
    set(v);
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-xs text-gray-600">
          Person
          <select className={`${select} block mt-1`} value={actor} onChange={(e) => resetLimit(setActor)(e.target.value)} aria-label="Nach Person filtern">
            <option value="">alle</option>
            {accounts.map((a) => (
              <option key={a.username} value={a.username}>
                {a.display_name} ({a.username})
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs text-gray-600">
          Gruppe
          <select className={`${select} block mt-1`} value={group} onChange={(e) => resetLimit(setGroup)(e.target.value)} aria-label="Nach Gruppe filtern">
            <option value="">alle</option>
            {groups.map((g) => (
              <option key={g.id} value={g.id}>
                {g.name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs text-gray-600">
          Ereignis
          <select className={`${select} block mt-1`} value={event} onChange={(e) => resetLimit(setEvent)(e.target.value)} aria-label="Nach Ereignis filtern">
            <option value="">alle</option>
            {Object.entries(EVENT_LABELS).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs text-gray-600">
          von
          <input type="date" className={`${select} block mt-1`} value={from} onChange={(e) => resetLimit(setFrom)(e.target.value)} aria-label="von Datum" />
        </label>
        <label className="text-xs text-gray-600">
          bis
          <input type="date" className={`${select} block mt-1`} value={to} onChange={(e) => resetLimit(setTo)(e.target.value)} aria-label="bis Datum" />
        </label>
      </div>
      <p className="text-xs text-gray-500">
        Festgehalten werden Anmeldungen, Konten, Gruppen, angelegte und gelöschte Sitzungen, Sprecherprofile, Protokolltypen
        und Zugriffe von Administratoren auf fremde Gruppen. Einträge werden nach 12 Monaten gelöscht.
      </p>
      {error && <p className="text-sm text-red-700">{error}</p>}
      {result && result.entries.length === 0 && <p className="text-sm text-gray-500">Keine Einträge.</p>}
      {result && result.entries.length > 0 && (
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-gray-500 border-b border-gray-200">
              <th className="py-2 pr-3 font-medium whitespace-nowrap">Zeit</th>
              <th className="py-2 pr-3 font-medium">Ereignis</th>
              <th className="py-2 pr-3 font-medium">Wer</th>
              <th className="py-2 pr-3 font-medium">Details</th>
              <th className="py-2 font-medium">IP</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {result.entries.map((e, i) => (
              <tr key={`${e.ts}-${i}`} className={WARNING_EVENTS.has(e.event) ? 'bg-amber-50' : ''}>
                <td className="py-1.5 pr-3 whitespace-nowrap text-xs text-gray-600">{dateFmt.format(new Date(e.ts * 1000))}</td>
                <td className="py-1.5 pr-3">{eventLabel(e.event)}</td>
                <td className="py-1.5 pr-3 text-xs">{e.actor ? (names.accounts[e.actor] ?? e.actor) : '–'}</td>
                <td className="py-1.5 pr-3 text-xs text-gray-700">{describeDetails(e, names)}</td>
                <td className="py-1.5 text-xs text-gray-500">{e.ip ?? ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {result?.more && (
        <button className="px-3 py-1.5 text-sm border border-gray-300 rounded hover:bg-gray-50" onClick={() => setLimit((l) => l + PAGE)}>
          Ältere Einträge laden
        </button>
      )}
    </div>
  );
}
