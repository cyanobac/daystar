# Foods quick-entry UI — implementation plan

## Context
Daystar can only get `foods` (meal-log) rows in via the restore tooling or direct
DB writes. This feature adds the first **user data-entry** path in the frontend: a
"Foods Entry" screen to quickly log food consumption against the existing
`food_types` catalog, reachable from a button in the main header. It establishes
the create/list/delete pattern (API mutations + TanStack `useMutation`) that the
other custom sources (work, notes) will reuse later.

**Scope:** log `foods` rows only. Creating new `food_types` is out of scope (the
catalog is managed via the restore tooling for now). The food picker is a
searchable combobox.

## UX
- **Foods button:** left-justified on the chips row, sized to match the "aligned"
  indicator height. Opens a full-screen Foods Entry view (App-level conditional
  render, mirroring the existing zoom-mode swap); Cancel/Back returns to the day
  view.
- **Entry form:** Date + Time (native inputs, prefilled to *now*, editable);
  **Food** searchable combobox (default Coffee, all food_types sorted by
  `food_type` then `food_name`, filter-as-you-type); **Qty** number (default 2);
  **Details** text (default empty); **Submit** / **Cancel**.
  - Submit POSTs the row, then resets Food→Coffee, Qty→2, Details→"" **but keeps
    the Date/Time** (fast multi-entry at one timestamp — e.g. coffee + breakfast).
  - Cancel returns to the day view.
- **Recent list:** most recent 50 foods (by `start_ts` desc) with ◀/▶ paging
  (step by 50). Each row shows date, time, `food_name`, first 40 chars of details,
  plus **Copy** and **Delete**. Copy loads that row's food/qty/details into the
  form but **resets Date/Time to now**. Delete confirms first, then removes.

## Backend (FastAPI)
New `backend/daystar/api/routers/foods.py`, registered in `api/main.py`:
- `GET /food-types` → `list[FoodTypeDTO]`, ordered `food_type, food_name`.
- `GET /foods?limit=50&offset=0` → `list[FoodEventDTO]`, ordered `start_ts DESC`
  (the recent list; client infers "no more" when a page returns `< limit`).
