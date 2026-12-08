/**
 * Sign-in state of this tab (ADR-0010).
 *
 * The API layer reports a lost sign-in (401) or a due password change (403) here and
 * waits until the person has signed in again in the dialog over the page; then the
 * request is repeated. Unsaved work, running uploads and live recordings therefore
 * survive an expired sign-in.
 */

import { useSyncExternalStore } from 'react';

export type PasswordChange = 'one_time' | 'expired' | null;

export interface Account {
  username: string;
  display_name: string;
  role: 'admin' | 'user';
  password_change: PasswordChange;
}

export interface AuthStatus {
  signed_in: boolean;
  setup_required?: boolean;
  remember_days: number;
  https_ok: boolean;
  account?: Account;
  password_change?: PasswordChange;
  signin?: { id: string; remember: boolean; expires_at: number | null };
}

export interface AuthSnapshot {
  status: AuthStatus | null;
  /** the sign-in ended while the app was in use: show the sign-in dialog */
  expired: boolean;
  /** counts successful sign-ins; streams (SSE) reconnect when it changes */
  epoch: number;
}

let snapshot: AuthSnapshot = { status: null, expired: false, epoch: 0 };
const listeners = new Set<() => void>();
let waiters: (() => void)[] = [];

function update(next: Partial<AuthSnapshot>): void {
  snapshot = { ...snapshot, ...next };
  listeners.forEach((l) => l());
}

export const authStore = {
  get: (): AuthSnapshot => snapshot,
  subscribe(listener: () => void): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  /** Status from the server (first load, after sign-in or password change). */
  set(status: AuthStatus): void {
    const ready = status.signed_in && !status.password_change;
    update({ status, expired: false, epoch: ready ? snapshot.epoch + 1 : snapshot.epoch });
    if (ready) {
      const pending = waiters;
      waiters = [];
      pending.forEach((resolve) => resolve());
    }
  },
  /** Back to the start (tests). */
  reset(): void {
    waiters = [];
    update({ status: null, expired: false, epoch: 0 });
  },
  /** The server no longer accepts this tab's sign-in. */
  markExpired(): void {
    if (!snapshot.expired) update({ expired: true });
  },
  /** The server wants a new password first (it expired while the app was open). */
  markPasswordChange(): void {
    const status = snapshot.status;
    if (status && !status.password_change) update({ status: { ...status, password_change: 'expired' } });
  },
};

/** Resolves once the person is signed in again (see authStore.set). */
export function waitForSignIn(reason: 'signed_out' | 'password_change'): Promise<void> {
  if (reason === 'signed_out') authStore.markExpired();
  else authStore.markPasswordChange();
  return new Promise((resolve) => waiters.push(resolve));
}

export function useAuth(): AuthSnapshot {
  return useSyncExternalStore(authStore.subscribe, authStore.get);
}

/** Rules of the IT department, mirrored from the backend (auth.password_problems) for live feedback. */
export function passwordRules(password: string): { label: string; ok: boolean }[] {
  return [
    { label: 'mindestens 8 Zeichen', ok: password.length >= 8 },
    { label: 'ein Großbuchstabe', ok: /[A-ZÄÖÜ]/.test(password) },
    { label: 'ein Kleinbuchstabe', ok: /[a-zäöüß]/.test(password) },
    { label: 'eine Ziffer', ok: /\d/.test(password) },
  ];
}
