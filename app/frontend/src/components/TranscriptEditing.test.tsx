import { act, fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { EditOp } from '../lib/edits';
import type { Sentence } from '../types';
import TranscriptPanel, { type PanelEditing } from './TranscriptPanel';

const sentences: Sentence[] = [
  { id: 's0', speaker: 'SPEAKER_00', text: 'Gibt es Fragen?', start: 0, end: 2 },
  { id: 's1', speaker: 'SPEAKER_00', text: 'Ja, ich hätte eine.', start: 2, end: 4 },
  { id: 's2', speaker: 'SPEAKER_01', text: 'Bitte schön.', start: 4, end: 5 },
];

function setup(extra: Partial<PanelEditing> = {}) {
  const onOp = vi.fn<(op: EditOp) => void>();
  const onUnitClick = vi.fn();
  const onModeChange = vi.fn();
  render(
    <TranscriptPanel
      title="Transkript"
      audioSrc="/a.mp3"
      sentences={sentences.filter((s) => !s.deleted)}
      assignments={{}}
      topIndex={{}}
      speakerNames={{ SPEAKER_00: 'Vorsitzender' }}
      highlightTerms={[]}
      modeKey="test:edit"
      onUnitClick={onUnitClick}
      editing={{
        allSentences: sentences,
        speakers: [
          { label: 'SPEAKER_00', name: 'Vorsitzender' },
          { label: 'SPEAKER_01', name: '' },
        ],
        onOp,
        onModeChange,
        ...extra,
      }}
    />,
  );
  fireEvent.click(screen.getByRole('button', { name: '✎ Bearbeiten' }));
  return { onOp, onUnitClick, onModeChange };
}

describe('transcript edit mode (requirements 25/29)', () => {
  it('selects single sentences inside a paragraph instead of assigning TOPs', () => {
    const { onUnitClick, onModeChange } = setup();
    expect(onModeChange).toHaveBeenCalledWith(true);
    fireEvent.click(screen.getByText('Ja, ich hätte eine.'));
    expect(onUnitClick).not.toHaveBeenCalled();
    expect(screen.getByText('1 Satz markiert')).toBeTruthy();
    // shift-click: range
    fireEvent.click(screen.getByText('Bitte schön.'), { shiftKey: true });
    expect(screen.getByText('2 Sätze markiert')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: '✓ Fertig' }));
    expect(onModeChange).toHaveBeenLastCalledWith(false);
  });

  it('gives the selected sentence a new speaker', () => {
    const { onOp } = setup();
    fireEvent.click(screen.getByText('Ja, ich hätte eine.'));
    fireEvent.click(screen.getByRole('button', { name: /Sprecher ändern/ }));
    fireEvent.click(screen.getByRole('menuitem', { name: '+ Neuer Sprecher …' }));
    fireEvent.change(screen.getByLabelText('Name des neuen Sprechers'), { target: { value: 'Frau Schulz' } });
    fireEvent.click(screen.getByRole('button', { name: 'Anlegen' }));
    expect(onOp).toHaveBeenCalledWith({ kind: 'newSpeaker', ids: ['s1'], name: 'Frau Schulz' });
  });

  it('edits and splits the text of a sentence', async () => {
    const { onOp } = setup();
    fireEvent.doubleClick(screen.getByText('Gibt es Fragen?'));
    const area = screen.getByLabelText('Satz bearbeiten') as HTMLTextAreaElement;
    fireEvent.change(area, { target: { value: 'Gibt es Fragen? Nein.' } });
    area.setSelectionRange(15, 15);
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: '✂ Hier teilen' }));
    });
    expect(onOp).toHaveBeenCalledWith({ kind: 'split', id: 's0', before: 'Gibt es Fragen?', after: ' Nein.' });

    fireEvent.doubleClick(screen.getByText('Bitte schön.'));
    const area2 = screen.getByLabelText('Satz bearbeiten');
    fireEvent.change(area2, { target: { value: 'Bitte sehr.' } });
    fireEvent.keyDown(area2, { key: 'Enter' });
    expect(onOp).toHaveBeenCalledWith({ kind: 'text', id: 's2', text: 'Bitte sehr.' });
  });

  it('shows deleted sentences only in edit mode and offers to restore them', () => {
    sentences.push({ id: 's3', speaker: 'SPEAKER_01', text: 'Untertitel im Auftrag des ZDF.', start: 5, end: 6, deleted: true, original: { text: 'Untertitel im Auftrag des ZDF.', speaker: 'SPEAKER_01' } });
    try {
      const { onOp } = setup();
      fireEvent.click(screen.getByText('Untertitel im Auftrag des ZDF.'));
      fireEvent.click(screen.getByRole('button', { name: 'Wiederherstellen' }));
      expect(onOp).toHaveBeenCalledWith({ kind: 'delete', ids: ['s3'], deleted: false });
      fireEvent.click(screen.getByRole('button', { name: '✓ Fertig' }));
      expect(screen.queryByText('Untertitel im Auftrag des ZDF.')).toBeNull();
    } finally {
      sentences.pop();
    }
  });

  it('puts "Bearbeiten" next to the extra header buttons (copy)', () => {
    render(
      <TranscriptPanel
        title="Transkript"
        audioSrc="/a.mp3"
        sentences={sentences}
        assignments={{}}
        topIndex={{}}
        speakerNames={{}}
        highlightTerms={[]}
        modeKey="test:order"
        headerExtra={<button>Kopieren ▾</button>}
        editing={{ allSentences: sentences, speakers: [], onOp: vi.fn(), onModeChange: vi.fn() }}
      />,
    );
    const edit = screen.getByRole('button', { name: '✎ Bearbeiten' });
    expect(edit.nextElementSibling).toBe(screen.getByRole('button', { name: 'Kopieren ▾' }));
  });
});
