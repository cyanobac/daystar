import type { FoodEventDTO } from '../api/client'
import { truncateDetails } from '../viewmodel/foods'

interface RecentFoodsListProps {
  foods: FoodEventDTO[]
  page: number
  hasMore: boolean
  isLoading: boolean
  onPage: (delta: number) => void
  onCopy: (food: FoodEventDTO) => void
  onDelete: (food: FoodEventDTO) => void
}

/** Split a naive-local ISO start ("2026-06-19T08:30:00") into date + HH:MM. */
function splitStart(start: string | null): { date: string; time: string } {
  if (!start) return { date: '—', time: '' }
  const [date, rest = ''] = start.split('T')
  return { date, time: rest.slice(0, 5) }
}

function foodName(food: FoodEventDTO['food']): string {
  return typeof food?.name === 'string' ? food.name : '—'
}

/**
 * The recent-foods list: newest first, paged 50 at a time (◀/▶). Each row shows
 * date / time / name / truncated details with Copy (load into the form) and
 * Delete (confirm first).
 */
export function RecentFoodsList({
  foods,
  page,
  hasMore,
  isLoading,
  onPage,
  onCopy,
  onDelete,
}: RecentFoodsListProps) {
  return (
    <section className="recent-foods">
      <div className="recent-header">
        <h2>Recent</h2>
        <div className="recent-paging">
          <button
            className="nav-btn"
            onClick={() => onPage(-1)}
            disabled={page === 0}
            aria-label="Newer foods"
          >
            ◀
          </button>
          <span className="recent-page-num">{page + 1}</span>
          <button
            className="nav-btn"
            onClick={() => onPage(1)}
            disabled={!hasMore}
            aria-label="Older foods"
          >
            ▶
          </button>
        </div>
      </div>
      {isLoading ? (
        <p className="recent-empty">Loading…</p>
      ) : foods.length === 0 ? (
        <p className="recent-empty">No foods logged.</p>
      ) : (
        <ul className="recent-list">
          {foods.map((food) => {
            const { date, time } = splitStart(food.start)
            return (
              <li key={food.id} className="recent-row">
                <span className="recent-date">{date}</span>
                <span className="recent-time">{time}</span>
                <span className="recent-name">{foodName(food.food)}</span>
                <span className="recent-details">{truncateDetails(food.details)}</span>
                <span className="recent-actions">
                  <button className="link-btn" onClick={() => onCopy(food)}>
                    Copy
                  </button>
                  <button className="link-btn danger" onClick={() => onDelete(food)}>
                    Delete
                  </button>
                </span>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
