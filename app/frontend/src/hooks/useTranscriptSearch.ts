import { useEffect, useMemo, useState } from 'react';
import { searchSentences, type SearchMatch } from '../lib/highlight';
import type { Sentence } from '../types';

/** Search state for one transcript (requirement 5). */
export function useTranscriptSearch(sentences: Sentence[]) {
  const [query, setQuery] = useState('');
  const [current, setCurrent] = useState(0);
  const matches = useMemo(() => searchSentences(sentences, query), [sentences, query]);
  useEffect(() => setCurrent(0), [query]);
  const index = matches.length ? Math.min(current, matches.length - 1) : -1;
  const currentMatch: SearchMatch | null = index >= 0 ? matches[index]! : null;
  const step = (delta: number) => {
    if (!matches.length) return;
    setCurrent((c) => (((Math.min(c, matches.length - 1) + delta) % matches.length) + matches.length) % matches.length);
  };
  return { query, setQuery, matches, index, currentMatch, next: () => step(1), prev: () => step(-1) };
}
