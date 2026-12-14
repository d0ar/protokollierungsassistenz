/** Texts of the upload progress (requirement 39). */

export interface UploadState {
  loaded: number;
  total: number;
  startedAt: number;
  /** time of the last progress report */
  at: number;
}

/** "180" or "4,2" (below 10 MB with one decimal) */
export const megabytes = (bytes: number, total: number) => {
  const digits = total < 10e6 ? 1 : 0;
  return (bytes / 1e6).toLocaleString('de-DE', { maximumFractionDigits: digits, minimumFractionDigits: digits });
};

/** "noch etwa 3 Minuten" once the speed is known (after a few seconds), else "". */
export function remainingText(u: UploadState): string {
  const elapsed = (u.at - u.startedAt) / 1000;
  if (elapsed < 3 || u.loaded <= 0 || u.loaded >= u.total) return '';
  const seconds = ((u.total - u.loaded) / u.loaded) * elapsed;
  if (seconds < 10) return 'noch wenige Sekunden';
  if (seconds < 60) return `noch etwa ${Math.ceil(seconds / 10) * 10} Sekunden`;
  const minutes = Math.round(seconds / 60);
  return minutes === 1 ? 'noch etwa 1 Minute' : `noch etwa ${minutes} Minuten`;
}
