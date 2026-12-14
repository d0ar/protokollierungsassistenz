/**
 * Small line icons that take the text color (requirement 38). Emoji look different on
 * every system and are too loud in small marks.
 */

interface IconProps {
  className?: string;
}

/** Sparkles: made automatically (language model) – please check. */
export function SparklesIcon({ className = 'w-3.5 h-3.5' }: IconProps) {
  return (
    <svg viewBox="0 0 24 24" className={`inline-block shrink-0 ${className}`} fill="currentColor" aria-hidden="true">
      <path d="M10 3.5c.3 0 .55.2.63.48l1.03 3.6a4.5 4.5 0 0 0 3.1 3.1l3.6 1.03a.65.65 0 0 1 0 1.25l-3.6 1.03a4.5 4.5 0 0 0-3.1 3.1l-1.03 3.6a.65.65 0 0 1-1.26 0l-1.03-3.6a4.5 4.5 0 0 0-3.1-3.1l-3.6-1.03a.65.65 0 0 1 0-1.25l3.6-1.03a4.5 4.5 0 0 0 3.1-3.1l1.03-3.6A.65.65 0 0 1 10 3.5z" />
      <path d="M18.5 1.5c.2 0 .37.13.42.32l.36 1.25a1.8 1.8 0 0 0 1.25 1.25l1.25.36a.43.43 0 0 1 0 .83l-1.25.36a1.8 1.8 0 0 0-1.25 1.25l-.36 1.25a.43.43 0 0 1-.83 0l-.36-1.25a1.8 1.8 0 0 0-1.25-1.25l-1.25-.36a.43.43 0 0 1 0-.83l1.25-.36a1.8 1.8 0 0 0 1.25-1.25l.36-1.25a.43.43 0 0 1 .41-.32z" />
    </svg>
  );
}

/** Warning triangle: automatic boundary without evidence – please check. */
export function WarningIcon({ className = 'w-3.5 h-3.5' }: IconProps) {
  return (
    <svg
      viewBox="0 0 24 24"
      className={`inline-block shrink-0 ${className}`}
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M10.3 3.9 1.9 18a2 2 0 0 0 1.7 3h16.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z" />
      <path d="M12 9v4" />
      <path d="M12 17h.01" />
    </svg>
  );
}
