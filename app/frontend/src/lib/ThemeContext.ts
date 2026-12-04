import { createContext, useContext } from 'react';
import { DEFAULT_THEME, type Theme } from './theme';

export const ThemeContext = createContext<Theme>(DEFAULT_THEME);
export const useTheme = () => useContext(ThemeContext);
