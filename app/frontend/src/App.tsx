import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import {
  audioUrl,
  checkBackendHealth,
  deleteSession,
  extractSessionTops,
  getAgendaExtraction,
  getAutoAssignment,
  getSession,
  getTranscript,
  markAutoAssignmentApplied,
  startAutoAssign,
  startSpeakerEmbeddings,
} from './api';
import AdminPage, { type AdminTab } from './components/admin/AdminPage';
import AssignmentPage from './components/AssignmentPage';
import Layout from './components/Layout';
import ProcessingView from './components/ProcessingView';
import ProtocolPage from './components/ProtocolPage';
import RecordingView from './components/RecordingView';
import SettingsDrawer from './components/SettingsDrawer';
import StartPage from './components/StartPage';
import StepIndicator from './components/StepIndicator';
import { useToast, type ToastMessage } from './components/Toast';
import { useSessionEvents } from './hooks/useSessionEvents';
import { useSettings } from './hooks/useSettings';
import { topSummaryInfo, useSummaries } from './hooks/useSummaries';
import { useSessionLock } from './hooks/useSessionLock';
import { useWorkState, type SaveStatus } from './hooks/useWorkState';
import { applyAutoAssignment, type AutoMode } from './lib/autoassign';
import { applyEdits, applyEditOp, type EditOp } from './lib/edits';
import { displayName } from './lib/transcript';
import type { SpeakerOption } from './components/TranscriptEditTools';
import { applyPart, EMPTY_HISTORY, pickUndoable, pushEntry, redoStep, undoStep, type History } from './lib/history';
import { newId } from './lib/agenda';
import { newerJob } from './lib/jobs';
import type { Job, Sentence, Session, SettingsView, Top, WorkState } from './types';
import { CheckIcon, LockIcon, SparklesIcon, WarningIcon } from './components/Icons';

type View = 'assign' | 'protocol';

/** "Karin Schulz · Windows, Chrome · 10.1.2.3" (the name since ADR-0010). */
function lockWho(h: { user?: string; device: string; ip: string }): string {
  return [h.user, h.device, h.ip].filter(Boolean).join(' · ');
}
interface Route {
  session: string | null;
  view: View;
  /** Verwaltung for administrators (ADR-0010) */
  admin?: AdminTab | null;
}

const ADMIN_TABS: AdminTab[] = ['konten', 'gruppen', 'protokoll'];

function readRoute(): Route {
  const p = new URLSearchParams(window.location.search);
  const admin = p.get('verwaltung') as AdminTab | null;
  return {
    session: p.get('s'),
    view: p.get('v') === 'protocol' ? 'protocol' : 'assign',
    admin: admin && ADMIN_TABS.includes(admin) ? admin : null,
  };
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
    if (!r.session && r.admin) p.set('verwaltung', r.admin);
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
  // settings belong to a group (ADR-0010): the open session's, or the one chosen for a new session
  const [startGroup, setStartGroup] = useState<string | null>(null);
  const [sessionGroup, setSessionGroup] = useState<string | null>(null);
  const activeGroup = route.session ? sessionGroup : startGroup;
  const settings = useSettings(activeGroup);
  const { show: toast, view: toastView } = useToast();

  useEffect(() => {
    void checkBackendHealth().then(setBackendAvailable);
  }, []);

  return (
    <Layout
      wide={!!route.session}
      onHome={() => navigate({ session: null, view: 'assign' })}
      onSettingsClick={() => setSettingsOpen(true)}
      onAdmin={() => navigate({ session: null, view: 'assign', admin: 'konten' })}
    >
      {backendAvailable === false && (
        <div className="mb-4 p-3 bg-yellow-50 border border-yellow-200 rounded-lg text-sm text-yellow-800">
          Backend nicht erreichbar oder startet noch (Modelle werden geladen).
        </div>
      )}
      {route.admin && !route.session ? (
        <AdminPage tab={route.admin} onTab={(admin) => navigate({ session: null, view: 'assign', admin })} />
      ) : route.session ? (
        <SessionScreen
          key={route.session}
          sessionId={route.session}
          view={route.view}
          navigate={(view) => navigate({ session: route.session, view })}
          goHome={() => navigate({ session: null, view: 'assign' })}
          settings={settings.view}
          onGroup={setSessionGroup}
          toast={toast}
        />
      ) : (
        <StartPage
          backendAvailable={backendAvailable}
          settings={settings.view}
          onGroupChange={setStartGroup}
          onOpen={(id) => navigate({ session: id, view: 'assign' })}
        />
      )}
      <SettingsDrawer
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        initialGroup={activeGroup}
        onChanged={(groupId) => groupId === activeGroup && settings.reload()}
      />
      {toastView}
    </Layout>
  );
}

