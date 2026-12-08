import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { authStore } from '../../lib/auth';
import AdminPage from './AdminPage';

const account = (username: string, display_name: string, extra: Record<string, unknown> = {}) => ({
  username,
  display_name,
  role: 'user',
  disabled: false,
  created_at: 1,
  password_changed_at: 1,
  password_change: null,
  one_time_expires_at: null,
  wait_until: null,
  last_sign_in_at: null,
  signins: 0,
  groups: [],
  ...extra,
});
const accounts = [
  account('admin', 'Admin', { role: 'admin', groups: ['g-bau'] }),
  account('kschulz', 'Karin Schulz', { password_change: 'one_time', one_time_expires_at: 1_796_000_000 }),
];
const groups = [{ id: 'g-bau', name: 'Bauamt', retention_days: 7, retention_custom: null, members: ['admin'], session_count: 4, created_at: 1 }];

const api = {
  createAccount: vi.fn(async () => ({ account: account('hmeier', 'H. Meier'), one_time_password: 'Ab3dEf7hJk2m' })),
  updateAccount: vi.fn(async () => ({})),
  setGroupMembers: vi.fn(async () => groups[0]),
  retentionPreview: vi.fn(async () => ({ days: 3, would_delete: 2, titles: ['Alt 1', 'Alt 2'] })),
  updateGroup: vi.fn(async () => groups[0]),
  deleteGroup: vi.fn(async () => ({ deleted: 'g-bau', sessions: 4 })),
  listAudit: vi.fn(async (_filter: Record<string, unknown>) => ({
    entries: [
      { ts: 1_796_000_000, event: 'group_member_added', actor: 'admin', ip: '10.0.0.1', account: 'kschulz', group: 'g-bau' },
      { ts: 1_795_999_000, event: 'login_failed', actor: null, ip: '10.0.0.9', account: 'kschulz' },
    ],
    more: false,
  })),
};
vi.mock('../../api', () => ({
  ApiError: class extends Error {},
  listAccounts: async () => ({ accounts }),
  listAdminGroups: async () => ({ groups, retention_default: 7, retention_max: 30 }),
  createAccount: (...a: unknown[]) => api.createAccount(...(a as [])),
  updateAccount: (...a: unknown[]) => api.updateAccount(...(a as [])),
  resetAccount: vi.fn(),
  deleteAccount: vi.fn(),
  accountSignIns: vi.fn(async () => ({ signins: [] })),
  endSignIn: vi.fn(),
  createGroup: vi.fn(),
  updateGroup: (...a: unknown[]) => api.updateGroup(...(a as [])),
  setGroupMembers: (...a: unknown[]) => api.setGroupMembers(...(a as [])),
  retentionPreview: (...a: unknown[]) => api.retentionPreview(...(a as [])),
  deleteGroup: (...a: unknown[]) => api.deleteGroup(...(a as [])),
  listAudit: (f: Record<string, unknown>) => api.listAudit(f),
}));

async function open(tab: 'konten' | 'gruppen' | 'protokoll') {
  await act(async () => {
    render(<AdminPage tab={tab} onTab={() => undefined} />);
  });
}

describe('Verwaltung (requirement 31 block 4)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authStore.reset();
    authStore.set({
      signed_in: true,
      remember_days: 30,
      https_ok: true,
      account: { username: 'admin', display_name: 'Admin', role: 'admin', password_change: null },
      password_change: null,
    });
  });

  it('is only for administrators', async () => {
    authStore.set({
      signed_in: true,
      remember_days: 30,
      https_ok: true,
      account: { username: 'kschulz', display_name: 'Karin Schulz', role: 'user', password_change: null },
      password_change: null,
    });
    await open('konten');
    expect(screen.getByText(/nur Administratoren/)).toBeTruthy();
  });

  it('lists accounts and shows the one-time password of a new one once', async () => {
    await open('konten');
    expect(screen.getByText('Karin Schulz')).toBeTruthy();
    expect(screen.getByText(/Einmalpasswort offen bis/)).toBeTruthy();
    expect(screen.getByText('keine')).toBeTruthy(); // Karin is in no group
    fireEvent.change(screen.getByPlaceholderText('mmustermann'), { target: { value: 'hmeier' } });
    fireEvent.change(screen.getByPlaceholderText('Max Mustermann'), { target: { value: 'H. Meier' } });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Konto anlegen' }));
    });
    expect(api.createAccount).toHaveBeenCalledWith({ username: 'hmeier', display_name: 'H. Meier', role: 'user' });
    expect(screen.getByLabelText('Einmalpasswort', { selector: 'code' }).textContent).toBe('Ab3dEf7hJk2m');
  });

  it('locking asks first', async () => {
    await open('konten');
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    const row = screen.getByText('Karin Schulz').closest('tr')!;
    await act(async () => {
      fireEvent.click(within(row).getByRole('button', { name: 'sperren' }));
    });
    expect(api.updateAccount).toHaveBeenCalledWith('kschulz', { disabled: true });
  });

  it('edits members and warns before a shorter retention deletes sessions', async () => {
    await open('gruppen');
    fireEvent.click(screen.getByRole('button', { name: /Bauamt/ }));
    fireEvent.click(screen.getByLabelText('Karin Schulz ist Mitglied'));
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Mitglieder speichern' }));
    });
    expect(api.setGroupMembers).toHaveBeenCalledWith('g-bau', ['admin', 'kschulz']);

    fireEvent.click(screen.getByLabelText(/Standard \(7 Tage\)/));
    fireEvent.change(screen.getByLabelText('Aufbewahrung in Tagen'), { target: { value: '3' } });
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Aufbewahrung speichern' }));
    });
    expect(confirm.mock.calls[0]?.[0]).toMatch(/2 Sitzung\(en\) gelöscht:\nAlt 1\nAlt 2/);
    expect(api.updateGroup).not.toHaveBeenCalled();
    confirm.mockReturnValue(true);
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Aufbewahrung speichern' }));
    });
    expect(api.updateGroup).toHaveBeenCalledWith('g-bau', { retention_days: 3 });

    const dissolve = screen.getByRole('button', { name: 'Endgültig auflösen' }) as HTMLButtonElement;
    expect(dissolve.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText('Name der Gruppe zum Bestätigen'), { target: { value: 'Bauamt' } });
    expect(dissolve.disabled).toBe(false);
  });

  it('shows the audit log with names and filters it', async () => {
    await open('protokoll');
    expect(screen.getByRole('cell', { name: 'Mitglied aufgenommen' })).toBeTruthy();
    expect(screen.getByText('Karin Schulz (kschulz) · Gruppe „Bauamt“')).toBeTruthy();
    expect(screen.getByRole('cell', { name: 'Anmeldung fehlgeschlagen' }).closest('tr')!.className).toContain('bg-amber-50');
    await act(async () => {
      fireEvent.change(screen.getByLabelText('Nach Person filtern'), { target: { value: 'kschulz' } });
    });
    expect(api.listAudit).toHaveBeenLastCalledWith(expect.objectContaining({ actor: 'kschulz', limit: 200 }));
    await act(async () => {
      fireEvent.change(screen.getByLabelText('von Datum'), { target: { value: '2026-12-01' } });
    });
    const since = api.listAudit.mock.calls[api.listAudit.mock.calls.length - 1]?.[0]?.since as number;
    expect(new Date(since * 1000).getDate()).toBe(1);
  });
});
