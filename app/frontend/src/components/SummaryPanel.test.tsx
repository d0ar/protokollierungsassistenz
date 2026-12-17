import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { ComponentProps } from 'react';
import type { TopSummaryInfo } from '../hooks/useSummaries';
import { PRESETS } from '../lib/promptAddition';
import type { Summary } from '../types';
import SummaryPanel from './SummaryPanel';

/** Requirement 41: prompt addition per TOP on the protocol page. */
const top = { id: 't1', number: '3', title: 'Haushalt' };
const summary = { status: 'done', text: 'Der Haushalt wurde beraten.', previous: null, prompt_addition: null } as unknown as Summary;
const info = (over: Partial<TopSummaryInfo> = {}): TopSummaryInfo => ({
  summary,
  status: 'done',
  promptChanged: false,
  typeChanged: false,
  inputChanged: false,
  additionPending: false,
  lineCount: 4,
  ...over,
});

const setup = (over: Partial<ComponentProps<typeof SummaryPanel>> = {}) => {
  const onAdditionChange = vi.fn();
  const props: ComponentProps<typeof SummaryPanel> = {
    top,
    info: info(),
    liveText: '',
    job: null,
    onRegenerate: vi.fn(),
    onRestore: vi.fn(),
    onCancel: vi.fn(),
    onSave: vi.fn(async () => undefined),
    addition: '',
    onAdditionChange,
    basePrompt: 'Du bist Protokollführer.',
    ...over,
  };
  render(<SummaryPanel {...props} />);
  return { onAdditionChange };
};

describe('prompt addition in the summary panel', () => {
  it('is collapsed without an addition and opens on click', () => {
    setup();
    expect(screen.queryByLabelText('Prompt-Ergänzung für diesen TOP')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: /Prompt-Ergänzung für diesen TOP/ }));
    expect(screen.getByLabelText('Prompt-Ergänzung für diesen TOP')).toBeTruthy();
  });

  it('is open with an addition, inserts presets and shows the type prompt on request', () => {
    const { onAdditionChange } = setup({ addition: 'Nenne Zahlen.' });
    expect((screen.getByLabelText('Prompt-Ergänzung für diesen TOP') as HTMLTextAreaElement).value).toBe('Nenne Zahlen.');
    fireEvent.click(screen.getByRole('button', { name: 'Kürzer' }));
    expect(onAdditionChange).toHaveBeenCalledWith(`Nenne Zahlen.\n${PRESETS.shorter.text}`);
    expect(screen.queryByText('Du bist Protokollführer.')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Prompt des Protokolltyps anzeigen' }));
    expect(screen.getByText('Du bist Protokollführer.')).toBeTruthy();
  });

  it('shows that a changed addition is not applied yet', () => {
    setup({ addition: 'Kürzer.', info: info({ additionPending: true }) });
    expect(screen.getByText('Prompt-Ergänzung geändert – noch nicht angewendet')).toBeTruthy();
  });

  it('shows the addition a version was made with and offers to adopt it', () => {
    const made = { ...summary, prompt_addition: 'Nur Beschlüsse.' } as Summary;
    const { onAdditionChange } = setup({ info: info({ summary: made, additionPending: true }) });
    expect(screen.getByText('„Nur Beschlüsse.“')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Diese Ergänzung übernehmen' }));
    expect(onAdditionChange).toHaveBeenCalledWith('Nur Beschlüsse.');
  });

  it('is read-only in a locked session', () => {
    setup({ addition: 'Kürzer.', readOnly: true });
    const field = screen.getByLabelText('Prompt-Ergänzung für diesen TOP') as HTMLTextAreaElement;
    expect(field.readOnly).toBe(true);
    expect(screen.queryByRole('button', { name: 'Kürzer' })).toBeNull();
  });
});
