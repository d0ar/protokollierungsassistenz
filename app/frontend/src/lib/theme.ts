/**
 * Runtime corporate design (requirement 23). The frontend container serves the chosen
 * branding folder under /branding/ (see docker-compose.yml, BRANDING). Its theme.json
 * is read once before the app renders; without it the built-in standard design stays.
 *
 * theme.json (all fields optional):
 * {
 *   "app_name": "Protokollierungsassistenz",
 *   "logo": { "src": "logo.png", "alt": "…", "height": 48 },
 *   "favicon": "favicon.png",
 *   "colors": { "primary", "primary_dark", "accent", "surface", "header", "header_text", "highlight" },
 *   "fonts": {
 *     "heading": { "family": "Roboto Slab", "files": [{ "src": "fonts/x.woff2", "weight": 700, "style": "normal" }] },
 *     "body":    { "family": "PT Sans", "files": [...] }
 *   },
 *   "footer": { "logos": [{ "src": "/logos/logo_bmftr_de.png", "alt": "…" }], "text": "…" }
 * }
 * Relative paths are relative to /branding/; paths starting with "/" are used as is.
 */

export interface ThemeImage {
  src: string;
  alt?: string;
  height?: number;
}

export interface ThemeFont {
  family: string;
  files?: { src: string; weight?: number | string; style?: string }[];
}

export interface Theme {
  app_name: string;
  logo?: ThemeImage | null;
  favicon?: string | null;
  colors?: Partial<Record<'primary' | 'primary_dark' | 'accent' | 'surface' | 'header' | 'header_text' | 'highlight', string>>;
  fonts?: { heading?: ThemeFont; body?: ThemeFont };
  footer?: { logos?: ThemeImage[]; text?: string } | null;
}

export const DEFAULT_THEME: Theme = {
  app_name: 'Protokollierungsassistenz',
  logo: null,
  favicon: '/logos/HPI_logo.svg',
  footer: {
    logos: [
      { src: '/logos/logo_bmftr_de.png', alt: 'BMFTR Logo' },
      { src: '/logos/logo_aisc_150dpi.png', alt: 'AISC Logo' },
    ],
    text: 'Entwickelt am KI-Servicezentrum Berlin-Brandenburg',
  },
};

const BASE = '/branding/';

export function resolveAsset(src: string): string {
  return src.startsWith('/') || /^https?:/.test(src) ? src : BASE + src.replace(/^\.\//, '');
}

const FALLBACK_SANS = 'ui-sans-serif, system-ui, sans-serif';
const FALLBACK_SERIF = 'ui-serif, Georgia, serif';
const COLOR_VARS: Record<string, string> = {
  primary: '--brand-primary',
  primary_dark: '--brand-primary-dark',
  accent: '--brand-accent',
  surface: '--brand-surface',
  header: '--brand-header',
  header_text: '--brand-header-text',
  highlight: '--brand-highlight',
};

/** Merge a loaded theme.json over the defaults (missing sections keep the default). */
export function mergeTheme(loaded: Partial<Theme> | null | undefined): Theme {
  if (!loaded) return DEFAULT_THEME;
  return {
    ...DEFAULT_THEME,
    ...loaded,
    footer: loaded.footer === undefined ? DEFAULT_THEME.footer : loaded.footer,
  };
}

/** CSS custom properties for a theme (pure, tested). */
export function themeVariables(theme: Theme): Record<string, string> {
  const vars: Record<string, string> = {};
  for (const [key, value] of Object.entries(theme.colors ?? {})) {
    const name = COLOR_VARS[key];
    if (name && value) vars[name] = value;
  }
  if (theme.colors?.primary && !theme.colors.primary_dark) {
    vars['--brand-primary-dark'] = `color-mix(in oklab, ${theme.colors.primary} 82%, black)`;
  }
  const body = theme.fonts?.body?.family;
  const heading = theme.fonts?.heading?.family;
  if (body) vars['--brand-font-body'] = `"${body}", ${FALLBACK_SANS}`;
  if (heading) vars['--brand-font-heading'] = `"${heading}", ${body ? `"${body}", ` : ''}${FALLBACK_SERIF}`;
  return vars;
}

/**
 * Fonts of the design as FontFace objects instead of an inserted <style> element, so the
 * Content-Security-Policy can forbid inline styles (IT-Sicherheitskonzept B3).
 */
export function loadFonts(theme: Theme, fonts: Pick<FontFaceSet, 'add'> | undefined = document.fonts): number {
  if (!fonts || typeof FontFace === 'undefined') return 0;
  let added = 0;
  for (const font of [theme.fonts?.heading, theme.fonts?.body]) {
    for (const file of font?.files ?? []) {
      const face = new FontFace(font!.family, `url("${resolveAsset(file.src)}") format("woff2")`, {
        weight: String(file.weight ?? 400),
        style: file.style ?? 'normal',
        display: 'swap',
      });
      fonts.add(face);
      added += 1;
    }
  }
  return added;
}

export function applyTheme(theme: Theme): void {
  const root = document.documentElement;
  for (const [name, value] of Object.entries(themeVariables(theme))) root.style.setProperty(name, value);
  loadFonts(theme);
  document.title = theme.app_name;
  if (theme.favicon) {
    let link = document.querySelector<HTMLLinkElement>('link[rel="icon"]');
    if (!link) {
      link = document.createElement('link');
      link.rel = 'icon';
      document.head.appendChild(link);
    }
    link.removeAttribute('type');
    link.href = resolveAsset(theme.favicon);
  }
}

/** Load /branding/theme.json (short timeout); any problem keeps the standard design. */
export async function loadTheme(): Promise<Theme> {
  try {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), 2500);
    const response = await fetch(`${BASE}theme.json`, { cache: 'no-cache', signal: controller.signal });
    window.clearTimeout(timer);
    if (!response.ok || !(response.headers.get('content-type') ?? '').includes('json')) return DEFAULT_THEME;
    return mergeTheme((await response.json()) as Partial<Theme>);
  } catch {
    return DEFAULT_THEME;
  }
}
