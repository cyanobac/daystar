# Notes quick-entry UI — implementation plan

## Context
Like `foods` and `work_sessions` before it, the **notes** data
(`notes` + `note_content` tables) can currently only be populated via the
restore tooling or direct DB writes. This feature adds a **"Notes Entry"**
screen to the frontend — a third user data-entry path that **mirrors the Foods /
Work quick-entry pattern** (`docs/plans/custom_data/{foods,work}_ui_plan.md`),
reusing the same create/list/edit/copy/delete flow, the `useMutation` plumbing,
and the neutral `.entry-*` / `.recent-*` CSS. The goal is parity of *pattern* so
the three entry screens stay consistent.

Notes differ from foods/work in three structural ways that shape the design:
1. **No catalog to pick from.** `note_content` is **not** a shared catalog like
   `food_types`/`work_types` — it holds each note's own body text
   (`content VARCHAR(240)`, per-note). So the form has a **free-text textarea**,
   **not a combobox**. There is **no `GET /note-types` endpoint**.
2. **`note_type` is a fixed 4-value enum** — DB `TINYINT` (0=Day, 1=Week,
   2=Month, 3=Year). The API exposes it as the **string labels**
   `"day"/"week"/"month"/"year"`; the backend maps label↔code.
3. **Two-table write.** Creating a note inserts a `note_content` row, then a
   `notes` row referencing it (FK `notes.note_id → note_content.id`). Editing
   updates the content in place; deleting removes the note **and its owned
   content row**.

Notes are **point events** (only `notes.ts`, like foods — no duration / open
state, so no `/open` endpoint and no resume logic). Circadian day is **computed
from `ts`** (no `day` column on `notes`).

**Scope:** log/edit `notes` rows only. **Notes are not rendered on the day view
today** (already present in the bundle as `bundle.notes` + `summary.notes` count,
but no timeline event/chip) — this pass adds the entry screen only; bundle
invalidation is still wired for when timeline rendering lands.

## Decisions (settled with the user — don't re-litigate)
- **`note_type` in the API:** **string labels** `"day"/"week"/"month"/"year"`;
  the backend owns the label↔TINYINT mapping. `NoteDTO.note_type` stays `str`.
- **Content input:** a **multi-line `<textarea>`** with a 240-char limit + live
  counter (DB column is `VARCHAR(240)`).
- **Delete:** content is owned 1:1 by the note — **delete the `notes` row, then
  its orphaned `note_content` row**, in one transaction (no leftover orphans).
- **Edit:** updates `note_content.content` **in place** (keeps `note_id` stable)
  and `notes.ts` / `notes.note_type`.
