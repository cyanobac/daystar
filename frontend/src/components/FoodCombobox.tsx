import { useEffect, useMemo, useRef, useState } from 'react'
import type { FoodTypeDTO } from '../api/client'
import { filterFoodTypes } from '../viewmodel/foods'

interface FoodComboboxProps {
  foodTypes: FoodTypeDTO[]
  value: number
  onChange: (foodId: number) => void
}

/** "Name (qualifiers) · type" label for a catalog row. */
function foodLabel(f: FoodTypeDTO): string {
  const q = f.qualifiers ? ` (${f.qualifiers})` : ''
  return `${f.name}${q} · ${f.type}`
}

/**
 * Searchable, theme-aware food picker built from scratch (no dep): a text input
 * over a filtered/sorted catalog list with keyboard up/down/enter/esc. The input
 * shows the selected food's label until focused, then becomes a filter box.
 */
export function FoodCombobox({ foodTypes, value, onChange }: FoodComboboxProps) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [rawHighlight, setHighlight] = useState(0)
  const rootRef = useRef<HTMLDivElement>(null)

  const selected = useMemo(() => foodTypes.find((f) => f.id === value), [foodTypes, value])
  const filtered = useMemo(() => filterFoodTypes(foodTypes, query), [foodTypes, query])

  // Clamp the highlight to the current filtered range at render time (no effect:
  // the list shrinks as the query narrows, and a stale index must not overflow).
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

  function commit(food: FoodTypeDTO) {
    onChange(food.id)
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
      const food = filtered[highlight]
      if (food) commit(food)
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
        placeholder={selected ? foodLabel(selected) : 'Search food…'}
        value={open ? query : selected ? foodLabel(selected) : ''}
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
          {filtered.map((food, i) => (
            <li
              key={food.id}
              role="option"
              aria-selected={food.id === value}
              className={
                'combobox-option' +
                (i === highlight ? ' highlight' : '') +
                (food.id === value ? ' selected' : '')
              }
              onMouseDown={(e) => {
                e.preventDefault()
                commit(food)
              }}
              onMouseEnter={() => setHighlight(i)}
            >
              {foodLabel(food)}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
