import { NOTE_TYPES, type NoteType } from '../viewmodel/notes'

interface NoteTypeSelectProps {
  value: NoteType
  onChange: (value: NoteType) => void
}

/**
 * The note period picker — a plain `<select>` over the fixed Day/Week/Month/Year
 * catalog. Notes have no searchable catalog like foods/work, so this is much
 * simpler than a combobox.
 */
export function NoteTypeSelect({ value, onChange }: NoteTypeSelectProps) {
  return (
    <select
      className="entry-select"
      value={value}
      onChange={(e) => onChange(e.target.value as NoteType)}
    >
      {NOTE_TYPES.map((t) => (
        <option key={t.value} value={t.value}>
          {t.label}
        </option>
      ))}
    </select>
  )
}
