import { useEffect, useRef, useState, type ReactNode } from 'react';
import type { EditOp } from '../lib/edits';
import type { Sentence } from '../types';
import { AddIcon, ChevronDownIcon, InfoIcon, SplitIcon } from './Icons';

/**
 * Tools of the transcript edit mode (requirements 25/29): the inline sentence editor
 * and the toolbar acting on the selected sentences.
 */

export interface SpeakerOption {
  label: string;
  name: string;
}

export function SentenceEditor(props: {
  sentence: Sentence;
  onSave: (text: string) => void;
  onSplit: (before: string, after: string) => void;
  onCancel: () => void;
}) {
  const [text, setText] = useState(props.sentence.text);
  const [hint, setHint] = useState<string | null>(null);
  const area = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = area.current;
    if (!el) return;
    el.focus();
    el.setSelectionRange(el.value.length, el.value.length);
  }, []);

  const save = () => {
    if (!text.trim()) {
      setHint('Ein leerer Satz wird nicht übernommen – zum Entfernen „Löschen“ verwenden.');
      return;
    }
    props.onSave(text);
  };
  const split = () => {
    const pos = area.current?.selectionStart ?? 0;
    const before = text.slice(0, pos);
    const after = text.slice(pos);
    if (!before.trim() || !after.trim()) {
      setHint('Schreibmarke an die Stelle setzen, an der geteilt werden soll.');
      return;
    }
    props.onSplit(before, after);
  };

  return (
    <span className="block rounded border border-primary-300 bg-white p-2 shadow-sm">
      <textarea
        ref={area}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setHint(null);
        }}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            save();
          } else if (e.key === 'Escape') {
            e.preventDefault();
            e.stopPropagation();
            props.onCancel();
          }
        }}
        rows={Math.min(6, Math.max(2, Math.ceil(text.length / 90)))}
        aria-label="Satz bearbeiten"
        className="w-full text-sm border border-gray-300 rounded px-2 py-1 focus:ring-2 focus:ring-primary-500 outline-none resize-y"
      />
      <span className="mt-1 flex items-center gap-2 flex-wrap text-xs">
        <button type="button" onClick={save} className="px-2 py-1 rounded bg-primary-600 text-white hover:bg-primary-700">
          Übernehmen
        </button>
        <button
          type="button"
          onClick={split}
          className="inline-flex items-center gap-1 px-2 py-1 rounded border border-gray-300 text-gray-700 hover:bg-gray-50"
          title="Den Satz an der Schreibmarke in zwei Sätze teilen, z. B. wenn darin zwei Personen sprechen"
        >
          <SplitIcon /> Hier teilen
        </button>
        <button type="button" onClick={props.onCancel} className="px-2 py-1 rounded text-gray-600 hover:bg-gray-100">
          Abbrechen
        </button>
        <span className="text-gray-400">Enter übernimmt · Esc bricht ab</span>
        {hint && <span className="basis-full text-amber-700">{hint}</span>}
      </span>
    </span>
  );
}

