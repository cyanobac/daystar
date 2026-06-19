import { useState } from 'react'
import type { FoodEventDTO } from '../api/client'
import { useCreateFood, useDeleteFood, useFoodTypes, useRecentFoods } from '../api/queries'
import {
  copyIntoForm,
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
}

/**
 * The Foods quick-entry screen: a log-against-the-catalog form plus a paged
 * recent list. Submit keeps the date/time for fast multi-entry; Copy fills the
 * form from a row but resets date/time to now. Mutations invalidate the day
 * bundles so the timeline + chips refresh on return.
 */
export function FoodsEntry({ onClose }: FoodsEntryProps) {
  const { data: foodTypes = [] } = useFoodTypes()
  const [page, setPage] = useState(0)
  const { data: recent = [], isLoading: recentLoading } = useRecentFoods(page)
  const createFood = useCreateFood()
  const deleteFood = useDeleteFood()

  const [form, setForm] = useState<FoodFormState>(() => initialFormState())
  // Whether the user has manually changed the date/time away from the
  // auto-prefilled now. Drives whether Copy refreshes the timestamp to now or
  // preserves the chosen (e.g. past) time.
  const [dateTimeDirty, setDateTimeDirty] = useState(false)

  function patch(p: Partial<FoodFormState>) {
    setForm((f) => ({ ...f, ...p }))
  }

  function patchDateTime(p: Partial<Pick<FoodFormState, 'date' | 'time'>>) {
    setDateTimeDirty(true)
    setForm((f) => ({ ...f, ...p }))
  }

  function onSubmit(e: React.FormEvent) {
    e.preventDefault()
    createFood.mutate(
      {
        start_ts: toStartTs(form.date, form.time),
        food_id: form.foodId,
        qty: form.qty,
        details: form.details || null,
      },
      { onSuccess: () => setForm((f) => resetFormKeepingDateTime(f)) },
    )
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
    // dirty stays as-is: a preserved (dirty) time is still user-chosen; a
    // refreshed (pristine) time is a fresh now, i.e. still pristine.
  }

  function onDelete(food: FoodEventDTO) {
    if (typeof food.id !== 'number') return
    if (!window.confirm('Delete this food entry?')) return
    deleteFood.mutate(food.id)
  }

  // The page returned fewer than a full page → there's nothing after it.
  const hasMore = recent.length === PAGE_SIZE

  return (
    <div className="foods-entry">
      <header className="foods-entry-header">
        <button className="nav-btn" onClick={onClose} aria-label="Back to day view">
          ←
        </button>
        <h1>Foods Entry</h1>
      </header>

      <form className="foods-form" onSubmit={onSubmit}>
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
        <div className="foods-form-actions">
          <button type="submit" className="primary-btn" disabled={createFood.isPending}>
            Submit
          </button>
          <button type="button" className="nav-btn-wide" onClick={onClose}>
            Cancel
          </button>
        </div>
      </form>

      {createFood.isError && <p className="error">Failed to add food.</p>}

      <RecentFoodsList
        foods={recent}
        page={page}
        hasMore={hasMore}
        isLoading={recentLoading}
        onPage={(delta) => setPage((p) => Math.max(0, p + delta))}
        onCopy={onCopy}
        onDelete={onDelete}
      />
    </div>
  )
}
