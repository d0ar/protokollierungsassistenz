import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  ApiError,
  accountSignIns,
  createAccount,
  deleteAccount,
  endSignIn,
  resetAccount,
  updateAccount,
  type AdminAccount,
  type AdminGroup,
  type SignIn,
} from '../../api';
import Modal from '../Modal';
import { CheckIcon } from '../Icons';

const dateFmt = new Intl.DateTimeFormat('de-DE', { dateStyle: 'short', timeStyle: 'short' });
const when = (ts: number | null | undefined) => (ts ? dateFmt.format(new Date(ts * 1000)) : '–');
const message = (e: unknown) => (e instanceof ApiError || e instanceof Error ? e.message : 'Fehler');

const input = 'px-2 py-1.5 text-sm border border-gray-300 rounded';
const primary = 'px-3 py-1.5 text-sm bg-primary-600 text-white rounded hover:bg-primary-700 disabled:opacity-50';
const link = 'text-xs text-primary-700 hover:underline';

function status(a: AdminAccount): { text: string; tone: 'ok' | 'warn' | 'off' } {
  if (a.disabled) return { text: 'gesperrt', tone: 'off' };
  if (a.wait_until) return { text: `Wartezeit bis ${when(a.wait_until)}`, tone: 'warn' };
  if (a.password_change === 'one_time') return { text: `Einmalpasswort offen bis ${when(a.one_time_expires_at)}`, tone: 'warn' };
  if (a.password_change === 'expired') return { text: 'Passwort abgelaufen', tone: 'warn' };
  return { text: 'aktiv', tone: 'ok' };
}