function SpeakerMenu(props: { disabled: boolean; speakers: SpeakerOption[]; onPick: (label: string) => void; onNew: (name: string) => void }) {
  const [open, setOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState('');
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  const close = () => {
    setOpen(false);
    setCreating(false);
    setName('');
  };

  return (
    <div ref={box} className="relative">
      <button
        type="button"
        disabled={props.disabled}
        onClick={() => setOpen(!open)}
        className="inline-flex items-center gap-1 px-2 py-1 rounded border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-40"
        aria-haspopup="menu"
        aria-expanded={open}
      >
        Sprecher ändern <ChevronDownIcon />
      </button>
      {open && (
        <div role="menu" className="absolute left-0 top-full mt-1 z-30 w-72 max-h-80 overflow-y-auto bg-white border border-gray-200 rounded-lg shadow-lg py-1">
          {props.speakers.map((sp) => (
            <button
              key={sp.label}
              role="menuitem"
              type="button"
              onClick={() => {
                props.onPick(sp.label);
                close();
              }}
              className="w-full text-left px-3 py-1.5 hover:bg-gray-100 flex items-baseline gap-2"
            >
              <span className="truncate">{sp.name || <em className="text-gray-400">ohne Namen</em>}</span>
              <span className="ml-auto text-[10px] font-mono text-gray-400">{sp.label}</span>
            </button>
          ))}
          <div className="border-t border-gray-100 mt-1 pt-1 px-3 pb-2">
            {creating ? (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!name.trim()) return;
                  props.onNew(name);
                  close();
                }}
                className="flex gap-1 pt-1"
              >
                <input
                  autoFocus
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Name des neuen Sprechers"
                  aria-label="Name des neuen Sprechers"
                  className="flex-1 min-w-0 px-2 py-1 border border-gray-300 rounded"
                />
                <button type="submit" disabled={!name.trim()} className="px-2 py-1 rounded bg-primary-600 text-white disabled:opacity-40">
                  Anlegen
                </button>
              </form>
            ) : (
              <button type="button" role="menuitem" onClick={() => setCreating(true)} className="w-full text-left py-1 text-primary-700 hover:underline inline-flex items-center gap-1">
                <AddIcon /> Neuer Sprecher …
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export function EditToolbar(props: {
  selected: Sentence[];
  speakers: SpeakerOption[];
  onOp: (op: EditOp) => void;
  onEditText: (id: string) => void;
  onClear: () => void;
  extra?: ReactNode;
}) {
  const { selected } = props;
  const ids = selected.map((s) => s.id);
  const live = selected.filter((s) => !s.deleted);
  const allDeleted = selected.length > 0 && live.length === 0;
  const changed = selected.filter((s) => s.original);
  const button = 'px-2 py-1 rounded border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-40';
  return (
    <div
      // always the same buttons (disabled without selection): selecting must not move the transcript,
      // otherwise the second click of a double click hits another sentence
      className="px-3 py-1.5 border-b border-primary-200 bg-primary-50 flex items-center gap-2 flex-wrap text-xs"
      role="toolbar"
      aria-label="Transkript bearbeiten"
      title="Klick markiert Sätze (Umschalt-Klick: Bereich, Klick auf den Namen: ganze Zeile), Doppelklick ändert den Text."
    >
      <span className="w-28 shrink-0 font-medium text-gray-800">
        {selected.length === 0 ? (
          <span className="inline-flex items-center gap-1">
            Nichts markiert <InfoIcon className="text-gray-500" />
          </span>
        ) : selected.length === 1 ? '1 Satz markiert' : `${selected.length} Sätze markiert`}
      </span>
      <SpeakerMenu
        disabled={live.length === 0}
        speakers={props.speakers}
        onPick={(speaker) => props.onOp({ kind: 'speaker', ids: live.map((s) => s.id), speaker })}
        onNew={(name) => props.onOp({ kind: 'newSpeaker', ids: live.map((s) => s.id), name })}
      />
      <button type="button" className={button} disabled={live.length !== 1 || selected.length !== 1} onClick={() => props.onEditText(ids[0]!)}>
        Text bearbeiten
      </button>
      {allDeleted ? (
        <button type="button" className={button} onClick={() => props.onOp({ kind: 'delete', ids, deleted: false })}>
          Wiederherstellen
        </button>
      ) : (
        <button
          type="button"
          className={`${button} text-red-700`}
          disabled={live.length === 0}
          onClick={() => props.onOp({ kind: 'delete', ids: live.map((s) => s.id), deleted: true })}
          title="Satz ausblenden (z. B. erfundene Sätze bei Stille); lässt sich wiederherstellen"
        >
          Löschen
        </button>
      )}
      <button
        type="button"
        className={button}
        disabled={changed.length === 0}
        onClick={() => props.onOp({ kind: 'restore', ids: changed.map((s) => s.id) })}
        title="Text, Sprecher und Teilung wie in der Transkription"
      >
        Original wiederherstellen
      </button>
      <button type="button" className={`${button} border-transparent bg-transparent`} disabled={selected.length === 0} onClick={props.onClear}>
        Auswahl aufheben
      </button>
      {props.extra && <span className="ml-auto flex items-center gap-1">{props.extra}</span>}
    </div>
  );
}
