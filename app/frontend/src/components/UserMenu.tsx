import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, endMySignIn, listMySignIns, signOutAndReload, type SignIn } from '../api';
import { useAuth } from '../lib/auth';
import { ChangePasswordForm } from './AuthForms';
import Modal from './Modal';
import { ChevronDownIcon, UserIcon } from './Icons';

const dateFmt = new Intl.DateTimeFormat('de-DE', { dateStyle: 'short', timeStyle: 'short' });
const when = (ts: number) => dateFmt.format(new Date(ts * 1000));

export function SignInsDialog({ onClose }: { onClose: () => void }) {
  const [signins, setSignins] = useState<SignIn[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    listMySignIns()
      .then((r) => setSignins(r.signins))
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Fehler'));
  }, []);
  useEffect(load, [load]);

  const end = async (s: SignIn) => {
    if (s.current) {
      await signOutAndReload();
      return;
    }
    try {
      await endMySignIn(s.id);
      load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Fehler');
    }
  };

  return (
    <Modal title="Meine Anmeldungen" onClose={onClose}>
      <p className="text-sm text-gray-600 mb-3">
        Geräte, auf denen Sie angemeldet sind. Eine vergessene Anmeldung, etwa an einem fremden Rechner, lässt sich hier
        beenden.
      </p>
      {error && <p className="text-sm text-red-700 mb-2">{error}</p>}
      {!signins && !error && <p className="text-sm text-gray-500">Lädt …</p>}
      <ul className="divide-y divide-gray-200">
        {signins?.map((s) => (
          <li key={s.id} className="py-2 flex items-start justify-between gap-3">
            <div className="text-sm">
              <div className="font-medium text-gray-900">
                {s.device}
                {s.current && <span className="ml-2 text-xs text-primary-700">(dieses Gerät)</span>}
              </div>
              <div className="text-xs text-gray-500">
                {s.ip} · angemeldet {when(s.created_at)} · zuletzt aktiv {when(s.last_seen)}
              </div>
              <div className="text-xs text-gray-500">
                {s.remember && s.expires_at ? `angemeldet bleiben bis ${when(s.expires_at)}` : 'bis der Browser geschlossen wird'}
              </div>
            </div>
            <button onClick={() => void end(s)} className="shrink-0 px-2 py-1 text-xs text-red-700 hover:bg-red-50 rounded">
              {s.current ? 'Abmelden' : 'Beenden'}
            </button>
          </li>
        ))}
      </ul>
    </Modal>
  );
}

/** Name of the signed-in person with password change, sign-ins and sign-out (header). */
export default function UserMenu({ onAdmin }: { onAdmin?: () => void }) {
  const { status } = useAuth();
  const [open, setOpen] = useState(false);
  const [dialog, setDialog] = useState<'password' | 'signins' | null>(null);
  const [changed, setChanged] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [open]);

  const account = status?.account;
  if (!account) return null;
  const choose = (d: 'password' | 'signins') => {
    setOpen(false);
    setChanged(false);
    setDialog(d);
  };

  return (
    <div className="relative" ref={ref}>
      <button
        onClick={() => setOpen((o) => !o)}
        className="px-3 py-1.5 text-sm text-gray-600 hover:text-gray-900 hover:bg-gray-100 rounded-lg"
        aria-haspopup="menu"
        aria-expanded={open}
      >
        <span className="inline-flex items-center gap-1.5">
          <UserIcon /> {account.display_name} <ChevronDownIcon />
        </span>
      </button>
      {open && (
        <div role="menu" className="absolute right-0 mt-1 w-60 bg-white border border-gray-200 rounded-lg shadow-lg z-40 py-1 text-sm">
          <div className="px-3 py-2 text-xs text-gray-500 border-b border-gray-100">
            {account.username} · {account.role === 'admin' ? 'Administrator' : 'Nutzer'}
          </div>
          {account.role === 'admin' && onAdmin && (
            <button
              role="menuitem"
              onClick={() => {
                setOpen(false);
                onAdmin();
              }}
              className="w-full text-left px-3 py-2 hover:bg-gray-50"
            >
              Verwaltung
            </button>
          )}
          <button role="menuitem" onClick={() => choose('password')} className="w-full text-left px-3 py-2 hover:bg-gray-50">
            Passwort ändern
          </button>
          <button role="menuitem" onClick={() => choose('signins')} className="w-full text-left px-3 py-2 hover:bg-gray-50">
            Meine Anmeldungen
          </button>
          <button
            role="menuitem"
            onClick={() => void signOutAndReload()}
            className="w-full text-left px-3 py-2 hover:bg-gray-50 border-t border-gray-100"
          >
            Abmelden
          </button>
        </div>
      )}
      {dialog === 'password' && (
        <Modal title="Passwort ändern" onClose={() => setDialog(null)}>
          {changed ? (
            <p className="text-sm text-green-700">Das Passwort wurde geändert. Andere Anmeldungen wurden beendet.</p>
          ) : (
            <ChangePasswordForm reason={null} onDone={() => setChanged(true)} onCancel={() => setDialog(null)} />
          )}
        </Modal>
      )}
      {dialog === 'signins' && <SignInsDialog onClose={() => setDialog(null)} />}
    </div>
  );
}
