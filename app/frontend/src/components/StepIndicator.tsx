export type Step = 'upload' | 'assign' | 'protocol';

const STEPS: { id: Step; name: string; hint: string }[] = [
  { id: 'upload', name: 'Hochladen', hint: 'Zurück zur Startseite mit den Sitzungen' },
  { id: 'assign', name: 'Zuordnen', hint: 'Sätze den Tagesordnungspunkten zuordnen' },
  { id: 'protocol', name: 'Protokoll & Export', hint: 'Zusammenfassungen und Export' },
];

interface StepIndicatorProps {
  current: Step;
  /** steps that may be clicked */
  enabled: Step[];
  onSelect: (step: Step) => void;
}

/**
 * The three steps as buttons (requirement 40): every step one can go to looks like a
 * button (frame, hover, pointer); the current step is filled; a step not reachable yet is
 * pale and says why.
 */
export default function StepIndicator({ current, enabled, onSelect }: StepIndicatorProps) {
  const currentIndex = STEPS.findIndex((s) => s.id === current);
  return (
    <nav aria-label="Schritte">
      <ol className="flex items-center gap-1 text-sm">
        {STEPS.map((step, i) => {
          const done = i < currentIndex;
          const isCurrent = i === currentIndex;
          const clickable = enabled.includes(step.id) && !isCurrent;
          const blocked = !enabled.includes(step.id) && !isCurrent;
          const look = isCurrent
            ? 'bg-primary-600 border-primary-600 text-white shadow-sm cursor-default'
            : clickable
              ? 'bg-white border-gray-300 text-gray-700 shadow-sm hover:border-primary-500 hover:bg-primary-50 hover:text-primary-700 cursor-pointer'
              : 'bg-gray-50 border-dashed border-gray-300 text-gray-400 cursor-not-allowed';
          const badge = isCurrent
            ? 'bg-white text-primary-700'
            : done
              ? 'bg-green-500 text-white'
              : clickable
                ? 'bg-gray-200 text-gray-700 group-hover:bg-primary-600 group-hover:text-white'
                : 'bg-gray-200 text-gray-400';
          return (
            <li key={step.id} className="flex items-center gap-1">
              <button
                type="button"
                disabled={!clickable}
                onClick={() => onSelect(step.id)}
                aria-current={isCurrent ? 'step' : undefined}
                title={
                  isCurrent ? `Aktueller Schritt: ${step.name}` : blocked ? 'Erst möglich, wenn das Transkript fertig ist' : step.hint
                }
                className={`group flex items-center gap-2 pl-1 pr-3 py-1 rounded-full border transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-600 ${look}`}
              >
                <span className={`w-6 h-6 shrink-0 rounded-full flex items-center justify-center text-xs font-semibold transition-colors ${badge}`}>
                  {done ? '✓' : i + 1}
                </span>
                <span className={isCurrent ? 'font-medium' : ''}>{step.name}</span>
              </button>
              {i < STEPS.length - 1 && (
                <svg viewBox="0 0 24 24" className="w-4 h-4 text-gray-400 shrink-0" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                  <path d="m9 6 6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
