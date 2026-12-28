import type { Job, Session, WorkState } from '../types';
import { minuteLabel } from '../lib/sessionFolder';
import { CheckIcon, FolderIcon, WarningIcon } from './Icons';

interface ProcessingViewProps {
  session: Session;
  job: Job | null;
  state: WorkState | null;
  extracting: boolean;
  onDelete: () => void;
}

const PHASES = [
  { at: 5, label: 'Audio laden' },
  { at: 15, label: 'Transkription' },
  { at: 45, label: 'Alignment (Satzgrenzen)' },
  { at: 65, label: 'Sprechererkennung' },
  { at: 85, label: 'Zusammenführen' },
];

/** Where the audio came from, when it was joined from a session folder (requirement 46). */
export function FolderImportNote({ session }: { session: Session }) {
  const f = session.folder_import;
  if (!f) return null;
  const silent = f.silent_minutes;
  return (
    <div className="mt-6 space-y-2 text-sm">
      <p className="flex items-start gap-2 text-gray-600">
        <FolderIcon className="mt-0.5" />
        <span>
          Aus dem Sitzungsordner „{f.folder}“ zusammengefügt: {f.minutes} Minuten in {f.blocks.length}{' '}
          {f.blocks.length === 1 ? 'Abschnitt' : 'Abschnitten'}
          {f.channels > 1 ? `, ${f.channels} Kanäle zusammengemischt` : ''}.
        </span>
      </p>
      {silent.length > 0 && (
        <p className="flex items-start gap-2 p-3 bg-amber-50 border border-amber-300 rounded-lg text-amber-900" role="alert">
          <WarningIcon className="mt-0.5" />
          <span>
            {silent.length === 1 ? 'Eine Minute war' : `${silent.length} Minuten waren`} nicht lesbar und{' '}
            {silent.length === 1 ? 'wurde' : 'wurden'} durch Stille ersetzt: {silent.map(minuteLabel).join(', ')}.
          </span>
        </p>
      )}
    </div>
  );
}

/** Transcription progress; the job keeps running when the page is closed. */
export default function ProcessingView({ session, job, state, extracting, onDelete }: ProcessingViewProps) {
  const progress = job?.progress ?? 0;
  const failed = job?.status === 'failed' || job?.status === 'cancelled';
  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div className="bg-white rounded-lg border border-gray-200 p-8">
        <h2 className="text-xl font-medium text-gray-900 text-center mb-1">{session.title}</h2>
        <p className="text-center text-sm text-gray-500 mb-6">
          {job?.status === 'queued'
            ? `In der Warteschlange${job.queue_position ? ` (Platz ${job.queue_position})` : ''} – eine andere Transkription läuft gerade.`
            : failed
              ? 'Die Transkription ist fehlgeschlagen.'
              : 'Transkription läuft. Sie können die Seite schließen und später über „Letzte Sitzungen“ weitermachen.'}
        </p>
        <div className="h-3 bg-gray-200 rounded-full overflow-hidden">
          <div className={`h-full transition-all duration-500 ${failed ? 'bg-red-500' : 'bg-primary-500'}`} style={{ width: `${progress}%` }} />
        </div>
        <div className="flex justify-between mt-2 text-xs text-gray-500">
          <span>{job?.message}</span>
          <span className="tabular-nums">{progress} %</span>
        </div>
        <ol className="mt-6 space-y-2">
          {PHASES.map((p, i) => {
            const next = PHASES[i + 1]?.at ?? 100;
            const done = progress >= next;
            const active = !done && progress >= p.at && job?.status === 'running';
            return (
              <li key={p.label} className="flex items-center gap-3 text-sm">
                <span
                  className={`w-5 h-5 rounded-full flex items-center justify-center text-[10px] ${
                    done ? 'bg-green-500 text-white' : active ? 'bg-primary-500 text-white animate-pulse' : 'bg-gray-200 text-gray-400'
                  }`}
                >
                  {done ? <CheckIcon className="w-3.5 h-3.5" /> : i + 1}
                </span>
                <span className={done ? 'text-green-700' : active ? 'text-gray-900' : 'text-gray-400'}>{p.label}</span>
              </li>
            );
          })}
        </ol>
        {session.folder_import && <FolderImportNote session={session} />}
        {job && job.attempts > 1 && !failed && (
          <p className="mt-4 text-xs text-amber-700">Nach einem Neustart des Servers automatisch fortgesetzt (Versuch {job.attempts}).</p>
        )}
        {failed && (
          <div className="mt-6 p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700">
            {job?.error ?? 'Abgebrochen'}
            <button onClick={onDelete} className="ml-3 underline">
              Sitzung löschen
            </button>
          </div>
        )}
      </div>
      {(extracting || (state?.tops.length ?? 0) > 0) && (
        <div className="bg-white rounded-lg border border-gray-200 p-6">
          <h3 className="text-sm font-medium text-gray-800 mb-2">Tagesordnung aus der Einladung</h3>
          {extracting ? (
            <p className="text-sm text-gray-500">Wird ausgelesen …</p>
          ) : (
            <ol className="text-sm text-gray-700 space-y-1">
              {state!.tops.map((t) => (
                <li key={t.id}>
                  <span className="tabular-nums text-gray-500">{t.number}.</span> {t.title}
                </li>
              ))}
            </ol>
          )}
        </div>
      )}
    </div>
  );
}
