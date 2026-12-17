import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { CloseIcon } from './Icons';

export interface ToastMessage {
  text: string;
  /** small icon before the text */
  icon?: ReactNode;
  action?: { label: string; run: () => void };
  /** ms, default 10 s */
  duration?: number;
}

/** One toast at a time at the bottom of the page (e.g. "TOP gelöscht – Rückgängig"). */
export function useToast() {
  const [toast, setToast] = useState<ToastMessage | null>(null);
  const timer = useRef<number | null>(null);
  const show = useCallback((t: ToastMessage) => {
    if (timer.current !== null) window.clearTimeout(timer.current);
    setToast(t);
    timer.current = window.setTimeout(() => setToast(null), t.duration ?? 10000);
  }, []);
  useEffect(() => () => {
    if (timer.current !== null) window.clearTimeout(timer.current);
  }, []);
  const view = toast ? (
    <div role="status" className="fixed bottom-6 left-1/2 -translate-x-1/2 z-50 flex items-center gap-4 bg-gray-900 text-white text-sm rounded-lg shadow-lg px-4 py-3">
      <span className="flex items-center gap-2">
        {toast.icon}
        {toast.text}
      </span>
      {toast.action && (
        <button
          onClick={() => {
            // close first: the action may show a follow-up toast
            setToast(null);
            toast.action!.run();
          }}
          className="font-semibold text-primary-300 hover:text-primary-200"
        >
          {toast.action.label}
        </button>
      )}
      <button onClick={() => setToast(null)} className="text-gray-400 hover:text-white" aria-label="Schließen">
        <CloseIcon className="w-4 h-4" />
      </button>
    </div>
  ) : null;
  return { show, view };
}
