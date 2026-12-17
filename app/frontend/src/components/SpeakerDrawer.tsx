import { useEffect, useMemo, useRef, useState } from 'react';
import { saveSpeakerProfile, unlinkSpeakerProfile } from '../api';
import { formatDuration, speakerStats } from '../lib/transcript';
import type { Sentence, SessionSpeaker, SpeakerProfile } from '../types';
import AudioPlayer, { type AudioPlayerHandle } from './AudioPlayer';
import { CheckIcon, CloseIcon, PauseIcon, PlayIcon, RecognizedIcon, RegenerateIcon, WaitIcon } from './Icons';

/** below this talk time a voice profile recognizes poorly (requirement 25) */
const MIN_PROFILE_SECONDS = 10;

interface SpeakerDrawerProps {
  open: boolean;
  onClose: () => void;
  sessionId: string;
  audioSrc: string;
  sentences: Sentence[];
  speakerNames: Record<string, string>;
  autoNamed: Record<string, string>;
  speakers: Record<string, SessionSpeaker>;
  profiles: SpeakerProfile[];
  onNameChange: (speaker: string, name: string, autoProfileId?: string | null) => void;
  /** reload speaker matches and profiles after a profile action */
  onProfilesChanged: () => void;
  onError: (message: string) => void;
  /** scroll to and highlight this speaker (click on an unnamed speaker in the transcript) */
  focus?: { speaker: string; nonce: number } | null;
  readOnly?: boolean;
  /** a voice sample starts: show its place in the transcript (requirement 27) */
  onSample?: (sentenceId: string) => void;
  /** playback position of the sample, null when it stops (requirement 27) */
  onPlayback?: (time: number | null) => void;
}

/**
 * Speaker assignment as a drawer from the right (requirement 16): the transcript stays
 * visible and usable next to it.
 */
