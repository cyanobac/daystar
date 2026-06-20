# Work Sessions quick-entry UI — implementation plan

## Context
Like `foods` before it, the `work_sessions` table can currently only be
populated via the restore tooling or direct DB writes. This feature adds a
**"Work Entry"** screen to the frontend — a second user data-entry path that
**mirrors the Foods quick-entry feature** (`docs/plans/custom_data/foods_ui_plan.md`),
reusing the same create/list/edit/copy/delete flow and the `useMutation`
plumbing. The goal is parity of *pattern* with Foods so the eventual **notes**
entry can reuse it too.

Work differs from Foods in three ways that shape the design:
1. Work sessions are **duration events** (`start_ts` + nullable `end_ts`), not
   point events.
2. The nested catalog object is `work_type {id, name, description}` (vs food's
   `{id, name, type, qualifiers, score}`); **no qty, no score** (so no
   signed-TINYINT cast concern).
3. There is **no special-cased default** like Coffee=`food_types.id 1`. The
   catalog today is `daystar`(1) / `shopping`(2) / `driving`(3) / `codeome`(4),
   with `daystar` by far the most used.

**Scope:** log/edit `work_sessions` rows only. Creating new `work_types` is out
of scope (catalog managed via restore tooling). **Work is not rendered on the
day view today** (no timeline event, no summary chip) — this pass adds the entry
screen only; no chip/timeline bars (bundle invalidation is still wired for when
that lands).

## Decisions (settled with the user — don't re-litigate)
- **Time input:** Date + Start time + End time on one Date. `end < start` ⇒ end
  is the **next calendar day**. A **blank End** ⇒ `end_ts` NULL (open/ongoing
  session).
- **Visibility:** entry screen only — no Work chip, no timeline rendering this
  pass.
- **Default work type:** `daystar` (id 1, most-used); fall back to the first
  catalog entry if id 1 is absent (work_types.id is not pinned like Coffee).
- Catalog read-only (no inline work_type creation).
- Recent list: `start_ts DESC`, paged 50; rows **Edit · Delete · Copy** (Copy
  rightmost), editing row highlighted.
- Submit keeps Date/Start/End for fast multi-entry. Copy fills type/details and
  keeps a user-changed time (else refreshes to now). Edit loads the row keeping
  its own times, Submit→**Update** (disabled until a field changes), then returns
  to a fresh add-mode form.
- Add/edit/delete invalidate `['work-recent']` **and** `['bundle', …]` (mirror
  Foods) even though nothing visible changes yet.

## Backend (FastAPI)
New **`backend/daystar/api/routers/work.py`**, registered in `api/main.py`
(`app.include_router(work.router)` after `foods.router`):
- `GET /work-types` → `list[WorkTypeDTO]`, ordered `item`.
- `GET /work-sessions?limit=50&offset=0` → `list[WorkSessionDTO]`, `start_ts DESC`
  (client infers "no more" when a page returns `< limit`).
- `POST /work-sessions` (body `WorkCreateRequest`) → `WorkSessionDTO`, 201; bad
  `type_id` (FK) → 400.
- `PUT /work-sessions/{id}` → `WorkSessionDTO`, 200; 404 if absent, 400 on bad
  `type_id`.
- `DELETE /work-sessions/{id}` → 204; 404 if absent.

**Schemas** (`api/schemas.py`): add
- `WorkTypeDTO(StrictModel)`: `id, name, description` (mirror the bundle's nested
  `work_type` — `item`→`name`, `details`→`description`; see
  `bundler/normalize.py:normalize_work_session`).
- `WorkCreateRequest(StrictModel)`: `start_ts: datetime`, `end_ts: datetime | None
  = None`, `type_id: int`, `details: str | None = None`.
- Reuse existing `WorkSessionDTO` for list/create/update responses.

**DB helpers** — new **`backend/daystar/api/work_queries.py`** (session-first,
mirroring `foods_queries.py`), reusing the SELECT shape from
`bundler/queries.py:fetch_work_sessions_for_window` (the `work_sessions JOIN
work_types` columns: `ws.id, ws.start_ts, ws.end_ts, ws.details, ws.type_id,
wt.item AS work_type, wt.details AS work_type_description` — no signed cast):
- `fetch_work_types(session)`, `fetch_recent_work_sessions(session, limit,
  offset)`, `fetch_work_session_by_id(session, id)`,
  `insert_work_session(session, start_ts, end_ts, type_id, details)` (via
  `cursor.lastrowid`), `update_work_session(...)` → **returns the updated row or
  `None`** (UPDATE then read-back in one helper — mirror the `foods.update_food`
  one-shot), `delete_work_session(session, id)` → rowcount.
- Route maps `mariadb.IntegrityError` (bad `type_id`) → 400; route normalizes
  rows via `normalize.normalize_work_session`; a `_work_type_dto(row)` maps
  `{id,item,details}` → `WorkTypeDTO`.

**Type codegen:** regenerate `frontend/src/api/types.gen.ts` offline
(`python -m daystar.tools.dump_openapi` | `openapi-typescript`); CI drift check
enforces it.

## Frontend
- **`api/client.ts`:** re-export `WorkSessionDTO` / `WorkTypeDTO` /
  `WorkCreateRequest`; add `getWorkTypes()`, `getRecentWorkSessions(limit,
  offset)`, `createWorkSession(body)`, `updateWorkSession(id, body)`,
  `deleteWorkSession(id)` (the `getJson/postJson/putJson/deleteJson` primitives
  already exist).
- **`api/queries.ts`:** `queryKeys.workTypes` + `queryKeys.workRecent(limit,
  offset)`; `useWorkTypes()`, `useRecentWorkSessions(page)`; mutations
  `useCreateWorkSession()` / `useUpdateWorkSession()` / `useDeleteWorkSession()`
  with a `useInvalidateWork()` helper invalidating `['work-recent']` **and**
  `['bundle']`.
