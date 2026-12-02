import { useEffect, useRef, useState } from 'react';
import { eventsUrl } from '../api';
import type { Job } from '../types';

/**
 * Follows the session's Server-Sent Events: job snapshots and streamed text.
 * Reconnects automatically (EventSource); on reconnect the server resends the full
 * text of running jobs, so the local text is reset per job first.
 */
export function useSessionEvents(sessionId: string | null) {
  const [jobs, setJobs] = useState<Record<string, Job>>({});
  const [texts, setTexts] = useState<Record<string, string>>({});
  const [deleted, setDeleted] = useState(false);
  const received = useRef(new Set<string>());

  useEffect(() => {
    setJobs({});
    setTexts({});
    setDeleted(false);
    if (!sessionId) return;
    const source = new EventSource(eventsUrl(sessionId));
    source.onopen = () => {
      received.current = new Set();
    };
    source.addEventListener('job', (e) => {
      const job = JSON.parse((e as MessageEvent).data) as Job;
      setJobs((prev) => ({ ...prev, [job.id]: job }));
    });
    source.addEventListener('text', (e) => {
      const { job_id, delta } = JSON.parse((e as MessageEvent).data) as { job_id: string; delta: string };
      const first = !received.current.has(job_id);
      received.current.add(job_id);
      setTexts((prev) => ({ ...prev, [job_id]: (first ? '' : (prev[job_id] ?? '')) + delta }));
    });
    source.addEventListener('text_reset', (e) => {
      const { job_id } = JSON.parse((e as MessageEvent).data) as { job_id: string };
      setTexts((prev) => ({ ...prev, [job_id]: '' }));
    });
    source.addEventListener('deleted', () => {
      setDeleted(true);
      source.close();
    });
    return () => source.close();
  }, [sessionId]);

  return { jobs, texts, deleted };
}
