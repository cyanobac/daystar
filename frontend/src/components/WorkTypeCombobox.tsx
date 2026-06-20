import { useEffect, useMemo, useRef, useState } from 'react'
import type { WorkTypeDTO } from '../api/client'
import { filterWorkTypes } from '../viewmodel/work'

interface WorkTypeComboboxProps {
  workTypes: WorkTypeDTO[]
  value: number
  onChange: (typeId: number) => void
}

/** "name — description" label for a catalog row (description optional). */
function workLabel(w: WorkTypeDTO): string {
  return w.description ? `${w.name} — ${w.description}` : w.name
}

/**
 * Searchable, theme-aware work-type picker built from scratch (mirrors
 * FoodCombobox): a text input over a filtered/sorted catalog with keyboard
 * up/down/enter/esc. Shows the selected type's label until focused, then becomes
 * a filter box.
 */
export function WorkTypeCombobox({ workTypes, value, onChange }: WorkTypeComboboxProps) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [rawHighlight, setHighlight] = useState(0)
  const rootRef = useRef<HTMLDivElement>(null)

  const selected = useMemo(() => workTypes.find((w) => w.id === value), [workTypes, value])
  const filtered = useMemo(() => filterWorkTypes(workTypes, query), [workTypes, query])

  // Clamp the highlight to the current filtered range at render time (the list
  // shrinks as the query narrows; a stale index must not overflow).
  const highlight = Math.min(rawHighlight, Math.max(0, filtered.length - 1))

  // Close the dropdown on an outside click.
  useEffect(() => {
    if (!open) return
    function onDocClick(e: MouseEvent) {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onDocClick)
    return () => document.removeEventListener('mousedown', onDocClick)
  }, [open])

  function commit(workType: WorkTypeDTO) {
    onChange(workType.id)
    setOpen(false)
    setQuery('')
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (!open && (e.key === 'ArrowDown' || e.key === 'Enter')) {
      setOpen(true)
      return
    }
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setHighlight((h) => Math.min(h + 1, filtered.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setHighlight((h) => Math.max(h - 1, 0))
    } else if (e.key === 'Enter') {
      e.preventDefault()
      const workType = filtered[highlight]
      if (workType) commit(workType)
    } else if (e.key === 'Escape') {
      setOpen(false)
      setQuery('')
    }
  }

  return (
    <div className="combobox" ref={rootRef}>
      <input
        className="combobox-input"
        type="text"
        role="combobox"
        aria-expanded={open}
        placeholder={selected ? workLabel(selected) : 'Search work type…'}
        value={open ? query : selected ? workLabel(selected) : ''}
        onChange={(e) => {
          setQuery(e.target.value)
          setOpen(true)
          setHighlight(0)
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={onKeyDown}
      />
      {open && (
        <ul className="combobox-list" role="listbox">
          {filtered.length === 0 && <li className="combobox-empty">No matches</li>}
          {filtered.map((workType, i) => (
            <li
              key={workType.id}
              role="option"
              aria-selected={workType.id === value}
              className={
                'combobox-option' +
                (i === highlight ? ' highlight' : '') +
                (workType.id === value ? ' selected' : '')
              }
              onMouseDown={(e) => {
                e.preventDefault()
                commit(workType)
              }}
              onMouseEnter={() => setHighlight(i)}
            >
              {workLabel(workType)}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
