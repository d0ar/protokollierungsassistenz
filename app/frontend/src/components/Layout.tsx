import type { ReactNode } from 'react';

interface LayoutProps {
  children: ReactNode;
  onSettingsClick?: () => void;
  onHome?: () => void;
  /** full-width workspace without footer (assignment / protocol) */
  wide?: boolean;
  subtitle?: ReactNode;
}

export default function Layout({ children, onSettingsClick, onHome, wide, subtitle }: LayoutProps) {
  return (
    <div className={`flex flex-col bg-gray-50 ${wide ? 'h-screen' : 'min-h-screen'}`}>
      <header className="bg-white border-b border-gray-200 px-4 py-3 shrink-0">
        <div className={`${wide ? '' : 'max-w-6xl'} mx-auto flex items-center gap-4`}>
          <button onClick={onHome} className="text-lg font-semibold text-gray-800 hover:text-blue-700" title="Zur Sitzungsliste">
            Protokollierungsassistenz
          </button>
          <div className="flex-1 min-w-0">{subtitle}</div>
          {onSettingsClick && (
            <button
              onClick={onSettingsClick}
              className="px-3 py-1.5 text-sm text-gray-600 hover:text-gray-900 hover:bg-gray-100 rounded-lg"
              title="Prompts, Hervorhebungen, Sprecherprofile"
            >
              ⚙ Einstellungen
            </button>
          )}
        </div>
      </header>

      <main className={`flex-1 min-h-0 ${wide ? 'px-4 py-3 overflow-y-auto' : 'px-6 py-8'}`}>
        <div className={`${wide ? 'h-full' : 'max-w-6xl'} mx-auto`}>{children}</div>
      </main>

      {!wide && (
        <footer className="bg-white border-t border-gray-200 px-6 py-6">
          <div className="max-w-6xl mx-auto flex flex-col items-center gap-4">
            <div className="flex items-center gap-8">
              <img src="/logos/logo_bmftr_de.png" alt="BMFTR Logo" className="h-10 object-contain" />
              <img src="/logos/logo_aisc_150dpi.png" alt="AISC Logo" className="h-10 object-contain" />
            </div>
            <p className="text-sm text-gray-500">Entwickelt am KI-Servicezentrum Berlin-Brandenburg</p>
          </div>
        </footer>
      )}
    </div>
  );
}
