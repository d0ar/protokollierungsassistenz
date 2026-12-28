/**
 * API client for the Protokollierungsassistenz backend.
 */

import { waitForSignIn, type AuthStatus } from './lib/auth';
import { browserId, clientId } from './lib/clientId';
import type {
  AgendaExtraction,
  AutoAssignment,
  ExtractResult,
  Job,
  Sentence,
  Session,
  SessionSpeaker,
  Group,
  Settings,
  SettingsView,
  SpeakerProfile,
  Summary,
  SummaryMode,
  Top,
  WorkState,
} from './types';

export const API_BASE = import.meta.env.VITE_API_URL || '';

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

function errorCode(detail: unknown): string | undefined {
  return detail && typeof detail === 'object' && 'code' in detail ? String((detail as { code: unknown }).code) : undefined;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  // every request names this tab, so the backend can enforce the session lock
  const headers = new Headers(init?.headers);
  headers.set('X-Client-Id', clientId);
  for (let attempt = 0; ; attempt++) {
    try {
      // the sign-in cookie; 'include' also covers the dev server on another port
      response = await fetch(`${API_BASE}${path}`, { ...init, headers, credentials: 'include' });
    } catch {
      throw new ApiError(0, 'Backend nicht erreichbar');
    }
    // Sign-in ended or password change due (ADR-0010): wait for the dialog, then repeat.
    // Not for the sign-in endpoints themselves and not while the page is closing.
    if ((response.status === 401 || response.status === 403) && !path.startsWith('/api/auth/') && !init?.keepalive && attempt < 3) {
      let code: string | undefined;
      try {
        code = errorCode((await response.clone().json()).detail);
      } catch {
        /* no JSON body */
      }
      if (code === 'signed_out' || code === 'password_change_required') {
        await waitForSignIn(code === 'signed_out' ? 'signed_out' : 'password_change');
        continue;
      }
    }
    break;
  }
  if (!response.ok) {
    let detail: unknown = undefined;
    try {
      detail = (await response.json()).detail;
    } catch {
      /* no JSON body */
    }
    throw apiError(response.status, detail);
  }
  return response.json() as Promise<T>;
}

function apiError(status: number, detail: unknown): ApiError {
  const message =
    typeof detail === 'string'
      ? detail
      : detail && typeof detail === 'object' && 'message' in detail
        ? String((detail as { message: unknown }).message)
        : `Fehler ${status}`;
  return new ApiError(status, message, detail);
}

// ----- Upload with progress (requirement 39) -----

export interface UploadProgress {
  loaded: number;
  total: number;
}

/** The person cancelled the upload. */
export class UploadCancelled extends Error {
  constructor() {
    super('Upload abgebrochen');
  }
}

export const UPLOAD_CONNECTION_LOST = 'Upload abgebrochen – Verbindung unterbrochen. Bitte erneut versuchen.';

