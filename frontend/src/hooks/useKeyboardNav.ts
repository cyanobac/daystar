import { useEffect } from 'react'

/**
 * Bind left/right arrow keys to prev/next day navigation. Ignores key events
 * originating from form controls so typing elsewhere isn't hijacked.
 */
export function useKeyboardNav(onPrev: () => void, onNext: () => void) {
  useEffect(() => {
    function handler(e: KeyboardEvent) {
      const target = e.target as HTMLElement | null
      if (target && /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName)) return
      if (e.key === 'ArrowLeft') {
        onPrev()
      } else if (e.key === 'ArrowRight') {
        onNext()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [onPrev, onNext])
}
