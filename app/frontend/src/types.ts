/**
 * Domain types. Terms follow CONTEXT.md (Sitzung, TOP, Satz, Absatz, Block, Zuordnung …).
 */

// ----- Backend data -----

export interface Sentence {
  id: string;
  speaker: string;
  text: string;
  start: number;
  end: number;
  /** corrected sentence (requirements 25/29): the sentence as transcribed */
  original?: { text: string; speaker: string };
  /** deleted by hand; only present in the edit-mode view */
  deleted?: boolean;
}

/** One part of a corrected sentence (state.transcriptEdits, see lib/edits.ts). */
export interface SentencePart {
  id: string;
  text: string;
  /** missing: the speaker of the original sentence */
  speaker?: string;
  deleted?: boolean;
  /** only for split parts: estimated times */
  start?: number;
  end?: number;
}

export type JobStatus = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';

export interface Job {
  id: string;
  session_id: string;
  kind: 'transcribe' | 'summarize' | 'extract_agenda' | 'auto_assign' | 'speaker_embeddings';
  params: Record<string, unknown>;
  status: JobStatus;
  progress: number;
  message: string;
  error: string | null;
  result: Record<string, unknown> | null;
  created_at: number;
  started_at: number | null;
  finished_at: number | null;
  attempts: number;
  queue_position: number | null;
}

export interface Session {
  id: string;
  created_at: number;
  updated_at: number;
  title: string;
  audio_filename: string | null;
  audio_bytes: number;
  duration_seconds: number | null;
  invitation_filename: string | null;
  has_invitation: boolean;
  transcription_job_id: string | null;
  sentence_count: number;
  speaker_count: number;
  top_count: number;
  audio_url: string;
  transcription: Job | null;
  active_jobs: Job[];
  extraction_job_id?: string | null;
  lock: { client_id: string; browser_id: string; device: string; ip: string; since: number } | null;
  /** choices made at the start (requirement 30); missing for older sessions */
  options?: SessionOptions;
  /** live recording in the browser (requirement 30) */
  recording?: Recording | null;
  /** workspace the session belongs to (ADR-0010) */
  group_id?: string | null;
  group_name?: string | null;
  /** days after the last change until the session is deleted (retention of its group) */
  retention_days?: number;
  /** made from a session folder of the recording software (requirement 46) */
  folder_import?: FolderImport | null;
}

export interface FolderImport {
  folder: string;
  minutes: number;
  blocks: { start: string; minutes: number }[];
  channels: number;
  /** minutes (ISO local time) that were unreadable and replaced by silence */
  silent_minutes: string[];
}

/** A group as the signed-in person sees it (ADR-0010). */
export interface Group {
  id: string;
  name: string;
  retention_days: number;
  /** only for administrators: whether they are a member themselves */
  member?: boolean;
}

export interface SessionOptions {
  protocol_type_id: string | null;
  single_speaker: boolean;
  speaker_name: string | null;
  /** no invitation: summarize at once and open the protocol page */
  dictation: boolean;
}

export interface Recording {
  state: 'recording' | 'done';
  started_at: number;
  last_chunk_at: number | null;
  finished_at?: number;
  parts: { file: string; mime: string; bytes: number; next_seq: number }[];
}

export interface AgendaExtraction {
  job_id: string;
  created_at: number;
  tops: Top[];
  committee: string | null;
  date: string | null;
}

export interface AutoBoundary {
  sentence_id: string;
  top_id: string | null;
  evidenced: boolean;
}

export interface AutoAssignment {
  job_id: string;
  created_at: number;
  trigger: 'auto' | 'manual';
  mode: 'fill' | 'replace';
  top_ids: string[];
  assignments: Record<string, string>;
  boundaries: AutoBoundary[];
  calls: number;
  windows: number;
  applied_at: number | null;
}

export interface AgendaItem {
  number: string;
  title: string;
}

export interface ExtractResult {
  items: AgendaItem[];
  committee: string | null;
  date: string | null;
}

export type SummaryMode = 'top' | 'generic';

