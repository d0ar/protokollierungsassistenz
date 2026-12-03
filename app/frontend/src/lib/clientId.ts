/**
 * Identity of this browser tab for the session lock (ADR-0006).
 *
 * clientId: new on every page load (a duplicated tab must not share it; a reload
 *           releases the old lock via sendBeacon first).
 * browserId: stable per browser, to recognize "another tab of mine".
 */

function random(): string {
  return Math.random().toString(36).slice(2, 10) + Math.random().toString(36).slice(2, 10);
}

export const clientId = `c-${random()}`;

export const browserId: string = (() => {
  try {
    const existing = localStorage.getItem('browser-id');
    if (existing) return existing;
    const id = `b-${random()}`;
    localStorage.setItem('browser-id', id);
    return id;
  } catch {
    return `b-${random()}`;
  }
})();
