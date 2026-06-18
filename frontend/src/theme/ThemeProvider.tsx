import { useCallback, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { themeFor, type ThemeMode } from './theme'
import { ThemeContext, type ThemeContextValue } from './themeContext'

const STORAGE_KEY = 'daystar-theme'

/** Default dark; a saved manual choice (localStorage) wins. OS is ignored. */
function initialMode(): ThemeMode {
  if (typeof localStorage !== 'undefined') {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved === 'light' || saved === 'dark') return saved
  }
  return 'dark'
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [mode, setMode] = useState<ThemeMode>(initialMode)

  // Drive the CSS layer (data-theme attribute) and persist the choice.
  useEffect(() => {
    document.documentElement.dataset.theme = mode
    localStorage.setItem(STORAGE_KEY, mode)
  }, [mode])

  const toggle = useCallback(() => setMode((m) => (m === 'dark' ? 'light' : 'dark')), [])

  const value = useMemo<ThemeContextValue>(
    () => ({ mode, theme: themeFor(mode), toggle }),
    [mode, toggle],
  )

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}
