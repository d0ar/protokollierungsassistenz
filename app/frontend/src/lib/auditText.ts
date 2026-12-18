/**
 * Readable German texts for the entries of the Änderungsprotokoll (ADR-0010).
 */
import type { AuditEntry } from '../api';

export interface Names {
  groups: Record<string, string>;
  accounts: Record<string, string>;
}

export const EVENT_LABELS: Record<string, string> = {
  login: 'Anmeldung',
  login_failed: 'Anmeldung fehlgeschlagen',
  login_throttled: 'Wartezeit nach Fehlversuchen',
  logout: 'Abmeldung',
  signin_revoked: 'Anmeldung beendet',
  password_changed: 'Passwort geändert',
  account_created: 'Konto angelegt',
  account_updated: 'Konto geändert',
  account_reset: 'Passwort zurückgesetzt',
  account_deleted: 'Konto gelöscht',
  group_created: 'Gruppe angelegt',
  group_renamed: 'Gruppe umbenannt',
  group_retention_changed: 'Aufbewahrung geändert',
  group_member_added: 'Mitglied aufgenommen',
  group_member_removed: 'Mitglied entfernt',
  group_deleted: 'Gruppe aufgelöst',
  session_created: 'Sitzung angelegt',
  session_deleted: 'Sitzung gelöscht',
  session_moved: 'Sitzung verschoben',
  session_expired: 'Sitzung nach Ablauf der Frist gelöscht',
  sessions_migrated: 'Sitzungen übernommen',
  settings_migrated: 'Einstellungen übernommen',
  admin_session_access: 'Administrator greift auf Sitzung einer fremden Gruppe zu',
  admin_group_access: 'Administrator greift auf Einstellungen einer fremden Gruppe zu',
  admin_session_list: 'Administrator sieht Sitzungsliste fremder Gruppen',
  audit_purged: 'Alte Einträge des Änderungsprotokolls gelöscht',
  speaker_profile_created: 'Sprecherprofil angelegt',
  speaker_profile_deleted: 'Sprecherprofil gelöscht',
  speaker_profile_merged: 'Sprecherprofile zusammengeführt',
  protocol_type_created: 'Protokolltyp angelegt',
  protocol_type_changed: 'Protokolltyp geändert',
  protocol_type_deleted: 'Protokolltyp gelöscht',
  protocol_type_reset: 'Protokolltyp zurückgesetzt',
  protocol_type_default: 'Standard-Protokolltyp gewählt',
};

export const eventLabel = (event: string) => EVENT_LABELS[event] ?? event;

/** Security events that deserve attention in the list. */
export const WARNING_EVENTS = new Set([
  'login_failed',
  'login_throttled',
  'admin_session_access',
  'admin_group_access',
  'group_deleted',
  'account_reset',
]);

/** First request of an administrator's access, if it was not simply opening the session or group. */
function accessPath(path: string | null): string | null {
  if (!path) return null;
  if (/^\/api\/sessions\/[^/]+$/.test(path)) return null;
  const part = /^\/api\/(?:sessions|groups)\/[^/]+\/([^/]+)/.exec(path)?.[1];
  const labels: Record<string, string> = {
    audio: 'Ton',
    transcript: 'Transkript',
    export: 'Export',
    summaries: 'Zusammenfassungen',
    state: 'Arbeitsstand',
    invitation: 'Einladung',
    events: 'Fortschritt',
    settings: 'Einstellungen',
    'speaker-profiles': 'Sprecherprofile',
    speakers: 'Sprecher',
  };
  return part ? `zuerst: ${labels[part] ?? part}` : `zuerst: ${path}`;
}

const FIELD_LABELS: Record<string, string> = {
  prompt_top: 'Prompt pro TOP',
  prompt_generic: 'Prompt Gesamtgespräch',
  name: 'Name',
  description: 'Beschreibung',
};

function str(v: unknown): string | null {
  return typeof v === 'string' && v ? v : null;
}

