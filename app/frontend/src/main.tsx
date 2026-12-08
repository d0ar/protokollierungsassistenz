import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './index.css';
import App from './App';
import AuthGate from './components/AuthGate';
import { applyTheme, loadTheme } from './lib/theme';
import { ThemeContext } from './lib/ThemeContext';

const rootElement = document.getElementById('root');
if (!rootElement) {
  throw new Error('Root element not found');
}

// the corporate design is applied before the first render (no flash of the default look)
void loadTheme().then((theme) => {
  applyTheme(theme);
  createRoot(rootElement).render(
    <StrictMode>
      <ThemeContext.Provider value={theme}>
        <AuthGate>
          <App />
        </AuthGate>
      </ThemeContext.Provider>
    </StrictMode>,
  );
});
