import { Fragment, useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { useLocalStorage } from '../hooks/useLocalStorage';

export interface Column {
  id: string;
  title: string;
  /** default share of the width (all defaults should add up to 1) */
  initial: number;
  minPx: number;
  content: ReactNode;
}

interface SplitColumnsProps {
  storageKey: string;
  columns: Column[];
  /** below this viewport width the columns are stacked vertically */
  stackBelowPx?: number;
  /** the first column can be collapsed to a narrow strip */
  collapsibleFirst?: boolean;
}

function useMediaQuery(query: string): boolean {
  const [matches, setMatches] = useState(() => window.matchMedia?.(query).matches ?? false);
  useEffect(() => {
    const mql = window.matchMedia?.(query);
    if (!mql) return;
    const onChange = () => setMatches(mql.matches);
    mql.addEventListener('change', onChange);
    return () => mql.removeEventListener('change', onChange);
  }, [query]);
  return matches;
}

/**
 * Side-by-side areas whose widths can be dragged (requirement 8). Widths are stored
 * per page in the browser; double-click on a divider restores the default widths.
 */
export default function SplitColumns({ storageKey, columns, stackBelowPx, collapsibleFirst }: SplitColumnsProps) {
  const defaults = columns.map((c) => c.initial);
  const [stored, setStored] = useLocalStorage<number[]>(`split:${storageKey}`, defaults);
  const [collapsed, setCollapsed] = useLocalStorage<boolean>(`split:${storageKey}:collapsed`, false);
  const widths = stored.length === columns.length ? stored : defaults;
  const [live, setLive] = useState<number[] | null>(null);
  const container = useRef<HTMLDivElement>(null);
  const stacked = useMediaQuery(`(max-width: ${(stackBelowPx ?? 0) - 1}px)`) && !!stackBelowPx;

  const current = live ?? widths;

  const startDrag = useCallback(
    (divider: number, e: React.PointerEvent) => {
      e.preventDefault();
      const el = container.current;
      if (!el) return;
      const total = el.getBoundingClientRect().width;
      const startX = e.clientX;
      const base = [...current];
      const minShare = (i: number) => columns[i]!.minPx / total;
      let latest = base;
      const move = (ev: PointerEvent) => {
        const delta = (ev.clientX - startX) / total;
        const left = base[divider]! + delta;
        const right = base[divider + 1]! - delta;
        if (left < minShare(divider) || right < minShare(divider + 1)) return;
        latest = [...base];
        latest[divider] = left;
        latest[divider + 1] = right;
        setLive(latest);
      };
      const up = () => {
        window.removeEventListener('pointermove', move);
        window.removeEventListener('pointerup', up);
        document.body.style.cursor = '';
        document.body.style.userSelect = '';
        setStored(latest);
        setLive(null);
      };
      document.body.style.cursor = 'col-resize';
      document.body.style.userSelect = 'none';
      window.addEventListener('pointermove', move);
      window.addEventListener('pointerup', up);
    },
    [current, columns, setStored],
  );

  if (stacked) {
    return (
      <div className="flex flex-col gap-4">
        {columns.map((c) => (
          <div key={c.id} className="h-[70vh] min-h-0 flex flex-col">
            {c.content}
          </div>
        ))}
      </div>
    );
  }

  return (
    <div ref={container} className="flex h-full min-h-0 w-full">
      {columns.map((c, i) => {
        const isCollapsed = collapsibleFirst && i === 0 && collapsed;
        const style = isCollapsed
          ? { flex: '0 0 2.25rem' }
          : { flex: `${current[i]} 1 0px`, minWidth: c.minPx };
        return (
          <Fragment key={c.id}>
            <div style={style} className="min-h-0 flex flex-col overflow-hidden">
              {isCollapsed ? (
                <button
                  onClick={() => setCollapsed(false)}
                  className="h-full w-9 bg-white border border-gray-200 rounded-lg text-gray-500 hover:bg-gray-50 flex flex-col items-center pt-3 gap-2"
                  title={`${c.title} einblenden`}
                >
                  <span>»</span>
                  <span className="[writing-mode:vertical-rl] text-xs tracking-wide">{c.title}</span>
                </button>
              ) : (
                <div className="relative h-full min-h-0 flex flex-col">
                  {collapsibleFirst && i === 0 && (
                    <button
                      onClick={() => setCollapsed(true)}
                      className="absolute top-2 right-2 z-10 px-1.5 text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded"
                      title={`${c.title} einklappen`}
                      aria-label={`${c.title} einklappen`}
                    >
                      «
                    </button>
                  )}
                  {c.content}
                </div>
              )}
            </div>
            {i < columns.length - 1 && (
              <div
                role="separator"
                aria-orientation="vertical"
                title="Ziehen zum Verändern der Breite, Doppelklick für Standardbreite"
                onPointerDown={(e) => !(isCollapsed) && startDrag(i, e)}
                onDoubleClick={() => setStored(defaults)}
                className={`w-3 shrink-0 flex justify-center group ${isCollapsed ? '' : 'cursor-col-resize'}`}
              >
                <div className="w-0.5 h-full rounded bg-gray-200 group-hover:bg-primary-400 transition-colors" />
              </div>
            )}
          </Fragment>
        );
      })}
    </div>
  );
}
