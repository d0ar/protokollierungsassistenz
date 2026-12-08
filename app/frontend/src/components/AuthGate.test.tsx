import { act, fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { authStore, type AuthStatus } from '../lib/auth';
import AuthGate from './AuthGate';

const getAuthStatus = vi.fn<() => Promise<AuthStatus>>();
const signIn = vi.fn<(u: string, p: string, r: boolean) => Promise<AuthStatus>>();
const changePassword = vi.fn<(c: string, n: string) => Promise<AuthStatus>>();
vi.mock('../api', () => ({
  ApiError: class extends Error {},
  getAuthStatus: () => getAuthStatus(),
  signIn: (u: string, p: string, r: boolean) => signIn(u, p, r),
  changePassword: (c: string, n: string) => changePassword(c, n),
  signOutAndReload: vi.fn(),
}));

const account = { username: 'kschulz', display_name: 'Karin Schulz', role: 'user' as const, password_change: null };
const signedOut: AuthStatus = { signed_in: false, setup_required: false, remember_days: 30, https_ok: true };
const signedIn: AuthStatus = { signed_in: true, remember_days: 30, https_ok: true, account, password_change: null };

async function renderGate(status: AuthStatus) {
  getAuthStatus.mockResolvedValue(status);
  await act(async () => {
    render(
      <AuthGate>
        <p>Die Anwendung</p>
      </AuthGate>,
    );
  });
}

describe('AuthGate (ADR-0010)', () => {
  beforeEach(() => {
    authStore.reset();
    vi.clearAllMocks();
  });

  it('asks for a sign-in before showing the app', async () => {
    await renderGate(signedOut);
    expect(screen.queryByText('Die Anwendung')).toBeNull();
    signIn.mockResolvedValue(signedIn);
    fireEvent.change(screen.getByPlaceholderText('Windows-Anmeldename'), { target: { value: 'kschulz' } });
    fireEvent.change(screen.getByLabelText('Passwort'), { target: { value: 'Kiefer-Grün7' } });
    fireEvent.click(screen.getByLabelText(/Angemeldet bleiben \(30 Tage/));
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Anmelden' }));
    });
    expect(signIn).toHaveBeenCalledWith('kschulz', 'Kiefer-Grün7', true);
    expect(screen.getByText('Die Anwendung')).toBeTruthy();
  });

  it('explains how the first administrator is created', async () => {
    await renderGate({ ...signedOut, setup_required: true });
    expect(screen.getByText('Es gibt noch kein Konto.')).toBeTruthy();
    expect(screen.getByText(/python -m auth admin/)).toBeTruthy();
  });

  it('refuses to send the password over http', async () => {
    await renderGate({ ...signedOut, https_ok: false });
    expect(screen.getByText(/nur über eine verschlüsselte Verbindung/)).toBeTruthy();
    expect((screen.getByRole('button', { name: 'Anmelden' }) as HTMLButtonElement).disabled).toBe(true);
  });

  it('the one-time password must be replaced first', async () => {
    await renderGate({ ...signedIn, password_change: 'one_time' });
    expect(screen.queryByText('Die Anwendung')).toBeNull();
    expect(screen.getByText(/Einmalpasswort durch ein eigenes/)).toBeTruthy();
    changePassword.mockResolvedValue(signedIn);
    fireEvent.change(screen.getByLabelText('Einmalpasswort'), { target: { value: 'Ab3dEf7hJk2m' } });
    fireEvent.change(screen.getByLabelText('Neues Passwort'), { target: { value: 'Kiefer-Grün7' } });
    fireEvent.change(screen.getByLabelText('Neues Passwort wiederholen'), { target: { value: 'Kiefer-Grün7' } });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Passwort speichern' }));
    });
    expect(changePassword).toHaveBeenCalledWith('Ab3dEf7hJk2m', 'Kiefer-Grün7');
    expect(screen.getByText('Die Anwendung')).toBeTruthy();
  });

  it('an expired sign-in opens a dialog over the app, which stays', async () => {
    await renderGate(signedIn);
    act(() => authStore.markExpired());
    expect(screen.getByText('Die Anwendung')).toBeTruthy();
    expect(screen.getByRole('dialog', { name: 'Anmeldung abgelaufen' })).toBeTruthy();
    expect((screen.getByDisplayValue('kschulz') as HTMLInputElement).readOnly).toBe(true);
    signIn.mockResolvedValue(signedIn);
    fireEvent.change(screen.getByLabelText('Passwort'), { target: { value: 'Kiefer-Grün7' } });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Anmelden' }));
    });
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByText('Die Anwendung')).toBeTruthy();
  });
});