function sendWithProgress(
  path: string,
  body: FormData,
  onProgress: ((p: UploadProgress) => void) | undefined,
  signal: AbortSignal | undefined,
): Promise<{ status: number; text: string }> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(new UploadCancelled());
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${API_BASE}${path}`);
    xhr.withCredentials = true;
    xhr.setRequestHeader('X-Client-Id', clientId);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress?.({ loaded: e.loaded, total: e.total });
    };
    xhr.onload = () => resolve({ status: xhr.status, text: xhr.responseText });
    xhr.onerror = () => reject(new ApiError(0, UPLOAD_CONNECTION_LOST));
    xhr.ontimeout = () => reject(new ApiError(0, UPLOAD_CONNECTION_LOST));
    xhr.onabort = () => reject(new UploadCancelled());
    signal?.addEventListener('abort', () => xhr.abort(), { once: true });
    xhr.send(body);
  });
}

/**
 * POST a form like request(), but with upload progress and cancelling (fetch reports no
 * upload progress). After a sign-in that ended meanwhile the upload starts again.
 */
async function uploadForm<T>(
  path: string,
  body: FormData,
  onProgress?: (p: UploadProgress) => void,
  signal?: AbortSignal,
): Promise<T> {
  for (let attempt = 0; ; attempt++) {
    const { status, text } = await sendWithProgress(path, body, onProgress, signal);
    let parsed: { detail?: unknown } | undefined;
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = undefined;
    }
    if (status >= 200 && status < 300) return parsed as T;
    if ((status === 401 || status === 403) && attempt < 3) {
      const code = errorCode(parsed?.detail);
      if (code === 'signed_out' || code === 'password_change_required') {
        await waitForSignIn(code === 'signed_out' ? 'signed_out' : 'password_change');
        continue;
      }
    }
    throw apiError(status, parsed?.detail);
  }
}

function json(method: string, body: unknown): RequestInit {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
}

// ----- Sign-in (ADR-0010) -----

export const getAuthStatus = () => request<AuthStatus>('/api/auth/status');

export const signIn = (username: string, password: string, remember: boolean) =>
  request<AuthStatus>('/api/auth/login', json('POST', { username, password, remember }));

export const signOut = () => request<AuthStatus>('/api/auth/logout', { method: 'POST' });

/** Sign out and start over (other person, or giving up on an expired sign-in). */
export async function signOutAndReload(): Promise<void> {
  try {
    await signOut();
  } finally {
    window.location.reload();
  }
}

export const changePassword = (current: string, next: string) =>
  request<AuthStatus>('/api/auth/password', json('POST', { current, new: next }));

export interface SignIn {
  id: string;
  device: string;
  ip: string;
  created_at: number;
  last_seen: number;
  remember: boolean;
  expires_at: number | null;
  current: boolean;
}

export const listMySignIns = () => request<{ signins: SignIn[] }>('/api/auth/signins');

export const endMySignIn = (id: string) => request<{ ended: string }>(`/api/auth/signins/${id}`, { method: 'DELETE' });

// ----- Administration (ADR-0010, requirement 31 block 4) -----

export interface AdminAccount {
  username: string;
  display_name: string;
  role: 'admin' | 'user';
  disabled: boolean;
  created_at: number | null;
  password_changed_at: number | null;
  password_change: 'one_time' | 'expired' | null;
  one_time_expires_at: number | null;
  wait_until: number | null;
  last_sign_in_at: number | null;
  signins: number;
  groups: string[];
}

export interface AdminGroup {
  id: string;
  name: string;
  retention_days: number;
  /** null: the standard (SESSION_RETENTION_DAYS) */
  retention_custom: number | null;
  members: string[];
  session_count: number;
  created_at: number | null;
}

export interface AuditEntry {
  ts: number;
  event: string;
  actor: string | null;
  ip: string | null;
  [detail: string]: unknown;
}

export const listAccounts = () => request<{ accounts: AdminAccount[] }>('/api/admin/accounts');

export const createAccount = (body: { username: string; display_name: string; role: 'admin' | 'user' }) =>
  request<{ account: AdminAccount; one_time_password: string }>('/api/admin/accounts', json('POST', body));

export const updateAccount = (
  username: string,
  body: Partial<{ display_name: string; role: 'admin' | 'user'; disabled: boolean }>,
) => request<{ account: AdminAccount }>(`/api/admin/accounts/${encodeURIComponent(username)}`, json('PATCH', body));

export const resetAccount = (username: string) =>
  request<{ account: AdminAccount; one_time_password: string }>(
    `/api/admin/accounts/${encodeURIComponent(username)}/reset`,
    { method: 'POST' },
  );

export const deleteAccount = (username: string) =>
  request<{ deleted: string }>(`/api/admin/accounts/${encodeURIComponent(username)}`, { method: 'DELETE' });

export const accountSignIns = (username: string) =>
  request<{ signins: SignIn[] }>(`/api/admin/accounts/${encodeURIComponent(username)}/signins`);

export const endSignIn = (id: string) => request<{ ended: string }>(`/api/admin/signins/${id}`, { method: 'DELETE' });

export const listAdminGroups = () =>
  request<{ groups: AdminGroup[]; retention_default: number; retention_max: number }>('/api/admin/groups');

export const createGroup = (body: { name: string; retention_days?: number | null }) =>
  request<AdminGroup>('/api/admin/groups', json('POST', body));

export const updateGroup = (
  id: string,
  body: Partial<{ name: string; retention_days: number; standard_retention: boolean }>,
) => request<AdminGroup>(`/api/admin/groups/${id}`, json('PATCH', body));

export const setGroupMembers = (id: string, usernames: string[]) =>
  request<AdminGroup>(`/api/admin/groups/${id}/members`, json('PUT', { usernames }));

export const retentionPreview = (id: string, days: number | null) =>
  request<{ days: number; would_delete: number; titles: string[] }>(
    `/api/admin/groups/${id}/retention-preview${days === null ? '' : `?days=${days}`}`,
  );

export const deleteGroup = (id: string, confirmName: string) =>
  request<{ deleted: string; sessions: number }>(`/api/admin/groups/${id}/delete`, json('POST', { confirm_name: confirmName }));

export const listAudit = (filter: { actor?: string; event?: string; group?: string; since?: number; until?: number; limit?: number }) => {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(filter)) if (v !== undefined && v !== '') q.set(k, String(v));
  return request<{ entries: AuditEntry[]; more: boolean }>(`/api/admin/audit?${q.toString()}`);
};

// ----- Health -----

export async function checkBackendHealth(): Promise<boolean> {
  try {
    const response = await fetch(`${API_BASE}/health`);
    return response.ok;
  } catch {
    return false;
  }
}

// ----- Sessions -----

export const listSessions = () =>
  request<{ sessions: Session[]; groups: Group[]; retention_days: number }>('/api/sessions');

/** Administrators: move a session to another group (ADR-0010). */
export const moveSession = (id: string, groupId: string) =>
  request<Session>(`/api/sessions/${id}/group`, json('POST', { group_id: groupId }));

export const getSession = (id: string) => request<Session>(`/api/sessions/${id}`);

/** Choices when a session starts (requirement 30). */
export interface SessionStartOptions {
  title?: string;
  protocolTypeId?: string | null;
  singleSpeaker: boolean;
  speakerName?: string;
  /** group of the new session; may be left out when the person works in one group only */
  groupId?: string | null;
}

function startForm(options: SessionStartOptions, invitation: File | null): FormData {
  const form = new FormData();
  if (invitation) form.append('invitation', invitation);
  if (options.title?.trim()) form.append('title', options.title.trim());
  if (options.protocolTypeId) form.append('protocol_type_id', options.protocolTypeId);
  form.append('single_speaker', options.singleSpeaker ? 'true' : 'false');
  if (options.singleSpeaker && options.speakerName?.trim()) form.append('speaker_name', options.speakerName.trim());
  if (options.groupId) form.append('group_id', options.groupId);
  return form;
}

export function createSession(
  audio: File,
  invitation: File | null,
  options: SessionStartOptions = { singleSpeaker: false },
  upload: { onProgress?: (p: UploadProgress) => void; signal?: AbortSignal } = {},
): Promise<Session> {
  const form = startForm(options, invitation);
  form.append('audio', audio);
  return uploadForm<Session>('/api/sessions', form, upload.onProgress, upload.signal);
}

/** A session folder of the recording software: the WMA minutes of the chosen blocks (requirement 46). */
export function createSessionFromFolder(
  folderName: string,
  minutes: { file: File; path: string }[],
  invitation: File | null,
  options: SessionStartOptions = { singleSpeaker: false },
  upload: { onProgress?: (p: UploadProgress) => void; signal?: AbortSignal } = {},
): Promise<Session> {
  const form = startForm(options, invitation);
  form.append('folder_name', folderName);
  for (const m of minutes) form.append('minutes', m.file, m.path);
  return uploadForm<Session>('/api/sessions/folder', form, upload.onProgress, upload.signal);
}

// ----- Live recordings (requirement 30) -----

export function createRecording(mime: string, invitation: File | null, options: SessionStartOptions): Promise<Session> {
  const form = startForm(options, invitation);
  form.append('mime', mime);
  return request<Session>('/api/recordings', { method: 'POST', body: form });
}

export const appendRecordingChunk = (id: string, part: number, seq: number, data: Blob) =>
  request<{ part: number; next_seq: number; bytes: number }>(`/api/sessions/${id}/recording/chunks?part=${part}&seq=${seq}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/octet-stream' },
    body: data,
  });

