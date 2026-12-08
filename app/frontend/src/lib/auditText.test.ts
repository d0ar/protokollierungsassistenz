import { describe, expect, it } from 'vitest';
import { describeDetails, eventLabel } from './auditText';

const names = { groups: { 'g-1': 'Bauamt', 'g-2': 'Jugendamt' }, accounts: { kschulz: 'Karin Schulz' } };
const entry = (event: string, details: Record<string, unknown> = {}) => ({ ts: 1, event, actor: 'admin', ip: '10.0.0.1', ...details });

describe('Änderungsprotokoll texts', () => {
  it('labels events in German and keeps unknown ones', () => {
    expect(eventLabel('admin_session_access')).toBe('Administrator öffnet Sitzung einer fremden Gruppe');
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
});