- **Time input:** Date + Time on one point (reuse foods' `toStartTs`).
- **Default note type:** `day` (most granular/common).
- Recent list: `ts DESC`, paged 50; rows **Edit · Delete · Copy** (Copy
  rightmost), editing row highlighted.
- Submit keeps Date/Time for fast multi-entry; Copy fills type/content and keeps
  a user-changed time (else refreshes to now); Edit loads the row keeping its own
  time, Submit→**Update** (disabled until a field changes), then returns to a
  fresh add-mode form.
- Add/edit/delete invalidate `['notes-recent']` **and** `['bundle', …]` (mirror
  Foods/Work) even though nothing visible changes yet.

## Backend (FastAPI)
**Shared label↔code mapping** in `bundler/normalize.py` (single source of truth):
add `NOTE_TYPE_BY_CODE = {0:"day",1:"week",2:"month",3:"year"}` + inverse
`NOTE_TYPE_BY_LABEL`. Update `normalize_note` to emit `note_type` as the **label
string** via `NOTE_TYPE_BY_CODE` (today it passes the raw TINYINT through, which
`PermissiveModel` coerces to a digit string — this makes the bundle + the new
endpoints agree). **Update the golden bundle fixture** to the label.

New **`backend/daystar/api/routers/notes.py`**, registered in `api/main.py`
(`app.include_router(notes.router)` after `work.router`):
- `GET /notes?limit=50&offset=0` → `list[NoteDTO]`, `ts DESC` (client infers
  "no more" when a page returns `< limit`).
- `POST /notes` (body `NoteCreateRequest`) → `NoteDTO`, 201.
- `PUT /notes/{id}` → `NoteDTO`, 200; 404 if absent.
- `DELETE /notes/{id}` → 204; 404 if absent.
- (**No** `GET /note-types`; **no** `/notes/open`.) Invalid `note_type` /
  over-length `content` are rejected by pydantic validation (422) — no FK/400
  path since the content row is created by us.

**Schemas** (`api/schemas.py`):
- Reuse the existing **`NoteDTO`** (`id, timestamp, note_id, note_type: str,
  text`) for list/create/update responses.
- Add **`NoteCreateRequest(StrictModel)`**: `ts: datetime`,
  `note_type: Literal["day","week","month","year"]`,
  `content: str = Field(min_length=1, max_length=240)`. The `Literal` makes
  `types.gen.ts` emit a proper union type for the frontend.

**DB helpers** — new **`backend/daystar/api/notes_queries.py`** (session-first,
mirroring `work_queries.py`), reusing the SELECT shape from
`bundler/queries.py:fetch_notes_for_window` (the `notes JOIN note_content`
columns: `dn.id, dn.ts, dn.note_id, dn.note_type, n.content AS note`):
- `fetch_recent_notes(session, limit, offset)` (`ts DESC`),
  `fetch_note_by_id(session, id)`.
- `insert_note(session, ts, content, note_type_code)` → **two-step**: INSERT
  `note_content(content)` → `cursor.lastrowid`, INSERT
  `notes(ts, note_id, note_type)`; read back and return the joined row.
- `update_note(session, id, ts, content, note_type_code)` → look up the note's
  `note_id`; if absent return `None`; UPDATE `note_content.content`, UPDATE
  `notes.ts/note_type`; read back the joined row.
- `delete_note(session, id)` → look up `note_id`; DELETE the `notes` row, then
  DELETE the `note_content` row; return rowcount (atomic under the request
  session's transaction).
- Route maps `note_type` label↔code via `NOTE_TYPE_BY_LABEL`/`_BY_CODE`;
  normalizes rows via `normalize.normalize_note`.

**Type codegen:** regenerate `frontend/src/api/types.gen.ts` offline
(`python -m daystar.tools.dump_openapi | openapi-typescript`); CI drift check
enforces it.

## Frontend
- **`api/client.ts`:** re-export `NoteDTO` / `NoteCreateRequest`; add
  `getRecentNotes(limit, offset)`, `createNote(body)`, `updateNote(id, body)`,
  `deleteNote(id)` (the `getJson/postJson/putJson/deleteJson` primitives already
  exist). No `getNoteTypes` (the enum is static).
- **`api/queries.ts`:** `queryKeys.notesRecent(limit, offset)`;
  `useRecentNotes(page)` (`NOTES_PAGE_SIZE = 50`); mutations `useCreateNote()` /
  `useUpdateNote()` / `useDeleteNote()` with a `useInvalidateNotes()` helper
  invalidating `['notes-recent']` **and** `['bundle']`.
- **`App.tsx`:** add `showNotesEntry` state; render `<NotesEntry/>` when true
  (mirror the `showFoodsEntry`/`showWorkEntry` swap); add a **+ Note** button to
  `.chips-row` beside **+ Foods** / **+ Work**.
- **New components** (`frontend/src/components/`):
  - `NotesEntry.tsx` — the screen; form state `{date, time, noteType, content}` +
    `dateTimeDirty` + `editingId` + `editBaseline` + `page`; submit/cancel/copy/
    edit/delete wiring. Closest to `FoodsEntry.tsx` (point event, **no
    open-session resolution** like Work). Fields: Date | Time | Type (select) |
    Content (textarea + char counter).
  - `NoteTypeSelect.tsx` — a plain `<select>` over the 4 static `NOTE_TYPES`
    (Day/Week/Month/Year). Much simpler than the combobox; **no catalog fetch.**
  - `RecentNotesList.tsx` — paged rows: date | time | note-type label | truncated
    content | **Edit · Delete · Copy**; editing row highlighted (mirror
    `RecentWorkSessionsList.tsx` but single-time column).
- **Pure, tested helpers** (`frontend/src/viewmodel/notes.ts`):
  - `NoteFormState {date, time, noteType, content}`;
    `NOTE_TYPES = [{value:"day",label:"Day"}, …]`; `DEFAULT_NOTE_TYPE = "day"`.
  - `initialNoteFormState(now)` (time=now, type=default, content="").
  - `resetNoteFormKeepingDateTime(prev)`, `copyIntoNoteForm(prev, copied,
    {keepDateTime, now})`, `editNoteFormFromNote(note, now)` (split `ts` back to
    date+time), `noteFormsEqual(a, b)`.
  - Reuse the **generic** helpers `nowDateTime`, `toStartTs`, `splitNaiveTs`,
    `truncateDetails` by importing them from `viewmodel/foods.ts` (no
    duplication).
- **Styling** (`App.css`): reuse the neutral `.entry-*` / `.recent-*` / `.field`
  / `.primary-btn` / `.link-btn` rules as-is. Add a small **textarea + char-
  counter** style (e.g. `.entry-textarea` / `.entry-counter`) and a `<select>`
  rule if one isn't already present. Theme-aware via existing tokens.

## Tests
- **Backend** (`tests/api/test_notes.py`, mirroring `test_work.py`): stubbed
  `get_db` unit tests for GET/POST/PUT/DELETE response shapes, label↔code
  mapping, invalid `note_type` → 422, `content` > 240 → 422, and 404 paths; a
  `@pytest.mark.db` round-trip (create → list → update → delete) that asserts the
  `note_content` row is **created on insert and removed on delete** (no orphan),
  and that the bundle/endpoint `note_type` is the label string.
- **Backend** (`tests/.../normalize` + golden bundle): assert `normalize_note`
  emits the label; update the golden bundle fixture.
- **Frontend** (`viewmodel/notes.test.ts`, vitest): `initialNoteFormState`,
  `resetNoteFormKeepingDateTime`, `copyIntoNoteForm` keep-vs-refresh,
  `editNoteFormFromNote` round-trip, `noteFormsEqual`, and `NOTE_TYPES` /
  default.
- **Type drift:** regenerate `types.gen.ts`; `npm run lint`/`test`/`build`.

## Verification (end-to-end)
1. `daystar-api` + `npm run dev`. Day view → click **+ Note**.
2. Add a Day note ("slept poorly", 09:00) → it appears in the recent list; Submit
   again (date/time retained) with a Week note.
3. Verify in the DB that each create made **one** `note_content` row + **one**
   `notes` row, and the bundle/endpoint `note_type` reads `"day"`/`"week"`.
4. **Copy** a row → form fills, time refreshes to now (unless you'd changed it);
   **Edit** a row → loads its time/type/content, Submit→**Update** writes in place
   and returns to add-mode; **Delete** → confirm → it disappears and its
   `note_content` row is gone (no orphan).
5. Confirm the 240-char counter blocks over-length content (422 if forced).
6. `ruff check . && pytest -q` and
   `MARIADB_DATABASE=daystar_test pytest -m db -q`;
   `npm run lint && npm run test && npm run build`; confirm no `types.gen.ts`
   drift.

## Critical files
- **New:** `backend/daystar/api/routers/notes.py`,
  `backend/daystar/api/notes_queries.py`,
  `frontend/src/components/{NotesEntry,NoteTypeSelect,RecentNotesList}.tsx`,
  `frontend/src/viewmodel/notes.ts` (+ `notes.test.ts`),
  `backend/tests/api/test_notes.py`,
  `docs/plans/custom_data/notes_ui_plan.md` (this plan, committed).
- **Edit:** `backend/daystar/api/main.py`, `backend/daystar/api/schemas.py`
  (add `NoteCreateRequest`), `backend/daystar/bundler/normalize.py` (label
  mapping + `normalize_note`), the golden bundle fixture,
  `frontend/src/App.tsx`, `frontend/src/api/{client,queries}.ts`,
  `frontend/src/App.css`, `frontend/src/api/types.gen.ts` (regenerated), and
  `README.md` / `CLAUDE.md` (document the new screen + endpoints).
