import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { Sentence } from '../types';
import TranscriptView from './TranscriptView';

const sentences: Sentence[] = [
  { id: 's0', speaker: 'SPEAKER_00', text: 'Wir kommen zum Haushalt.', start: 0, end: 2 },
  { id: 's1', speaker: 'SPEAKER_00', text: 'Nun zum Radweg.', start: 2, end: 4 },
  { id: 's2', speaker: 'SPEAKER_01', text: 'Danke.', start: 4, end: 5 },
];

const base = {
  sentences,
  assignments: { s0: 'a', s1: 'b' },
  topIndex: { a: 0, b: 1 },
  speakerNames: { SPEAKER_00: 'Vorsitzender' },
  highlightTerms: ['haushalt'],
  matches: [],
  currentMatch: null,
  playingSentenceId: null,
};

describe('TranscriptView', () => {
  it('paragraph view: marks a TOP change inside a paragraph as mixed and clicks the whole paragraph', () => {
    const onUnitClick = vi.fn();
    render(<TranscriptView {...base} mode="paragraphs" onUnitClick={onUnitClick} />);
    expect(screen.getByText('gemischt')).toBeTruthy();
    expect(screen.getByText('Vorsitzender:')).toBeTruthy();
    fireEvent.click(screen.getByText('Nun zum Radweg.'));
    expect(onUnitClick.mock.calls[0]![0]).toEqual(['s0', 's1']);
  });

  it('sentence view: one row per sentence, speaker only at speaker changes', () => {
    const onUnitClick = vi.fn();
    render(<TranscriptView {...base} mode="sentences" onUnitClick={onUnitClick} />);
    expect(screen.queryByText('gemischt')).toBeNull();
    expect(screen.getAllByText('Vorsitzender:')).toHaveLength(1);
    fireEvent.click(screen.getByText('Nun zum Radweg.'));
    expect(onUnitClick.mock.calls[0]![0]).toEqual(['s1']);
  });

  it('highlights terms case-insensitively in bold', () => {
    render(<TranscriptView {...base} mode="sentences" />);
    const term = screen.getByText('Haushalt');
    expect(term.className).toContain('font-bold');
  });

  it('unnamed speakers are clickable and do not assign the row (requirement 19)', () => {
    const onUnitClick = vi.fn();
    const onSpeakerClick = vi.fn();
    render(<TranscriptView {...base} mode="sentences" onUnitClick={onUnitClick} onSpeakerClick={onSpeakerClick} />);
    fireEvent.click(screen.getByRole('button', { name: 'SPEAKER_01:' }));
    expect(onSpeakerClick).toHaveBeenCalledWith('SPEAKER_01');
    expect(onUnitClick).not.toHaveBeenCalled();
    expect(screen.queryByRole('button', { name: 'Vorsitzender:' })).toBeNull();
  });

  it('shows automatic boundary marks, unevidenced ones as warning (requirement 17)', () => {
    render(
      <TranscriptView
        {...base}
        mode="sentences"
        boundaryMarks={{ s1: { label: 'Beginn TOP 2', evidenced: false }, s0: { label: 'Beginn TOP 1', evidenced: true } }}
      />,
    );
    // requirement 38: line icons instead of emoji
    const sure = screen.getByText('Beginn TOP 1');
    expect(sure.getAttribute('data-mark')).toBe('evidenced');
    expect(sure.querySelector('svg')).toBeTruthy();
    const unsure = screen.getByText('Beginn TOP 2');
    expect(unsure.getAttribute('data-mark')).toBe('unevidenced');
    expect(unsure.className).toContain('bg-yellow-100');
    expect(document.body.textContent).not.toMatch(/🤖|⚠/);
  });
});
