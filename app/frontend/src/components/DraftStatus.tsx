import { STATUS_TEXT, type SaveState } from '../hooks/useDraft';
import { CheckIcon } from './Icons';

/** Save state of a field that saves itself ("gespeichert" with a check, requirement 42). */
export default function DraftStatus({ status }: { status: SaveState }) {
  return (
    <span className="inline-flex items-center gap-1 text-xs text-gray-500">
      {status === 'saved' && <CheckIcon />}
      {STATUS_TEXT[status]}
    </span>
  );
}
