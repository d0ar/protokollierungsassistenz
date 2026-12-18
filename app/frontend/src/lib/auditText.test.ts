import { describe, expect, it } from 'vitest';
import { describeDetails, eventLabel } from './auditText';

const names = { groups: { 'g-1': 'Bauamt', 'g-2': 'Jugendamt' }, accounts: { kschulz: 'Karin Schulz' } };
const entry = (event: string, details: Record<string, unknown> = {}) => ({ ts: 1, event, actor: 'admin', ip: '10.0.0.1', ...details });

describe('Änderungsprotokoll texts', () => {
  it('labels events in German and keeps unknown ones', () => {
    expect(eventLabel('admin_session_access')).toBe('Administrator greift auf Sitzung einer fremden Gruppe zu');
    expect(eventLabel('something_new')).toBe('something_new');
  });

  it('names people and groups instead of IDs', () => {
    expect(describeDetails(entry('group_member_added', { account: 'kschulz', group: 'g-2' }), names)).toBe(
      'Karin Schulz (kschulz) · Gruppe „Jugendamt“',
    );
    expect(describeDetails(entry('session_moved', { title: 'Kreistag', from_group: 'g-1', to_group: 'g-2', to_group_name: 'Jugendamt' }), names)).toBe(
      '„Kreistag“ · Bauamt → Jugendamt',
    );
    expect(describeDetails(entry('account_updated', { account: 'kschulz', disabled: true }), names)).toBe('Karin Schulz (kschulz) · gesperrt');
    expect(describeDetails(entry('login_throttled', { account: 'hmeier', wait_seconds: 120 }), names)).toBe(
      'Benutzername „hmeier“ · Wartezeit 2 min',
    );
    expect(describeDetails(entry('group_deleted', { name: 'Jugendamt', sessions: 3 }), names)).toBe('Gruppe „Jugendamt“ · 3 Sitzung(en) gelöscht');
    expect(describeDetails(entry('protocol_type_changed', { group: 'g-1', fields: ['prompt_top'] }), names)).toBe(
      'Gruppe „Bauamt“ · Prompt pro TOP',
    );
  });

  it('describes administrators in foreign groups, deletions and the clean-up', () => {
    const open = entry('admin_session_access', { title: 'Kreistag', group: 'g-2', path: '/api/sessions/abc' });
    expect(describeDetails(open, names)).toBe('„Kreistag“ · Gruppe „Jugendamt“');
    const download = entry('admin_session_access', { title: 'Kreistag', group: 'g-2', path: '/api/sessions/abc/audio' });
    expect(describeDetails(download, names)).toBe('„Kreistag“ · Gruppe „Jugendamt“ · zuerst: Ton');
    expect(describeDetails(entry('admin_group_access', { group: 'g-1', path: '/api/groups/g-1/speaker-profiles' }), names)).toBe(
      'Gruppe „Bauamt“ · zuerst: Sprecherprofile',
    );
    expect(describeDetails(entry('admin_session_list', { groups: ['g-1', 'g-2'], group_names: ['Bauamt', 'Jugendamt'], sessions: 4 }), names)).toBe(
      '„Bauamt“, „Jugendamt“ · 4 Sitzung(en)',
    );
    expect(describeDetails(entry('session_expired', { title: 'Bauausschuss', group: 'g-1', retention_days: 7 }), names)).toBe(
      '„Bauausschuss“ · Gruppe „Bauamt“ · Frist 7 Tage',
    );
    expect(describeDetails(entry('account_deleted', { account: 'hmeier' }), names)).toBe('hmeier');
    expect(describeDetails(entry('audit_purged', { files: ['2025-11.jsonl'] }), names)).toBe('2025-11');
    expect(describeDetails(entry('audit_purged', { entries: 12 }), names)).toBe('12 Einträge');
    expect(describeDetails(entry('audit_purged', { entries: 1 }), names)).toBe('1 Eintrag');
  });
});
