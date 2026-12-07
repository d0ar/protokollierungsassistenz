/**
 * API client for the Protokollierungsassistenz backend.
 */

import { browserId, clientId } from './lib/clientId';
import type {
  AgendaExtraction,
  AutoAssignment,
  ExtractResult,
  Job,
  Sentence,
  Session,
  SessionSpeaker,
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

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  // every request names this tab, so the backend can enforce the session lock
  const headers = new Headers(init?.headers);
  headers.set('X-Client-Id', clientId);
  try {
    response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, 'Backend nicht erreichbar');
  }
  if (!response.ok) {
    let detail: unknown = undefined;
    try {
      detail = (await response.json()).detail;
    } catch {
      /* no JSON body */
    }
    const message =
      typeof detail === 'string'
        ? detail
        : detail && typeof detail === 'object' && 'message' in detail
          ? String((detail as { message: unknown }).message)
          : `Fehler ${response.status}`;
    throw new ApiError(response.status, message, detail);
  }
  return response.json() as Promise<T>;
}

function json(method: string, body: unknown): RequestInit {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
}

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
  request<{ sessions: Session[]; retention_days: number }>('/api/sessions');

export const getSession = (id: string) => request<Session>(`/api/sessions/${id}`);

export function createSession(audio: File, invitation: File | null): Promise<Session> {
  const form = new FormData();
  form.append('audio', audio);
  if (invitation) form.append('invitation', invitation);
  return request<Session>('/api/sessions', { method: 'POST', body: form });
}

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
});

// ----- Settings -----

export const getSettings = () => request<SettingsView>('/api/settings');

// ----- Protocol types (requirement 24) -----

export const createProtocolType = (body: { name: string; description?: string; copy_from?: string }) =>
  request<SettingsView & { created_id: string }>('/api/protocol-types', json('POST', body));

export const updateProtocolType = (
  id: string,
  body: Partial<{ name: string; description: string; prompt_top: string; prompt_generic: string }>,
) => request<SettingsView>(`/api/protocol-types/${id}`, json('PATCH', body));

export const deleteProtocolType = (id: string) =>
  request<SettingsView>(`/api/protocol-types/${id}`, { method: 'DELETE' });

export const resetStandardType = () => request<SettingsView>('/api/protocol-types/standard/reset', { method: 'POST' });

export const setDefaultProtocolType = (id: string) =>
  request<SettingsView>('/api/protocol-types/default', json('PUT', { id }));

export const putSettings = (changes: Partial<Settings> & { reset?: (keyof Settings)[] }) =>
  request<SettingsView>('/api/settings', json('PUT', changes));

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

export const listProfiles = () => request<{ profiles: SpeakerProfile[] }>('/api/speaker-profiles');

export const renameProfile = (profileId: string, name: string) =>
  request<SpeakerProfile>(`/api/speaker-profiles/${profileId}`, json('PATCH', { name }));

export const deleteProfile = (profileId: string) =>
  request<{ deleted: string }>(`/api/speaker-profiles/${profileId}`, { method: 'DELETE' });

export const mergeProfiles = (targetId: string, sourceId: string) =>
  request<SpeakerProfile>(`/api/speaker-profiles/${targetId}/merge`, json('POST', { source_id: sourceId }));

// ----- Jobs / events -----

export const cancelJob = (jobId: string) => request<Job>(`/api/jobs/${jobId}/cancel`, { method: 'POST' });

export const eventsUrl = (id: string) => `${API_BASE}/api/sessions/${id}/events`;

// ----- Session lock (requirement 18) -----

export interface LockHolder {
  client_id: string;
  browser_id: string;
  device: string;
  ip: string;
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