export default function SpeakerDrawer(props: SpeakerDrawerProps) {
  const { open, sentences, speakerNames, autoNamed, speakers, profiles } = props;
  const stats = useMemo(() => speakerStats(sentences), [sentences]);
  const player = useRef<AudioPlayerHandle>(null);
  const [playing, setPlaying] = useState<string | null>(null);
  const [sampleIndex, setSampleIndex] = useState<Record<string, number>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [onlyUnnamed, setOnlyUnnamed] = useState(false);
  const [highlight, setHighlight] = useState<string | null>(null);
  const list = useRef<HTMLDivElement>(null);
  const readOnly = !!props.readOnly;

  // requirement 19: jump to the speaker clicked in the transcript
  const focus = props.focus;
  useEffect(() => {
    if (!focus || !open) return;
    setOnlyUnnamed(false);
    setHighlight(focus.speaker);
    const t = window.setTimeout(() => {
      const el = list.current?.querySelector<HTMLElement>(`[data-speaker="${CSS.escape(focus.speaker)}"]`);
      el?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      el?.querySelector<HTMLInputElement>('input')?.focus({ preventScroll: true });
    }, 250);
    const clear = window.setTimeout(() => setHighlight(null), 2500);
    return () => {
      window.clearTimeout(t);
      window.clearTimeout(clear);
    };
  }, [focus, open]);

  useEffect(() => {
    if (!open) {
      player.current?.stop();
      setPlaying(null);
    }
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && props.onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open, props]);

  const play = (speaker: string, index: number) => {
    const st = stats.find((s) => s.speaker === speaker);
    const sample = st?.samples[index];
    if (!sample) return;
    setPlaying(speaker);
    props.onSample?.(sample.sentenceId);
    player.current?.playSegment(sample.start, sample.end);
  };

  const profileAction = async (speaker: string, action: () => Promise<unknown>) => {
    setBusy(speaker);
    try {
      await action();
      props.onProfilesChanged();
    } catch (e) {
      props.onError(e instanceof Error ? e.message : 'Fehler');
    } finally {
      setBusy(null);
    }
  };

  const unnamed = stats.filter((s) => !speakerNames[s.speaker]?.trim()).length;

  return (
    <aside
      aria-label="Sprecher zuordnen"
      aria-hidden={!open}
      className={`fixed right-0 top-0 h-full w-[30rem] max-w-full bg-white shadow-2xl z-40 flex flex-col transition-transform duration-200 ${
        open ? 'translate-x-0' : 'translate-x-full'
      }`}
    >
      <div className="flex items-center justify-between px-5 py-3 border-b border-gray-200">
        <div>
          <h2 className="font-semibold text-gray-900">Sprecher zuordnen</h2>
          <p className="text-xs text-gray-500">
            {stats.length} Sprecher{unnamed ? `, ${unnamed} ohne Namen` : ''} · sortiert nach Redezeit
          </p>
        </div>
        {unnamed > 0 && (
          <label className="ml-auto mr-3 flex items-center gap-1 text-xs text-yellow-800 bg-yellow-50 border border-yellow-300 rounded px-2 py-1 cursor-pointer">
            <input type="checkbox" checked={onlyUnnamed} onChange={(e) => setOnlyUnnamed(e.target.checked)} />
            Nur unbenannte ({unnamed})
          </label>
        )}
        <button onClick={props.onClose} className="p-1 text-gray-400 hover:text-gray-700" aria-label="Schließen">
          <CloseIcon className="w-5 h-5" />
        </button>
      </div>
      <div className="px-5 py-2 border-b border-gray-100 bg-gray-50">
        <AudioPlayer
          ref={player}
          src={props.audioSrc}
          compact
          onTimeUpdate={(t) => props.onPlayback?.(t)}
          onSegmentEnd={() => {
            setPlaying(null);
            props.onPlayback?.(null);
          }}
        />
      </div>
      <div ref={list} className="flex-1 overflow-y-auto divide-y divide-gray-100">
        {stats.filter((st) => !onlyUnnamed || !speakerNames[st.speaker]?.trim()).map((st) => {
          const info = speakers[st.speaker];
          const idx = sampleIndex[st.speaker] ?? 0;
          const sample = st.samples[idx];
          const name = speakerNames[st.speaker] ?? '';
          const linked = info?.linked_profile ?? null;
          const match = info?.match ?? null;
          const auto = autoNamed[st.speaker];
          const isPlaying = playing === st.speaker;
          return (
            <div
              key={st.speaker}
              data-speaker={st.speaker}
              className={`px-5 py-3 space-y-2 border-l-4 transition-colors ${
                highlight === st.speaker ? 'bg-primary-50 border-primary-500' : !name.trim() ? 'border-yellow-400 bg-yellow-50/40' : 'border-transparent'
              }`}
            >
              <div className="flex items-center gap-2">
                <span className="text-xs font-mono text-gray-500 w-24 shrink-0">{st.speaker}</span>
                <input
                  value={name}
                  onChange={(e) => props.onNameChange(st.speaker, e.target.value, null)}
                  disabled={readOnly}
                  placeholder="Name eingeben …"
                  aria-label={`Name für ${st.speaker}`}
                  className="flex-1 min-w-0 px-2 py-1 text-sm border border-gray-300 rounded focus:ring-2 focus:ring-primary-500 outline-none"
                />
              </div>
              <div className="text-xs text-gray-500">
                {formatDuration(st.seconds)} Redezeit · {st.turns} Beiträge
              </div>
              {sample && (
                <div className="flex items-start gap-2">
                  <button
                    onClick={() => (isPlaying ? (player.current?.stop(), setPlaying(null)) : play(st.speaker, idx))}
                    className={`shrink-0 inline-flex items-center gap-1 px-2 py-1 text-xs rounded border ${
                      isPlaying ? 'bg-primary-600 text-white border-primary-600' : 'bg-primary-50 text-primary-700 border-primary-200 hover:bg-primary-100'
                    }`}
                  >
                    {isPlaying ? (
                      <>
                        <PauseIcon /> Stopp
                      </>
                    ) : (
                      <>
                        <PlayIcon /> Ausschnitt anhören
                      </>
                    )}
                  </button>
                  {st.samples.length > 1 && (
                    <button
                      onClick={() => {
                        const next = (idx + 1) % st.samples.length;
                        setSampleIndex({ ...sampleIndex, [st.speaker]: next });
                        play(st.speaker, next);
                      }}
                      className="shrink-0 inline-flex items-center gap-1 px-2 py-1 text-xs rounded border border-gray-200 text-gray-600 hover:bg-gray-50"
                      title="Nächstlängeren Beitrag dieses Sprechers anhören"
                    >
                      <RegenerateIcon />
                      <span>
                        anderer ({idx + 1}/{st.samples.length})
                      </span>
                    </button>
                  )}
                  <p className="text-xs text-gray-400 italic line-clamp-2">„{sample.text}“</p>
                </div>
              )}
              <div className="text-xs space-y-1">
                {linked ? (
                  <div className="flex items-center gap-2 text-green-700">
                    <span className="inline-flex items-center gap-1">
                      <CheckIcon /> <span>Dauerhaft gespeichert: {linked.name}</span>
                    </span>
                    <button
                      disabled={readOnly || busy === st.speaker}
                      onClick={() => profileAction(st.speaker, () => unlinkSpeakerProfile(props.sessionId, st.speaker))}
                      className="text-gray-500 hover:underline"
                    >
                      lösen
                    </button>
                  </div>
                ) : (
                  <>
                    {match && (
                      <div className={`flex items-center gap-2 ${auto === match.profile_id ? 'text-primary-700' : 'text-amber-700'}`}>
                        <span>
                          {auto === match.profile_id ? (
                            <>
                              <RecognizedIcon className="mr-1" />
                              automatisch erkannt
                            </>
                          ) : (
                            'Vielleicht'
                          )}
                          : {match.name} (
                          {Math.round(match.similarity * 100)} %)
                        </span>
                        <button
                          disabled={readOnly || busy === st.speaker}
                          onClick={() =>
                            profileAction(st.speaker, async () => {
                              if (auto !== match.profile_id) props.onNameChange(st.speaker, match.name, match.profile_id);
                              await saveSpeakerProfile(props.sessionId, st.speaker, { profile_id: match.profile_id });
                            })
                          }
                          className="px-1.5 py-0.5 rounded bg-white border border-current hover:bg-gray-50"
                        >
                          {auto === match.profile_id ? 'Bestätigen' : 'Übernehmen'}
                        </button>
                      </div>
                    )}
                    {info?.pending && (
                      <div className="text-gray-500 inline-flex items-center gap-1" title="Die Sätze dieses Sprechers wurden von Hand geändert">
                        <WaitIcon /> Stimm-Fingerabdruck wird aus den geänderten Sätzen neu berechnet …
                      </div>
                    )}
                    {info?.has_embedding && !info.pending && st.seconds < MIN_PROFILE_SECONDS && (
                      <div className="text-amber-700">
                        Nur {Math.round(st.seconds)} s Sprechzeit – die Wiedererkennung aus einem Profil wird unsicher sein.
                      </div>
                    )}
                    {info?.has_embedding && !info.pending && (
                      <ProfileSave
                        disabled={readOnly || busy === st.speaker}
                        name={name}
                        profiles={profiles}
                        onSave={(profileId) =>
                          profileAction(st.speaker, async () => {
                            if (profileId) {
                              // the speaker is that person: take the profile's name unless one was typed
                              const profile = profiles.find((p) => p.id === profileId);
                              if (profile && !name.trim()) props.onNameChange(st.speaker, profile.name, null);
                              await saveSpeakerProfile(props.sessionId, st.speaker, { profile_id: profileId });
                            } else {
                              await saveSpeakerProfile(props.sessionId, st.speaker, { name: name.trim() });
                            }
                          })
                        }
                      />
                    )}
                  </>
                )}
              </div>
            </div>
          );
        })}
      </div>
      <p className="px-5 py-2 border-t border-gray-200 text-[11px] text-gray-500">
        Sprecherprofile speichern Stimmmerkmale (biometrische Daten) lokal auf diesem Server. Profile entstehen nur
        über „Als Profil speichern“ und lassen sich in den Einstellungen löschen.
      </p>
    </aside>
  );
}

function ProfileSave(props: { name: string; profiles: SpeakerProfile[]; disabled: boolean; onSave: (profileId: string | null) => void }) {
  const [target, setTarget] = useState('');
  const canSave = target ? true : props.name.trim().length > 0;
  return (
    <div className="flex items-center gap-1">
      <select
        value={target}
        onChange={(e) => setTarget(e.target.value)}
        className="text-xs border border-gray-200 rounded px-1 py-0.5 max-w-[12rem]"
        aria-label="Profil wählen"
      >
        <option value="">Neues Profil</option>
        {props.profiles.map((p) => (
          <option key={p.id} value={p.id}>
            zu „{p.name}“ hinzufügen
          </option>
        ))}
      </select>
      <button
        disabled={props.disabled || !canSave}
        onClick={() => props.onSave(target || null)}
        title={canSave ? 'Stimme dauerhaft speichern, um sie in künftigen Sitzungen zu erkennen' : 'Zuerst einen Namen eingeben'}
        className="px-1.5 py-0.5 rounded border border-gray-300 text-gray-700 hover:bg-gray-50 disabled:opacity-40"
      >
        Als Profil speichern
      </button>
    </div>
  );
}
