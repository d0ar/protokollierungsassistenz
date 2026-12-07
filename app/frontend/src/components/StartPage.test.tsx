import { act, fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ProtocolType, SettingsView } from '../types';
import StartPage from './StartPage';

const createSession = vi.fn(async (..._args: unknown[]) => ({ id: 'new' }));
vi.mock('../api', () => ({
  listSessions: async () => ({ sessions: [], retention_days: 7 }),
  deleteSession: vi.fn(),
  createSession: (...args: unknown[]) => createSession(...args),
  createRecording: vi.fn(),
}));

const type = (id: string, name: string): ProtocolType => ({
  id,
  name,
  description: '',
  prompt_top: '',
  prompt_generic: '',
  builtin: id === 'standard',
  customized: false,
});
const settings = {
  protocol_types: [type('standard', 'Standard'), type('diktat', 'Diktat'), type('pt-1', 'Ergebnisprotokoll')],
  default_type_id: 'pt-1',
} as unknown as SettingsView;

async function setup() {
  const onOpen = vi.fn();
  await act(async () => {
    render(<StartPage backendAvailable onOpen={onOpen} settings={settings} />);
  });
  return onOpen;
}

describe('StartPage (requirement 30)', () => {
  beforeEach(() => {
    createSession.mockClear();
    localStorage.clear();
  });

  it('without invitation: one speaker and the dictation type are suggested', async () => {
    await setup();
    expect((screen.getByRole('checkbox', { name: /Nur eine Person spricht/ }) as HTMLInputElement).checked).toBe(true);
    expect((screen.getByLabelText('Protokolltyp') as HTMLSelectElement).value).toBe('diktat');
  });

  it('with an invitation: several speakers and the default type', async () => {
    await setup();
    const pdf = new File(['%PDF'], 'einladung.pdf', { type: 'application/pdf' });
    fireEvent.change(document.querySelector('input[accept*="pdf"]')!, { target: { files: [pdf] } });
    expect((screen.getByRole('checkbox', { name: /Nur eine Person spricht/ }) as HTMLInputElement).checked).toBe(false);
    expect((screen.getByLabelText('Protokolltyp') as HTMLSelectElement).value).toBe('pt-1');
  });

  it('sends the choices with the upload', async () => {
    const onOpen = await setup();
    const audio = new File(['x'], 'diktat.webm', { type: 'audio/webm' });
    fireEvent.change(document.querySelector('input[accept*="audio"]')!, { target: { files: [audio] } });
    fireEvent.change(screen.getByLabelText('Name der sprechenden Person'), { target: { value: 'Frau Schulz' } });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Hochladen und transkribieren/ }));
    });
    expect(createSession).toHaveBeenCalledWith(audio, null, {
      title: '',
      protocolTypeId: 'diktat',
      singleSpeaker: true,
      speakerName: 'Frau Schulz',
    });
    expect(onOpen).toHaveBeenCalledWith('new');
  });

  it('recording over plain http explains why it is not possible', async () => {
    await setup();
    fireEvent.click(screen.getByRole('tab', { name: '🎙 Live aufnehmen' }));
    expect(screen.getByRole('alert').textContent).toMatch(/https:\/\//);
    expect((screen.getByRole('button', { name: /Weiter zur Aufnahme/ }) as HTMLButtonElement).disabled).toBe(true);
  });
});
