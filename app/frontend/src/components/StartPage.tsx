import { useCallback, useEffect, useMemo, useRef, useState, type DragEvent } from 'react';
import {
  createRecording,
  createSession,
  createSessionFromFolder,
  deleteSession,
  listSessions,
  moveSession,
  UploadCancelled,
  type SessionStartOptions,
} from '../api';
import { useLocalStorage } from '../hooks/useLocalStorage';
import { useAuth } from '../lib/auth';
import { pickMime, recordingSupport } from '../lib/recorder';
import {
  blockLabel,
  chosenFiles,
  chosenMinutes,
  defaultBlocks,
  droppedFolder,
  minuteLabel,
  pickedFolder,
  readFolder,
  type FolderFile,
  type SessionFolder,
} from '../lib/sessionFolder';
import { formatDuration } from '../lib/transcript';
import { megabytes, remainingText, type UploadState } from '../lib/upload';
import type { Group, Session, SettingsView } from '../types';
import { FolderIcon, ForwardIcon, MicrophoneIcon, PdfIcon, RecordIcon, UploadIcon } from './Icons';

interface StartPageProps {
  backendAvailable: boolean | null;
  onOpen: (sessionId: string) => void;
  /** settings of the group chosen for the new session (protocol types) */
  settings: SettingsView | null;
  onGroupChange?: (groupId: string | null) => void;
}

const AUDIO_NAME = /\.(mp3|wav|m4a|webm|ogg|opus|wma)$/i;
const NO_MINUTES = 'Im Ordner wurden keine Minuten-Dateien der Aufnahmesoftware (…_JJJJ_MM_TT_HHMM_d.wma) gefunden.';
/** React does not know the attribute; it lets <input type="file"> choose a whole folder */
const DIRECTORY_PICKER = { webkitdirectory: '' } as Record<string, string>;
const DICTATION_TYPE = 'diktat';
/** a recording without a chunk for this long is shown as interrupted */
const RECORDING_STALE_SECONDS = 30;

function statusText(s: Session): { text: string; tone: 'ok' | 'busy' | 'error'; recording?: boolean } {
  const rec = s.recording;
  if (rec?.state === 'recording') {
    const live = !!s.lock && !!rec.last_chunk_at && Date.now() / 1000 - rec.last_chunk_at < RECORDING_STALE_SECONDS;
    return live ? { text: 'Aufnahme läuft', tone: 'busy', recording: true } : { text: 'Aufnahme unterbrochen', tone: 'error' };
  }
  const t = s.transcription;
  if (!t) return { text: 'unbekannt', tone: 'error' };
  if (t.status === 'queued') return { text: `Transkription wartet${t.queue_position ? ` (Platz ${t.queue_position})` : ''}`, tone: 'busy' };
  if (t.status === 'running') return { text: `Transkription ${t.progress} %`, tone: 'busy' };
  if (t.status === 'failed') return { text: 'Transkription fehlgeschlagen', tone: 'error' };
  if (t.status === 'cancelled') return { text: 'abgebrochen', tone: 'error' };
  const summaries = s.active_jobs.filter((j) => j.kind === 'summarize').length;
  if (summaries) return { text: `${summaries} Zusammenfassung(en) in Arbeit`, tone: 'busy' };
  return { text: `${s.top_count} TOPs · ${s.sentence_count} Sätze`, tone: 'ok' };
}

/** " · aus Sitzungsordner" plus the minutes replaced by silence (requirement 46). */
function FolderNote({ session }: { session: Session }) {
  const f = session.folder_import;
  if (!f) return null;
  const silent = f.silent_minutes.length;
  return (
    <>
      {' · aus Sitzungsordner'}
      {silent > 0 && (
        <span className="text-amber-700" title={`Unlesbar, durch Stille ersetzt: ${f.silent_minutes.map(minuteLabel).join(', ')}`}>
          {` · ${silent} Min. unlesbar`}
        </span>
      )}
    </>
  );
}