export const newRecordingPart = (id: string, mime: string) =>
  request<{ part: number }>(`/api/sessions/${id}/recording/parts`, json('POST', { mime }));

export const finishRecording = (id: string) => request<Session>(`/api/sessions/${id}/recording/finish`, { method: 'POST' });

export const deleteSession = (id: string) =>
  request<{ deleted: string }>(`/api/sessions/${id}`, { method: 'DELETE' });

export const getTranscript = (id: string) =>
  request<{ sentences: Sentence[] }>(`/api/sessions/${id}/transcript`);

export const audioUrl = (id: string) => `${API_BASE}/api/sessions/${id}/audio`;

export function uploadInvitation(id: string, pdf: File): Promise<Session> {
  const form = new FormData();
  form.append('invitation', pdf);
  return request<Session>(`/api/sessions/${id}/invitation`, { method: 'PUT', body: form });
}

export const extractSessionTops = (id: string) =>
  request<ExtractResult>(`/api/sessions/${id}/extract-tops`, { method: 'POST' });

// ----- Working state -----

export const getState = (id: string) =>
  request<{ revision: number; state: WorkState | null }>(`/api/sessions/${id}/state`);

export const putState = (id: string, revision: number, state: WorkState, keepalive = false) =>
  request<{ revision: number }>(`/api/sessions/${id}/state`, {
    ...json('PUT', { revision, state }),
    keepalive,
  });

