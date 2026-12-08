import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { getSession } from '../api';
import { authStore, passwordRules, waitForSignIn, type AuthStatus } from './auth';

const signedIn: AuthStatus = {
  signed_in: true,
  remember_days: 30,
  https_ok: true,
  account: { username: 'kschulz', display_name: 'Karin Schulz', role: 'user', password_change: null },
  password_change: null,
};

function reply(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

describe('sign-in state (ADR-0010)', () => {
  beforeEach(() => authStore.reset());
  afterEach(() => vi.unstubAllGlobals());

  it('waits for a new sign-in and counts it', async () => {
    authStore.set(signedIn);
    expect(authStore.get().epoch).toBe(1);
    let done = false;
    const waiting = waitForSignIn('signed_out').then(() => (done = true));
    expect(authStore.get().expired).toBe(true);
    await Promise.resolve();
    expect(done).toBe(false);
    authStore.set(signedIn);
    await waiting;
    expect(done).toBe(true);
    expect(authStore.get()).toMatchObject({ expired: false, epoch: 2 });
  });

  it('a due password change keeps the requests waiting until it is done', async () => {
    authStore.set(signedIn);
    let done = false;
    const waiting = waitForSignIn('password_change').then(() => (done = true));
    expect(authStore.get().status?.password_change).toBe('expired');
    authStore.set({ ...signedIn, password_change: 'expired' }); // signed in again, change still due
    await Promise.resolve();
    expect(done).toBe(false);
    authStore.set(signedIn);
    await waiting;
    expect(done).toBe(true);
  });

  it('repeats a request refused for an expired sign-in once signed in again', async () => {
    authStore.set(signedIn);
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(reply(401, { detail: { message: 'Bitte anmelden.', code: 'signed_out' } }))
      .mockResolvedValueOnce(reply(200, { id: 's1' }));
    vi.stubGlobal('fetch', fetchMock);
    const result = getSession('s1');
    await vi.waitFor(() => expect(authStore.get().expired).toBe(true));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0]?.[1]).toMatchObject({ credentials: 'include' });
    authStore.set(signedIn);
    await expect(result).resolves.toEqual({ id: 's1' });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('other refusals are plain errors', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(reply(403, { detail: { message: 'Nur für Administratoren.', code: 'admin_only' } })));
    await expect(getSession('s1')).rejects.toMatchObject({ status: 403, message: 'Nur für Administratoren.' });
    expect(authStore.get().expired).toBe(false);
  });

  it('mirrors the password rules of the IT department', () => {
    expect(passwordRules('Kiefer-Grün7').every((r) => r.ok)).toBe(true);
    expect(passwordRules('kiefer').filter((r) => !r.ok).map((r) => r.label)).toEqual([
      'mindestens 8 Zeichen',
      'ein Großbuchstabe',
      'eine Ziffer',
    ]);
  });
});
