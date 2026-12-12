import { afterEach, describe, expect, it, vi } from 'vitest';
import { DEFAULT_THEME, loadFonts, mergeTheme, resolveAsset, themeVariables } from './theme';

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

  describe('fonts', () => {
    afterEach(() => vi.unstubAllGlobals());

    it('are added as FontFace objects, not as an inline <style> (CSP)', () => {
      const created: { family: string; source: string; descriptors: FontFaceDescriptors }[] = [];
      vi.stubGlobal(
        'FontFace',
        class {
          constructor(family: string, source: string, descriptors: FontFaceDescriptors) {
            created.push({ family, source, descriptors });
          }
        },
      );
      const add = vi.fn();
      const theme = mergeTheme({
        fonts: { heading: { family: 'Roboto Slab', files: [{ src: 'fonts/rs.woff2', weight: 700 }] }, body: { family: 'PT Sans' } },
      });
      expect(loadFonts(theme, { add })).toBe(1);
      expect(add).toHaveBeenCalledTimes(1);
      expect(created).toEqual([
        { family: 'Roboto Slab', source: 'url("/branding/fonts/rs.woff2") format("woff2")', descriptors: { weight: '700', style: 'normal', display: 'swap' } },
      ]);
      expect(document.querySelector('style')).toBeNull();
    });

    it('are skipped where the browser has no FontFace', () => {
      vi.stubGlobal('FontFace', undefined);
      const theme = mergeTheme({ fonts: { body: { family: 'PT Sans', files: [{ src: 'a.woff2' }] } } });
      expect(loadFonts(theme, { add: vi.fn() })).toBe(0);
    });
  });
});
