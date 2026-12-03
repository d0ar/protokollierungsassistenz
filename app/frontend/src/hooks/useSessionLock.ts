import { useCallback, useEffect, useRef, useState } from 'react';
import { acquireLock, releaseLock, releaseLockBeacon, type LockHolder, type LockResult } from '../api';
import { browserId } from '../lib/clientId';

const HEARTBEAT_MS = 10_000;
const PENDING_POLL_MS = 2_000;

export type LockMode = 'checking' | 'editing' | 'readonly' | 'pending';

type Peer = Omit<LockHolder, 'since' | 'last_seen'>;

/**
 * Session lock of this tab (requirement 18, ADR-0006).
 *
 * editing:  this tab holds the lock (heartbeat every 10 s)
 * readonly: someone else edits; `holder` says who (sameBrowser: another tab of mine)
 * pending:  a takeover was requested and waits for the holder to hand over (max. 20 s)
 *
 * When another tab asks to take over, beforeHandOver() saves pending changes, then the
 * lock is released and this tab becomes read-only ("displacedBy").
 */
export function useSessionLock(sessionId: string, beforeHandOver: () => Promise<void>) {
  const [mode, setMode] = useState<LockMode>('checking');
  const [holder, setHolder] = useState<LockHolder | null>(null);
  const [displacedBy, setDisplacedBy] = useState<Peer | null>(null);
  const [editingSince, setEditingSince] = useState(0);
  const wantTakeover = useRef(false);
  const modeRef = useRef<LockMode>('checking');
  const handOver = useRef(beforeHandOver);
  useEffect(() => {
    handOver.current = beforeHandOver;
  });

  const apply = useCallback(
    async (r: LockResult) => {
      setHolder(r.holder);
      if (r.displaced_by) setDisplacedBy(r.displaced_by);
      if (r.granted && r.takeover_requested) {
        // someone wants to take over: save, release, become read-only
        await handOver.current();
        await releaseLock(sessionId).catch(() => undefined);
        setDisplacedBy(r.takeover_requested);
        modeRef.current = 'readonly';
        setMode('readonly');
        return;
      }
      if (r.granted) {
        wantTakeover.current = false;
        if (modeRef.current !== 'editing') {
          setDisplacedBy(null);
          setEditingSince(Date.now());
        }
        modeRef.current = 'editing';
        setMode('editing');
      } else {
        const next: LockMode = r.pending_takeover ? 'pending' : 'readonly';
        modeRef.current = next;
        setMode(next);
      }
    },
    [sessionId],
  );

  const beat = useCallback(async () => {
    try {
      await apply(await acquireLock(sessionId, wantTakeover.current));
    } catch {
      /* network hiccup: keep the current mode, the lock survives 60 s */
    }
  }, [apply, sessionId]);

  useEffect(() => {
    void beat();
    const t = window.setInterval(() => void beat(), mode === 'pending' ? PENDING_POLL_MS : HEARTBEAT_MS);
    return () => window.clearInterval(t);
  }, [beat, mode]);

  // release when leaving (reload / close / other session)
  useEffect(() => {
    const onHide = () => {
      if (modeRef.current === 'editing') releaseLockBeacon(sessionId);
    };
    window.addEventListener('pagehide', onHide);
    return () => {
      window.removeEventListener('pagehide', onHide);
      if (modeRef.current === 'editing') void releaseLock(sessionId).catch(() => undefined);
    };
  }, [sessionId]);

  const requestTakeover = useCallback(() => {
    wantTakeover.current = true;
    modeRef.current = 'pending';
    setMode('pending');
    void beat();
  }, [beat]);

  return {
    mode,
    holder,
    displacedBy,
    /** changes whenever this tab (re)gains the lock: reload the state then */
    editingSince,
    sameBrowser: !!holder && holder.browser_id === browserId,
    requestTakeover,
  };
}
