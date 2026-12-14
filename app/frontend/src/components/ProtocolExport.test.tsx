import { act, fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ComponentProps } from 'react';
import { ExportSection } from './ProtocolPage';

/** Requirement 37: the transcript as Word, time stamps switchable and remembered. */
describe('transcript download', () => {
  beforeEach(() => localStorage.clear());

  const setup = () => {
    const flush = vi.fn(async () => undefined);
    const props = {
      session: { id: 'abc' },
      state: { tops: [], assignments: {}, meta: {} },
      setState: vi.fn(),
      sentences: [],
      flush,
      readOnly: false,
    } as unknown as ComponentProps<typeof ExportSection>;
    render(<ExportSection {...props} />);
    return { flush };
  };

  it('offers the transcript with time stamps by default', () => {
    setup();
    const link = screen.getAllByRole('link', { name: '📄 Word (.docx)' })[1]!;
    expect(link.getAttribute('href')).toBe('/api/sessions/abc/export/transcript.docx?timestamps=true');
    expect((screen.getByRole('checkbox', { name: 'mit Zeitmarken' }) as HTMLInputElement).checked).toBe(true);
  });

  it('switches time stamps off and remembers it', async () => {
    const { flush } = setup();
    fireEvent.click(screen.getByRole('checkbox', { name: 'mit Zeitmarken' }));
    const link = screen.getAllByRole('link', { name: '📄 Word (.docx)' })[1]!;
    expect(link.getAttribute('href')).toBe('/api/sessions/abc/export/transcript.docx?timestamps=false');
    expect(localStorage.getItem('export:transcript-timestamps')).toBe('false');
    await act(async () => {
      link.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
    });
    expect(flush).toHaveBeenCalled(); // pending edits are saved before the download
  });
});