// ----- Summaries -----

export const listSummaries = (id: string) =>
  request<{ summaries: Record<string, Summary> }>(`/api/sessions/${id}/summaries`);

export interface GenerateRequest {
  mode: SummaryMode;
  protocol_type_id?: string;
  top_number: string | null;
  top_title: string;
  lines: { speaker: string; text: string }[];
  input_fingerprint: string;
  /** requirement 41: hints for this TOP only */
  prompt_addition?: string;
}

export const generateSummary = (id: string, topId: string, body: GenerateRequest) =>
  request<Summary>(`/api/sessions/${id}/summaries/${topId}/generate`, json('POST', body));

export const editSummary = (id: string, topId: string, text: string) =>
  request<Summary>(`/api/sessions/${id}/summaries/${topId}`, json('PUT', { text }));

export const restoreSummary = (id: string, topId: string) =>
  request<Summary>(`/api/sessions/${id}/summaries/${topId}/restore`, { method: 'POST' });

export const cancelSummary = (id: string, topId: string) =>
  request<{ cancelled: string }>(`/api/sessions/${id}/summaries/${topId}/cancel`, { method: 'POST' });

// ----- Exports (plain links, the browser downloads) -----

export const exportUrls = (id: string) => ({
  topAudio: (topId: string) => `${API_BASE}/api/sessions/${id}/export/audio/${topId}`,
  audioZip: `${API_BASE}/api/sessions/${id}/export/audio.zip`,
  protocol: (fmt: 'docx' | 'md' | 'txt') => `${API_BASE}/api/sessions/${id}/export/protocol.${fmt}`,
  /** corrected transcript as Word (requirement 37) */
  transcript: (timestamps: boolean) => `${API_BASE}/api/sessions/${id}/export/transcript.docx?timestamps=${timestamps}`,
});

// ----- Settings and protocol types of a group (ADR-0010, requirement 24) -----

const groupPath = (groupId: string) => `/api/groups/${encodeURIComponent(groupId)}`;

export const listGroups = () => request<{ groups: Group[] }>('/api/groups');

export const getSettings = (groupId: string) => request<SettingsView>(`${groupPath(groupId)}/settings`);

export const putSettings = (groupId: string, changes: Partial<Settings> & { reset?: (keyof Settings)[] }) =>
  request<SettingsView>(`${groupPath(groupId)}/settings`, json('PUT', changes));

export const createProtocolType = (groupId: string, body: { name: string; description?: string; copy_from?: string }) =>
  request<SettingsView & { created_id: string }>(`${groupPath(groupId)}/protocol-types`, json('POST', body));

export const updateProtocolType = (
  groupId: string,
  id: string,
  body: Partial<{ name: string; description: string; prompt_top: string; prompt_generic: string }>,
) => request<SettingsView>(`${groupPath(groupId)}/protocol-types/${id}`, json('PATCH', body));

export const deleteProtocolType = (groupId: string, id: string) =>
  request<SettingsView>(`${groupPath(groupId)}/protocol-types/${id}`, { method: 'DELETE' });

/** Shipped prompts again ("Standard" and shipped types such as "Diktat"). */
export const resetProtocolType = (groupId: string, id: string) =>
  request<SettingsView>(`${groupPath(groupId)}/protocol-types/${id}/reset`, { method: 'POST' });

export const setDefaultProtocolType = (groupId: string, id: string) =>
  request<SettingsView>(`${groupPath(groupId)}/protocol-types/default`, json('PUT', { id }));