/** Shows a one-time password exactly once. */
function OneTimeDialog({ account, password, onClose }: { account: string; password: string; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  return (
    <Modal title="Einmalpasswort" onClose={onClose} footer={<button className={primary} onClick={onClose}>Notiert, schließen</button>}>
      <p className="text-sm text-gray-700">
        Einmalpasswort für <strong>{account}</strong>. Es wird <strong>nur jetzt</strong> angezeigt, gilt 7 Tage und muss
        bei der ersten Anmeldung durch ein eigenes Passwort ersetzt werden. Bitte persönlich oder telefonisch weitergeben.
      </p>
      <div className="mt-3 flex items-center gap-2">
        <code className="flex-1 text-lg tracking-wider bg-gray-100 rounded px-3 py-2 select-all" aria-label="Einmalpasswort">
          {password}
        </code>
        <button
          className="inline-flex items-center gap-1 px-2 py-1 text-sm border border-gray-300 rounded hover:bg-gray-50"
          onClick={() => {
            void navigator.clipboard?.writeText(password).then(() => setCopied(true));
          }}
        >
          {copied ? (
            <>
              <CheckIcon /> kopiert
            </>
          ) : (
            'Kopieren'
          )}
        </button>
      </div>
    </Modal>
  );
}

function SignInsDialog({ account, onClose }: { account: AdminAccount; onClose: () => void }) {
  const [signins, setSignins] = useState<SignIn[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(
    () => accountSignIns(account.username).then((r) => setSignins(r.signins)).catch((e) => setError(message(e))),
    [account.username],
  );
  useEffect(() => {
    void load();
  }, [load]);
  return (
    <Modal title={`Anmeldungen von ${account.display_name}`} onClose={onClose}>
      {error && <p className="text-sm text-red-700">{error}</p>}
      {signins?.length === 0 && <p className="text-sm text-gray-500">Keine aktiven Anmeldungen.</p>}
      <ul className="divide-y divide-gray-200">
        {signins?.map((s) => (
          <li key={s.id} className="py-2 flex items-start justify-between gap-3 text-sm">
            <div>
              <div className="font-medium">{s.device}</div>
              <div className="text-xs text-gray-500">
                {s.ip} · angemeldet {when(s.created_at)} · zuletzt aktiv {when(s.last_seen)}
                {s.remember && s.expires_at ? ` · bleibt bis ${when(s.expires_at)}` : ''}
              </div>
            </div>
            <button
              className="text-xs text-red-700 hover:bg-red-50 px-2 py-1 rounded"
              onClick={() => endSignIn(s.id).then(load, (e) => setError(message(e)))}
            >
              Beenden
            </button>
          </li>
        ))}
      </ul>
    </Modal>
  );
}

function EditDialog({ account, onClose, onSaved }: { account: AdminAccount; onClose: () => void; onSaved: () => void }) {
  const [name, setName] = useState(account.display_name);
  const [role, setRole] = useState(account.role);
  const [error, setError] = useState<string | null>(null);
  const save = async () => {
    try {
      await updateAccount(account.username, { display_name: name, role });
      onSaved();
      onClose();
    } catch (e) {
      setError(message(e));
    }
  };
  return (
    <Modal
      title={`Konto ${account.username}`}
      onClose={onClose}
      footer={
        <>
          <button className="px-3 py-1.5 text-sm text-gray-700 hover:bg-gray-100 rounded" onClick={onClose}>
            Abbrechen
          </button>
          <button className={primary} onClick={() => void save()}>
            Speichern
          </button>
        </>
      }
    >
      <div className="space-y-3">
        <label className="block text-sm">
          Anzeigename
          <input className={`${input} block w-full mt-1`} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="block text-sm">
          Rolle
          <select className={`${input} block w-full mt-1 bg-white`} value={role} onChange={(e) => setRole(e.target.value as 'admin' | 'user')}>
            <option value="user">Nutzer</option>
            <option value="admin">Administrator (sieht alle Sitzungen)</option>
          </select>
        </label>
        {error && <p className="text-sm text-red-700">{error}</p>}
      </div>
    </Modal>
  );
}

interface Props {
  accounts: AdminAccount[];
  groups: AdminGroup[];
  me: string;
  reload: () => void;
}

export default function AccountsTab({ accounts, groups, me, reload }: Props) {
  const [username, setUsername] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [role, setRole] = useState<'user' | 'admin'>('user');
  const [error, setError] = useState<string | null>(null);
  const [oneTime, setOneTime] = useState<{ account: string; password: string } | null>(null);
  const [editing, setEditing] = useState<AdminAccount | null>(null);
  const [showSignIns, setShowSignIns] = useState<AdminAccount | null>(null);
  const groupName = (id: string) => groups.find((g) => g.id === id)?.name ?? id;

  const act = async (fn: () => Promise<unknown>) => {
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(message(e));
    }
    reload();
  };

  const create = async (e: FormEvent) => {
    e.preventDefault();
    await act(async () => {
      const r = await createAccount({ username, display_name: displayName, role });
      setOneTime({ account: r.account.username, password: r.one_time_password });
      setUsername('');
      setDisplayName('');
      setRole('user');
    });
  };

  return (
    <div className="space-y-4">
      <form onSubmit={create} className="flex flex-wrap items-end gap-3 bg-gray-50 border border-gray-200 rounded-lg p-3">
        <label className="text-xs text-gray-600">
          Windows-Anmeldename
          <input className={`${input} block mt-1`} value={username} onChange={(e) => setUsername(e.target.value)} placeholder="mmustermann" required />
        </label>
        <label className="text-xs text-gray-600">
          Anzeigename
          <input className={`${input} block mt-1`} value={displayName} onChange={(e) => setDisplayName(e.target.value)} placeholder="Max Mustermann" />
        </label>
        <label className="text-xs text-gray-600">
          Rolle
          <select className={`${input} block mt-1 bg-white`} value={role} onChange={(e) => setRole(e.target.value as 'user' | 'admin')}>
            <option value="user">Nutzer</option>
            <option value="admin">Administrator</option>
          </select>
        </label>
        <button type="submit" className={primary} disabled={!username.trim()}>
          Konto anlegen
        </button>
        <p className="text-xs text-gray-500 basis-full">
          Neue Konten bekommen ein Einmalpasswort. Gruppen werden im Reiter „Gruppen“ zugeordnet.
        </p>
      </form>
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-xs text-gray-500 border-b border-gray-200">
            <th className="py-2 pr-3 font-medium">Person</th>
            <th className="py-2 pr-3 font-medium">Rolle</th>
            <th className="py-2 pr-3 font-medium">Gruppen</th>
            <th className="py-2 pr-3 font-medium">Status</th>
            <th className="py-2 pr-3 font-medium">Letzte Anmeldung</th>
            <th className="py-2 font-medium">Aktionen</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100">
          {accounts.map((a) => {
            const st = status(a);
            return (
              <tr key={a.username} className={a.disabled ? 'text-gray-400' : ''}>
                <td className="py-2 pr-3">
                  <div className="font-medium">{a.display_name}</div>
                  <div className="text-xs text-gray-500">
                    {a.username}
                    {a.username === me && ' (Sie)'}
                  </div>
                </td>
                <td className="py-2 pr-3">{a.role === 'admin' ? 'Administrator' : 'Nutzer'}</td>
                <td className="py-2 pr-3 text-xs">{a.groups.length ? a.groups.map(groupName).join(', ') : <span className="text-amber-700">keine</span>}</td>
                <td className="py-2 pr-3">
                  <span
                    className={`text-xs px-2 py-0.5 rounded-full ${
                      st.tone === 'ok' ? 'bg-green-50 text-green-800' : st.tone === 'warn' ? 'bg-amber-50 text-amber-800' : 'bg-gray-100 text-gray-500'
                    }`}
                  >
                    {st.text}
                  </span>
                </td>
                <td className="py-2 pr-3 text-xs">
                  {when(a.last_sign_in_at)}
                  {a.signins > 0 && (
                    <button className={`${link} block`} onClick={() => setShowSignIns(a)}>
                      {a.signins} aktiv
                    </button>
                  )}
                </td>
                <td className="py-2">
                  <div className="flex flex-wrap gap-x-3 gap-y-1">
                    <button className={link} onClick={() => setEditing(a)}>
                      bearbeiten
                    </button>
                    <button
                      className={link}
                      onClick={() =>
                        window.confirm(`Passwort von ${a.display_name} zurücksetzen? Alle Anmeldungen enden.`) &&
                        void act(async () => {
                          const r = await resetAccount(a.username);
                          setOneTime({ account: a.username, password: r.one_time_password });
                        })
                      }
                    >
                      Passwort zurücksetzen
                    </button>
                    <button
                      className={link}
                      onClick={() =>
                        (a.disabled || window.confirm(`${a.display_name} sperren? Alle Anmeldungen enden sofort.`)) &&
                        void act(() => updateAccount(a.username, { disabled: !a.disabled }))
                      }
                    >
                      {a.disabled ? 'entsperren' : 'sperren'}
                    </button>
                    {a.disabled && (
                      <button
                        className="text-xs text-red-700 hover:underline"
                        onClick={() =>
                          window.confirm(`Konto ${a.username} endgültig löschen?`) && void act(() => deleteAccount(a.username))
                        }
                      >
                        löschen
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {oneTime && <OneTimeDialog {...oneTime} onClose={() => setOneTime(null)} />}
      {editing && <EditDialog account={editing} onClose={() => setEditing(null)} onSaved={reload} />}
      {showSignIns && (
        <SignInsDialog
          account={showSignIns}
          onClose={() => {
            setShowSignIns(null);
            reload();
          }}
        />
      )}
    </div>
  );
}
