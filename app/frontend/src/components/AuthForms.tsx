import { useState, type FormEvent } from 'react';
import { ApiError, changePassword, signIn } from '../api';
import { authStore, passwordRules, type AuthStatus, type PasswordChange } from '../lib/auth';
import { CheckIcon, OpenIcon } from './Icons';

const inputClass =
  'w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary-500 focus:border-primary-500';
const buttonClass =
  'w-full px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 disabled:cursor-not-allowed';

function message(e: unknown): string {
  return e instanceof ApiError ? e.message : 'Unerwarteter Fehler';
}

interface SignInFormProps {
  status: AuthStatus;
  /** fixed user name (sign-in dialog after the sign-in expired) */
  username?: string;
  onSignedIn?: (status: AuthStatus) => void;
}

export function SignInForm({ status, username: fixedUser, onSignedIn }: SignInFormProps) {
  const [username, setUsername] = useState(fixedUser ?? '');
  const [password, setPassword] = useState('');
  const [remember, setRemember] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const next = await signIn(username, password, remember);
      setPassword('');
      onSignedIn?.(next);
      authStore.set(next);
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  };

  if (status.setup_required) {
    return (
      <div className="space-y-3 text-sm text-gray-700">
        <p className="font-medium text-gray-900">Es gibt noch kein Konto.</p>
        <p>Das erste Administratorkonto wird auf dem Server angelegt:</p>
        <pre className="bg-gray-100 rounded p-2 text-xs whitespace-pre-wrap">
          docker compose exec backend python -m auth admin &lt;windows-anmeldename&gt;
        </pre>
        <p>Der Befehl gibt ein Einmalpasswort aus. Danach diese Seite neu laden.</p>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      {!status.https_ok && (
        <p className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-lg p-3">
          Anmelden ist nur über eine verschlüsselte Verbindung (https) möglich. Bitte die https-Adresse der Anwendung
          verwenden.
        </p>
      )}
      <label className="block">
        <span className="block text-sm font-medium text-gray-700 mb-1">Benutzername</span>
        {fixedUser ? (
          <input className={`${inputClass} bg-gray-50`} value={fixedUser} readOnly autoComplete="username" name="username" />
        ) : (
          <input
            className={inputClass}
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="username"
            name="username"
            placeholder="Windows-Anmeldename"
            autoFocus
            required
          />
        )}
      </label>
      <label className="block">
        <span className="block text-sm font-medium text-gray-700 mb-1">Passwort</span>
        <input
          className={inputClass}
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="current-password"
          name="password"
          autoFocus={!!fixedUser}
          required
        />
      </label>
      {status.remember_days > 0 && (
        <label className="flex items-center gap-2 text-sm text-gray-700">
          <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
          Angemeldet bleiben ({status.remember_days} Tage, nur auf eigenen Geräten)
        </label>
      )}
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}
      <button type="submit" className={buttonClass} disabled={busy || !status.https_ok || !username || !password}>
        {busy ? 'Anmelden …' : 'Anmelden'}
      </button>
    </form>
  );
}

interface ChangePasswordFormProps {
  reason: PasswordChange;
  onDone?: () => void;
  onCancel?: () => void;
}

export function ChangePasswordForm({ reason, onDone, onCancel }: ChangePasswordFormProps) {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [repeat, setRepeat] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const rules = passwordRules(next);
  const valid = rules.every((r) => r.ok) && next === repeat && current.length > 0;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const status = await changePassword(current, next);
      authStore.set(status);
      onDone?.();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      {reason === 'one_time' && (
        <p className="text-sm text-gray-700">Bitte das Einmalpasswort durch ein eigenes Passwort ersetzen.</p>
      )}
      {reason === 'expired' && (
        <p className="text-sm text-gray-700">Das Passwort ist älter als ein Jahr. Bitte ein neues festlegen.</p>
      )}
      <label className="block">
        <span className="block text-sm font-medium text-gray-700 mb-1">
          {reason === 'one_time' ? 'Einmalpasswort' : 'Bisheriges Passwort'}
        </span>
        <input
          className={inputClass}
          type="password"
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
          autoComplete="current-password"
          autoFocus
          required
        />
      </label>
      <label className="block">
        <span className="block text-sm font-medium text-gray-700 mb-1">Neues Passwort</span>
        <input
          className={inputClass}
          type="password"
          value={next}
          onChange={(e) => setNext(e.target.value)}
          autoComplete="new-password"
          required
        />
      </label>
      <ul className="text-xs space-y-0.5" aria-label="Anforderungen an das Passwort">
        {rules.map((r) => (
          <li key={r.label} className={`flex items-center gap-1.5 ${r.ok ? 'text-green-700' : 'text-gray-500'}`}>
            {r.ok ? <CheckIcon /> : <OpenIcon />} <span>{r.label}</span>
          </li>
        ))}
        <li className="flex items-center gap-1.5 text-gray-500">
          <OpenIcon /> <span>kein häufig verwendetes Passwort, nicht das bisherige</span>
        </li>
      </ul>
      <label className="block">
        <span className="block text-sm font-medium text-gray-700 mb-1">Neues Passwort wiederholen</span>
        <input
          className={inputClass}
          type="password"
          value={repeat}
          onChange={(e) => setRepeat(e.target.value)}
          autoComplete="new-password"
          required
        />
        {repeat && next !== repeat && <span className="text-xs text-red-700">Die Eingaben stimmen nicht überein.</span>}
      </label>
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}
      <div className="flex gap-2">
        {onCancel && (
          <button type="button" onClick={onCancel} className="px-4 py-2 text-gray-700 hover:bg-gray-100 rounded-lg">
            Abbrechen
          </button>
        )}
        <button type="submit" className={buttonClass} disabled={busy || !valid}>
          {busy ? 'Speichern …' : 'Passwort speichern'}
        </button>
      </div>
      <p className="text-xs text-gray-500">Alle anderen Anmeldungen mit diesem Konto werden dabei beendet.</p>
    </form>
  );
}
