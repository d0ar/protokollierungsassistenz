import { useEffect, useRef, useState } from 'react';
import { CheckIcon, ChevronDownIcon } from './Icons';

interface CopyMenuProps {
  /** label -> text factory; null disables the entry */
  entries: { label: string; text: (() => string) | null }[];
}

/** "Kopieren" menu with several texts to copy (requirement 20). */
export default function CopyMenu({ entries }: CopyMenuProps) {
  const [open, setOpen] = useState(false);
  const [done, setDone] = useState<{ ok: boolean; text: string } | null>(null);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [open]);

  const copy = async (label: string, text: () => string) => {
    setOpen(false);
    try {
      await navigator.clipboard.writeText(text());
      setDone({ ok: true, text: `${label} kopiert` });
    } catch {
      setDone({ ok: false, text: 'Kopieren nicht möglich' });
    }
    window.setTimeout(() => setDone(null), 2000);
  };

  return (
    <div ref={box} className="relative">
      <button
        onClick={() => setOpen(!open)}
        className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded-lg border border-gray-300 bg-white text-gray-700 hover:bg-gray-100"
        aria-haspopup="menu"
        aria-expanded={open}
      >
        {done ? (
          <>
            {done.ok && <CheckIcon />} {done.text}
          </>
        ) : (
          <>
            Kopieren <ChevronDownIcon />
          </>
        )}
      </button>
      {open && (
        <div role="menu" className="absolute right-0 mt-1 z-20 w-56 bg-white border border-gray-200 rounded-lg shadow-lg py-1">
          {entries.map((e) => (
            <button
              key={e.label}
              role="menuitem"
              disabled={!e.text}
              onClick={() => e.text && void copy(e.label, e.text)}
              className="w-full text-left px-3 py-1.5 text-sm hover:bg-gray-100 disabled:opacity-40 disabled:hover:bg-white"
            >
              {e.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