/** The details of an entry in one line, with names instead of IDs. */
export function describeDetails(e: AuditEntry, names: Names): string {
  const account = str(e.account);
  const who = account ? (names.accounts[account] ? `${names.accounts[account]} (${account})` : account) : null;
  const groupId = str(e.group);
  const group = str(e.group_name) ?? (groupId ? (names.groups[groupId] ?? str(e.name) ?? groupId) : null);
  const parts: string[] = [];
  switch (e.event) {
    case 'login':
      parts.push(String(e.device ?? ''), e.remember ? 'angemeldet bleiben' : '');
      break;
    case 'login_failed':
    case 'login_throttled':
      parts.push(`Benutzername „${account ?? '?'}“`);
      if (e.reason === 'one_time_expired') parts.push('Einmalpasswort abgelaufen');
      if (typeof e.wait_seconds === 'number') parts.push(`Wartezeit ${Math.round(e.wait_seconds / 60)} min`);
      break;
    case 'account_created':
      parts.push(who ?? '', e.role === 'admin' ? 'Administrator' : 'Nutzer');
      break;
    case 'account_updated': {
      parts.push(who ?? '');
      if (typeof e.disabled === 'boolean') parts.push(e.disabled ? 'gesperrt' : 'entsperrt');
      if (e.role) parts.push(e.role === 'admin' ? 'jetzt Administrator' : 'jetzt Nutzer');
      if (str(e.display_name)) parts.push(`Name „${e.display_name}“`);
      break;
    }
    case 'password_changed':
      parts.push(e.reason === 'one_time' ? 'Einmalpasswort ersetzt' : e.reason === 'expired' ? 'nach Ablauf' : 'freiwillig');
      if (typeof e.ended_signins === 'number' && e.ended_signins) parts.push(`${e.ended_signins} weitere Anmeldung(en) beendet`);
      break;
    case 'group_member_added':
    case 'group_member_removed':
      parts.push(who ?? '', group ? `Gruppe „${group}“` : '');
      break;
    case 'group_renamed':
      parts.push(`„${String(e.previous ?? '')}“ → „${String(e.name ?? '')}“`);
      break;
    case 'group_retention_changed':
      parts.push(group ? `Gruppe „${group}“` : '', `${String(e.previous)} → ${String(e.retention_days)} Tage`);
      break;
    case 'group_deleted':
      parts.push(`Gruppe „${String(e.name ?? group)}“`, `${String(e.sessions ?? 0)} Sitzung(en) gelöscht`);
      break;
    case 'session_moved': {
      const from = str(e.from_group);
      parts.push(`„${String(e.title ?? e.session)}“`, `${from ? (names.groups[from] ?? from) : '?'} → ${String(e.to_group_name ?? e.to_group)}`);
      break;
    }
    case 'admin_session_access':
    case 'admin_group_access':
      if (str(e.title)) parts.push(`„${String(e.title)}“`);
      parts.push(group ? `Gruppe „${group}“` : '', accessPath(str(e.path)) ?? '');
      break;
    case 'admin_session_list': {
      const listed = Array.isArray(e.group_names) ? (e.group_names as string[]) : [];
      parts.push(listed.map((n) => `„${n}“`).join(', '), `${String(e.sessions ?? 0)} Sitzung(en)`);
      break;
    }
    case 'session_expired':
      parts.push(`„${String(e.title ?? e.session)}“`, group ? `Gruppe „${group}“` : '', `Frist ${String(e.retention_days)} Tage`);
      break;
    case 'account_deleted':
      parts.push(who ?? '');
      break;
    case 'audit_purged':
      // until requirement 43 whole month files were deleted, since then single entries
      if (typeof e.entries === 'number') parts.push(`${e.entries} ${e.entries === 1 ? 'Eintrag' : 'Einträge'}`);
      else parts.push(Array.isArray(e.files) ? (e.files as string[]).map((f) => f.replace('.jsonl', '')).join(', ') : '');
      break;
    case 'sessions_migrated':
      parts.push(`${String(e.sessions)} Sitzung(en) nach „${group ?? 'Allgemein'}“`);
      break;
    case 'protocol_type_changed': {
      const fields = Array.isArray(e.fields) ? (e.fields as string[]).map((f) => FIELD_LABELS[f] ?? f) : [];
      parts.push(group ? `Gruppe „${group}“` : '', fields.join(', '));
      break;
    }
    default: {
      if (str(e.title)) parts.push(`„${String(e.title)}“`);
      else if (str(e.name) && !e.event.startsWith('group_')) parts.push(`„${String(e.name)}“`);
      if (who) parts.push(who);
      if (group) parts.push(`Gruppe „${group}“`);
    }
  }
  return parts.filter(Boolean).join(' · ');
}