export interface SummarySnapshot {
  text: string;
  edited: boolean;
  mode: SummaryMode;
  prompt_hash: string | null;
  input_fingerprint: string | null;
  top_number: string | null;
  top_title: string | null;
  generated_at: number | null;
  /** prompt addition this version was generated with (requirement 41); missing/null: none */
  prompt_addition?: string | null;
}

export interface Summary extends SummarySnapshot {
  status: 'generating' | 'done' | 'failed';
  job_id: string | null;
  error: string | null;
  truncated: boolean;
  duration_seconds: number | null;
  model: string | null;
  previous: SummarySnapshot | null;
  protocol_type_id?: string | null;
  protocol_type_name?: string | null;
  job: Job | null;
  live_text?: string;
}

export interface Settings {
  prompt_top: string;
  prompt_generic: string;
  highlight_terms: string[];
}

export interface ProtocolType {
  id: string;
  name: string;
  description: string;
  prompt_top: string;
  prompt_generic: string;
  builtin: boolean;
  /** delivered with the application ("Standard", "Diktat"): can be reset to the shipped prompts */
  shipped?: boolean;
  customized: boolean;
}

export interface SettingsView {
  /** settings belong to a group (ADR-0010) */
  group_id: string;
  settings: Settings;
  defaults: Settings;
  customized: Record<keyof Settings, boolean>;
  prompt_hashes: Record<SummaryMode, string>;
  /** requirement 24 */
  protocol_types: ProtocolType[];
  default_type_id: string;
  type_prompt_hashes: Record<string, Record<SummaryMode, string>>;
  llm_model: string;
}

export interface SpeakerProfile {
  id: string;
  name: string;
  sample_count: number;
  created_at: number;
  updated_at: number;
  last_used_at: number | null;
}

export interface SpeakerMatch {
  profile_id: string;
  name: string;
  similarity: number;
  decision: 'auto' | 'suggest';
}

export interface SessionSpeaker {
  has_embedding: boolean;
  /** sentences changed by hand, the voice fingerprint is being recomputed (requirement 25) */
  pending?: boolean;
  linked_profile: SpeakerProfile | null;
  match: SpeakerMatch | null;
}

// ----- Frontend working state (persisted as state.json, see docs/state-schema.md) -----

export interface Top {
  id: string;
  number: string;
  title: string;
}

export interface TrashItem {
  top: Top;
  /** id of the TOP that stood directly before it, null if it was the first */
  previousTopId: string | null;
  sentenceIds: string[];
  deletedAt: number;
}

export interface ProtocolMeta {
  committee?: string;
  date?: string;
  location?: string;
}

export interface WorkState {
  version: 1;
  tops: Top[];
  trash: TrashItem[];
  /** sentence id -> TOP id */
  assignments: Record<string, string>;
  speakerNames: Record<string, string>;
  /** speakers whose name was filled in automatically from a profile: speaker -> profile id */
  autoNamed: Record<string, string>;
  meta: ProtocolMeta;
  invitationTops?: AgendaItem[];
  /** "generic": no agenda, one implicit TOP for the whole conversation */
  mode?: SummaryMode;
  /** markers of the last applied automatic assignment (requirement 17) */
  autoAssign?: AppliedAutoAssign | null;
  /** protocol type of this session (requirement 24); default type if missing */
  protocolTypeId?: string;
  /** corrections of the transcript: original sentence id -> its parts (requirements 25/29) */
  transcriptEdits?: Record<string, SentencePart[]>;
  /** prompt addition per TOP: TOP id -> extra hints for its summary (requirement 41) */
  promptAdditions?: Record<string, string>;
  ui: { speakerOverlaySeen?: boolean };
}

export const EMPTY_STATE: WorkState = {
  version: 1,
  tops: [],
  trash: [],
  assignments: {},
  speakerNames: {},
  autoNamed: {},
  meta: {},
  ui: {},
};

export interface AppliedAutoAssign {
  jobId: string;
  appliedAt: number;
  mode: 'fill' | 'replace';
  assigned: number;
  /** boundaries still marked; removed one by one when rearranged by hand */
  boundaries: AutoBoundary[];
}

// ----- Derived -----

export interface Paragraph {
  speaker: string;
  sentences: Sentence[];
  start: number;
  end: number;
}

export interface TopColor {
  bg: string;
  border: string;
  text: string;
  dot: string;
}
