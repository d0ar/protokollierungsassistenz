import { useState, type ReactNode } from 'react';
import { topColor } from '../lib/transcript';
import type { Top, TrashItem } from '../types';
import { AddIcon, ChevronDownIcon, ChevronUpIcon, DeleteIcon, EditIcon, MoveDownIcon, MoveUpIcon } from './Icons';

interface AgendaPanelProps {
  tops: Top[];
  trash: TrashItem[];
  selectedId: string | null;
  counts: Record<string, number>;
  onSelect: (id: string) => void;
  onMove: (from: number, to: number) => void;
  onUpdate: (id: string, patch: Partial<Omit<Top, 'id'>>) => void;
  onDelete: (id: string) => void;
  onRestore: (id: string) => void;
  onAdd: () => void;
  onRenumber: () => void;
  footer?: ReactNode;
  header?: ReactNode;
  /** session locked by another tab: selecting works, nothing changes */
  readOnly?: boolean;
}

/** Agenda column of the assignment page (requirements 6, 7, 14 and TOP management). */
export default function AgendaPanel(props: AgendaPanelProps) {
  const { tops, trash, selectedId, counts } = props;
  const readOnly = !!props.readOnly;
  const [editing, setEditing] = useState<string | null>(null);
  const [dragFrom, setDragFrom] = useState<number | null>(null);
  const [dropAt, setDropAt] = useState<number | null>(null);
  const [trashOpen, setTrashOpen] = useState(false);

  return (
    <div className="h-full min-h-0 flex flex-col bg-white rounded-lg border border-gray-200 overflow-hidden">
      <div className="px-3 py-2 border-b border-gray-200 bg-gray-50 pr-8">
        <h3 className="font-medium text-gray-900 text-sm">Tagesordnung</h3>
        {props.header}
      </div>
      <div className="flex-1 overflow-y-auto p-2 space-y-1" onDragOver={(e) => e.preventDefault()}>
        {tops.length === 0 && <p className="text-sm text-gray-400 p-2">Noch keine TOPs.</p>}
        {tops.map((top, index) => {
          const color = topColor(index);
          const selected = top.id === selectedId;
          return (
            <div
              key={top.id}
              draggable={!readOnly && editing !== top.id}
              onDragStart={(e) => {
                setDragFrom(index);
                e.dataTransfer.effectAllowed = 'move';
                e.dataTransfer.setData('text/plain', top.id);
              }}
              onDragOver={(e) => {
                e.preventDefault();
                const rect = e.currentTarget.getBoundingClientRect();
                setDropAt(e.clientY < rect.top + rect.height / 2 ? index : index + 1);
              }}
              onDrop={(e) => {
                e.preventDefault();
                if (dragFrom !== null && dropAt !== null) {
                  props.onMove(dragFrom, dropAt > dragFrom ? dropAt - 1 : dropAt);
                }
                setDragFrom(null);
                setDropAt(null);
              }}
              onDragEnd={() => {
                setDragFrom(null);
                setDropAt(null);
              }}
              className={`group relative rounded-lg border-2 transition-colors ${
                selected ? `${color.bg} ${color.border}` : 'border-transparent hover:bg-gray-50'
              } ${dragFrom === index ? 'opacity-40' : ''} ${
                dropAt === index && dragFrom !== null ? 'before:absolute before:-top-1 before:inset-x-0 before:h-0.5 before:bg-primary-500' : ''
              } ${
                dropAt === index + 1 && index === tops.length - 1 && dragFrom !== null
                  ? 'after:absolute after:-bottom-1 after:inset-x-0 after:h-0.5 after:bg-primary-500'
                  : ''
              }`}
            >
              {editing === top.id ? (
                <TopEditor top={top} onDone={(patch) => {
                  if (patch) props.onUpdate(top.id, patch);
                  setEditing(null);
                }} />
              ) : (
                <div className="flex items-start gap-1 px-1 py-2">
                  <span className="cursor-grab text-gray-300 group-hover:text-gray-500 select-none px-0.5" title="Ziehen zum Verschieben" aria-hidden>
                    ⋮⋮
                  </span>
                  <button onClick={() => props.onSelect(top.id)} className="flex-1 min-w-0 text-left" title={top.title}>
                    <div className="flex items-start gap-2">
                      <span className={`w-3 h-3 rounded-full mt-1 shrink-0 ${color.dot}`} />
                      <div className="min-w-0">
                        <div className={`text-sm font-medium ${selected ? color.text : 'text-gray-800'} line-clamp-2`}>
                          {top.number && <span className="tabular-nums">{top.number}. </span>}
                          {top.title || <em className="text-gray-400">ohne Titel</em>}
                        </div>
                        <div className="text-xs text-gray-500 mt-0.5">{counts[top.id] ?? 0} Sätze</div>
                      </div>
                    </div>
                  </button>
                  <div className={`flex flex-col items-center opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition-opacity ${readOnly ? 'hidden' : ''}`}>
                    <div className="flex">
                      <IconButton label="Nach oben" disabled={index === 0} onClick={() => props.onMove(index, index - 1)}><MoveUpIcon className="w-3.5 h-3.5" /></IconButton>
                      <IconButton label="Nach unten" disabled={index === tops.length - 1} onClick={() => props.onMove(index, index + 1)}><MoveDownIcon className="w-3.5 h-3.5" /></IconButton>
                    </div>
                    <div className="flex">
                      <IconButton label="Bearbeiten" onClick={() => setEditing(top.id)}><EditIcon className="w-3.5 h-3.5" /></IconButton>
                      <IconButton label="TOP löschen" danger onClick={() => props.onDelete(top.id)}><DeleteIcon className="w-3.5 h-3.5" /></IconButton>
                    </div>
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
      <div className="border-t border-gray-200 p-2 space-y-2">
        <div className="flex gap-2">
          <button onClick={props.onAdd} disabled={readOnly} className="disabled:opacity-40 flex-1 px-2 py-1.5 text-xs bg-gray-100 hover:bg-gray-200 rounded-lg text-gray-700">
            <span className="inline-flex items-center gap-1 whitespace-nowrap">
              <AddIcon /> TOP hinzufügen
            </span>
          </button>
          <button
            onClick={props.onRenumber}
            disabled={readOnly || tops.length === 0}
            className="flex-1 px-2 py-1.5 text-xs bg-gray-100 hover:bg-gray-200 rounded-lg text-gray-700 disabled:opacity-40"
            title="Nummern gleich der Position setzen (1, 2, 3 …)"
          >
            Neu durchnummerieren
          </button>
        </div>
        {trash.length > 0 && (
          <div className="rounded-lg border border-gray-200">
            <button
              onClick={() => setTrashOpen(!trashOpen)}
              className="w-full flex justify-between items-center px-2 py-1.5 text-xs text-gray-600 hover:bg-gray-50"
              aria-expanded={trashOpen}
            >
              <span className="inline-flex items-center gap-1">
                <DeleteIcon /> <span>Gelöschte TOPs ({trash.length})</span>
              </span>
              {trashOpen ? <ChevronUpIcon /> : <ChevronDownIcon />}
            </button>
            {trashOpen && (
              <ul className="max-h-48 overflow-y-auto divide-y divide-gray-100">
                {trash.map((item) => (
                  <li key={item.top.id} className="flex items-center gap-2 px-2 py-1.5 text-xs">
                    <span className="flex-1 min-w-0 truncate text-gray-600" title={item.top.title}>
                      {item.top.number && `${item.top.number}. `}
                      {item.top.title}
                      <span className="text-gray-400"> · {item.sentenceIds.length} Sätze</span>
                    </span>
                    <button onClick={() => props.onRestore(item.top.id)} disabled={readOnly} className="text-primary-600 hover:underline whitespace-nowrap disabled:opacity-40">
                      Wiederherstellen
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
        {props.footer}
      </div>
    </div>
  );
}

function IconButton(props: { label: string; onClick: () => void; children: ReactNode; disabled?: boolean; danger?: boolean }) {
  return (
    <button
      onClick={props.onClick}
      disabled={props.disabled}
      title={props.label}
      aria-label={props.label}
      className={`w-6 h-6 inline-flex items-center justify-center text-xs rounded disabled:opacity-20 ${props.danger ? 'hover:bg-red-100 text-red-500' : 'hover:bg-gray-200 text-gray-500'}`}
    >
      {props.children}
    </button>
  );
}

function TopEditor({ top, onDone }: { top: Top; onDone: (patch: Partial<Omit<Top, 'id'>> | null) => void }) {
  const [number, setNumber] = useState(top.number);
  const [title, setTitle] = useState(top.title);
  const save = () => onDone({ number: number.trim(), title: title.trim() || top.title });
  return (
    <div
      className="p-2 space-y-1"
      onKeyDown={(e) => {
        if (e.key === 'Enter') save();
        if (e.key === 'Escape') onDone(null);
      }}
    >
      <div className="flex gap-1">
        <input
          value={number}
          onChange={(e) => setNumber(e.target.value)}
          className="w-14 px-1.5 py-1 text-sm border border-gray-300 rounded"
          placeholder="Nr."
          aria-label="Nummer"
        />
        <input
          autoFocus
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          className="flex-1 min-w-0 px-1.5 py-1 text-sm border border-gray-300 rounded"
          placeholder="Titel"
          aria-label="Titel"
        />
      </div>
      <div className="flex justify-end gap-1">
        <button onClick={() => onDone(null)} className="px-2 py-0.5 text-xs text-gray-600 hover:bg-gray-100 rounded">
          Abbrechen
        </button>
        <button onClick={save} className="px-2 py-0.5 text-xs bg-primary-600 text-white rounded hover:bg-primary-700">
          Übernehmen
        </button>
      </div>
    </div>
  );
}
