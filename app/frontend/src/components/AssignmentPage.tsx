import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type MouseEvent } from 'react';
import { extractSessionTops, getSessionSpeakers, listSessionProfiles, startSpeakerEmbeddings, uploadInvitation } from '../api';
import type { EditOp } from '../lib/edits';
import type { RecordState } from '../App';
import * as agenda from '../lib/agenda';
import { autoAssignCounts, dropTouchedBoundaries, type AutoMode } from '../lib/autoassign';
import { fullTranscriptText, topTranscriptText } from '../lib/copyText';
import { blocksForTop, nextJumpBlock, speakerStats, toParagraphs } from '../lib/transcript';
import type { ExtractResult, Job, Sentence, Session, SessionSpeaker, SpeakerProfile, WorkState } from '../types';
import AgendaPanel from './AgendaPanel';
import AutoAssignBanner from './AutoAssignBanner';
import CopyMenu from './CopyMenu';
import Modal from './Modal';
import ReextractDialog from './ReextractDialog';
import SpeakerDrawer from './SpeakerDrawer';
import SplitColumns from './SplitColumns';
import type { SpeakerOption } from './TranscriptEditTools';
import type { ToastMessage } from './Toast';
import TranscriptPanel, { type TranscriptPanelHandle } from './TranscriptPanel';
import type { TranscriptMode } from './TranscriptView';
import { ForwardIcon, RedoIcon, RegenerateIcon, SparklesIcon, SpeakersIcon, UndoIcon } from './Icons';

interface AssignmentPageProps {
  session: Session;
  sentences: Sentence[];
  audioSrc: string;
  state: WorkState;
  setState: (update: (prev: WorkState) => WorkState) => void;
  /** undoable change (requirement 21) */
  recordState: RecordState;
  undo: () => void;
  redo: () => void;
  undoLabel: string | null;
  redoLabel: string | null;
  /** session locked by another tab (requirement 18) */
  readOnly: boolean;
  autoJob: Job | null;
  onAutoAssign: (mode: AutoMode) => void;
  highlightTerms: string[];
  toast: (t: ToastMessage) => void;
  onSessionChanged: (s: Session) => void;
  onNext: () => void;
  /** requirements 25/29: transcript including deleted sentences, speakers, corrections */
  editSentences: Sentence[];
  speakerOptions: SpeakerOption[];
  onEditOp: (op: EditOp) => void;
  onEditModeChange: (on: boolean) => Promise<void> | void;
  /** changes when a recomputation of voice fingerprints ends: reload the speaker matches */
  speakersRefresh: string;
}

