import { useMemo, useState } from 'react';
import { proposeMapping } from '../lib/agenda';
import type { ExtractResult, Top } from '../types';
import Modal from './Modal';

interface ReextractDialogProps {
  oldTops: Top[];
  counts: Record<string, number>;
  result: ExtractResult;
  onApply: (mapping: (string | null)[]) => void;
  onClose: () => void;
}

const label = (t: { number: string; title: string }) => `${t.number ? `${t.number}. ` : ''}${t.title}`;

/**
 * Old vs. new agenda after re-reading the invitation (requirement 2). Equal titles are
 * linked automatically; every new TOP can take over the assignments of one old TOP.
 */
export default function ReextractDialog({ oldTops, counts, result, onApply, onClose }: ReextractDialogProps) {
  const initial = useMemo(() => proposeMapping(oldTops, result.items), [oldTops, result.items]);
  const [mapping, setMapping] = useState<(string | null)[]>(initial);
  const used = new Set(mapping.filter(Boolean));
  const unlinked = oldTops.filter((t) => !used.has(t.id));
  const freed = unlinked.reduce((sum, t) => sum + (counts[t.id] ?? 0), 0);

  return (
    <Modal
      wide
      title="Tagesordnung neu einlesen"
      onClose={onClose}
      footer={
        <>
          <button onClick={onClose} className="px-4 py-2 text-sm text-gray-700 hover:bg-gray-200 rounded-lg">
            Abbrechen
          </button>
          <button
            onClick={() => onApply(mapping)}
            disabled={result.items.length === 0}
            className="px-4 py-2 text-sm bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-40"
          >
            Übernehmen
          </button>
        </>
      }
    >
      {result.items.length === 0 ? (
        <p className="text-sm text-red-600">In der Einladung wurden keine TOPs gefunden.</p>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-[3fr_2fr] gap-6">
          <section>
            <h3 className="text-sm font-semibold text-gray-700 mb-2">Neue Tagesordnung ({result.items.length})</h3>
            <ul className="space-y-2">
              {result.items.map((item, i) => (
                <li key={i} className="border border-gray-200 rounded-lg p-2">
                  <div className="text-sm text-gray-900">{label(item)}</div>
                  <select
                    value={mapping[i] ?? ''}
                    onChange={(e) => {
                      const next = [...mapping];
                      next[i] = e.target.value || null;
                      setMapping(next);
                    }}
                    className={`mt-1 w-full text-xs border rounded px-1 py-1 ${mapping[i] ? 'border-green-300 bg-green-50' : 'border-gray-300'}`}
                    aria-label={`Zuordnungen für ${label(item)}`}
                  >
                    <option value="">Neu (ohne Zuordnungen)</option>
                    {oldTops
                      .filter((t) => t.id === mapping[i] || !used.has(t.id))
                      .map((t) => (
                        <option key={t.id} value={t.id}>
                          übernimmt von: {label(t)} ({counts[t.id] ?? 0} Sätze)
                        </option>
                      ))}
                  </select>
                </li>
              ))}
            </ul>
          </section>
          <section>
            <h3 className="text-sm font-semibold text-gray-700 mb-2">Bisherige TOPs ({oldTops.length})</h3>
            <ul className="space-y-1 text-sm">
              {oldTops.map((t) => {
                const target = mapping.findIndex((m) => m === t.id);
                return (
                  <li key={t.id} className={`rounded px-2 py-1 ${target >= 0 ? 'bg-green-50 text-green-900' : 'bg-amber-50 text-amber-900'}`}>
                    <div>{label(t)}</div>
                    <div className="text-xs opacity-75">
                      {target >= 0
                        ? `→ ${label(result.items[target]!)}`
                        : `wird entfernt · ${counts[t.id] ?? 0} Sätze werden frei`}
                    </div>
                  </li>
                );
              })}
            </ul>
            {unlinked.length > 0 && (
              <p className="mt-3 text-xs text-gray-600">
                {unlinked.length} TOP(s) ohne Entsprechung kommen in den Papierkorb und lassen sich dort
                wiederherstellen. {freed} Sätze werden frei.
              </p>
            )}
            {(result.committee || result.date) && (
              <p className="mt-3 text-xs text-gray-500">
                Aus der Einladung: {[result.committee, result.date].filter(Boolean).join(', ')}
              </p>
            )}
          </section>
        </div>
      )}
    </Modal>
  );
}
