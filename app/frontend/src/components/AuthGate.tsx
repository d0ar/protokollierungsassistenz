import { useEffect, useState, type ReactNode } from 'react';
import { getAuthStatus, signOutAndReload } from '../api';
import { authStore, useAuth } from '../lib/auth';
import { resolveAsset } from '../lib/theme';
import { useTheme } from '../lib/ThemeContext';
import { ChangePasswordForm, SignInForm } from './AuthForms';

/** Centered card in the corporate design, for the pages before the app. */
function Card({ title, children }: { title: string; children: ReactNode }) {
  const theme = useTheme();
  return (
    <div className="min-h-screen bg-surface flex items-center justify-center p-4">
      <div className="w-full max-w-sm bg-white rounded-xl shadow-lg border border-gray-200 p-6 space-y-5">
        <div className="flex flex-col items-center gap-2 text-center">
          {theme.logo && (
            <img src={resolveAsset(theme.logo.src)} alt={theme.logo.alt ?? ''} style={{ height: theme.logo.height ?? 40 }} />
          )}
          <h1 className="font-heading font-semibold text-lg text-gray-900">{theme.app_name}</h1>
          <p className="text-sm text-gray-600">{title}</p>
        </div>
        {children}
      </div>
    </div>
  );
}

function Overlay({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/40 p-4">
      <div role="dialog" aria-modal="true" aria-label={title} className="w-full max-w-sm bg-white rounded-xl shadow-xl p-6 space-y-4">
        <h2 className="font-semibold text-gray-900">{title}</h2>
        {children}
      </div>
    </div>
  );
}

/**
 * Before the app: sign-in page, first password, hint for the first administrator.
 * Once the app is shown it stays mounted; an expired sign-in or a due password change
 * then opens a dialog over it, and waiting requests continue afterwards (lib/auth.ts).
 */
export default function AuthGate({ children }: { children: ReactNode }) {
  const { status, expired } = useAuth();
  const [entered, setEntered] = useState(false);
  const [unreachable, setUnreachable] = useState(false);

  useEffect(() => {
    getAuthStatus()
      .then(authStore.set)
      .catch(() => setUnreachable(true));
  }, []);

  const ready = !!status?.signed_in && !status.password_change;
  useEffect(() => {
    if (ready) setEntered(true);
  }, [ready]);

  if (!entered) {
    if (unreachable) {
      return (
        <Card title="Anmeldung">
          <p className="text-sm text-red-700">Der Server ist nicht erreichbar. Bitte später erneut versuchen.</p>
        </Card>
      );
    }
    if (!status) return <div className="min-h-screen bg-surface" />;
    if (!status.signed_in) {
      return (
        <Card title="Bitte anmelden">
          <SignInForm status={status} />
        </Card>
      );
    }
    if (status.password_change) {
      return (
        <Card title={`Neues Passwort für ${status.account?.display_name ?? ''}`}>
          <ChangePasswordForm reason={status.password_change} />
          <button onClick={() => void signOutAndReload()} className="w-full text-sm text-gray-500 hover:text-gray-800">
            Abmelden
          </button>
        </Card>
      );
    }
  }

  return (
    <>
      {children}
      {status && expired && (
        <Overlay title="Anmeldung abgelaufen">
          <p className="text-sm text-gray-700">
            Bitte erneut anmelden. Die Arbeit auf dieser Seite bleibt erhalten und wird danach gespeichert.
          </p>
          <SignInForm status={{ ...status, signed_in: false }} username={status.account?.username} />
          <button onClick={() => void signOutAndReload()} className="w-full text-sm text-gray-500 hover:text-gray-800">
            Als andere Person anmelden (nicht Gespeichertes geht verloren)
          </button>
        </Overlay>
      )}
      {status && !expired && status.signed_in && status.password_change && entered && (
        <Overlay title="Neues Passwort festlegen">
          <ChangePasswordForm reason={status.password_change} />
        </Overlay>
      )}
    </>
  );
}
