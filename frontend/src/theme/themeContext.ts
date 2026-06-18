import { createContext, useContext } from 'react'
import type { Theme, ThemeMode } from './theme'

export interface ThemeContextValue {
  mode: ThemeMode
  theme: Theme
  toggle: () => void
}

export const ThemeContext = createContext<ThemeContextValue | null>(null)

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext)
  if (!ctx) throw new Error('useTheme must be used within a ThemeProvider')
  return ctx
}
