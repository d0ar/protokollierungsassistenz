import { useCallback, useEffect, useMemo, useRef, useState, type DragEvent } from 'react';
import { createRecording, createSession, deleteSession, listSessions, type SessionStartOptions } from '../api';
import { useLocalStorage } from '../hooks/useLocalStorage';
import { pickMime, recordingSupport } from '../lib/recorder';
import { formatDuration } from '../lib/transcript';
import type { Session, SettingsView } from '../types';

interface StartPageProps {
  backendAvailable: boolean | null;
  onOpen: (sessionId: string) => void;
  settings: SettingsView | null;
}

const AUDIO_NAME = /\.(mp3|wav|m4a|webm|ogg|opus)$/i;
const DICTATION_TYPE = 'diktat';
/** a recording without a chunk for this long is shown as interrupted */
const RECORDING_STALE_SECONDS = 30;

function statusText(s: Session): { text: string; tone: 'ok' | 'busy' | 'error' } {
  const rec = s.recording;
  if (rec?.state === 'recording') {
    const live = !!s.lock && !!rec.last_chunk_at && Date.now() / 1000 - rec.last_chunk_at < RECORDING_STALE_SECONDS;
    return live ? { text: '● Aufnahme läuft', tone: 'busy' } : { text: 'Aufnahme unterbrochen', tone: 'error' };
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

const dateFmt = new Intl.DateTimeFormat('de-DE', { dateStyle: 'medium', timeStyle: 'short' });

export default function StartPage({ backendAvailable, onOpen, settings }: StartPageProps) {
  const [sessions, setSessions] = useState<Session[] | null>(null);
  const [retention, setRetention] = useState(7);
  const [audio, setAudio] = useState<File | null>(null);
  const [invitation, setInvitation] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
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
  const singleSpeaker = single ?? !invitation;
  const types = settings?.protocol_types ?? [];
  const suggestedType =
    singleSpeaker && types.some((t) => t.id === DICTATION_TYPE) ? DICTATION_TYPE : (settings?.default_type_id ?? null);
  const chosenType = typeId && types.some((t) => t.id === typeId) ? typeId : suggestedType;
  const options: SessionStartOptions = { title, protocolTypeId: chosenType, singleSpeaker, speakerName };

  const reload = useCallback(async () => {
    try {
      const r = await listSessions();
      setSessions(r.sessions);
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

  const start = async () => {
    if (source === 'upload' && !audio) return;
    setUploading(true);
    setError(null);
    try {
      const s =
        source === 'upload' ? await createSession(audio!, invitation, options) : await createRecording(pickMime(), invitation, options);
      onOpen(s.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unbekannter Fehler');
      setUploading(false);
    }
  };

  const drop = (kind: 'audio' | 'pdf') => (e: DragEvent) => {
    e.preventDefault();
    setDrag(null);
    const f = e.dataTransfer.files?.[0];
    if (!f) return;
    if (kind === 'audio' && (f.type.startsWith('audio/') || AUDIO_NAME.test(f.name))) setAudio(f);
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
                ['upload', '📁 Datei hochladen'],
                ['record', '🎙 Live aufnehmen'],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                role="tab"
                aria-selected={source === key}
                onClick={() => setSource(key)}
                className={`px-3 py-1.5 ${source === key ? 'bg-primary-600 text-white' : 'bg-white text-gray-700 hover:bg-gray-50'}`}
              >
                {label}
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
              onClick={() => audioInput.current?.click()}
              className={`cursor-pointer border-2 border-dashed rounded-lg p-6 text-center transition-colors ${
                drag === 'audio' ? 'border-primary-500 bg-primary-50' : audio ? 'border-green-400 bg-green-50' : 'border-gray-300 hover:border-gray-400'
              }`}
            >
              <div className="text-3xl mb-2">🎙️</div>
              <div className="text-sm font-medium text-gray-800">{audio ? audio.name : 'Aufnahme auswählen oder hierher ziehen'}</div>
              <div className="text-xs text-gray-500 mt-1">
                {audio ? `${(audio.size / 1e6).toFixed(1)} MB` : 'MP3, WAV, M4A, WebM, OGG (max. 2 GB) – erforderlich'}
              </div>
              <input
                ref={audioInput}
                type="file"
                accept="audio/*,.mp3,.wav,.m4a,.webm,.ogg,.opus"
                className="hidden"
                onChange={(e) => setAudio(e.target.files?.[0] ?? null)}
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
            onClick={() => pdfInput.current?.click()}
            className={`cursor-pointer border-2 border-dashed rounded-lg p-6 text-center transition-colors ${
              drag === 'pdf' ? 'border-primary-500 bg-primary-50' : invitation ? 'border-green-400 bg-green-50' : 'border-gray-300 hover:border-gray-400'
            }`}
          >
            <div className="text-3xl mb-2">📄</div>
            <div className="text-sm font-medium text-gray-800">{invitation ? invitation.name : 'Einladung (PDF) auswählen oder hierher ziehen'}</div>
            <div className="text-xs text-gray-500 mt-1">
              optional – die Tagesordnung wird {source === 'record' ? 'während der Aufnahme' : 'während der Transkription'} ausgelesen;
              ohne Einladung wird das Ganze zusammengefasst
            </div>
            <input ref={pdfInput} type="file" accept=".pdf,application/pdf" className="hidden" onChange={(e) => setInvitation(e.target.files?.[0] ?? null)} />
          </div>
        </div>
        <div className="mt-4 flex items-end gap-4 flex-wrap text-sm">
          <label className="text-xs text-gray-600">
            Protokolltyp
            <select
              value={chosenType ?? ''}
              onChange={(e) => setTypeId(e.target.value)}
              aria-label="Protokolltyp"
              className="mt-1 block min-w-48 px-2 py-1.5 text-sm border border-gray-300 rounded bg-white"
            >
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
          {(audio || invitation) && (
            <button
              onClick={() => {
                setAudio(null);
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
              disabled={!audio || uploading || backendAvailable === false}
              className="px-5 py-2 text-sm rounded-lg bg-primary-600 text-white hover:bg-primary-700 disabled:bg-gray-200 disabled:text-gray-400"
            >
              {uploading ? 'Wird hochgeladen …' : 'Hochladen und transkribieren →'}
            </button>
          ) : (
            <button
              onClick={start}
              disabled={support !== 'ok' || uploading || backendAvailable === false}
              className="px-5 py-2 text-sm rounded-lg bg-primary-600 text-white hover:bg-primary-700 disabled:bg-gray-200 disabled:text-gray-400"
            >
              {uploading ? 'Wird angelegt …' : 'Weiter zur Aufnahme →'}
            </button>
          )}
        </div>
      </section>

      <section className="bg-white rounded-lg border border-gray-200">
        <div className="px-6 py-4 border-b border-gray-200 flex items-baseline justify-between">
          <h2 className="text-lg font-medium text-gray-900">Letzte Sitzungen</h2>
          <span className="text-xs text-gray-500">werden {retention} Tage nach der letzten Änderung gelöscht</span>
        </div>
        {sessions === null ? (
          <p className="p-6 text-sm text-gray-400">Wird geladen …</p>
        ) : sessions.length === 0 ? (
          <p className="p-6 text-sm text-gray-400">Noch keine Sitzungen.</p>
        ) : (
          <ul className="divide-y divide-gray-100">
            {sessions.map((s) => {
              const st = statusText(s);
              return (
                <li key={s.id} className="px-6 py-3 flex items-center gap-4">
                  <button onClick={() => onOpen(s.id)} className="flex-1 min-w-0 text-left group">
                    <div className="text-sm font-medium text-gray-900 group-hover:text-primary-700 truncate">{s.title}</div>
                    <div className="text-xs text-gray-500">
                      {dateFmt.format(new Date(s.created_at * 1000))}
                      {s.recording?.state === 'recording'
                        ? ` · ${(s.audio_bytes / 1e6).toFixed(1)} MB gesichert`
                        : ` · ${formatDuration(s.duration_seconds)}`}
                      {s.invitation_filename ? ' · mit Einladung' : ''}
                    </div>
                  </button>
                  <span
                    className={`text-xs px-2 py-0.5 rounded-full whitespace-nowrap ${
                      st.tone === 'ok' ? 'bg-gray-100 text-gray-600' : st.tone === 'busy' ? 'bg-primary-100 text-primary-700' : 'bg-red-100 text-red-700'
                    }`}
                  >
                    {st.text}
                  </span>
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
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
