import { useEffect, useRef, useState } from 'react';
import { API_BASE, eventsUrl } from '../api';
import { useAuth, waitForSignIn } from '../lib/auth';
import type { Job } from '../types';

const LIVE_TIMEOUT_MS = 40_000; // server pings every 15 s

/**
 * Follows the session's Server-Sent Events: job snapshots and streamed text.
 * Reconnects automatically (EventSource); on reconnect the server resends the full
 * text of running jobs, so the local text is reset per job first.
 *
 * `live` is false when no event (not even the heartbeat) arrived for a while, e.g.
 * because a proxy or virus scanner holds the stream back. Callers then rely on polling.
 */
export function useSessionEvents(sessionId: string | null) {
  const [jobs, setJobs] = useState<Record<string, Job>>({});
  const [texts, setTexts] = useState<Record<string, string>>({});
  const [deleted, setDeleted] = useState(false);
  const [live, setLive] = useState(true);
  const received = useRef(new Set<string>());
  const lastEvent = useRef(0); // set when the stream opens
  // a stream refused for an expired sign-in is closed for good; reopen after signing in again
  const { epoch } = useAuth();

  useEffect(() => {
    setJobs({});
    setTexts({});
    setDeleted(false);
    if (!sessionId) return;
    const source = new EventSource(eventsUrl(sessionId), { withCredentials: !!API_BASE });
    lastEvent.current = Date.now();
    const alive = () => {
      lastEvent.current = Date.now();
      setLive(true);
    };
    const check = window.setInterval(() => setLive(Date.now() - lastEvent.current < LIVE_TIMEOUT_MS), 5000);
    source.onopen = () => {
      received.current = new Set();
    };
    source.addEventListener('ping', alive);
    source.addEventListener('job', (e) => {
      alive();
      const job = JSON.parse((e as MessageEvent).data) as Job;
      setJobs((prev) => ({ ...prev, [job.id]: job }));
    });
    source.addEventListener('text', (e) => {
      alive();
      const { job_id, delta } = JSON.parse((e as MessageEvent).data) as { job_id: string; delta: string };
      const first = !received.current.has(job_id);
      received.current.add(job_id);
      setTexts((prev) => ({ ...prev, [job_id]: (first ? '' : (prev[job_id] ?? '')) + delta }));
    });
    source.addEventListener('text_reset', (e) => {
      const { job_id } = JSON.parse((e as MessageEvent).data) as { job_id: string };
      setTexts((prev) => ({ ...prev, [job_id]: '' }));
    });
    source.addEventListener('signed_out', () => {
      // the sign-in ended while the stream was open (ADR-0010): ask for it, then reconnect (epoch)
      source.close();
      void waitForSignIn('signed_out');
    });
    source.addEventListener('deleted', () => {
      setDeleted(true);
      source.close();
    });
    return () => {
      window.clearInterval(check);
      source.close();
    };
  }, [sessionId, epoch]);

  return { jobs, texts, deleted, live };
}
