import type { useTranscriptSearch } from '../hooks/useTranscriptSearch';
import { ChevronDownIcon, ChevronUpIcon, SearchIcon } from './Icons';

interface SearchBarProps {
  search: ReturnType<typeof useTranscriptSearch>;
  /** called whenever the current match should be scrolled into view */
  onNavigate: () => void;
}

export default function SearchBar({ search, onNavigate }: SearchBarProps) {
  const { query, setQuery, matches, index, next, prev } = search;
  const count = matches.length;
  return (
    <div className="flex items-center gap-1 bg-white border border-gray-300 rounded-lg px-2 py-1 focus-within:ring-2 focus-within:ring-primary-500">
      <SearchIcon className="w-4 h-4 text-gray-400" />
      <input
        value={query}
        onChange={(e) => {
          setQuery(e.target.value);
          onNavigate();
        }}
        onKeyDown={(e) => {
          if (e.key === 'Enter') {
            e.preventDefault();
            if (e.shiftKey) prev();
            else next();
            onNavigate();
          } else if (e.key === 'Escape') {
            setQuery('');
          }
        }}
        placeholder="Im Transkript suchen"
        aria-label="Im Transkript suchen"
        className="w-40 lg:w-56 text-sm outline-none bg-transparent"
      />
      {query.trim() && (
        <span className={`text-xs tabular-nums whitespace-nowrap ${count ? 'text-gray-500' : 'text-red-500'}`}>
          {count ? `${index + 1} / ${count}` : '0 Treffer'}
        </span>
      )}
      <button
        onClick={() => {
          prev();
          onNavigate();
        }}
        disabled={!count}
        className="px-1 text-gray-500 hover:text-gray-900 disabled:opacity-30"
        title="Vorheriger Treffer (Shift+Enter)"
        aria-label="Vorheriger Treffer"
      >
        <ChevronUpIcon className="w-4 h-4" />
      </button>
      <button
        onClick={() => {
          next();
          onNavigate();
        }}
        disabled={!count}
        className="px-1 text-gray-500 hover:text-gray-900 disabled:opacity-30"
        title="Nächster Treffer (Enter)"
        aria-label="Nächster Treffer"
      >
        <ChevronDownIcon className="w-4 h-4" />
      </button>
    </div>
  );
}