// ----- Speakers -----

export const getSessionSpeakers = (id: string) =>
  request<{ speakers: Record<string, SessionSpeaker> }>(`/api/sessions/${id}/speakers`);

export const saveSpeakerProfile = (
  id: string,
  speaker: string,
  body: { name?: string; profile_id?: string },
) => request<SpeakerProfile>(`/api/sessions/${id}/speakers/${speaker}/profile`, json('POST', body));

export const unlinkSpeakerProfile = (id: string, speaker: string) =>
  request<{ unlinked: string }>(`/api/sessions/${id}/speakers/${speaker}/profile`, { method: 'DELETE' });

/** Recompute the voice fingerprints of speakers changed by hand (requirement 25); job null if nothing to do. */
export const startSpeakerEmbeddings = (id: string) =>
  request<{ job: Job | null }>(`/api/sessions/${id}/speaker-embeddings`, { method: 'POST' });

/** Speaker profiles of a group; they never leave it (ADR-0010). */
export const listProfiles = (groupId: string) =>
  request<{ profiles: SpeakerProfile[] }>(`${groupPath(groupId)}/speaker-profiles`);

/** Profiles of the session's group (to add a speaker to an existing profile). */
export const listSessionProfiles = (sessionId: string) =>
  request<{ profiles: SpeakerProfile[] }>(`/api/sessions/${sessionId}/speaker-profiles`);

export const renameProfile = (groupId: string, profileId: string, name: string) =>
  request<SpeakerProfile>(`${groupPath(groupId)}/speaker-profiles/${profileId}`, json('PATCH', { name }));

export const deleteProfile = (groupId: string, profileId: string) =>
  request<{ deleted: string }>(`${groupPath(groupId)}/speaker-profiles/${profileId}`, { method: 'DELETE' });

export const mergeProfiles = (groupId: string, targetId: string, sourceId: string) =>
  request<SpeakerProfile>(`${groupPath(groupId)}/speaker-profiles/${targetId}/merge`, json('POST', { source_id: sourceId }));

// ----- Jobs / events -----

export const cancelJob = (jobId: string) => request<Job>(`/api/jobs/${jobId}/cancel`, { method: 'POST' });

export const eventsUrl = (id: string) => `${API_BASE}/api/sessions/${id}/events`;

// ----- Session lock (requirement 18) -----

export interface LockHolder {
  client_id: string;
  browser_id: string;
  device: string;
  ip: string;
  /** display name of the signed-in person (ADR-0010) */
  user?: string;
  username?: string;
  since: number;
  last_seen: number;
}

export interface LockResult {
  granted: boolean;
  holder: LockHolder;
  takeover_requested?: Omit<LockHolder, 'since' | 'last_seen'> | null;
  pending_takeover?: boolean;
  displaced_by?: Omit<LockHolder, 'since' | 'last_seen'> | null;
}

export const acquireLock = (id: string, takeover = false) =>
  request<LockResult>(`/api/sessions/${id}/lock`, json('POST', { client_id: clientId, browser_id: browserId, takeover }));

export const releaseLock = (id: string) =>
  request<{ released: boolean }>(`/api/sessions/${id}/lock/release`, json('POST', { client_id: clientId }));

/** Release while the page is being closed (no response needed). */
export function releaseLockBeacon(id: string): void {
  try {
    navigator.sendBeacon?.(`${API_BASE}/api/sessions/${id}/lock/release`, JSON.stringify({ client_id: clientId }));
  } catch {
    /* page is going away anyway; the lock expires */
  }
}

// ----- Agenda extraction and automatic assignment (requirement 17) -----

export const getAgendaExtraction = (id: string) => request<AgendaExtraction | null>(`/api/sessions/${id}/agenda-extraction`);

export const getAutoAssignment = (id: string) => request<AutoAssignment | null>(`/api/sessions/${id}/auto-assignment`);

export const startAutoAssign = (id: string, tops: Top[], mode: 'fill' | 'replace') =>
  request<Job>(`/api/sessions/${id}/auto-assign`, json('POST', { tops, mode }));

export const markAutoAssignmentApplied = (id: string, jobId: string) =>
  request<{ applied_at: number }>(`/api/sessions/${id}/auto-assignment/applied`, json('POST', { job_id: jobId }));