function UploadStatus({ upload, onCancel }: { upload: UploadState; onCancel: () => void }) {
  const done = upload.total > 0 && upload.loaded >= upload.total;
  const percent = upload.total ? Math.floor((upload.loaded / upload.total) * 100) : 0;
  const rest = remainingText(upload);
  return (
    <div className="mt-3 text-left" onClick={(e) => e.stopPropagation()}>
      {done ? (
        <div className="flex items-center justify-center gap-2 text-sm text-gray-700" role="status">
          <span className="inline-block w-4 h-4 border-2 border-primary-600 border-t-transparent rounded-full animate-spin" />
          Wird auf dem Server gespeichert …
        </div>
      ) : (
        <>
          <div className="flex items-center gap-3">
            <div
              className="flex-1 h-2 rounded-full bg-gray-200 overflow-hidden"
              role="progressbar"
              aria-label="Upload"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={percent}
            >
              <div className="h-full bg-primary-600 rounded-full transition-[width] duration-300" style={{ width: `${percent}%` }} />
            </div>
            <button onClick={onCancel} className="px-2 py-0.5 text-xs text-gray-700 rounded border border-gray-300 bg-white hover:bg-gray-100">
              Abbrechen
            </button>
          </div>
          <div className="mt-1 text-xs text-gray-600 tabular-nums">
            {percent} % · {megabytes(upload.loaded, upload.total)} von {megabytes(upload.total, upload.total)} MB{rest ? ` · ${rest}` : ''}
          </div>
        </>
      )}
    </div>
  );
}

const dateFmt = new Intl.DateTimeFormat('de-DE', { dateStyle: 'medium', timeStyle: 'short' });
const dayFmt = new Intl.DateTimeFormat('de-DE', { dateStyle: 'medium' });
const timeFmt = new Intl.DateTimeFormat('de-DE', { timeStyle: 'short' });

/** "heute, 14:32", "gestern, 09:10" or "08.12.2026, 14:32" */
function changedText(seconds: number, now: Date = new Date()): string {
  const d = new Date(seconds * 1000);
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const days = Math.round((day(now) - day(d)) / 86_400_000);
  if (days === 0) return `heute, ${timeFmt.format(d)}`;
  if (days === 1) return `gestern, ${timeFmt.format(d)}`;
  return dateFmt.format(d);
}

/** "werden 7 Tage …" or "je nach Gruppe 7–30 Tage …" for the groups shown. */
function retentionText(groups: Group[], fallback: number): string {
  const days = [...new Set(groups.map((g) => g.retention_days))].sort((a, b) => a - b);
  if (days.length > 1) return `werden je nach Gruppe ${days[0]}–${days[days.length - 1]} Tage nach der letzten Änderung gelöscht`;
  return `werden ${days[0] ?? fallback} Tage nach der letzten Änderung gelöscht`;
}