- **`App.tsx`:** add `showWorkEntry` state; render `<WorkEntry/>` when true
  (mirror the `showFoodsEntry` swap); add a **+ Work** button to `.chips-row`
  beside **+ Foods**.
- **New components** (`frontend/src/components/`):
  - `WorkEntry.tsx` — the screen; form state `{date, startTime, endTime, typeId,
    details}` + `dateRangeDirty` + `editingId` + `editBaseline` + `page`;
    submit/cancel/copy/edit/delete wiring (a 1:1 mirror of `FoodsEntry.tsx`).
  - `WorkTypeCombobox.tsx` — searchable combobox over work types (mirror
    `FoodCombobox.tsx`); option label `"name — description"`.
  - `RecentWorkSessionsList.tsx` — paged rows: date | `start–end` (open sessions
    show `start–…`) | work-type name | truncated details | **Edit · Delete ·
    Copy**; editing row highlighted (mirror `RecentFoodsList.tsx`).
- **Pure, tested helpers** (`frontend/src/viewmodel/work.ts`):
  - `WorkFormState`; `DEFAULT_WORK_TYPE_ID = 1`.
  - `initialWorkFormState(now)` (start=end=now, type=default).
  - **`toStartEndTs(date, startTime, endTime)` → `{start_ts, end_ts}`** — the core
    logic: `start_ts = ${date}T${startTime}:00`; if `endTime < startTime` the end
    rolls to **date+1 day**; a blank `endTime` ⇒ `end_ts = null`. (Pure date math;
    HH:MM strings compare lexicographically.)
  - `filterWorkTypes(list, query)` (sort by `name`, substring filter on
    `name`+`description`).
  - `resetWorkFormKeepingDateRange(prev)`, `copyIntoWorkForm(prev, copied,
    {keepDateRange, now})`, `editWorkFormFromSession(session, now)` (splits the
    row's `start`/`end` back into date+times; <24h sessions round-trip cleanly),
    `workFormsEqual(a, b)`.
  - Reuse the **generic** helpers `nowDateTime`, `truncateDetails`,
    `splitNaiveTs` by importing them from `viewmodel/foods.ts` (no duplication; a
    later `viewmodel/entryShared.ts` extraction is optional).
- **Styling** (`App.css`): generalize the four `.foods-*` structural wrappers to
  neutral names so both screens share them — `.foods-entry`→`.entry-screen`,
  `.foods-entry-header`→`.entry-header`, `.foods-form`→`.entry-form`,
  `.foods-form-actions`→`.entry-form-actions`, `.recent-foods`→`.recent-entries`,
  and `.foods-btn`→`.entry-btn` (a no-visual-change rename; update `FoodsEntry.tsx`
  + `App.tsx` to match). Reuse the already-neutral `.field` / `.combobox*` /
  `.recent-row|date|time|name|details|actions` / `.primary-btn` / `.link-btn`
  rules as-is for `WorkEntry`. Theme-aware via existing tokens.

## Tests
- **Backend** (`tests/api/test_work.py`, mirroring `test_foods.py`): stubbed
  `get_db` unit tests for GET/POST/PUT/DELETE/work-types response shapes, bad
  `type_id` → 400, and 404 paths; a `@pytest.mark.db` round-trip (create → list →
  update → delete) plus work-types listing, cleaning up its rows (seed a throwaway
  `work_types` row; delete child `work_sessions` before the type).
- **Frontend** (`viewmodel/work.test.ts`, vitest): the pure helpers — especially
  `toStartEndTs` (same-day, `end<start` next-day, blank-end → null), `filterWorkTypes`
  sort/substring, `initialWorkFormState`, `copyIntoWorkForm` keep-vs-refresh,
  `editWorkFormFromSession` round-trip, `workFormsEqual`.
- **Type drift:** regenerate `types.gen.ts`; `npm run lint`/`test`/`build`.

## Verification (end-to-end)
1. `daystar-api` + `npm run dev`. Day view → click **+ Work**.
2. Add a session (daystar, 14:30–15:15) → it appears in the recent list; Submit
   again (date/range retained) with a different type.
3. Add one crossing midnight (23:30–00:30) → end stored on the next day; verify in
   the recent list / DB. Add one with a blank End → `end_ts` NULL (open session).
4. **Copy** a row → form fills, time refreshes to now (unless you'd changed it);
   **Edit** a row → loads its times, Submit→**Update** writes and returns to
   add-mode; **Delete** → confirm → it disappears.
5. `ruff check . && pytest -q` and `MARIADB_DATABASE=daystar_test pytest -m db -q`;
   `npm run lint && npm run test && npm run build`; confirm no `types.gen.ts` drift.

## Critical files
- **New:** `backend/daystar/api/routers/work.py`,
  `backend/daystar/api/work_queries.py`,
  `frontend/src/components/{WorkEntry,WorkTypeCombobox,RecentWorkSessionsList}.tsx`,
  `frontend/src/viewmodel/work.ts` (+ `work.test.ts`),
  `backend/tests/api/test_work.py`, `docs/plans/custom_data/work_ui_plan.md`.
- **Edit:** `backend/daystar/api/main.py`, `backend/daystar/api/schemas.py`,
  `frontend/src/App.tsx`, `frontend/src/api/{client,queries}.ts`,
  `frontend/src/components/FoodsEntry.tsx` (CSS class rename only),
  `frontend/src/App.css`, `frontend/src/api/types.gen.ts` (regenerated), and
  `README.md` / `CLAUDE.md` (document the new screen + endpoints).
