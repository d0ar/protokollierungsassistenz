export type Step = 'upload' | 'assign' | 'protocol';

const STEPS: { id: Step; name: string }[] = [
  { id: 'upload', name: 'Hochladen' },
  { id: 'assign', name: 'Zuordnen' },
  { id: 'protocol', name: 'Protokoll & Export' },
];

interface StepIndicatorProps {
  current: Step;
  /** steps that may be clicked */
  enabled: Step[];
  onSelect: (step: Step) => void;
}

export default function StepIndicator({ current, enabled, onSelect }: StepIndicatorProps) {
  const currentIndex = STEPS.findIndex((s) => s.id === current);
  return (
    <nav className="flex items-center gap-2 text-sm" aria-label="Schritte">
      {STEPS.map((step, i) => {
        const done = i < currentIndex;
        const isCurrent = i === currentIndex;
        const clickable = enabled.includes(step.id) && !isCurrent;
        return (
          <div key={step.id} className="flex items-center gap-2">
            <button
              disabled={!clickable}
              onClick={() => onSelect(step.id)}
              aria-current={isCurrent ? 'step' : undefined}
              className={`flex items-center gap-2 px-2 py-1 rounded-lg ${clickable ? 'hover:bg-gray-100' : 'cursor-default'}`}
            >
              <span
                className={`w-6 h-6 rounded-full flex items-center justify-center text-xs font-medium ${
                  done ? 'bg-green-500 text-white' : isCurrent ? 'bg-primary-600 text-white' : 'bg-gray-200 text-gray-500'
                }`}
              >
                {done ? '✓' : i + 1}
              </span>
              <span className={isCurrent ? 'text-primary-700 font-medium' : 'text-gray-600'}>{step.name}</span>
            </button>
            {i < STEPS.length - 1 && <span className="w-6 h-0.5 bg-gray-200" />}
          </div>
        );
      })}
    </nav>
  );
}
