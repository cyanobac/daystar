import { useEffect, useRef, useState, type ReactNode } from 'react'

export interface MenuItem {
  key: string
  label: ReactNode
  /** Marks the current selection (shows a check); for radio-style menus. */
  active?: boolean
  onSelect: () => void
}

interface MenuButtonProps {
  /** Static button label (kept regardless of selection, e.g. "View Mode"). */
  label: ReactNode
  items: MenuItem[]
  ariaLabel?: string
  /** Extra class on the wrapper (e.g. for layout/spacing). */
  className?: string
}

/**
 * A header button that opens a small popup menu below it. Click toggles it;
 * choosing an item runs its action and closes; click-away or Esc also close. The
 * button keeps a static label (so it can read "View Mode" / "Custom" rather than
 * the current value). Used for the view-mode and custom-entry headers.
 */
export function MenuButton({ label, items, ariaLabel, className }: MenuButtonProps) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  return (
    <div className={className ? `menu ${className}` : 'menu'} ref={ref}>
      <button
        type="button"
        className="hbtn menu-btn"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={ariaLabel}
        onClick={() => setOpen((o) => !o)}
      >
        {label}
        <span className="menu-caret" aria-hidden="true">
          ▾
        </span>
      </button>
      {open && (
        <ul className="menu-list" role="menu">
          {items.map((it) => (
            <li key={it.key} role="none">
              <button
                type="button"
                role="menuitem"
                className={it.active ? 'menu-item active' : 'menu-item'}
                onClick={() => {
                  it.onSelect()
                  setOpen(false)
                }}
              >
                <span className="menu-check" aria-hidden="true">
                  {it.active ? '✓' : ''}
                </span>
                {it.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
