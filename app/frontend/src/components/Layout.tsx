import type { ReactNode } from 'react';
import { resolveAsset } from '../lib/theme';
import { useTheme } from '../lib/ThemeContext';
import UserMenu from './UserMenu';
import { SettingsIcon } from './Icons';

interface LayoutProps {
  children: ReactNode;
  onSettingsClick?: () => void;
  onHome?: () => void;
  /** full-width workspace without footer (assignment / protocol) */
  wide?: boolean;
  subtitle?: ReactNode;
  /** opens the Verwaltung (administrators) */
  onAdmin?: () => void;
}

export default function Layout({ children, onSettingsClick, onHome, wide, subtitle, onAdmin }: LayoutProps) {
  const theme = useTheme();
  return (
    <div className={`flex flex-col bg-surface ${wide ? 'h-screen' : 'min-h-screen'}`}>
      <header className="bg-header border-b border-gray-200 px-4 py-2 shrink-0">
        <div className={`${wide ? '' : 'max-w-6xl'} mx-auto flex items-center gap-4`}>
          <button onClick={onHome} className="flex items-center gap-3 text-header-text hover:opacity-80" title="Zur Sitzungsliste">
            {theme.logo && (
              <img
                src={resolveAsset(theme.logo.src)}
                alt={theme.logo.alt ?? ''}
                style={{ height: wide ? Math.min(theme.logo.height ?? 40, 40) : (theme.logo.height ?? 40) }}
                className="w-auto object-contain"
              />
            )}
            <span className={`font-heading font-semibold ${theme.logo ? 'text-base' : 'text-lg'}`}>{theme.app_name}</span>
          </button>
          <div className="flex-1 min-w-0">{subtitle}</div>
          {onSettingsClick && (
            <button
              onClick={onSettingsClick}
              className="px-3 py-1.5 text-sm text-gray-600 hover:text-gray-900 hover:bg-gray-100 rounded-lg"
              title="Protokolltypen, Hervorhebungen, Sprecherprofile"
            >
              <span className="inline-flex items-center gap-1.5">
                <SettingsIcon /> Einstellungen
              </span>
            </button>
          )}
          <UserMenu onAdmin={onAdmin} />
        </div>
      </header>

      <main className={`flex-1 min-h-0 ${wide ? 'px-4 py-3 overflow-y-auto' : 'px-6 py-8'}`}>
        <div className={`${wide ? 'h-full' : 'max-w-6xl'} mx-auto`}>{children}</div>
      </main>

      {!wide && theme.footer && (theme.footer.logos?.length || theme.footer.text) && (
        <footer className="bg-white border-t border-gray-200 px-6 py-6">
          <div className="max-w-6xl mx-auto flex flex-col items-center gap-4">
            {!!theme.footer.logos?.length && (
              <div className="flex items-center gap-8">
                {theme.footer.logos.map((logo) => (
                  <img
                    key={logo.src}
                    src={resolveAsset(logo.src)}
                    alt={logo.alt ?? ''}
                    style={{ height: logo.height ?? 40 }}
                    className="object-contain"
                  />
                ))}
              </div>
            )}
            {theme.footer.text && <p className="text-sm text-gray-500">{theme.footer.text}</p>}
          </div>
        </footer>
      )}
    </div>
  );
}
