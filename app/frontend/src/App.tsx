import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { audioUrl, checkBackendHealth, deleteSession, extractSessionTops, getSession, getTranscript } from './api';
import AssignmentPage from './components/AssignmentPage';
import Layout from './components/Layout';
import ProcessingView from './components/ProcessingView';
import ProtocolPage from './components/ProtocolPage';
import SettingsDrawer from './components/SettingsDrawer';
import StartPage from './components/StartPage';
import StepIndicator from './components/StepIndicator';
import { useToast, type ToastMessage } from './components/Toast';
import { useSessionEvents } from './hooks/useSessionEvents';
import { useSettings } from './hooks/useSettings';
import { topSummaryInfo, useSummaries } from './hooks/useSummaries';
import { useWorkState, type SaveStatus } from './hooks/useWorkState';
import { newId } from './lib/agenda';
import { newerJob } from './lib/jobs';
import type { Sentence, Session, SettingsView } from './types';

type View = 'assign' | 'protocol';
interface Route {
  session: string | null;
  view: View;
}

function readRoute(): Route {
  const p = new URLSearchParams(window.location.search);
  return { session: p.get('s'), view: p.get('v') === 'protocol' ? 'protocol' : 'assign' };
}

function useRoute(): [Route, (r: Route) => void] {
  const [route, setRoute] = useState(readRoute);
  useEffect(() => {
    const onPop = () => setRoute(readRoute());
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);
  const navigate = useCallback((r: Route) => {
    const p = new URLSearchParams();
    if (r.session) p.set('s', r.session);
    if (r.session && r.view === 'protocol') p.set('v', 'protocol');
    const qs = p.toString();
    window.history.pushState(null, '', qs ? `?${qs}` : window.location.pathname);
    setRoute(r);
  }, []);
  return [route, navigate];
}

export default function App() {
  const [route, navigate] = useRoute();
  const [backendAvailable, setBackendAvailable] = useState<boolean | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const settings = useSettings();
  const { show: toast, view: toastView } = useToast();

  useEffect(() => {
    void checkBackendHealth().then(setBackendAvailable);
  }, []);

  return (
    <Layout
      wide={!!route.session}
      onHome={() => navigate({ session: null, view: 'assign' })}
      onSettingsClick={() => setSettingsOpen(true)}
    >
      {backendAvailable === false && (
        <div className="mb-4 p-3 bg-yellow-50 border border-yellow-200 rounded-lg text-sm text-yellow-800">
          Backend nicht erreichbar oder startet noch (Modelle werden geladen).
        </div>
      )}
      {route.session ? (
        <SessionScreen
          key={route.session}
          sessionId={route.session}
          view={route.view}
          navigate={(view) => navigate({ session: route.session, view })}
          goHome={() => navigate({ session: null, view: 'assign' })}
          settings={settings.view}
          toast={toast}
        />
      ) : (
        <StartPage backendAvailable={backendAvailable} onOpen={(id) => navigate({ session: id, view: 'assign' })} />
      )}
      <SettingsDrawer open={settingsOpen} onClose={() => setSettingsOpen(false)} view={settings.view} update={settings.update} />
      {toastView}
    </Layout>
  );
}

const SAVE_TEXT: Record<SaveStatus, string> = {
  idle: '',
  pending: 'Änderungen …',
  saving: 'speichert …',
  saved: '✓ gespeichert',
  error: '⚠ Speichern fehlgeschlagen – wird wiederholt',
  conflict: '',
};

interface SessionScreenProps {
  sessionId: string;
  view: View;
  navigate: (view: View) => void;
  goHome: () => void;
  settings: SettingsView | null;
  toast: (t: ToastMessage) => void;
}

function SessionScreen({ sessionId, view, navigate, goHome, settings, toast }: SessionScreenProps) {
  const [session, setSession] = useState<Session | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [sentences, setSentences] = useState<Sentence[] | null>(null);
  const [extracting, setExtracting] = useState(false);
  const events = useSessionEvents(sessionId);
  const { state, setState, saveStatus, flush, getState } = useWorkState(sessionId);
  const summaries = useSummaries(sessionId, events.jobs);

  useEffect(() => {
    getSession(sessionId)
      .then(setSession)
      .catch((e: Error) => setLoadError(e.message));
  }, [sessionId]);

  const transcriptionJob = session?.transcription_job_id
    ? newerJob(events.jobs[session.transcription_job_id], session.transcription)
    : null;
  const transcribed = transcriptionJob?.status === 'completed';
  const transcriptionDone = transcribed || transcriptionJob?.status === 'failed' || transcriptionJob?.status === 'cancelled';

  // fallback when the event stream does not get through: poll the session
  useEffect(() => {
    if (!session || transcriptionDone) return;
    const t = window.setInterval(() => {
      getSession(sessionId).then(setSession).catch(() => undefined);
    }, 3000);
    return () => window.clearInterval(t);
  }, [session, transcriptionDone, sessionId]);

  useEffect(() => {
    if (!transcribed || sentences) return;
    getTranscript(sessionId)
      .then((t) => setSentences(t.sentences))
      .catch((e: Error) => setLoadError(e.message));
    void getSession(sessionId).then(setSession);
  }, [transcribed, sentences, sessionId]);

  // read the agenda from the invitation once, in parallel to the transcription
  const extractStarted = useRef(false);
  useEffect(() => {
    if (!session?.has_invitation || !state || extractStarted.current) return;
    if (state.tops.length > 0 || state.invitationTops) return;
    extractStarted.current = true;
    setExtracting(true);
    extractSessionTops(sessionId)
      .then((r) =>
        setState((prev) =>
          prev.tops.length > 0
            ? prev
            : {
                ...prev,
                tops: r.items.map((item) => ({ id: newId(), number: item.number, title: item.title })),
                invitationTops: r.items,
                meta: { ...prev.meta, committee: prev.meta.committee || r.committee || undefined, date: prev.meta.date || r.date || undefined },
              },
        ),
      )
      .catch((e: Error) => toast({ text: `Tagesordnung konnte nicht gelesen werden: ${e.message}`, duration: 8000 }))
      .finally(() => setExtracting(false));
  }, [session?.has_invitation, state, sessionId, setState, toast]);

  // "nur fehlende erzeugen" when moving on to the protocol (decision 15)
  const goToProtocol = useCallback(async () => {
    const state = getState();
    if (!state || !sentences) return;
    await flush();
    navigate('protocol');
    for (const top of state.tops) {
      const info = topSummaryInfo(top, summaries.summaries[top.id] ?? null, state, sentences, settings);
      if (info.status === 'empty' || (info.status === 'failed' && !info.summary?.text)) {
        try {
          await summaries.generate(top, state, sentences);
        } catch (e) {
          toast({ text: `Zusammenfassung für „${top.title}“ konnte nicht gestartet werden: ${e instanceof Error ? e.message : e}` });
        }
      }
    }
  }, [getState, sentences, summaries, settings, navigate, toast, flush]);

  const highlightTerms = useMemo(() => settings?.settings.highlight_terms ?? [], [settings]);

  if (loadError) {
    return (
      <div className="max-w-xl mx-auto mt-10 p-4 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700">
        Sitzung konnte nicht geladen werden: {loadError}{' '}
        <button onClick={goHome} className="underline">
          Zur Sitzungsliste
        </button>
      </div>
    );
  }
  if (events.deleted) {
    return (
      <p className="mt-10 text-center text-sm text-gray-600">
        Diese Sitzung wurde gelöscht.{' '}
        <button onClick={goHome} className="underline">
          Zur Sitzungsliste
        </button>
      </p>
    );
  }
  if (!session || !state) return <p className="mt-10 text-center text-sm text-gray-400">Sitzung wird geladen …</p>;

  const ready = transcribed && sentences !== null;
  const step = !ready ? 'upload' : view;

  return (
    <div className="h-full min-h-0 flex flex-col gap-3">
      <div className="flex items-center gap-4 flex-wrap shrink-0">
        <StepIndicator
          current={step}
          enabled={ready ? ['upload', 'assign', 'protocol'] : ['upload']}
          onSelect={(s) => (s === 'upload' ? goHome() : s === 'protocol' ? void goToProtocol() : navigate('assign'))}
        />
        <span className="text-sm text-gray-700 font-medium truncate max-w-md" title={session.audio_filename}>
          {session.title}
        </span>
        {!events.live && (
          <span
            className="text-xs text-amber-700 ml-auto"
            title="Die Live-Verbindung (Server-Sent Events) kommt nicht an, z. B. weil ein Proxy oder Virenscanner sie zurückhält. Über https:// klappt es meist."
          >
            ⚠ Live-Verbindung gestört – Stand wird alle 3 s abgefragt
          </span>
        )}
        <span className={`text-xs text-gray-500 ${events.live ? 'ml-auto' : ''}`}>{SAVE_TEXT[saveStatus]}</span>
      </div>
      {saveStatus === 'conflict' && (
        <div className="p-3 bg-amber-50 border border-amber-300 rounded-lg text-sm text-amber-900">
          Diese Sitzung wurde in einem anderen Fenster geändert. Ihre letzten Änderungen hier wurden nicht gespeichert.{' '}
          <button onClick={() => window.location.reload()} className="underline font-medium">
            Neu laden
          </button>
        </div>
      )}
      <div className="flex-1 min-h-0">
        {!ready ? (
          <ProcessingView
            session={session}
            job={transcriptionJob}
            state={state}
            extracting={extracting}
            onDelete={async () => {
              if (!window.confirm('Sitzung löschen?')) return;
              await deleteSession(sessionId).catch(() => undefined);
              goHome();
            }}
          />
        ) : view === 'assign' ? (
          <AssignmentPage
            session={session}
            sentences={sentences}
            audioSrc={audioUrl(sessionId)}
            state={state}
            setState={setState}
            highlightTerms={highlightTerms}
            toast={toast}
            onSessionChanged={setSession}
            onNext={() => void goToProtocol()}
          />
        ) : (
          <ProtocolPage
            session={session}
            sentences={sentences}
            audioSrc={audioUrl(sessionId)}
            state={state}
            setState={setState}
            settings={settings}
            summaries={summaries}
            jobs={events.jobs}
            texts={events.texts}
            toast={toast}
            flush={flush}
            onBack={() => navigate('assign')}
          />
        )}
      </div>
    </div>
  );
}
