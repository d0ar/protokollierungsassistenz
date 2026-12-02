import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type MouseEvent } from 'react';
import { extractSessionTops, getSessionSpeakers, listProfiles, uploadInvitation } from '../api';
import * as agenda from '../lib/agenda';
import { blocksForTop, nextJumpBlock, speakerStats, toParagraphs } from '../lib/transcript';
import type { ExtractResult, Sentence, Session, SessionSpeaker, SpeakerProfile, WorkState } from '../types';
import AgendaPanel from './AgendaPanel';
import ReextractDialog from './ReextractDialog';
import SpeakerDrawer from './SpeakerDrawer';
import SplitColumns from './SplitColumns';
import type { ToastMessage } from './Toast';
import TranscriptPanel, { type TranscriptPanelHandle } from './TranscriptPanel';
import type { TranscriptMode } from './TranscriptView';

interface AssignmentPageProps {
  session: Session;
  sentences: Sentence[];
  audioSrc: string;
  state: WorkState;
  setState: (update: (prev: WorkState) => WorkState) => void;
  highlightTerms: string[];
  toast: (t: ToastMessage) => void;
  onSessionChanged: (s: Session) => void;
  onNext: () => void;
}

export default function AssignmentPage(props: AssignmentPageProps) {
  const { session, sentences, state, setState, toast } = props;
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
  const stateRef = useRef(state);
  useLayoutEffect(() => {
    stateRef.current = state;
  });

  // keep a valid selection
  useEffect(() => {
    if (!selected || !state.tops.some((t) => t.id === selected)) setSelected(state.tops[0]?.id ?? null);
  }, [state.tops, selected]);

  const topIndex = useMemo(() => Object.fromEntries(state.tops.map((t, i) => [t.id, i])), [state.tops]);
  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    for (const tid of Object.values(state.assignments)) c[tid] = (c[tid] ?? 0) + 1;
    return c;
  }, [state.assignments]);
  const assignedCount = useMemo(
    () => sentences.filter((s) => state.assignments[s.id] && topIndex[state.assignments[s.id]!] !== undefined).length,
    [sentences, state.assignments, topIndex],
  );

  // ----- speakers & profiles (requirements 13, 16) -----

  const loadSpeakers = useCallback(async () => {
    try {
      const [sp, pr] = await Promise.all([getSessionSpeakers(session.id), listProfiles()]);
      setSpeakers(sp.speakers);
      setProfiles(pr.profiles);
      return sp.speakers;
    } catch {
      return {};
    }
  }, [session.id]);

  const autoApplied = useRef(false);
  useEffect(() => {
    void loadSpeakers().then((sp) => {
      if (autoApplied.current) return;
      autoApplied.current = true;
      // fill in names of confidently recognized speakers that have no name yet
      const prev = stateRef.current;
      const autoNames: Record<string, { name: string; profile: string }> = {};
      for (const [speaker, info] of Object.entries(sp)) {
        if (info.match?.decision === 'auto' && !prev.speakerNames[speaker]?.trim() && !info.linked_profile) {
          autoNames[speaker] = { name: info.match.name, profile: info.match.profile_id };
        }
      }
      const named = (speaker: string) => !!(prev.speakerNames[speaker]?.trim() || autoNames[speaker]);
      const unnamedLeft = speakerStats(sentences).some((s) => !named(s.speaker));
      const suggestions = Object.values(sp).some((i) => i.match && !i.linked_profile);
      // open the speaker drawer once per session (requirement 16)
      const openNow = !prev.ui.speakerOverlaySeen && (unnamedLeft || suggestions);
      if (openNow) setDrawerOpen(true);
      if (Object.keys(autoNames).length === 0 && !openNow) return;
      setState((cur) => {
        const speakerNames = { ...cur.speakerNames };
        const autoNamed = { ...cur.autoNamed };
        for (const [speaker, a] of Object.entries(autoNames)) {
          if (speakerNames[speaker]?.trim()) continue;
          speakerNames[speaker] = a.name;
          autoNamed[speaker] = a.profile;
        }
        return { ...cur, speakerNames, autoNamed, ui: { ...cur.ui, speakerOverlaySeen: true } };
      });
    });
  }, [loadSpeakers, setState, sentences]);

  const stats = useMemo(() => speakerStats(sentences), [sentences]);
  const unnamed = stats.filter((s) => !state.speakerNames[s.speaker]?.trim()).length;

  // ----- assignment clicks -----

  const onUnitClick = (ids: string[], unit: number, e: MouseEvent, mode: TranscriptMode) => {
    if (!selected) {
      toast({ text: 'Bitte zuerst links einen TOP auswählen oder anlegen.', duration: 4000 });
      return;
    }
    if (e.shiftKey && anchor.current && anchor.current.mode === mode) {
      const units = mode === 'paragraphs' ? toParagraphs(sentences).map((p) => p.sentences) : sentences.map((s) => [s]);
      const [a, b] = [Math.min(anchor.current.unit, unit), Math.max(anchor.current.unit, unit)];
      const range = units.slice(a, b + 1).flat().map((s) => s.id);
      setState((prev) => agenda.assignRange(prev, range, selected));
      window.getSelection()?.removeAllRanges();
    } else {
      setState((prev) => agenda.toggleAssignment(prev, ids, selected));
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
    setState((prev) => agenda.deleteTop(prev, id));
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
    setState(() => r.state);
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
    setState(() => r.state);
    setSelected(r.top.id);
  };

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
    setState(() => ({
      ...r.state,
      mode: 'top',
      meta: {
        ...prev.meta,
        committee: prev.meta.committee || result.committee || undefined,
        date: prev.meta.date || result.date || undefined,
      },
    }));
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
    setState((prev) => ({
      ...prev,
      mode: 'generic',
      tops: [top],
      assignments: Object.fromEntries(sentences.map((s) => [s.id, top.id])),
    }));
    props.onNext();
  };

  const agendaHeader = (
    <div className="flex flex-wrap gap-1 mt-1">
      {session.has_invitation && (
        <button
          onClick={() => runExtract()}
          disabled={extracting}
          className="text-xs px-2 py-0.5 rounded border border-gray-300 bg-white hover:bg-gray-100 disabled:opacity-50"
          title={`Tagesordnung erneut aus ${session.invitation_filename ?? 'der Einladung'} lesen`}
        >
          {extracting ? 'Liest …' : '↻ Neu extrahieren'}
        </button>
      )}
      <button
        onClick={() => fileInput.current?.click()}
        disabled={extracting}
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
        className="w-full px-2 py-1.5 text-xs bg-blue-50 hover:bg-blue-100 text-blue-700 border border-blue-200 rounded-lg"
      >
        Ohne Tagesordnung: gesamtes Gespräch zusammenfassen
      </button>
    ) : null;

  return (
    <div className="h-full min-h-0 flex flex-col gap-3">
      <div className="flex items-center gap-3 flex-wrap">
        <p
          className="text-xs text-gray-500 mr-auto"
          title="Erneuter Klick auf einen TOP springt zu seinem nächsten Abschnitt im Transkript."
        >
          TOP wählen · Klick ordnet zu (Shift+Klick: Bereich) · Doppelklick spielt ab · TOP erneut klicken: nächster Abschnitt
        </p>
        <button
          onClick={() => setDrawerOpen(true)}
          className="px-3 py-1.5 text-sm bg-white border border-gray-300 rounded-lg hover:bg-gray-50"
        >
          👥 Sprecher ({stats.length}
          {unnamed ? `, davon ${unnamed} unbenannt` : ''})
        </button>
        <div className="flex items-center gap-2 text-xs text-gray-600">
          <span className="tabular-nums">
            {assignedCount} / {sentences.length} Sätze zugeordnet
          </span>
          <div className="w-28 h-2 bg-gray-200 rounded-full overflow-hidden">
            <div className="h-full bg-blue-500" style={{ width: `${(assignedCount / Math.max(1, sentences.length)) * 100}%` }} />
          </div>
        </div>
        <button
          onClick={props.onNext}
          disabled={assignedCount === 0}
          className="px-4 py-1.5 text-sm rounded-lg bg-blue-600 text-white hover:bg-blue-700 disabled:bg-gray-200 disabled:text-gray-400"
        >
          Weiter zum Protokoll →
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
                  onMove={(from, to) => setState((prev) => agenda.moveTop(prev, from, to))}
                  onUpdate={(id, patch) => setState((prev) => agenda.updateTop(prev, id, patch))}
                  onDelete={deleteTop}
                  onRestore={restoreTop}
                  onAdd={addTop}
                  onRenumber={() => setState((prev) => agenda.renumber(prev))}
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
                  onUnitClick={onUnitClick}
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
      <SpeakerDrawer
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
      />
    </div>
  );
}
