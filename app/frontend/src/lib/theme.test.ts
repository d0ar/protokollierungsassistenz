import { describe, expect, it } from 'vitest';
import { DEFAULT_THEME, mergeTheme, resolveAsset, themeVariables } from './theme';

describe('corporate design (requirement 23)', () => {
  it('keeps the standard design without theme.json', () => {
    expect(mergeTheme(null)).toBe(DEFAULT_THEME);
    expect(themeVariables(DEFAULT_THEME)).toEqual({});
  });

  it('maps colors and fonts to CSS variables', () => {
    const vars = themeVariables(
      mergeTheme({
        colors: { primary: '#106B56', accent: '#0081BD', surface: '#F3F6EC' },
        fonts: { heading: { family: 'Roboto Slab' }, body: { family: 'PT Sans' } },
      }),
    );
    expect(vars['--brand-primary']).toBe('#106B56');
    expect(vars['--brand-primary-dark']).toBe('color-mix(in oklab, #106B56 82%, black)');
    expect(vars['--brand-accent']).toBe('#0081BD');
    expect(vars['--brand-font-body']).toBe('"PT Sans", ui-sans-serif, system-ui, sans-serif');
    expect(vars['--brand-font-heading']).toBe('"Roboto Slab", "PT Sans", ui-serif, Georgia, serif');
  });

  it('a theme may drop or replace the footer', () => {
    expect(mergeTheme({ app_name: 'X' }).footer).toEqual(DEFAULT_THEME.footer);
    expect(mergeTheme({ footer: null }).footer).toBeNull();
  });

  it('resolves branding paths', () => {
    expect(resolveAsset('logo.png')).toBe('/branding/logo.png');
    expect(resolveAsset('./fonts/a.woff2')).toBe('/branding/fonts/a.woff2');
    expect(resolveAsset('/logos/logo_bmftr_de.png')).toBe('/logos/logo_bmftr_de.png');
  });
});