export default function AssignmentPage(props: AssignmentPageProps) {
  const { session, sentences, state, setState, recordState, readOnly, toast } = props;
  const [selected, setSelected] = useState<string | null>(state.tops[0]?.id ?? null);
  const [lastBlock, setLastBlock] = useState<Record<string, number>>({});
  const anchor = useRef<{ mode: TranscriptMode; unit: number } | null>(null);
  const panel = useRef<TranscriptPanelHandle>(null);
  const [extracting, setExtracting] = useState(false);
  const [reextract, setReextract] = useState<ExtractResult | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [speakers, setSpeakers] = useState<Record<string, SessionSpeaker>>({});
  const [profiles, setProfiles] = useState<SpeakerProfile[]>([]);
  const [drawerFocus, setDrawerFocus] = useState<{ speaker: string; nonce: number } | null>(null);
  const [autoDialog, setAutoDialog] = useState(false);
  const stateRef = useRef(state);
  useLayoutEffect(() => {
    stateRef.current = state;
  });

  // keep a valid selection
  useEffect(() => {
    if (!selected || !state.tops.some((t) => t.id === selected)) setSelected(state.tops[0]?.id ?? null);
  }, [state.tops, selected]);

  const selectedTop = state.tops.find((t) => t.id === selected) ?? null;
  const topIndex = useMemo(() => Object.fromEntries(state.tops.map((t, i) => [t.id, i])), [state.tops]);
  const counts = useMemo(() => {
    // over the corrected transcript: deleted sentences and stale ids do not count
    const c: Record<string, number> = {};
    for (const s of sentences) {
      const tid = state.assignments[s.id];
      if (tid) c[tid] = (c[tid] ?? 0) + 1;
    }
    return c;
  }, [sentences, state.assignments]);
  const assignedCount = useMemo(
    () => sentences.filter((s) => state.assignments[s.id] && topIndex[state.assignments[s.id]!] !== undefined).length,
    [sentences, state.assignments, topIndex],
  );

  // ----- speakers & profiles (requirements 13, 16) -----

  const loadSpeakers = useCallback(async () => {
    try {
      const [sp, pr] = await Promise.all([getSessionSpeakers(session.id), listSessionProfiles(session.id)]);
      setSpeakers(sp.speakers);
      setProfiles(pr.profiles);
      return sp.speakers;
    } catch {
      return {};
    }
  }, [session.id]);

  const sentencesRef = useRef(sentences);
  useLayoutEffect(() => {
    sentencesRef.current = sentences;
  });
  const autoApplied = useRef(false);
  const recomputeAsked = useRef(false);
  useEffect(() => {
    void loadSpeakers().then((sp) => {
      if (autoApplied.current) return;
      autoApplied.current = true;
      const sentences = sentencesRef.current;
      // speakers changed by hand without a recomputed fingerprint (e.g. the tab was closed in edit mode)
      if (!readOnly && !recomputeAsked.current && Object.values(sp).some((i) => i.pending)) {
        recomputeAsked.current = true;
        void startSpeakerEmbeddings(session.id).catch(() => undefined);
      }
      // fill in names of confidently recognized speakers that have no name yet
      const prev = stateRef.current;
      const autoNames: Record<string, { name: string; profile: string }> = {};
      const linkedNames: Record<string, string> = {};
      for (const [speaker, info] of Object.entries(sp)) {
        if (prev.speakerNames[speaker]?.trim()) continue;
        if (info.linked_profile) {
          // stored in a profile but without a name in this session: show the profile's name
          linkedNames[speaker] = info.linked_profile.name;
        } else if (info.match?.decision === 'auto') {
          autoNames[speaker] = { name: info.match.name, profile: info.match.profile_id };
        }
      }
      const named = (speaker: string) => !!(prev.speakerNames[speaker]?.trim() || autoNames[speaker] || linkedNames[speaker]);
      const unnamedLeft = speakerStats(sentences).some((s) => !named(s.speaker));
      const suggestions = Object.values(sp).some((i) => i.match && !i.linked_profile);
      // open the speaker drawer once per session (requirement 16)
      const openNow = !prev.ui.speakerOverlaySeen && (unnamedLeft || suggestions);
      if (openNow) setDrawerOpen(true);
      if (Object.keys(autoNames).length === 0 && Object.keys(linkedNames).length === 0 && !openNow) return;
      setState((cur) => {
        const speakerNames = { ...cur.speakerNames };
        const autoNamed = { ...cur.autoNamed };
        for (const [speaker, n] of Object.entries(linkedNames)) {
          if (!speakerNames[speaker]?.trim()) speakerNames[speaker] = n;
        }
        for (const [speaker, a] of Object.entries(autoNames)) {
          if (speakerNames[speaker]?.trim()) continue;
          speakerNames[speaker] = a.name;
          autoNamed[speaker] = a.profile;
        }
        return { ...cur, speakerNames, autoNamed, ui: { ...cur.ui, speakerOverlaySeen: true } };
      });
    });
  }, [loadSpeakers, setState, readOnly, session.id]);

  // a recomputation of voice fingerprints started or ended: fresh matches and pending flags
  const refresh = props.speakersRefresh;
  const firstRefresh = useRef(refresh);
  useEffect(() => {
    if (refresh === firstRefresh.current) return;
    firstRefresh.current = refresh;
    void loadSpeakers();
  }, [refresh, loadSpeakers]);

  const stats = useMemo(() => speakerStats(sentences), [sentences]);
  const unnamed = stats.filter((s) => !state.speakerNames[s.speaker]?.trim()).length;

  // ----- assignment clicks -----

  const topLabel = (id: string) => {
    const t = state.tops.find((x) => x.id === id);
    return t ? `TOP ${t.number || t.title}` : 'TOP';
  };

  const onUnitClick = (ids: string[], unit: number, e: MouseEvent, mode: TranscriptMode) => {
    if (readOnly) return;
    if (!selected) {
      toast({ text: 'Bitte zuerst links einen TOP auswählen oder anlegen.', duration: 4000 });
      return;
    }
    if (e.shiftKey && anchor.current && anchor.current.mode === mode) {
      const units = mode === 'paragraphs' ? toParagraphs(sentences).map((p) => p.sentences) : sentences.map((s) => [s]);
      const [a, b] = [Math.min(anchor.current.unit, unit), Math.max(anchor.current.unit, unit)];
      const range = units.slice(a, b + 1).flat().map((s) => s.id);
      recordState(
        (prev) => dropTouchedBoundaries(agenda.assignRange(prev, range, selected), range, sentences),
        `${range.length} Sätze → ${topLabel(selected)}`,
      );
      window.getSelection()?.removeAllRanges();
    } else {
      const unassign = ids.every((sid) => state.assignments[sid] === selected);
      recordState(
        (prev) => dropTouchedBoundaries(agenda.toggleAssignment(prev, ids, selected), ids, sentences),
        unassign ? `${ids.length} Satz/Sätze aus ${topLabel(selected)} entfernt` : `${ids.length} Satz/Sätze → ${topLabel(selected)}`,
      );
    }
    anchor.current = { mode, unit };
  };

  // ----- agenda actions -----

  const selectTop = (id: string) => {
    const blocks = blocksForTop(sentences, state.assignments, id);
    const target = nextJumpBlock(blocks.length, id === selected, lastBlock[id] ?? null);
    setSelected(id);
    if (target !== null) {
      setLastBlock({ ...lastBlock, [id]: target });
      panel.current?.jumpTo(sentences[blocks[target]!.first]!.id, true);
    }
  };

  const deleteTop = (id: string) => {
    const top = state.tops.find((t) => t.id === id);
    recordState((prev) => agenda.deleteTop(prev, id), `TOP „${top?.title ?? ''}“ gelöscht`);
    if (top) {
      toast({
        text: `TOP „${top.title}“ gelöscht`,
        action: { label: 'Rückgängig', run: () => restoreTop(id) },
      });
    }
  };

  const restoreTop = (id: string) => {
    const r = agenda.restoreTop(stateRef.current, id);
    if (r.state === stateRef.current) return;
    recordState(() => r.state, `TOP „${r.state.tops.find((t) => t.id === id)?.title ?? ''}“ wiederhergestellt`);
    toast({
      duration: 6000,
      text:
        r.total === r.restored
          ? `TOP wiederhergestellt (${r.restored} Sätze)`
          : `TOP wiederhergestellt: ${r.restored} von ${r.total} Sätzen (die übrigen sind inzwischen anderen TOPs zugeordnet)`,
    });
  };

  const addTop = () => {
    const r = agenda.addTop(stateRef.current, 'Neuer TOP', selected ?? undefined);
    recordState(() => r.state, 'TOP hinzugefügt');
    setSelected(r.top.id);
  };

  // ----- undo / redo keys (requirement 21): not while typing in a field -----
  const { undo, redo } = props;
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey)) return;
      const el = e.target as HTMLElement | null;
      if (el && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName))) return;
      const key = e.key.toLowerCase();
      if (key === 'z' && !e.shiftKey) {
        e.preventDefault();
        undo();
      } else if (key === 'y' || (key === 'z' && e.shiftKey)) {
        e.preventDefault();
        redo();
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [undo, redo]);

  // ----- automatic assignment (requirement 17) -----
  const autoCounts = useMemo(() => autoAssignCounts(state, sentences), [state, sentences]);
  const autoRunning = props.autoJob?.status === 'queued' || props.autoJob?.status === 'running';
  const startAuto = () => {
    if (state.tops.length === 0) {
      toast({ text: 'Für die automatische Zuordnung wird eine Tagesordnung benötigt.', duration: 5000 });
      return;
    }
    if (autoCounts.assigned === 0) props.onAutoAssign('fill');
    else setAutoDialog(true);
  };
  const boundaryMarks = useMemo(() => {
    const marks: Record<string, { label: string; evidenced: boolean }> = {};
    for (const b of state.autoAssign?.boundaries ?? []) {
      const t = state.tops.find((x) => x.id === b.top_id);
      if (t) marks[b.sentence_id] = { label: `Beginn TOP ${t.number || t.title}`, evidenced: b.evidenced };
    }
    return marks;
  }, [state.autoAssign, state.tops]);
  const bannerJob = props.autoJob && (autoRunning || (props.autoJob.status === 'failed' && state.autoAssign?.jobId !== props.autoJob.id))
    ? props.autoJob
    : null;

  // ----- re-reading the invitation (requirement 2) -----

  const runExtract = async (pdf?: File) => {
    setExtracting(true);
    try {
      if (pdf) props.onSessionChanged(await uploadInvitation(session.id, pdf));
      setReextract(await extractSessionTops(session.id));
    } catch (e) {
      toast({ text: `Extraktion fehlgeschlagen: ${e instanceof Error ? e.message : e}`, duration: 8000 });
    } finally {
      setExtracting(false);
    }
  };

  const applyReextract = (mapping: (string | null)[]) => {
    if (!reextract) return;
    const result = reextract;
    const prev = stateRef.current;
    const r = agenda.applyReextract(prev, result.items, mapping);
    recordState(() => ({
      ...r.state,
      mode: 'top',
      meta: {
        ...prev.meta,
        committee: prev.meta.committee || result.committee || undefined,
        date: prev.meta.date || result.date || undefined,
      },
    }), 'Tagesordnung neu eingelesen');
    setReextract(null);
    toast({
      duration: 8000,
      text:
        `Tagesordnung übernommen (${result.items.length} TOPs)` +
        (r.removedTops ? ` · ${r.removedTops} TOP(s) im Papierkorb, ${r.freedSentences} Sätze frei` : ''),
    });
  };

  const startGeneric = () => {
    const top = { id: agenda.newId(), number: '', title: 'Gesamtes Gespräch' };
    recordState((prev) => ({
      ...prev,
      mode: 'generic',
      tops: [top],
      assignments: Object.fromEntries(sentences.map((s) => [s.id, top.id])),
    }), 'Ohne Tagesordnung');
    props.onNext();
  };

  const agendaHeader = (
    <div className="flex flex-wrap gap-1 mt-1">
      <button
        onClick={startAuto}
        disabled={readOnly || autoRunning || state.tops.length === 0}
        className="inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded border border-indigo-300 bg-indigo-50 text-indigo-800 hover:bg-indigo-100 disabled:opacity-50"
        title="Sätze mit dem Sprachmodell automatisch den TOPs zuordnen"
      >
        <SparklesIcon className="w-3 h-3" />
        {autoRunning ? 'läuft …' : 'Automatisch zuordnen'}
      </button>
      {session.has_invitation && (
        <button
          onClick={() => runExtract()}
          disabled={extracting || readOnly}
          className="inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded border border-gray-300 bg-white hover:bg-gray-100 disabled:opacity-50"
          title={`Tagesordnung erneut aus ${session.invitation_filename ?? 'der Einladung'} lesen`}
        >
          {extracting ? (
            'Liest …'
          ) : (
            <>
              <RegenerateIcon /> Neu extrahieren
            </>
          )}
        </button>
      )}
      <button
        onClick={() => fileInput.current?.click()}
        disabled={extracting || readOnly}
        className="text-xs px-2 py-0.5 rounded border border-gray-300 bg-white hover:bg-gray-100 disabled:opacity-50"
      >
        {session.has_invitation ? 'Neue Einladung …' : 'Einladung hochladen …'}
      </button>
      <input
        ref={fileInput}
        type="file"
        accept=".pdf,application/pdf"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = '';
          if (f) void runExtract(f);
        }}
      />
    </div>
  );

  const genericFooter =
    state.tops.length === 0 ? (
      <button
        onClick={startGeneric}
        disabled={readOnly}
        className="w-full px-2 py-1.5 text-xs bg-primary-50 hover:bg-primary-100 text-primary-700 border border-primary-200 rounded-lg"
      >
        Ohne Tagesordnung: gesamtes Gespräch zusammenfassen
      </button>
    ) : null;

  return (
    <div
      className={`h-full min-h-0 flex flex-col gap-3 transition-[padding] duration-200 ${
        // requirement 27: the open speaker drawer makes room instead of covering the transcript
        drawerOpen ? 'min-[1100px]:pr-[30rem]' : ''
      }`}
    >
      <div className="flex items-center gap-3 flex-wrap">
        <p
          className="text-xs text-gray-500 mr-auto basis-0 grow min-w-48"
          title="Erneuter Klick auf einen TOP springt zu seinem nächsten Abschnitt im Transkript."
        >
          TOP wählen · Klick ordnet zu (Shift+Klick: Bereich) · Doppelklick spielt ab · TOP erneut klicken: nächster Abschnitt
        </p>
        <div className="flex rounded-lg border border-gray-300 overflow-hidden" role="group" aria-label="Rückgängig und Wiederholen">
          <button
            onClick={props.undo}
            disabled={readOnly || !props.undoLabel}
            title={props.undoLabel ? `Rückgängig: ${props.undoLabel} (Strg+Z)` : 'Nichts rückgängig zu machen'}
            aria-label="Rückgängig"
            className="px-2.5 py-1.5 text-sm bg-white hover:bg-gray-50 disabled:opacity-40"
          >
            <UndoIcon className="w-4 h-4" />
          </button>
          <button
            onClick={props.redo}
            disabled={readOnly || !props.redoLabel}
            title={props.redoLabel ? `Wiederholen: ${props.redoLabel} (Strg+Y)` : 'Nichts zu wiederholen'}
            aria-label="Wiederholen"
            className="px-2.5 py-1.5 text-sm bg-white hover:bg-gray-50 border-l border-gray-300 disabled:opacity-40"
          >
            <RedoIcon className="w-4 h-4" />
          </button>
        </div>
        <button
          onClick={() => setDrawerOpen(true)}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm bg-white border border-gray-300 rounded-lg hover:bg-gray-50"
        >
          <SpeakersIcon />
          <span>
            Sprecher ({stats.length}
            {unnamed ? `, davon ${unnamed} unbenannt` : ''})
          </span>
        </button>
        <div className="flex items-center gap-2 text-xs text-gray-600">
          <span className="tabular-nums">
            {assignedCount} / {sentences.length} Sätze zugeordnet
          </span>
          <div className="w-28 h-2 bg-gray-200 rounded-full overflow-hidden">
            <div className="h-full bg-primary-500" style={{ width: `${(assignedCount / Math.max(1, sentences.length)) * 100}%` }} />
          </div>
        </div>
        <button
          onClick={props.onNext}
          disabled={assignedCount === 0}
          className="inline-flex items-center gap-1.5 px-4 py-1.5 text-sm rounded-lg bg-primary-600 text-white hover:bg-primary-700 disabled:bg-gray-200 disabled:text-gray-400"
        >
          Weiter zum Protokoll <ForwardIcon />
        </button>
      </div>
      <div className="flex-1 min-h-0">
        <SplitColumns
          storageKey="assign"
          collapsibleFirst
          columns={[
            {
              id: 'agenda',
              title: 'Tagesordnung',
              initial: 0.27,
              minPx: 220,
              content: (
                <AgendaPanel
                  tops={state.tops}
                  trash={state.trash}
                  selectedId={selected}
                  counts={counts}
                  onSelect={selectTop}
                  readOnly={readOnly}
                  onMove={(from, to) => recordState((prev) => agenda.moveTop(prev, from, to), 'TOP verschoben')}
                  onUpdate={(id, patch) => recordState((prev) => agenda.updateTop(prev, id, patch), 'TOP bearbeitet')}
                  onDelete={deleteTop}
                  onRestore={restoreTop}
                  onAdd={addTop}
                  onRenumber={() => recordState((prev) => agenda.renumber(prev), 'Neu durchnummeriert')}
                  header={agendaHeader}
                  footer={genericFooter}
                />
              ),
            },
            {
              id: 'transcript',
              title: 'Transkript',
              initial: 0.73,
              minPx: 360,
              content: (
                <TranscriptPanel
                  ref={panel}
                  title="Transkript"
                  audioSrc={props.audioSrc}
                  sentences={sentences}
                  assignments={state.assignments}
                  topIndex={topIndex}
                  speakerNames={state.speakerNames}
                  highlightTerms={props.highlightTerms}
                  modeKey="view:assign"
                  onUnitClick={readOnly ? undefined : onUnitClick}
                  editing={
                    readOnly
                      ? undefined
                      : {
                          allSentences: props.editSentences,
                          speakers: props.speakerOptions,
                          onOp: props.onEditOp,
                          onModeChange: (on) => {
                            // afterwards the drawer shows the changed speakers as "being recomputed"
                            void Promise.resolve(props.onEditModeChange(on)).then(() => {
                              if (!on) void loadSpeakers();
                            });
                          },
                        }
                  }
                  onSpeakerClick={(speaker) => {
                    setDrawerFocus({ speaker, nonce: Date.now() });
                    setDrawerOpen(true);
                  }}
                  boundaryMarks={boundaryMarks}
                  banner={
                    <AutoAssignBanner
                      auto={state.autoAssign}
                      job={bannerJob}
                      tops={state.tops}
                      readOnly={readOnly}
                      onJump={(sid) => panel.current?.jumpTo(sid, true)}
                      onUndo={() => {
                        if (props.undoLabel === 'Automatische Zuordnung') props.undo();
                        else toast({ text: 'Danach wurde schon weiter zugeordnet – mit „Rückgängig“ Schritt für Schritt zurückgehen.', duration: 6000 });
                      }}
                      onHide={() => recordState((prev) => ({ ...prev, autoAssign: null }), 'Marken ausgeblendet')}
                    />
                  }
                  headerExtra={
                    <CopyMenu
                      entries={[
                        {
                          label: 'Transkript dieses TOP',
                          text: selectedTop ? () => topTranscriptText(selectedTop, sentences, state.assignments, state.speakerNames) : null,
                        },
                        {
                          label: 'Gesamtes Transkript',
                          text: () => fullTranscriptText(state.tops, sentences, state.assignments, state.speakerNames),
                        },
                      ]}
                    />
                  }
                />
              ),
            },
          ]}
        />
      </div>
      {reextract && (
        <ReextractDialog
          oldTops={state.tops}
          counts={counts}
          result={reextract}
          onApply={applyReextract}
          onClose={() => setReextract(null)}
        />
      )}
      {autoDialog && (
        <Modal title="Automatisch zuordnen" onClose={() => setAutoDialog(false)}>
          <p className="text-sm text-gray-700 mb-4">
            {autoCounts.assigned} von {sentences.length} Sätzen sind bereits zugeordnet. Was soll die automatische Zuordnung tun?
          </p>
          <div className="flex flex-col gap-2">
            <button
              onClick={() => {
                setAutoDialog(false);
                props.onAutoAssign('fill');
              }}
              disabled={autoCounts.empty === 0}
              className="px-4 py-2 text-sm text-left rounded-lg border border-gray-300 hover:bg-gray-50 disabled:opacity-40"
            >
              <strong>Nur Lücken füllen</strong> – {autoCounts.empty} Sätze ohne TOP werden zugeordnet, bestehende Zuordnungen bleiben.
            </button>
            <button
              onClick={() => {
                setAutoDialog(false);
                props.onAutoAssign('replace');
              }}
              className="px-4 py-2 text-sm text-left rounded-lg border border-amber-300 bg-amber-50 hover:bg-amber-100"
            >
              <strong>Alle ersetzen</strong> – die {autoCounts.assigned} bestehenden Zuordnungen werden neu berechnet.
            </button>
            <p className="text-xs text-gray-500 mt-1">Beides lässt sich mit „Rückgängig“ zurücknehmen.</p>
          </div>
        </Modal>
      )}
      <SpeakerDrawer
        readOnly={readOnly}
        focus={drawerFocus}
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        sessionId={session.id}
        audioSrc={props.audioSrc}
        sentences={sentences}
        speakerNames={state.speakerNames}
        autoNamed={state.autoNamed}
        speakers={speakers}
        profiles={profiles}
        onNameChange={(speaker, name, autoProfileId) =>
          setState((prev) => {
            const autoNamed = { ...prev.autoNamed };
            if (autoProfileId) autoNamed[speaker] = autoProfileId;
            else delete autoNamed[speaker];
            return { ...prev, speakerNames: { ...prev.speakerNames, [speaker]: name }, autoNamed };
          })
        }
        onProfilesChanged={() => void loadSpeakers()}
        onError={(m) => toast({ text: m, duration: 6000 })}
        onSample={(sid) => panel.current?.showSample(sid)}
        onPlayback={(t) => panel.current?.externalPlayback(t)}
      />
    </div>
  );
}