export default function StartPage({ backendAvailable, onOpen, settings: groupSettings, onGroupChange }: StartPageProps) {
  const [sessions, setSessions] = useState<Session[] | null>(null);
  const [retention, setRetention] = useState(7);
  // groups as workspaces (ADR-0010)
  const [groups, setGroups] = useState<Group[] | null>(null);
  const [groupFilter, setGroupFilter] = useLocalStorage<string>('start:group-filter', '');
  const [newGroup, setNewGroup] = useLocalStorage<string>('start:group', '');
  const isAdmin = useAuth().status?.account?.role === 'admin';
  const [audio, setAudio] = useState<File | null>(null);
  // requirement 46: a session folder of the recording software instead of one file
  const [folder, setFolder] = useState<SessionFolder | null>(null);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const folderInput = useRef<HTMLInputElement>(null);
  const [invitation, setInvitation] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [upload, setUpload] = useState<UploadState | null>(null);
  const cancelUpload = useRef<AbortController | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [drag, setDrag] = useState<'audio' | 'pdf' | null>(null);
  const audioInput = useRef<HTMLInputElement>(null);
  const pdfInput = useRef<HTMLInputElement>(null);
  // requirement 30: upload or live recording, chosen settings for the new session
  const [source, setSource] = useLocalStorage<'upload' | 'record'>('start:source', 'upload');
  const [title, setTitle] = useState('');
  const [single, setSingle] = useState<boolean | null>(null); // null: follows the invitation
  const [speakerName, setSpeakerName] = useState('');
  const [typeId, setTypeId] = useState<string | null>(null); // null: suggestion
  const support = useMemo(() => recordingSupport(), []);
  const chosenGroup =
    groups?.some((g) => g.id === newGroup) ? newGroup : groups?.length === 1 ? (groups[0]?.id ?? null) : null;
  useEffect(() => onGroupChange?.(chosenGroup), [chosenGroup, onGroupChange]);
  // protocol types of the chosen group only
  const settings = groupSettings && groupSettings.group_id === chosenGroup ? groupSettings : null;
  const types = settings?.protocol_types ?? [];
  // without invitation a dictation is suggested, but not for a session folder: it comes from the
  // meeting room, so several people speak (requirement 46)
  const suggestedType =
    !invitation && !folder && types.some((t) => t.id === DICTATION_TYPE) ? DICTATION_TYPE : (settings?.default_type_id ?? null);
  const chosenType = typeId && types.some((t) => t.id === typeId) ? typeId : suggestedType;
  // "one person speaks" follows the type (only a dictation presets it) until it is set by hand
  const singleSpeaker = single ?? chosenType === DICTATION_TYPE;
  const noGroup = groups !== null && groups.length === 0;
  const options: SessionStartOptions = { title, protocolTypeId: chosenType, singleSpeaker, speakerName, groupId: chosenGroup };
  const multiGroup = (groups?.length ?? 0) > 1;
  const filter = multiGroup && groups?.some((g) => g.id === groupFilter) ? groupFilter : '';
  const shown = sessions && filter ? sessions.filter((s) => s.group_id === filter) : sessions;

  const reload = useCallback(async () => {
    try {
      const r = await listSessions();
      setSessions(r.sessions);
      setGroups(r.groups ?? []);
      setRetention(r.retention_days);
    } catch {
      setSessions((s) => s ?? []);
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  // refresh while something is running
  const busy = sessions?.some((s) => statusText(s).tone === 'busy');
  useEffect(() => {
    if (!busy) return;
    const t = window.setInterval(() => void reload(), 3000);
    return () => window.clearInterval(t);
  }, [busy, reload]);

  // leaving the page would end the upload silently: let the browser ask first
  useEffect(() => {
    if (!upload) return;
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [upload]);

  const folderMinutes = folder ? chosenMinutes(folder, chosen) : 0;
  const hasUpload = !!audio || folderMinutes > 0;

  const chooseAudio = (f: File | null) => {
    setAudio(f);
    if (f && folder) {
      setFolder(null);
      setTitle(''); // the folder name is no title for this file
    }
  };
  const chooseFolder = (files: FolderFile[]) => {
    const f = readFolder(files);
    if (!f) {
      setError(NO_MINUTES);
      return;
    }
    setError(null);
    setAudio(null);
    setFolder(f);
    setChosen(defaultBlocks(f));
    setTitle(f.name);
  };
  const toggleBlock = (key: string) =>
    setChosen((c) => {
      const next = new Set(c);
      if (!next.delete(key)) next.add(key);
      return next;
    });

  const start = async () => {
    if (source === 'upload' && !hasUpload) return;
    setUploading(true);
    setError(null);
    try {
      let s;
      if (source === 'upload') {
        const controller = new AbortController();
        cancelUpload.current = controller;
        const startedAt = Date.now();
        const progress = { signal: controller.signal, onProgress: (p: { loaded: number; total: number }) => setUpload({ ...p, startedAt, at: Date.now() }) };
        if (folder) {
          const files = chosenFiles(folder, chosen);
          setUpload({ loaded: 0, total: files.reduce((n, f) => n + f.file.size, 0), startedAt, at: startedAt });
          s = await createSessionFromFolder(folder.name, files, invitation, { ...options, title: title.trim() || folder.name }, progress);
        } else {
          setUpload({ loaded: 0, total: audio!.size, startedAt, at: startedAt });
          s = await createSession(audio!, invitation, options, progress);
        }
      } else {
        s = await createRecording(pickMime(), invitation, options);
      }
      setUpload(null);
      onOpen(s.id);
    } catch (e) {
      if (!(e instanceof UploadCancelled)) setError(e instanceof Error ? e.message : 'Unbekannter Fehler');
      setUpload(null);
      setUploading(false);
    } finally {
      cancelUpload.current = null;
    }
  };

  const drop = (kind: 'audio' | 'pdf') => (e: DragEvent) => {
    e.preventDefault();
    setDrag(null);
    const f = e.dataTransfer.files?.[0];
    if (kind === 'audio') {
      if (uploading) return;
      // the entries have to be taken now: the drop data is gone after the event
      droppedFolder(e.dataTransfer.items ?? [])
        .then((files) => {
          if (files) chooseFolder(files);
          else if (f && (f.type.startsWith('audio/') || AUDIO_NAME.test(f.name))) chooseAudio(f);
        })
        .catch(() => setError('Der Ordner kann nicht gelesen werden.'));
      return;
    }
    if (!f) return;
    if (kind === 'pdf' && (f.type === 'application/pdf' || /\.pdf$/i.test(f.name))) setInvitation(f);
  };

  return (
    <div className="max-w-5xl mx-auto space-y-8">
      <section className="bg-white rounded-lg border border-gray-200 p-6">
        <div className="flex items-center gap-4 flex-wrap mb-4">
          <h2 className="text-lg font-medium text-gray-900">Neue Sitzung</h2>
          <div className="flex rounded-lg border border-gray-300 overflow-hidden text-sm" role="tablist" aria-label="Quelle">
            {(
              [
                ['upload', 'Datei hochladen', <UploadIcon key="i" />],
                ['record', 'Live aufnehmen', <MicrophoneIcon key="i" />],
              ] as const
            ).map(([key, label, icon]) => (
              <button
                key={key}
                role="tab"
                aria-selected={source === key}
                onClick={() => setSource(key)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 ${source === key ? 'bg-primary-600 text-white' : 'bg-white text-gray-700 hover:bg-gray-50'}`}
              >
                {icon} {label}
              </button>
            ))}
          </div>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {source === 'record' ? (
            <div className="border-2 border-gray-200 rounded-lg p-4 space-y-3">
              <label className="block text-xs text-gray-600">
                Titel
                <input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="z. B. Vermerk Ortstermin Radweg (sonst „Aufnahme“ mit Datum)"
                  className="mt-1 w-full px-2 py-1.5 text-sm border border-gray-300 rounded"
                />
              </label>
              {support === 'ok' ? (
                <p className="text-xs text-gray-500">
                  Die Aufnahme wird während des Sprechens laufend auf dem Server gesichert. Nach dem Stopp wird transkribiert
                  {invitation ? ' und den TOPs zugeordnet.' : ' und sofort zusammengefasst.'}
                </p>
              ) : (
                <p className="text-xs p-2 bg-amber-50 border border-amber-300 rounded text-amber-900" role="alert">
                  {support === 'insecure'
                    ? 'Aufnehmen ist nur über eine sichere Verbindung (https://) möglich – der Browser gibt das Mikrofon über http nicht frei. Bitte die https-Adresse der Anwendung verwenden. Fertige Aufnahmen lassen sich weiterhin hochladen.'
                    : 'Dieser Browser kann nicht aufnehmen. Bitte einen aktuellen Chrome, Edge, Firefox oder Safari verwenden.'}
                </p>
              )}
            </div>
          ) : (
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDrag('audio');
              }}
              onDragLeave={() => setDrag(null)}
              onDrop={drop('audio')}
              onClick={() => !uploading && audioInput.current?.click()}
              className={`cursor-pointer border-2 border-dashed rounded-lg p-6 text-center transition-colors ${
                drag === 'audio'
                  ? 'border-primary-500 bg-primary-50'
                  : audio || folder
                    ? 'border-green-400 bg-green-50'
                    : 'border-gray-300 hover:border-gray-400'
              }`}
            >
              {folder ? <FolderIcon className="w-10 h-10 mb-2 text-gray-500" /> : <MicrophoneIcon className="w-10 h-10 mb-2 text-gray-500" />}
              <div className="text-sm font-medium text-gray-800">
                {audio ? audio.name : folder ? `Sitzungsordner „${folder.name}“` : 'Aufnahme auswählen oder hierher ziehen'}
              </div>
              {upload ? (
                <UploadStatus upload={upload} onCancel={() => cancelUpload.current?.abort()} />
              ) : (
                <>
                  <div className="text-xs text-gray-500 mt-1">
                    {audio
                      ? `${(audio.size / 1e6).toFixed(1)} MB`
                      : folder
                        ? `${folderMinutes} von ${folder.blocks.reduce((n, b) => n + b.minutes.length, 0)} Minuten gewählt`
                        : 'MP3, WAV, M4A, WebM, OGG, WMA (max. 2 GB) – erforderlich'}
                  </div>
                  <div className="text-xs text-gray-500 mt-2">
                    oder einen Sitzungsordner der Aufnahmesoftware{' '}
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        if (!uploading) folderInput.current?.click();
                      }}
                      className="ml-1 inline-flex items-center gap-1 px-2 py-0.5 rounded border border-gray-300 bg-white text-gray-700 hover:bg-gray-100"
                    >
                      <FolderIcon /> Ordner wählen
                    </button>
                  </div>
                </>
              )}
              <input
                ref={audioInput}
                type="file"
                accept="audio/*,.mp3,.wav,.m4a,.webm,.ogg,.opus,.wma"
                className="hidden"
                onChange={(e) => chooseAudio(e.target.files?.[0] ?? null)}
              />
              <input
                ref={folderInput}
                type="file"
                {...DIRECTORY_PICKER}
                multiple
                aria-label="Sitzungsordner"
                className="hidden"
                onClick={(e) => e.stopPropagation()}
                onChange={(e) => {
                  const files = e.target.files;
                  if (files?.length) chooseFolder(pickedFolder(files));
                  e.target.value = '';
                }}
              />
            </div>
          )}
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDrag('pdf');
            }}
            onDragLeave={() => setDrag(null)}
            onDrop={drop('pdf')}
            onClick={() => !uploading && pdfInput.current?.click()}
            className={`cursor-pointer border-2 border-dashed rounded-lg p-6 text-center transition-colors ${
              drag === 'pdf' ? 'border-primary-500 bg-primary-50' : invitation ? 'border-green-400 bg-green-50' : 'border-gray-300 hover:border-gray-400'
            }`}
          >
            <PdfIcon className="w-10 h-10 mb-2 text-gray-500" />
            <div className="text-sm font-medium text-gray-800">{invitation ? invitation.name : 'Einladung (PDF) auswählen oder hierher ziehen'}</div>
            <div className="text-xs text-gray-500 mt-1">
              optional – die Tagesordnung wird {source === 'record' ? 'während der Aufnahme' : 'während der Transkription'} ausgelesen;
              ohne Einladung wird das Ganze zusammengefasst
            </div>
            <input ref={pdfInput} type="file" accept=".pdf,application/pdf" className="hidden" onChange={(e) => setInvitation(e.target.files?.[0] ?? null)} />
          </div>
        </div>
        {source === 'upload' && folder && (
          <div className="mt-4 border border-gray-200 rounded-lg p-4 space-y-3" role="group" aria-label="Sitzungsordner">
            <label className="block text-xs text-gray-600">
              Titel
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder={folder.name}
                className="mt-1 w-full px-2 py-1.5 text-sm border border-gray-300 rounded"
              />
            </label>
            <fieldset>
              <legend className="text-xs text-gray-600 mb-1">Abschnitte ohne Lücke – nur die gewählten werden hochgeladen</legend>
              <ul className="space-y-1">
                {folder.blocks.map((b) => (
                  <li key={b.key}>
                    <label className="inline-flex items-center gap-2 text-sm text-gray-800 tabular-nums">
                      <input type="checkbox" checked={chosen.has(b.key)} disabled={uploading} onChange={() => toggleBlock(b.key)} />
                      {blockLabel(b)}
                    </label>
                  </li>
                ))}
              </ul>
            </fieldset>
            {folder.blocks.some((b) => b.minutes.length === 1) && (
              <p className="text-xs text-gray-500">Einzelne Minuten sind meist Probeaufnahmen und deshalb nicht gewählt.</p>
            )}
            {folder.channels > 1 && (
              <p className="text-xs text-gray-600">
                Die Aufnahme hat {folder.channels} Kanäle; sie werden zu einer Spur zusammengemischt.
              </p>
            )}
            {folderMinutes === 0 && <p className="text-xs text-amber-800">Bitte mindestens einen Abschnitt wählen.</p>}
          </div>
        )}
        {noGroup && (
          <p className="mt-4 text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-lg p-3">
            Sie sind noch keiner Gruppe zugeordnet und können deshalb keine Sitzungen anlegen. Bitte wenden Sie sich an
            einen Administrator.
          </p>
        )}
        <div className="mt-4 flex items-end gap-4 flex-wrap text-sm">
          {multiGroup && (
            <label className="text-xs text-gray-600">
              Gruppe
              <select
                value={chosenGroup ?? ''}
                onChange={(e) => setNewGroup(e.target.value)}
                aria-label="Gruppe der neuen Sitzung"
                className={`mt-1 block min-w-48 px-2 py-1.5 text-sm border rounded bg-white ${chosenGroup ? 'border-gray-300' : 'border-amber-400'}`}
              >
                <option value="" disabled>
                  Gruppe wählen …
                </option>
                {groups!.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name}
                    {isAdmin && g.member === false ? ' (nicht Mitglied)' : ''}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="text-xs text-gray-600">
            Protokolltyp
            <select
              value={chosenType ?? ''}
              onChange={(e) => setTypeId(e.target.value)}
              aria-label="Protokolltyp"
              disabled={types.length === 0}
              className="mt-1 block min-w-48 px-2 py-1.5 text-sm border border-gray-300 rounded bg-white disabled:bg-gray-50 disabled:text-gray-400"
            >
              {types.length === 0 && <option value="">{chosenGroup ? 'wird geladen …' : 'erst Gruppe wählen'}</option>}
              {types.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-2 py-1.5 text-gray-700" title="Ohne Sprechererkennung: alle Sätze gehören einer Person">
            <input type="checkbox" checked={singleSpeaker} onChange={(e) => setSingle(e.target.checked)} />
            Nur eine Person spricht
          </label>
          {singleSpeaker && (
            <label className="text-xs text-gray-600">
              Name (optional)
              <input
                value={speakerName}
                onChange={(e) => setSpeakerName(e.target.value)}
                placeholder="z. B. Frau Schulz"
                aria-label="Name der sprechenden Person"
                className="mt-1 block w-48 px-2 py-1.5 text-sm border border-gray-300 rounded"
              />
            </label>
          )}
        </div>
        {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
        <div className="mt-4 flex justify-end gap-2">
          {(audio || folder || invitation) && !uploading && (
            <button
              onClick={() => {
                setAudio(null);
                if (folder) setTitle('');
                setFolder(null);
                setInvitation(null);
              }}
              className="px-4 py-2 text-sm text-gray-600 hover:bg-gray-100 rounded-lg"
            >
              Zurücksetzen
            </button>
          )}
          {source === 'upload' ? (
            <button
              onClick={start}
              disabled={!hasUpload || uploading || backendAvailable === false || !chosenGroup}
              className="inline-flex items-center gap-1.5 px-5 py-2 text-sm rounded-lg bg-primary-600 text-white hover:bg-primary-700 disabled:bg-gray-200 disabled:text-gray-400"
            >
              {uploading ? (
                'Wird hochgeladen …'
              ) : (
                <>
                  Hochladen und transkribieren <ForwardIcon />
                </>
              )}
            </button>
          ) : (
            <button
              onClick={start}
              disabled={support !== 'ok' || uploading || backendAvailable === false || !chosenGroup}
              className="inline-flex items-center gap-1.5 px-5 py-2 text-sm rounded-lg bg-primary-600 text-white hover:bg-primary-700 disabled:bg-gray-200 disabled:text-gray-400"
            >
              {uploading ? (
                'Wird angelegt …'
              ) : (
                <>
                  Weiter zur Aufnahme <ForwardIcon />
                </>
              )}
            </button>
          )}
        </div>
      </section>

      <section className="bg-white rounded-lg border border-gray-200">
        <div className="px-6 py-4 border-b border-gray-200 flex items-baseline justify-between gap-4 flex-wrap">
          <div className="flex items-baseline gap-4">
            <h2 className="text-lg font-medium text-gray-900">Letzte Sitzungen</h2>
            {multiGroup && (
              <select
                value={filter}
                onChange={(e) => setGroupFilter(e.target.value)}
                aria-label="Nach Gruppe filtern"
                className="px-2 py-1 text-sm border border-gray-300 rounded bg-white"
              >
                <option value="">Alle Gruppen</option>
                {groups!.map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name}
                  </option>
                ))}
              </select>
            )}
          </div>
          <span className="text-xs text-gray-500">
            {retentionText(filter ? groups!.filter((g) => g.id === filter) : (groups ?? []), retention)}
          </span>
        </div>
        {shown === null ? (
          <p className="p-6 text-sm text-gray-400">Wird geladen …</p>
        ) : shown.length === 0 ? (
          <p className="p-6 text-sm text-gray-400">Noch keine Sitzungen.</p>
        ) : (
          // one grid for all rows (subgrid), so group, change and status line up in columns
          <div
            className={`grid gap-x-4 ${
              multiGroup ? 'grid-cols-[minmax(0,1fr)_auto_auto_auto_auto]' : 'grid-cols-[minmax(0,1fr)_auto_auto_auto]'
            }`}
          >
            <div className="col-span-full grid grid-cols-subgrid px-6 py-2 border-b border-gray-100 text-xs text-gray-500" aria-hidden="true">
              <span>Sitzung</span>
              {multiGroup && <span>Gruppe</span>}
              <span>Zuletzt geändert</span>
              <span>Status</span>
              <span />
            </div>
            <ul className="col-span-full grid grid-cols-subgrid divide-y divide-gray-100">
              {shown.map((s) => {
                const st = statusText(s);
                const changed = s.updated_at ?? s.created_at;
                const deletion = changed + (s.retention_days ?? retention) * 86_400;
                return (
                  <li key={s.id} className="col-span-full grid grid-cols-subgrid items-center px-6 py-3">
                    <button onClick={() => onOpen(s.id)} className="min-w-0 text-left group">
                      <div className="text-sm font-medium text-gray-900 group-hover:text-primary-700 truncate">{s.title}</div>
                      <div className="text-xs text-gray-500">
                        erstellt {dateFmt.format(new Date(s.created_at * 1000))}
                        {s.recording?.state === 'recording'
                          ? ` · ${(s.audio_bytes / 1e6).toFixed(1)} MB gesichert`
                          : ` · ${formatDuration(s.duration_seconds)}`}
                        {s.invitation_filename ? ' · mit Einladung' : ''}
                        <FolderNote session={s} />
                      </div>
                    </button>
                    {multiGroup &&
                      (isAdmin ? (
                        <select
                          value={s.group_id ?? ''}
                          onChange={async (e) => {
                            const target = groups!.find((g) => g.id === e.target.value);
                            if (!target || !window.confirm(`Sitzung „${s.title}“ in die Gruppe „${target.name}“ verschieben?`)) return;
                            try {
                              await moveSession(s.id, target.id);
                            } catch (err) {
                              window.alert(`Sitzung kann nicht verschoben werden: ${err instanceof Error ? err.message : err}`);
                            }
                            void reload();
                          }}
                          aria-label={`Gruppe von ${s.title}`}
                          title="Gruppe (Administratoren können verschieben)"
                          className="justify-self-start text-xs px-1 py-0.5 border border-gray-200 rounded bg-white text-gray-600 max-w-40"
                        >
                          {groups!.map((g) => (
                            <option key={g.id} value={g.id}>
                              {g.name}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <span className="justify-self-start text-xs px-2 py-0.5 rounded-full bg-gray-50 border border-gray-200 text-gray-600 whitespace-nowrap max-w-40 truncate">
                          {s.group_name}
                        </span>
                      ))}
                    <span
                      className="text-xs text-gray-600 whitespace-nowrap tabular-nums"
                      title={`Zuletzt geändert am ${dateFmt.format(new Date(changed * 1000))}; ohne weitere Änderung wird die Sitzung am ${dayFmt.format(new Date(deletion * 1000))} gelöscht`}
                    >
                      {changedText(changed)}
                    </span>
                    <span
                      className={`justify-self-start inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full whitespace-nowrap ${
                        st.tone === 'ok' ? 'bg-gray-100 text-gray-600' : st.tone === 'busy' ? 'bg-primary-100 text-primary-700' : 'bg-red-100 text-red-700'
                      }`}
                    >
                      {st.recording && <RecordIcon className="text-red-600" />}
                      {st.text}
                    </span>
                    <div className="flex items-center gap-2">
                      <button onClick={() => onOpen(s.id)} className="px-3 py-1 text-sm bg-gray-100 hover:bg-gray-200 rounded-lg">
                        Öffnen
                      </button>
                      <button
                        onClick={async () => {
                          if (!window.confirm(`Sitzung „${s.title}“ mit Audio, Transkript und Zusammenfassungen endgültig löschen?`)) return;
                          try {
                            await deleteSession(s.id);
                          } catch (e) {
                            // e.g. 423: someone is editing the session right now
                            window.alert(`Sitzung kann nicht gelöscht werden: ${e instanceof Error ? e.message : e}`);
                          }
                          void reload();
                        }}
                        className="px-2 py-1 text-sm text-red-600 hover:bg-red-50 rounded-lg"
                        aria-label={`Sitzung ${s.title} löschen`}
                      >
                        Löschen
                      </button>
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
      </section>
    </div>
  );
}
