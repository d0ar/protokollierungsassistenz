import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import tseslint from 'typescript-eslint'
import { defineConfig, globalIgnores } from 'eslint/config'

export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      js.configs.recommended,
      tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    languageOptions: {
      ecmaVersion: 2022,
      globals: globals.browser,
    },
    rules: {
      // TypeScript (noUnusedLocals/noUnusedParameters) already reports these
      '@typescript-eslint/no-unused-vars': 'off',
      // Resetting local UI state when a prop changes (selected TOP, session) is done in
      // effects on purpose; the rule would force key-based remounts everywhere.
      'react-hooks/set-state-in-effect': 'off',
    },
  },
])
