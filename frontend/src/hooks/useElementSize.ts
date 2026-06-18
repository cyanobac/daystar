import { useEffect, useRef, useState } from 'react'

/**
 * Measure an element's height via ResizeObserver. Returns a ref to attach and the
 * latest measured height (0 until first measure). Used to drive the chart's
 * viewport-fill height: the element fills its flex parent, we read that height,
 * and feed it to the option builders. No feedback loop — the element's height is
 * set by flexbox, not by the chart content.
 */
export function useElementHeight<T extends HTMLElement = HTMLDivElement>(): {
  ref: React.RefObject<T | null>
  height: number
} {
  const ref = useRef<T>(null)
  const [height, setHeight] = useState(0)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    const observer = new ResizeObserver((entries) => {
      const h = entries[0]?.contentRect.height
      if (h != null) setHeight(h)
    })
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  return { ref, height }
}
