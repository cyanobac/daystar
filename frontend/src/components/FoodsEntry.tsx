import { useState } from 'react'
import type { FoodEventDTO } from '../api/client'
import {
  useCreateFood,
  useDeleteFood,
  useFoodTypes,
  useRecentFoods,
  useUpdateFood,
} from '../api/queries'
import {
  copyIntoForm,
  editFormFromFood,
  editFormFromFoodEvent,
  formsEqual,
  initialFormState,
  resetFormKeepingDateTime,
  toStartTs,
  type FoodFormState,
} from '../viewmodel/foods'
import { FoodCombobox } from './FoodCombobox'
import { RecentFoodsList } from './RecentFoodsList'

const PAGE_SIZE = 50

interface FoodsEntryProps {
  onClose: () => void
  /** When opened from a day-view click, pre-load this food event for editing. */
  initialEdit?: FoodEventDTO | null
}

/**
 * The Foods quick-entry screen: a log-against-the-catalog form plus a paged
 * recent list. Submit keeps the date/time for fast multi-entry; Copy fills the
 * form from a row but resets date/time to now. Mutations invalidate the day
 * bundles so the timeline + chips refresh on return.
 */
export function FoodsEntry({ onClose, initialEdit }: FoodsEntryProps) {
  const { data: foodTypes = [] } = useFoodTypes()
  const [page, setPage] = useState(0)
  const { data: recent = [], isLoading: recentLoading } = useRecentFoods(page)
  const createFood = useCreateFood()
  const updateFood = useUpdateFood()
  const deleteFood = useDeleteFood()

  // When opened on a clicked food event, seed edit mode from it; else add-mode.
  const seedFood = initialEdit && typeof initialEdit.id === 'number' ? initialEdit : null
  const seedForm = seedFood ? editFormFromFoodEvent(seedFood) : null

  const [form, setForm] = useState<FoodFormState>(() => seedForm ?? initialFormState())
  // Whether the user has manually changed the date/time away from the
  // auto-prefilled now. Drives whether Copy refreshes the timestamp to now or
  // preserves the chosen (e.g. past) time. A seeded edit keeps the row's own time.
  const [dateTimeDirty, setDateTimeDirty] = useState(seedForm != null)
  // Edit mode: the id of the row being edited (null = add mode) plus the form
  // values it was loaded with, so Update stays disabled until something changes.
  const [editingId, setEditingId] = useState<number | null>(
    seedFood ? (seedFood.id as number) : null,
  )
  const [editBaseline, setEditBaseline] = useState<FoodFormState | null>(seedForm)

  function exitEditMode() {
    setEditingId(null)
    setEditBaseline(null)
  }

  function patch(p: Partial<FoodFormState>) {
    setForm((f) => ({ ...f, ...p }))
  }

  function patchDateTime(p: Partial<Pick<FoodFormState, 'date' | 'time'>>) {
    setDateTimeDirty(true)
    setForm((f) => ({ ...f, ...p }))
  }

  function onSubmit(e: React.FormEvent) {
    e.preventDefault()
    const body = {
      start_ts: toStartTs(form.date, form.time),
      food_id: form.foodId,
      qty: form.qty,
      details: form.details || null,
    }
    if (editingId == null) {
      // Add: keep the date/time for fast multi-entry at one timestamp.
      createFood.mutate(body, { onSuccess: () => setForm((f) => resetFormKeepingDateTime(f)) })
    } else {
      // Update: write the change, then return to a fresh add-mode form.
      updateFood.mutate(
        { id: editingId, body },
        {
          onSuccess: () => {
            setForm(initialFormState())
            setDateTimeDirty(false)
            exitEditMode()
          },
        },
      )
    }
  }

  function onCopy(food: FoodEventDTO) {
    const id = typeof food.food?.id === 'number' ? food.food.id : form.foodId
    setForm((f) =>
      copyIntoForm(
        f,
        {
          foodId: id,
          qty: typeof food.qty === 'number' ? food.qty : 1,
          details: food.details ?? '',
        },
        { keepDateTime: dateTimeDirty },
      ),
    )
    // Copy always produces an add-mode form (even if we were mid-edit). dirty
    // stays as-is: a preserved (dirty) time is still user-chosen; a refreshed
    // (pristine) time is a fresh now, i.e. still pristine.
    exitEditMode()
  }

  function onEdit(food: FoodEventDTO) {
    if (typeof food.id !== 'number') return
    const foodId = typeof food.food?.id === 'number' ? food.food.id : form.foodId
    const next = editFormFromFood({
      start: food.start,
      foodId,
      qty: typeof food.qty === 'number' ? food.qty : 1,
      details: food.details ?? '',
    })
    setForm(next)
    setEditBaseline(next)
    setEditingId(food.id)
    // The loaded timestamp is the row's own (not now), so treat it as a
    // user-chosen time for any subsequent Copy.
    setDateTimeDirty(true)
  }

  function onDelete(food: FoodEventDTO) {
    if (typeof food.id !== 'number') return
    if (!window.confirm('Delete this food entry?')) return
    deleteFood.mutate(food.id)
  }

  // The page returned fewer than a full page → there's nothing after it.
  const hasMore = recent.length === PAGE_SIZE

  const editing = editingId != null
  // Update is disabled until the form differs from the row it was loaded with.
  const noEditChanges = editing && editBaseline != null && formsEqual(form, editBaseline)
  const submitDisabled = editing
    ? noEditChanges || updateFood.isPending
    : createFood.isPending

  return (
    <div className="entry-screen">
      <header className="entry-header">
        <button className="nav-btn" onClick={onClose} aria-label="Back to day view">
          ←
        </button>
        <h1>Foods Entry</h1>
      </header>

      <form className="entry-form" onSubmit={onSubmit}>
        <div className="field">
          <label htmlFor="food-date">Date</label>
          <input
            id="food-date"
            type="date"
            value={form.date}
            onChange={(e) => patchDateTime({ date: e.target.value })}
          />
        </div>
        <div className="field">
          <label htmlFor="food-time">Time</label>
          <input
            id="food-time"
            type="time"
            value={form.time}
            onChange={(e) => patchDateTime({ time: e.target.value })}
          />
        </div>
        <div className="field field-grow">
          <label>Food</label>
          <FoodCombobox
            foodTypes={foodTypes}
            value={form.foodId}
            onChange={(foodId) => patch({ foodId })}
          />
        </div>
        <div className="field field-qty">
          <label htmlFor="food-qty">Qty</label>
          <input
            id="food-qty"
            type="number"
            min={1}
            value={form.qty}
            onChange={(e) => patch({ qty: Number(e.target.value) })}
          />
        </div>
        <div className="field field-grow">
          <label htmlFor="food-details">Details</label>
          <input
            id="food-details"
            type="text"
            value={form.details}
            onChange={(e) => patch({ details: e.target.value })}
          />
        </div>
        <div className="entry-form-actions">
          <button type="submit" className="primary-btn" disabled={submitDisabled}>
            {editing ? 'Update' : 'Submit'}
          </button>
          <button type="button" className="nav-btn-wide" onClick={onClose}>
            Cancel
          </button>
        </div>
      </form>

      {(createFood.isError || updateFood.isError) && (
        <p className="error">Failed to save food.</p>
      )}

      <RecentFoodsList
        foods={recent}
        page={page}
        hasMore={hasMore}
        isLoading={recentLoading}
        editingId={editingId}
        onPage={(delta) => setPage((p) => Math.max(0, p + delta))}
        onEdit={onEdit}
        onCopy={onCopy}
        onDelete={onDelete}
      />
    </div>
  )
}
