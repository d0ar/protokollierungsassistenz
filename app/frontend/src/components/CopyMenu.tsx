import { useEffect, useRef, useState } from 'react';

interface CopyMenuProps {
  /** label -> text factory; null disables the entry */
  entries: { label: string; text: (() => string) | null }[];
}

/** "Kopieren ▾" with several texts to copy (requirement 20). */
export default function CopyMenu({ entries }: CopyMenuProps) {
  const [open, setOpen] = useState(false);
  const [done, setDone] = useState<string | null>(null);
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
      setDone(`✓ ${label} kopiert`);
    } catch {
      setDone('Kopieren nicht möglich');
    }
    window.setTimeout(() => setDone(null), 2000);
  };

  return (
    <div ref={box} className="relative">
      <button
        onClick={() => setOpen(!open)}
        className="px-2 py-1 text-xs rounded-lg border border-gray-300 bg-white text-gray-700 hover:bg-gray-100"
        aria-haspopup="menu"
        aria-expanded={open}
      >
        {done ?? 'Kopieren ▾'}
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