const SAVE_TEXT: Record<SaveStatus, ReactNode> = {
  idle: '',
  pending: 'Änderungen …',
  saving: 'speichert …',
  saved: (
    <span className="inline-flex items-center gap-1">
      <CheckIcon /> gespeichert
    </span>
  ),
  error: (
    <span className="inline-flex items-center gap-1">
      <WarningIcon /> Speichern fehlgeschlagen – wird wiederholt
    </span>
  ),
  conflict: '',
  locked: '',
};

const timeFmt = new Intl.DateTimeFormat('de-DE', { timeStyle: 'short' });

/** Undo-aware state setter handed to the assignment page (requirement 21). */
export type RecordState = (update: (prev: WorkState) => WorkState, label: string) => void;

interface SessionScreenProps {
  sessionId: string;
  view: View;
  navigate: (view: View) => void;
  goHome: () => void;
  settings: SettingsView | null;
  /** tells the app the session's group, whose settings it then loads */
  onGroup: (groupId: string | null) => void;
  toast: (t: ToastMessage) => void;
}

function SessionScreen({ sessionId, view, navigate, goHome, settings: appSettings, onGroup, toast }: SessionScreenProps) {
  const [session, setSession] = useState<Session | null>(null);
  const groupId = session?.group_id ?? null;
  useEffect(() => onGroup(groupId), [groupId, onGroup]);
  // only the settings of the session's own group (the app may still hold another group's)
  const settings = appSettings && appSettings.group_id === groupId ? appSettings : null;
  const [loadError, setLoadError] = useState<string | null>(null);
  // transcript as transcribed; the pages get it with the corrections applied (requirements 25/29)
  const [rawSentences, setRawSentences] = useState<Sentence[] | null>(null);
  const events = useSessionEvents(sessionId);
  // session lock (requirement 18): only the holder edits, everybody else views
  const flushRef = useRef<() => Promise<void>>(async () => undefined);
  const lock = useSessionLock(sessionId, () => flushRef.current());
  const readOnly = lock.mode !== 'editing';
  const { state, setState, saveStatus, flush, settle, getState, reload } = useWorkState(sessionId, readOnly);
  useEffect(() => {
    flushRef.current = flush;
  }, [flush]);
  const summaries = useSummaries(sessionId, events.jobs);

  useEffect(() => {
    getSession(sessionId)
      .then(setSession)
      .catch((e: Error) => setLoadError(e.message));
  }, [sessionId]);

  // (re)gained the lock: start from the stored state
  useEffect(() => {
    if (lock.editingSince) void reload();
  }, [lock.editingSince, reload]);

  // read-only viewers follow the editor's changes
  const reloadSummaries = summaries.reload;
  useEffect(() => {
    if (!readOnly) return;
    const t = window.setInterval(() => {
      void reload();
      void reloadSummaries();
    }, 5000);
    return () => window.clearInterval(t);
  }, [readOnly, reload, reloadSummaries]);

  const transcriptionJob = session?.transcription_job_id
    ? newerJob(events.jobs[session.transcription_job_id], session.transcription)
    : null;
  const transcribed = transcriptionJob?.status === 'completed';
  const transcriptionDone = transcribed || transcriptionJob?.status === 'failed' || transcriptionJob?.status === 'cancelled';

  // all jobs of the session, from events and from the polled session (fallback)
  const allJobs = useMemo(() => {
    const merged: Record<string, Job> = {};
    for (const j of session?.active_jobs ?? []) merged[j.id] = j;
    for (const j of Object.values(events.jobs)) merged[j.id] = newerJob(merged[j.id], j)!;
    return Object.values(merged).sort((a, b) => a.created_at - b.created_at);
  }, [session?.active_jobs, events.jobs]);
  const activeJobs = allJobs.filter((j) => j.status === 'queued' || j.status === 'running');
  const extractionJob = session?.extraction_job_id ? (allJobs.find((j) => j.id === session.extraction_job_id) ?? null) : null;
  const autoJob = [...allJobs].reverse().find((j) => j.kind === 'auto_assign') ?? null;
  const embedJob = [...allJobs].reverse().find((j) => j.kind === 'speaker_embeddings') ?? null;
  const speakersRefresh = embedJob ? `${embedJob.id}:${embedJob.status}` : '';

  // fallback when the event stream does not get through: poll the session
  const busy = !transcriptionDone || activeJobs.length > 0;
  useEffect(() => {
    if (!session || !busy) return;
    const t = window.setInterval(() => {
      getSession(sessionId).then(setSession).catch(() => undefined);
    }, 3000);
    return () => window.clearInterval(t);
  }, [session, busy, sessionId]);

  useEffect(() => {
    if (!transcribed || rawSentences) return;
    getTranscript(sessionId)
      .then((t) => setRawSentences(t.sentences))
      .catch((e: Error) => setLoadError(e.message));
    void getSession(sessionId).then(setSession);
  }, [transcribed, rawSentences, sessionId]);

  const edits = state?.transcriptEdits;
  const sentences = useMemo(() => (rawSentences ? applyEdits(rawSentences, edits) : null), [rawSentences, edits]);
  const editSentences = useMemo(() => (rawSentences ? applyEdits(rawSentences, edits, true) : null), [rawSentences, edits]);
  const speakerNames = state?.speakerNames;
  const speakerOptions: SpeakerOption[] = useMemo(() => {
    const labels = [...new Set((sentences ?? []).map((s) => s.speaker))];
    return labels
      .map((label) => ({ label, name: speakerNames?.[label]?.trim() ?? '' }))
      .sort((a, b) => (a.name ? 0 : 1) - (b.name ? 0 : 1) || (a.name || a.label).localeCompare(b.name || b.label, 'de'));
  }, [sentences, speakerNames]);

  // requirement 24: a session gets a protocol type the first time it is edited – the one
  // chosen at the start (requirement 30) or the default; likewise the name of a single speaker
  useEffect(() => {
    if (readOnly || !state || !settings || !session || state.protocolTypeId) return;
    const chosen = session.options?.protocol_type_id;
    const typeId = chosen && settings.protocol_types.some((t) => t.id === chosen) ? chosen : settings.default_type_id;
    const name = session.options?.single_speaker ? session.options.speaker_name : null;
    setState((prev) =>
      prev.protocolTypeId
        ? prev
        : {
            ...prev,
            protocolTypeId: typeId,
            speakerNames: name && !prev.speakerNames.SPEAKER_00 ? { ...prev.speakerNames, SPEAKER_00: name } : prev.speakerNames,
          },
    );
  }, [readOnly, state, settings, session, setState]);

  // ----- undo / redo (requirement 21) -----
  const [history, setHistory] = useState<History>(EMPTY_HISTORY);
  const recordState: RecordState = useCallback(
    (update, label) => {
      const before = getState();
      if (!before) return;
      setState(update);
      const after = getState();
      if (!after || after === before) return;
      setHistory((h) => pushEntry(h, { label, before: pickUndoable(before), after: pickUndoable(after) }));
    },
    [getState, setState],
  );
  const undo = useCallback(() => {
    const r = undoStep(history);
    if (!r || readOnly) return;
    setState((prev) => applyPart(prev, r.entry.before));
    setHistory(r.history);
    toast({ text: `Rückgängig: ${r.entry.label}`, duration: 3000 });
  }, [history, readOnly, setState, toast]);
  const redo = useCallback(() => {
    const r = redoStep(history);
    if (!r || readOnly) return;
    setState((prev) => applyPart(prev, r.entry.after));
    setHistory(r.history);
    toast({ text: `Wiederholt: ${r.entry.label}`, duration: 3000 });
  }, [history, readOnly, setState, toast]);

  // ----- transcript corrections (requirements 25/29) -----
  const onEditOp = useCallback(
    (op: EditOp) => {
      const cur = getState();
      if (!cur || !rawSentences || readOnly) return;
      const name = (label: string) => displayName(label, cur.speakerNames);
      const { label } = applyEditOp(cur, rawSentences, op, name);
      recordState((prev) => applyEditOp(prev, rawSentences, op, name).state, label);
    },
    [getState, rawSentences, readOnly, recordState],
  );
  // leaving the edit mode: voice fingerprints of changed speakers are recomputed
  const onEditModeChange = useCallback(
    async (on: boolean) => {
      if (on || readOnly) return;
      // the job reads the stored corrections
      if (!(await settle())) return;
      try {
        const r = await startSpeakerEmbeddings(sessionId);
        if (r.job) setSession((s) => (s ? { ...s, active_jobs: [...s.active_jobs, r.job!] } : s));
      } catch {
        /* the speaker drawer asks again */
      }
    },
    [settle, readOnly, sessionId],
  );

  // ----- agenda from the invitation (backend job, requirement 17) -----
  const agendaDone = useRef(false);
  const legacyExtract = useRef(false);
  const extractionPending = !!extractionJob && (extractionJob.status === 'queued' || extractionJob.status === 'running');
  useEffect(() => {
    if (readOnly || !state || !session?.has_invitation || agendaDone.current) return;
    if (state.tops.length > 0 || state.invitationTops) {
      agendaDone.current = true;
      return;
    }
    let cancelled = false;
    const take = (tops: Top[], committee: string | null, date: string | null) =>
      setState((prev) =>
        prev.tops.length > 0
          ? prev
          : {
              ...prev,
              tops,
              invitationTops: tops.map(({ number, title }) => ({ number, title })),
              meta: { ...prev.meta, committee: prev.meta.committee || committee || undefined, date: prev.meta.date || date || undefined },
            },
      );
    const attempt = async () => {
      try {
        const r = await getAgendaExtraction(sessionId);
        if (cancelled || agendaDone.current) return;
        if (r) {
          agendaDone.current = true;
          take(r.tops, r.committee, r.date);
          return;
        }
        if (session.extraction_job_id || legacyExtract.current) return; // job still running
      } catch {
        return;
      }
      // sessions created before the extraction job existed: extract synchronously once
      legacyExtract.current = true;
      try {
        const r = await extractSessionTops(sessionId);
        agendaDone.current = true;
        take(r.items.map((item) => ({ id: newId(), number: item.number, title: item.title })), r.committee, r.date);
      } catch (err) {
        toast({ text: `Tagesordnung konnte nicht gelesen werden: ${err instanceof Error ? err.message : err}`, duration: 8000 });
      }
    };
    void attempt();
    const t = window.setInterval(() => void attempt(), 3000);
    return () => {
      cancelled = true;
      window.clearInterval(t);
    };
  }, [readOnly, state, session, sessionId, setState, toast]);

  // ----- automatic assignment: apply finished results (requirement 17) -----
  const appliedJob = useRef<string | null>(null);
  const autoJobDone = autoJob?.status === 'completed' ? autoJob.id : null;
  const tryApplyAuto = useCallback(async () => {
    const cur = getState();
    if (readOnly || !cur || !sentences || cur.tops.length === 0) return;
    let result;
    try {
      result = await getAutoAssignment(sessionId);
    } catch {
      return;
    }
    if (!result || result.applied_at !== null || appliedJob.current === result.job_id) return;
    appliedJob.current = result.job_id;
    const latest = getState();
    if (!latest) return;
    const r = applyAutoAssignment(latest, result, result.mode);
    recordState(() => r.state, 'Automatische Zuordnung');
    await markAutoAssignmentApplied(sessionId, result.job_id).catch(() => undefined);
    toast({ text: `Automatisch zugeordnet: ${r.assigned} Sätze – bitte prüfen`, icon: <SparklesIcon />, duration: 6000 });
  }, [getState, readOnly, sentences, sessionId, recordState, toast]);
  const topsLoaded = (state?.tops.length ?? 0) > 0;
  useEffect(() => {
    void tryApplyAuto();
  }, [tryApplyAuto, autoJobDone, topsLoaded]);

  const runAutoAssign = useCallback(
    async (mode: AutoMode) => {
      const cur = getState();
      if (!cur) return;
      try {
        const job = await startAutoAssign(sessionId, cur.tops, mode);
        setSession((s) => (s ? { ...s, active_jobs: [...s.active_jobs, job] } : s));
      } catch (e) {
        toast({ text: `Automatische Zuordnung nicht möglich: ${e instanceof Error ? e.message : e}`, duration: 8000 });
      }
    },
    [getState, sessionId, toast],
  );

  // "nur fehlende erzeugen" when moving on to the protocol (decision 15)
  const goToProtocol = useCallback(async () => {
    const state = getState();
    if (!state || !sentences) return;
    await flush();
    navigate('protocol');
    if (readOnly) return; // viewers do not start generations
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
  }, [getState, sentences, summaries, settings, navigate, toast, flush, readOnly]);

  // requirement 30: a session without invitation (dictation) is summarized as a whole right
  // after the transcription and opens on the protocol page
  const dictationStarted = useRef(false);
  useEffect(() => {
    if (readOnly || !state || !sentences || !session?.options?.dictation || dictationStarted.current) return;
    if (!state.protocolTypeId) return; // the chosen type (e.g. "Diktat") must be set before generating
    dictationStarted.current = true;
    if (state.tops.length > 0 || state.mode) return; // already set up (or an agenda added by hand)
    const top: Top = { id: newId(), number: '', title: 'Gesamtes Gespräch' };
    setState((prev) => ({
      ...prev,
      mode: 'generic',
      tops: [top],
      assignments: Object.fromEntries(sentences.map((s) => [s.id, top.id])),
    }));
    void goToProtocol();
  }, [readOnly, state, sentences, session, setState, goToProtocol]);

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
        <span className="text-sm text-gray-700 font-medium truncate max-w-md" title={session.audio_filename ?? undefined}>
          {session.title}
        </span>
        {session.group_name && (
          <span className="text-xs px-2 py-0.5 rounded-full bg-gray-50 border border-gray-200 text-gray-600 whitespace-nowrap" title="Gruppe">
            {session.group_name}
          </span>
        )}
        {!events.live && (
          <span
            className="text-xs text-amber-700 ml-auto"
            title="Die Live-Verbindung (Server-Sent Events) kommt nicht an, z. B. weil ein Proxy oder Virenscanner sie zurückhält. Über https:// klappt es meist."
          >
            <span className="inline-flex items-center gap-1">
              <WarningIcon /> Live-Verbindung gestört – Stand wird alle 3 s abgefragt
            </span>
          </span>
        )}
        <span className={`text-xs text-gray-500 ${events.live ? 'ml-auto' : ''}`}>{SAVE_TEXT[saveStatus]}</span>
      </div>
      {lock.mode === 'readonly' && lock.holder && (
        <div className="p-3 bg-slate-100 border border-slate-300 rounded-lg text-sm text-slate-800 flex items-center gap-3 flex-wrap" role="status">
          <span className="inline-flex items-center gap-2">
            <LockIcon className="w-4 h-4" />
            {lock.displacedBy
              ? `Die Bearbeitung wurde von einem anderen Gerät übernommen (${lockWho(lock.displacedBy)}) – nur Ansicht.`
              : lock.sameBrowser
                ? 'Diese Sitzung ist in einem anderen Fenster oder Tab dieses Browsers zur Bearbeitung geöffnet – hier nur Ansicht.'
                : `Wird gerade an einem anderen Gerät bearbeitet (${lockWho(lock.holder)}) seit ${timeFmt.format(new Date(lock.holder.since * 1000))} – nur Ansicht.`}
          </span>
          <button
            onClick={() => {
              if (
                lock.sameBrowser ||
                window.confirm(
                  'Bearbeitung übernehmen? Am anderen Gerät werden die letzten Änderungen gespeichert, danach ist die Sitzung dort nur noch zum Ansehen geöffnet.',
                )
              ) {
                lock.requestTakeover();
              }
            }}
            className="ml-auto px-3 py-1 text-sm bg-white border border-slate-400 rounded-lg hover:bg-slate-50"
          >
            {lock.sameBrowser ? 'Hier weiterarbeiten' : 'Bearbeitung übernehmen'}
          </button>
        </div>
      )}
      {lock.mode === 'pending' && (
        <div className="p-3 bg-slate-100 border border-slate-300 rounded-lg text-sm text-slate-800" role="status">
          Übernahme angefragt – warte auf die Freigabe durch das andere Gerät (höchstens 20 s) …
        </div>
      )}
      {saveStatus === 'conflict' && (
        <div className="p-3 bg-amber-50 border border-amber-300 rounded-lg text-sm text-amber-900">
          Diese Sitzung wurde in einem anderen Fenster geändert. Ihre letzten Änderungen hier wurden nicht gespeichert.{' '}
          <button onClick={() => window.location.reload()} className="underline font-medium">
            Neu laden
          </button>
        </div>
      )}
      <div className="flex-1 min-h-0">
        {session.recording?.state === 'recording' ? (
          <RecordingView
            session={session}
            readOnly={readOnly}
            onSession={setSession}
            onDiscard={async () => {
              try {
                await deleteSession(sessionId);
                goHome();
              } catch (e) {
                toast({ text: `Aufnahme kann nicht gelöscht werden: ${e instanceof Error ? e.message : e}`, duration: 8000 });
              }
            }}
          />
        ) : !ready ? (
          <ProcessingView
            session={session}
            job={transcriptionJob}
            state={state}
            extracting={extractionPending}
            onDelete={async () => {
              if (!window.confirm('Sitzung löschen?')) return;
              try {
                await deleteSession(sessionId);
                goHome();
              } catch (e) {
                toast({ text: `Sitzung kann nicht gelöscht werden: ${e instanceof Error ? e.message : e}`, duration: 8000 });
              }
            }}
          />
        ) : view === 'assign' ? (
          <AssignmentPage
            session={session}
            sentences={sentences}
            audioSrc={audioUrl(sessionId)}
            state={state}
            setState={setState}
            recordState={recordState}
            undo={undo}
            redo={redo}
            undoLabel={history.undo[history.undo.length - 1]?.label ?? null}
            redoLabel={history.redo[history.redo.length - 1]?.label ?? null}
            readOnly={readOnly}
            autoJob={autoJob}
            onAutoAssign={runAutoAssign}
            highlightTerms={highlightTerms}
            toast={toast}
            onSessionChanged={setSession}
            onNext={() => void goToProtocol()}
            editSentences={editSentences!}
            speakerOptions={speakerOptions}
            onEditOp={onEditOp}
            onEditModeChange={onEditModeChange}
            speakersRefresh={speakersRefresh}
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
            readOnly={readOnly}
            onBack={() => navigate('assign')}
            editSentences={editSentences!}
            speakerOptions={speakerOptions}
            onEditOp={onEditOp}
            onEditModeChange={onEditModeChange}
            undo={undo}
            redo={redo}
            undoLabel={history.undo[history.undo.length - 1]?.label ?? null}
            redoLabel={history.redo[history.redo.length - 1]?.label ?? null}
          />
        )}
      </div>
    </div>
  );
}
