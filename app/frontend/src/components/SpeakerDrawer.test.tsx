import { act, fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Sentence, SpeakerProfile } from '../types';
import SpeakerDrawer from './SpeakerDrawer';

const saveSpeakerProfile = vi.fn(async (..._args: unknown[]) => ({}));
vi.mock('../api', () => ({
  saveSpeakerProfile: (...args: unknown[]) => saveSpeakerProfile(...args),
  unlinkSpeakerProfile: vi.fn(),
}));

const sentences: Sentence[] = [
  { id: 's0', speaker: 'SPEAKER_13', text: 'Ich habe eine Frage zum Haushalt.', start: 0, end: 4 },
  { id: 's1', speaker: 'SPEAKER_02', text: 'Bitte.', start: 4, end: 5 },
];
const profiles: SpeakerProfile[] = [
  { id: 'p-schmidt', name: 'Herr Schmidt', sample_count: 1, created_at: 0, updated_at: 0, last_used_at: 0 },
];

function setup(names: Record<string, string>, onSample?: (sid: string) => void) {
  const onNameChange = vi.fn();
  render(
    <SpeakerDrawer
      open
      onClose={() => undefined}
      sessionId="sess"
      audioSrc="/a.mp3"
      sentences={sentences}
      speakerNames={names}
      autoNamed={{}}
      speakers={{
        SPEAKER_13: { has_embedding: true, linked_profile: null, match: null },
        SPEAKER_02: { has_embedding: true, linked_profile: null, match: null },
      }}
      profiles={profiles}
      onNameChange={onNameChange}
      onProfilesChanged={() => undefined}
      onError={() => undefined}
      onSample={onSample}
    />,
  );
  return onNameChange;
}

async function addToSchmidt(speaker: string) {
  const row = document.querySelector(`[data-speaker="${speaker}"]`) as HTMLElement;
  const select = row.querySelector('select') as HTMLSelectElement;
  fireEvent.change(select, { target: { value: 'p-schmidt' } });
  const save = Array.from(row.querySelectorAll('button')).find((b) => b.textContent === 'Als Profil speichern')!;
  await act(async () => {
    fireEvent.click(save);
  });
}

describe('SpeakerDrawer: add to an existing profile', () => {
  beforeEach(() => saveSpeakerProfile.mockClear());

  it('gives an unnamed speaker the profile name and does not send a name (no profile rename)', async () => {
    const onNameChange = setup({});
    await addToSchmidt('SPEAKER_13');
    expect(onNameChange).toHaveBeenCalledWith('SPEAKER_13', 'Herr Schmidt', null);
    expect(saveSpeakerProfile).toHaveBeenCalledWith('sess', 'SPEAKER_13', { profile_id: 'p-schmidt' });
  });

  it('keeps a typed name', async () => {
    const onNameChange = setup({ SPEAKER_13: 'Hr. Schmidt (Fraktion)' });
    await addToSchmidt('SPEAKER_13');
    expect(onNameChange).not.toHaveBeenCalled();
    expect(saveSpeakerProfile).toHaveBeenCalledWith('sess', 'SPEAKER_13', { profile_id: 'p-schmidt' });
  });

  it('unnamed speakers are marked and can be filtered', () => {
    setup({ SPEAKER_02: 'Vorsitzender' });
    expect(screen.getByText('Nur unbenannte (1)')).toBeTruthy();
    fireEvent.click(screen.getByRole('checkbox'));
    expect(document.querySelector('[data-speaker="SPEAKER_02"]')).toBeNull();
    expect(document.querySelector('[data-speaker="SPEAKER_13"]')).not.toBeNull();
  });
});

describe('SpeakerDrawer: jump to the sample (requirement 27)', () => {
  it('reports the first sentence of the played turn', () => {
    const onSample = vi.fn();
    setup({}, onSample);
    const row = document.querySelector('[data-speaker="SPEAKER_02"]') as HTMLElement;
    const listen = Array.from(row.querySelectorAll('button')).find((b) => b.textContent?.includes('Ausschnitt anhören'))!;
    fireEvent.click(listen);
    expect(onSample).toHaveBeenCalledWith('s1');
  });
});