- `POST /foods` (body `FoodCreateRequest`) → `FoodEventDTO`, `status_code=201`.
- `DELETE /foods/{id}` → `204 No Content` (404 if the id doesn't exist).

**Schemas** (`api/schemas.py`): add
- `FoodTypeDTO(StrictModel)`: `id, name, type, qualifiers, score` (mirror the
  bundle's nested food shape — `food_name`→`name`, `food_type`→`type`).
- `FoodCreateRequest(StrictModel)`: `start_ts: datetime, food_id: int, qty: int,
  details: str | None = None`.
- Reuse existing `FoodEventDTO` for list/create responses.

**DB helpers** — new `backend/daystar/api/foods_queries.py` (session-first
functions, like `bundler/queries.py`), reusing the existing food SELECT shape
(the `foods JOIN food_types` + `CAST(f.score AS SIGNED)` from
`bundler/queries.py:fetch_food_events_for_window`):
- `fetch_food_types(session)`, `fetch_recent_foods(session, limit, offset)`,
  `fetch_food_by_id(session, id)`, `insert_food(session, ...)` (via
  `cursor.lastrowid`), `delete_food(session, id)`.
- Writes go through the injected `DbSession` inside `get_db()`; use
  `session.execute(...)` / cursor `lastrowid`. Validate `food_id` — a bad FK
  raises a mariadb IntegrityError → map to HTTP 400 (try/except in the route or a
  small exception handler).

**Type codegen:** after the endpoints land, regenerate
`frontend/src/api/types.gen.ts` via `python -m daystar.tools.dump_openapi` +
`openapi-typescript` (CI drift check enforces it).

## Frontend
- **`api/client.ts`:** add `postJson`/`deleteJson` helpers (only `getJson` exists)
  and `getFoodTypes()`, `getRecentFoods(limit, offset)`, `createFood(body)`,
  `deleteFood(id)`; re-export `FoodTypeDTO` / `FoodCreateRequest` from
  `types.gen.ts`.
- **`api/queries.ts`:** add `queryKeys.foodTypes` and `queryKeys.foodsRecent(limit,
  offset)`; `useFoodTypes()`, `useRecentFoods(page)`; and **mutations**
  `useCreateFood()` / `useDeleteFood()` (first `useMutation` usage). On success
  invalidate `foodsRecent` **and** the `['bundle', ...]` keys so the day
  timeline + chips reflect the change.
- **`App.tsx`:** add `showFoodsEntry` state; when true render `<FoodsEntry/>` in
  place of the day view (mirror the zoom swap); pass an `onOpenFoods` callback to
  the chips row.
- **Header/chips row:** wrap the existing `<SummaryChips/>` in a flex `.chips-row`
  with a left-justified `.foods-btn` (styled like `.offset-value`: 6px padding,
  13px, theme vars) — keeps chips behavior unchanged.
- **New components** (`frontend/src/components/`):
  - `FoodsEntry.tsx` — the screen; owns form state (date, time, food_id, qty,
    details) + recent-list page; submit/cancel/copy/delete wiring.
  - `FoodCombobox.tsx` — searchable, theme-aware combobox built from scratch
    (input + filtered/grouped list, keyboard up/down/enter/esc); no new dep.
  - `RecentFoodsList.tsx` — paged list rows (date/time/name/40-char details) with
    Copy + Delete (confirm via a small inline confirm or `window.confirm`).
- **Pure, testable helpers** (`frontend/src/viewmodel/` or a `foods/` util):
  `nowDateTime()` (now → {date, time} strings), `filterFoodTypes(list, query)`
  (sort `food_type,food_name` + substring filter), `truncateDetails(s, 40)`,
  `resetFormKeepingDateTime(...)`.
- **Styling:** add form/input/combobox/list rules to `index.css` using the
  existing `--panel/--border/--text` tokens; reuse `.nav-btn`/`.offset-btn` button
  idioms. Theme-aware (light/dark) per the existing convention.

## Tests
- **Backend** (`tests/api/test_foods.py`): unit tests with stubbed `get_db` for
  GET/POST/DELETE/food-types response shapes + bad-`food_id` → 400; a
  `@pytest.mark.db` round-trip (create → list → delete) plus food-types listing,
  cleaning up its rows.
- **Frontend** (vitest): the pure helpers — combobox filter/sort, `nowDateTime`,
  `truncateDetails`, form-reset logic. Keep DOM-heavy combobox/list interaction
  light.
- **Type drift:** regenerate `types.gen.ts`; `npm run lint`/`test`/`build`.

## Verification (end-to-end)
1. `daystar-api` + `npm run dev`. Open the day view → click **Foods**.
2. Add Coffee at *now* → it appears in the recent list; Submit again at the same
   time (date/time retained) with a different food.
3. Back to the day view → the new foods show on the timeline + the meals/coffee
   chips updated (bundle invalidation).
4. **Copy** a recent row → form fills, date/time reset to now; **Delete** a row →
   confirm → it disappears.
5. `ruff check . && pytest -q` and `MARIADB_DATABASE=daystar_test pytest -m db -q`;
   `npm run lint && npm run test && npm run build`; confirm no `types.gen.ts` drift.

## Critical files
- New: `backend/daystar/api/routers/foods.py`, `backend/daystar/api/foods_queries.py`,
  `frontend/src/components/{FoodsEntry,FoodCombobox,RecentFoodsList}.tsx`,
  `backend/tests/api/test_foods.py`, frontend vitest file(s).
- Edit: `backend/daystar/api/main.py`, `backend/daystar/api/schemas.py`,
  `frontend/src/App.tsx`, `frontend/src/api/{client,queries}.ts`,
  `frontend/src/index.css`, `frontend/src/api/types.gen.ts` (regenerated),
  and `README.md`/`CLAUDE.md` (document the new screen + endpoints).
