import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { appendRecordingChunk, finishRecording, newRecordingPart } from '../api';
import { CHUNK_SECONDS, ChunkUploader, pickMime, recordingSupport, type UploadState } from '../lib/recorder';
import { formatTime } from '../lib/transcript';
import type { Session } from '../types';

interface RecordingViewProps {
  session: Session;
  /** another tab/device holds the session (it may be recording there) */
  readOnly: boolean;
  onSession: (s: Session) => void;
  onDiscard: () => void;
}

type Phase = 'ready' | 'recording' | 'paused' | 'stopping';

const mb = (bytes: number) => `${(bytes / 1e6).toFixed(1)} MB`;

/**
 * Live recording (requirement 30). The audio goes to the server in chunks of a few
 * seconds while recording; an interrupted recording can be continued (new part) or
 * finished. Finishing joins the parts and starts the transcription.
 */
export default function RecordingView({ session, readOnly, onSession, onDiscard }: RecordingViewProps) {
  const support = useMemo(() => recordingSupport(), []);
  const rec = session.recording!;
  // stored when the view opened; what this view sends is counted separately
  const [savedBefore] = useState(() => rec.parts.reduce((sum, p) => sum + p.bytes, 0));
  const [phase, setPhase] = useState<Phase>('ready');
  const [error, setError] = useState<string | null>(null);
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [deviceId, setDeviceId] = useState<string>('');
  const [level, setLevel] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const [upload, setUpload] = useState<UploadState>({ pending: 0, offline: false, error: null });
  const [sentBytes, setSentBytes] = useState(0);
  const [interrupted, setInterrupted] = useState(savedBefore > 0);

  const stream = useRef<MediaStream | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const stopping = useRef(false);
  const usedPart = useRef(false);
  const setPhaseBoth = setPhase;

  const uploader = useMemo(
    () =>
      new ChunkUploader(async (part, seq, blob) => {
        await appendRecordingChunk(session.id, part, seq, blob);
        setSentBytes((b) => b + blob.size);
      }, setUpload),
    [session.id],
  );

  // ----- microphone and level meter -----
  const openMic = useCallback(async (id: string) => {
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    try {
      const s = await navigator.mediaDevices.getUserMedia({ audio: id ? { deviceId: { exact: id } } : true });
      stream.current = s;
      const all = await navigator.mediaDevices.enumerateDevices();
      setDevices(all.filter((d) => d.kind === 'audioinput'));
      setDeviceId(s.getAudioTracks()[0]?.getSettings().deviceId ?? id);
      setError(null);
      return s;
    } catch (e) {
      setError(
        e instanceof DOMException && e.name === 'NotAllowedError'
          ? 'Kein Zugriff auf das Mikrofon – bitte im Browser erlauben (Schloss-Symbol in der Adresszeile).'
          : `Mikrofon nicht verfügbar: ${e instanceof Error ? e.message : e}`,
      );
      return null;
    }
  }, []);

  const [micStream, setMicStream] = useState<MediaStream | null>(null);
  useEffect(() => {
    if (support !== 'ok' || readOnly) return;
    let cancelled = false;
    void openMic('').then((s) => !cancelled && setMicStream(s));
    return () => {
      cancelled = true;
    };
  }, [support, readOnly, openMic]);

  useEffect(() => {
    if (!micStream) return;
    const ctx = new AudioContext();
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 1024;
    ctx.createMediaStreamSource(micStream).connect(analyser);
    const data = new Float32Array(analyser.fftSize);
    let raf = 0;
    let last = 0;
    const tick = (t: number) => {
      raf = requestAnimationFrame(tick);
      if (t - last < 80) return;
      last = t;
      analyser.getFloatTimeDomainData(data);
      let sum = 0;
      for (const v of data) sum += v * v;
      // RMS on a logarithmic scale: -60 dB .. 0 dB -> 0 .. 1
      const db = 20 * Math.log10(Math.sqrt(sum / data.length) || 1e-6);
      setLevel(Math.max(0, Math.min(1, (db + 60) / 60)));
    };
    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      void ctx.close();
    };
  }, [micStream]);

  // release everything when leaving; a running recording sends its last chunk
  useEffect(
    () => () => {
      stopping.current = true;
      if (recorder.current && recorder.current.state !== 'inactive') recorder.current.stop();
      stream.current?.getTracks().forEach((t) => t.stop());
    },
    [],
  );

  // ----- timer, wake lock, leaving the page -----
  useEffect(() => {
    if (phase !== 'recording') return;
    const t = window.setInterval(() => setElapsed((e) => e + 0.25), 250);
    return () => window.clearInterval(t);
  }, [phase]);

  useEffect(() => {
    if (phase !== 'recording' || !('wakeLock' in navigator)) return;
    let lock: WakeLockSentinel | null = null;
    const acquire = () => {
      if (document.visibilityState === 'visible') {
        navigator.wakeLock.request('screen').then((l) => (lock = l), () => undefined);
      }
    };
    acquire();
    document.addEventListener('visibilitychange', acquire);
    return () => {
      document.removeEventListener('visibilitychange', acquire);
      void lock?.release().catch(() => undefined);
    };
  }, [phase]);

  const busy = phase === 'recording' || phase === 'paused' || upload.pending > 0;
  useEffect(() => {
    if (!busy) return;
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
    };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [busy]);

  // ----- actions -----
  const start = async () => {
    setError(null);
    const s = stream.current ?? (await openMic(deviceId));
    if (!s) return;
    const mime = pickMime();
    const last = rec.parts[rec.parts.length - 1];
    let part = rec.parts.length - 1;
    const sameFormat = last && last.mime.split(';')[0] === mime.split(';')[0];
    try {
      // a part is one container stream: continuing needs a new part
      if (!last || last.bytes > 0 || last.next_seq > 0 || usedPart.current || !sameFormat) {
        part = (await newRecordingPart(session.id, mime)).part;
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return;
    }
    usedPart.current = true;
    let seq = 0;
    const r = new MediaRecorder(s, mime ? { mimeType: mime } : undefined);
    r.ondataavailable = (e) => {
      if (e.data.size > 0) uploader.push(part, seq++, e.data);
    };
    r.onstop = () => {
      if (!stopping.current) {
        // not stopped by us: microphone gone, page put to sleep (mobile) …
        setPhaseBoth('ready');
        setInterrupted(true);
        setError('Die Aufnahme wurde unterbrochen. Das bisher Aufgenommene ist gesichert – „Fortsetzen“ nimmt weiter auf.');
      }
    };
    s.getAudioTracks().forEach((t) => (t.onended = () => r.state !== 'inactive' && r.stop()));
    stopping.current = false;
    recorder.current = r;
    r.start(CHUNK_SECONDS * 1000);
    setInterrupted(false);
    setPhaseBoth('recording');
  };

  const pause = () => {
    recorder.current?.pause();
    setPhaseBoth('paused');
  };
  const resume = () => {
    recorder.current?.resume();
    setPhaseBoth('recording');
  };

  const finish = async () => {
    setError(null);
    const r = recorder.current;
    if (r && r.state !== 'inactive') {
      stopping.current = true;
      const stopped = new Promise<void>((resolve) => r.addEventListener('stop', () => resolve(), { once: true }));
      r.stop();
      await stopped;
    }
    setPhaseBoth('stopping');
    if (!(await uploader.drained())) {
      setPhaseBoth('ready');
      setError(`Die Aufnahme konnte nicht vollständig übertragen werden: ${upload.error ?? 'unbekannter Fehler'}`);
      return;
    }
    try {
      onSession(await finishRecording(session.id));
    } catch (e) {
      setPhaseBoth('ready');
      setInterrupted(true);
      setError(`Abschließen fehlgeschlagen: ${e instanceof Error ? e.message : e}`);
    }
  };

  // ----- view -----
  const saved = savedBefore + sentBytes;
  const recording = phase === 'recording' || phase === 'paused';

  if (readOnly) {
    return (
      <div className="max-w-md mx-auto mt-10 p-6 bg-white rounded-lg border border-gray-200 text-sm text-gray-700 text-center">
        Diese Aufnahme ist an einem anderen Gerät oder in einem anderen Fenster geöffnet. Bisher gesichert: {mb(saved)}.
      </div>
    );
  }

  return (
    <div className="max-w-md mx-auto mt-4 sm:mt-8 p-5 sm:p-6 bg-white rounded-lg border border-gray-200 space-y-5" data-testid="recording-view">
      <div className="text-center">
        <h2 className="text-lg font-medium text-gray-900">{session.title}</h2>
        <p className="text-xs text-gray-500">
          {session.options?.single_speaker
            ? `Eine Person${session.options.speaker_name ? `: ${session.options.speaker_name}` : ''}`
            : 'Mehrere Personen'}
          {session.has_invitation ? ' · mit Einladung' : ' · ohne Tagesordnung'}
        </p>
      </div>

      {support !== 'ok' ? (
        <div className="p-3 bg-amber-50 border border-amber-300 rounded-lg text-sm text-amber-900" role="alert">
          {support === 'insecure' ? (
            <>
              Der Browser erlaubt das Mikrofon nur über eine sichere Verbindung (<strong>https://</strong>). Diese Seite ist
              über http geöffnet. Bitte die Anwendung über ihre https-Adresse aufrufen (siehe Betriebshandbuch, „Live
              aufnehmen“).
            </>
          ) : (
            'Dieser Browser kann nicht aufnehmen. Bitte einen aktuellen Chrome, Edge, Firefox oder Safari verwenden.'
          )}
        </div>
      ) : (
        <>
          {devices.length > 1 && !recording && phase !== 'stopping' && (
            <label className="block text-xs text-gray-600">
              Mikrofon
              <select
                value={deviceId}
                onChange={(e) => {
                  setDeviceId(e.target.value);
                  void openMic(e.target.value).then(setMicStream);
                }}
                className="mt-1 w-full text-sm border border-gray-300 rounded px-2 py-1.5"
              >
                {devices.map((d, i) => (
                  <option key={d.deviceId || i} value={d.deviceId}>
                    {d.label || `Mikrofon ${i + 1}`}
                  </option>
                ))}
              </select>
            </label>
          )}
          <div>
            <div className="h-2 bg-gray-100 rounded-full overflow-hidden" aria-label="Pegel" role="meter" aria-valuenow={Math.round(level * 100)}>
              <div
                className={`h-full transition-[width] duration-75 ${level > 0.9 ? 'bg-red-500' : 'bg-accent-500'}`}
                style={{ width: `${Math.round(level * 100)}%` }}
              />
            </div>
            <p className="mt-1 text-[11px] text-gray-500 text-center">
              {micStream ? 'Pegel – beim Sprechen sollte der Balken deutlich ausschlagen' : 'Mikrofon wird angefragt …'}
            </p>
          </div>

          <div className="text-center">
            <div className="text-4xl font-light tabular-nums text-gray-900" aria-live="off">
              {formatTime(elapsed)}
            </div>
            <div className={`text-xs mt-1 ${phase === 'recording' ? 'text-red-600 font-medium animate-pulse' : 'text-gray-500'}`}>
              {phase === 'recording' ? '● Aufnahme läuft' : phase === 'paused' ? '❚❚ Pausiert' : phase === 'stopping' ? 'Wird abgeschlossen …' : ' '}
            </div>
          </div>

          <div className="flex items-center justify-center gap-3">
            {!recording && phase !== 'stopping' && (
              <button
                onClick={() => void start()}
                disabled={!micStream}
                className="w-20 h-20 rounded-full bg-red-600 text-white text-sm font-medium shadow hover:bg-red-700 disabled:opacity-40"
              >
                {interrupted ? 'Fort­setzen' : '● Start'}
              </button>
            )}
            {phase === 'recording' && (
              <button onClick={pause} className="px-4 py-2 rounded-lg border border-gray-300 hover:bg-gray-50 text-sm">
                ❚❚ Pause
              </button>
            )}
            {phase === 'paused' && (
              <button onClick={resume} className="px-4 py-2 rounded-lg border border-gray-300 hover:bg-gray-50 text-sm">
                ● Weiter
              </button>
            )}
            {recording && (
              <button onClick={() => void finish()} className="px-4 py-2 rounded-lg bg-primary-600 text-white hover:bg-primary-700 text-sm">
                ■ Stopp und transkribieren
              </button>
            )}
          </div>
        </>
      )}

      <div className="text-xs text-center space-y-1">
        <p className="text-gray-500">Auf dem Server gesichert: {mb(saved)}</p>
        {upload.pending > 0 && (
          <p className={upload.offline ? 'text-amber-700' : 'text-gray-500'}>
            {upload.offline ? '⚠ Verbindung unterbrochen – ' : ''}
            {upload.pending * CHUNK_SECONDS} s Aufnahme warten auf Übertragung
          </p>
        )}
        {upload.error && <p className="text-red-700">Übertragung gestoppt: {upload.error}</p>}
      </div>

      {error && (
        <p className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded p-2" role="status">
          {error}
        </p>
      )}

      {!recording && phase !== 'stopping' && (
        <div className="flex items-center justify-between gap-2 pt-2 border-t border-gray-100">
          <button
            onClick={() => window.confirm('Aufnahme verwerfen und die Sitzung löschen?') && onDiscard()}
            className="px-3 py-1.5 text-sm text-red-600 hover:bg-red-50 rounded-lg"
          >
            Verwerfen
          </button>
          {saved > 0 && (
            <button onClick={() => void finish()} className="px-3 py-1.5 text-sm rounded-lg bg-primary-600 text-white hover:bg-primary-700">
              Abschließen und transkribieren →
            </button>
          )}
        </div>
      )}
    </div>
  );
}
