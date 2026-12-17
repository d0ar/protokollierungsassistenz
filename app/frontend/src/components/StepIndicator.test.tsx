import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import StepIndicator from './StepIndicator';

/** Requirement 40: the steps are recognisable buttons. */
describe('StepIndicator', () => {
  it('marks the current step and lets one go to the others', () => {
    const onSelect = vi.fn();
    render(<StepIndicator current="assign" enabled={['upload', 'assign', 'protocol']} onSelect={onSelect} />);
    const current = screen.getByRole('button', { name: /Zuordnen/ });
    expect(current.getAttribute('aria-current')).toBe('step');
    expect((current as HTMLButtonElement).disabled).toBe(true);
    const protocol = screen.getByRole('button', { name: /Protokoll & Export/ });
    expect(protocol.className).toContain('cursor-pointer');
    fireEvent.click(protocol);
    expect(onSelect).toHaveBeenCalledWith('protocol');
    expect(screen.getByRole('button', { name: /Hochladen/ }).textContent).not.toContain('Hochladen1');
  });

  it('explains why a step is not reachable yet', () => {
    render(<StepIndicator current="assign" enabled={['upload']} onSelect={vi.fn()} />);
    const protocol = screen.getByRole('button', { name: /Protokoll & Export/ }) as HTMLButtonElement;
    expect(protocol.disabled).toBe(true);
    expect(protocol.title).toMatch(/Transkript fertig/);
    expect(protocol.className).toContain('cursor-not-allowed');
  });
});
