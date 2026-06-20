# Plan: Show Work, Foods, and Notes on the Day View

## Context

The Day View chart already renders sleep, meditation, and workout events on the
events lane, plus HR/HRV/hypnogram/stress lanes. Three newer user-entered data
sources — **Work** sessions, **Foods/Coffee**, and **Notes** — are now captured
by the entry screens, imported, and **already present in every day bundle**
(`bundle.work`, `bundle.meals`, `bundle.coffee`, `bundle.notes`, with matching
`summary.work/meals/coffee/notes`). They just aren't surfaced on the timeline yet.

This change makes them visible:
- **Work** → a bar on the events lane, drawn *underneath* all other bars (work
  often brackets naps/meditation/food), with a hover detail popover.
- **Foods / Coffee** → point markers on the events lane: a glyph `F` for food, `C`
  for coffee. Foods/coffee within **15 minutes** of each other merge into one
  marker showing the glyphs side-by-side (e.g. `CF`), with a single combined
  popover listing every item in the group.
- **Notes** → a header **chip** (count); hovering it shows a popover with the
  note text(s), combining all of the day's notes.
- Plus legend chips for Work / Foods / Coffee so their colors are explained.

**No backend changes** — the bundle and summary already carry all of this. This is
purely `frontend/src/`.

### Decisions (confirmed with the user)
- Food/Coffee merge window: **15 minutes**.
- New event kinds are **hover-only** (no click-to-zoom). Work bars, food/coffee
  markers do not zoom; clicking them is inert.
- Chips row gains **Work, Foods, Coffee, and Notes** chips (Notes has the hover
  popover).
- Unique colors (I picked these; tweak freely in `theme.ts`):
  - Work `#607d8b` (slate), Food `#9b59b6` (amethyst), Coffee `#795548` (brown),
    Notes chip `#16a085` (teal). Dark mode reuses the light values (current
    convention).

## Key existing code being reused
- `frontend/src/viewmodel/events.ts` — `EventKind`, `KIND_STYLE`, `makeEvent`,
  `buildTimelineEvents`, the `z`-sort precedence model (lower `z` drawn first).
- `frontend/src/viewmodel/eventDetails.ts` — `EventDetail`/`DetailRow`, the
  `pushDur/pushNum/pushText/timeRow/clock/spanSeconds` row helpers; pattern of one
  `*Detail(dto)` builder per kind.
- `frontend/src/chart/buildDayOption.ts` — `renderEventBar` custom-series renderer,
  the per-item `Events` tooltip (`eventTooltipHtml`), the `stressSeries` pattern
  for a second `z`-ordered custom series in the same lane.
- `frontend/src/chart/DayTimeline.tsx` — `buildTimelineEvents` memo + the `click`
  handler that maps `dataIndex` back to the events array.
- `frontend/src/components/SummaryChips.tsx` — `Chip`, `tint()`, `countWithTime`.
- `frontend/src/theme/theme.ts` — `theme.event` color map (single color source).

## Changes

### 1. `viewmodel/events.ts` — kinds, work bars, food/coffee markers
- Extend `EventKind` to `'sleep' | 'meditation' | 'run' | 'walk' | 'work' | 'food' | 'coffee'`.
- Add to `KIND_STYLE`: `work: { label: 'Work', z: 0 }` (lowest → drawn first /
  underneath), `food: { label: 'Food', glyph: 'F', z: 5 }`,
  `coffee: { label: 'Coffee', glyph: 'C', z: 5 }`.
- Export `isZoomableKind(kind): boolean` (`sleep|meditation|run|walk` only) — used
  by the click guard so the new kinds stay hover-only.
- In `buildTimelineEvents`, add a **work** loop over `bundle.work` using a variant
  of `makeEvent` that tolerates a **null `end`** (open session): substitute
  `end = windowMin` (draw to the window's right edge) and mark the detail as
  ongoing. Build detail with the new `workDetail` (below). Work bars keep flowing
  through the existing `events.sort((a,b)=>a.z-b.z)`.
- Add a **point-marker** model + builder (kept separate from bars):
  ```ts
  export interface PointMarker {
    atMin: number          // clamped circadian minutes (x position)
    atTs: string
    members: { kind: 'food' | 'coffee'; glyph: string; clock: string }[]
    detail: EventDetail    // combined popover
  }
  export function buildFoodMarkers(bundle, anchor, windowMin): PointMarker[]
  ```
  - Combine `bundle.meals` (kind `food`) + `bundle.coffee` (kind `coffee`) — the
    bundler already split coffee out, so no client-side coffee detection is
    needed. Use each event's `start` for position.
  - Convert each to circadian minutes (`toCircadianMinutes`), drop those outside
    `[0, windowMin]`, sort by time, then **greedily group** consecutive events
    whose time is within **15 min** of the group's first member.
  - Each group → one `PointMarker` at the group's earliest time, `members` in time
    order (glyph from `KIND_STYLE`), and `detail = foodGroupDetail(members,rawEvents)`.

### 2. `viewmodel/eventDetails.ts` — new detail builders
- `workDetail(w: WorkSessionDTO)`: title = `work_type.name` (titleCased) or
  `'Work'`; rows: `timeRow(start,end)` (show `…` for open end), `pushDur` Duration
  via `spanSeconds`, `pushText` Details. (Add `WorkSessionDTO` to the local DTO
  type aliases.)
- `foodGroupDetail(events)`: title `'Coffee'` / `'Food'` / `'Food & Coffee'`
  depending on member kinds; one row per item — label = clock time, value =
  `name` (+ ` ×qty` when `qty`) (+ ` — details` when present). Reads `food.name`
  off the permissive `food` object. Combines every item in the group.

### 3. `theme/theme.ts` — colors
- Add `work`, `food`, `coffee` entries to `lightTheme.event` (slate/amethyst/brown
  above). `darkTheme.event = lightTheme.event` already, so dark inherits.
- Add a top-level `note: string` accent to the `Theme` interface + both themes
  (teal `#16a085`) for the Notes chip.

### 4. `chart/buildDayOption.ts` — render work bars + markers
- Work bars need no renderer change — they're just more `Events` bars (their lower
  `z` means they're earliest in the pre-sorted array → drawn first → underneath).
- Add a **`markers: PointMarker[]`** parameter and a **second custom series**
  ("Markers", same `xAxisIndex/yAxisIndex` = events lane), mirroring the
  `stressSeries` pattern but drawn **on top** (`z` above the bars). Its
  `renderItem` reads the full marker from the `markers` closure via
  `params.dataIndex` (like the existing tooltip does), and draws each member glyph
  as a small rounded-rect chip in `theme.event[member.kind]` with the glyph in
  `c.glyphText`, chips laid side-by-side and centered on the marker's x (so `C`
  and `F` sit next to each other, each in its own color). `value: [atMin, atMin]`
  supplies the coordinate.
- Markers get a per-item tooltip reusing `eventTooltipHtml(marker.detail)`.
- The existing axis tooltip's `for (const e of events)` overlap lines can stay as
  is (work bars will list there too, which is fine).

### 5. `chart/DayTimeline.tsx` — wire markers + guard zoom
- Add a `markers` memo: `buildFoodMarkers(bundle, viewWindow.anchor, viewWindow.minutes)`.
- Pass `markers` to `buildDayOption`.
- In the `click` handler, only zoom for zoomable kinds:
  `const e = events[dataIndex]; if (e && isZoomableKind(e.kind)) onSelect(e)`.
  Ignore clicks on the `Markers` series entirely.

### 6. `chart/zoomLayout.ts` — keep the switch exhaustive
- Add `case 'work': case 'food': case 'coffee': return []` to `lanesForKind`
  (never reached because of the click guard, but required for the typed switch to
  compile after `EventKind` grows). Short comment noting they're hover-only.

### 7. `components/SummaryChips.tsx` — Work/Foods/Coffee chips + Notes popover
- Add `Work` chip → `countWithTime(summary.work.count, summary.work.total_minutes)`,
  accent `theme.event.work`.
- Add `Foods` chip → `summary.meals.count`, accent `theme.event.food`; `Coffee`
  chip → `summary.coffee.count`, accent `theme.event.coffee`.
- Accept a new prop `notes: NoteDTO[]`. Add a **Notes** chip (accent `theme.note`):
  value = `summary.notes.count`; when there are notes, render a hover popover
  (`.chip-popover`) listing each note as `[Type] text` (combining all). Use a
  `.chip--has-popover` wrapper shown on `:hover`/`:focus-within` via CSS.

### 8. `App.tsx` + `index.css`
- Pass `notes={bundle?.notes ?? []}` (or `data?.notes`) into `<SummaryChips>`.
- Add `.chip-popover` styling to `index.css` (positioned popover reusing the
  tooltip look — `--chip-bg`/border/shadow, `data-theme`-aware), so the Notes chip
  popover matches the chart tooltip feel.

### 9. Tests (`frontend/src/viewmodel/*.test.ts`)
- `events.test.ts`: work bars built from `bundle.work` (incl. open-session end
  clamped to `windowMin`); `buildFoodMarkers` groups items within 15 min and keeps
  separate markers beyond it; glyph/member ordering; out-of-window dropped;
  `isZoomableKind` excludes work/food/coffee.
- `eventDetails.test.ts`: `workDetail` (open vs closed), `foodGroupDetail` title +
  combined rows (coffee-only / food-only / mixed).

### 10. Docs (end of session)
- Update `docs/frontend.md` and the `CLAUDE.md` Frontend section: events lane now
  also shows Work (lowest-precedence bar) and Food/Coffee point markers (15-min
  grouped, `F`/`C` glyphs, combined popover, hover-only); chips row gains
  Work/Foods/Coffee/Notes (Notes chip has a hover popover).

## Verification
- From `frontend/`: `npm run lint`, `npm run test` (new + existing vitest pass),
  `npm run build` (tsc exhaustiveness check catches any missed `EventKind` case).
- `npm run gen:types` **not** needed (no API/schema change).
- Manual eyeball: start backend (`python -m daystar.api` from `backend/`, venv) +
  `npm run dev`, open a day known to have work/food/coffee/notes (e.g. navigate
  with the date picker). Confirm:
  - Work bar sits under naps/meditation/food bars; hover shows its detail.
  - `F`/`C` glyphs appear at the right times; a coffee+food logged together shows
    a single `CF` marker whose hover popover lists both.
  - Notes chip shows the count and its hover popover shows the note text; Work/
    Foods/Coffee chips carry their colors as a legend.
  - Light + dark mode both legible; new colors are distinct from existing bars.

---

# Plan: Custom-data Day View refinements

## Context

The first pass (merged in #20) put Work, Foods/Coffee, and Notes on the Day View:
Work as a low-precedence bar, Foods/Coffee as merged `F`/`C` point markers in the
events lane, and Notes as a header chip with a hover popover. This refinement pass
polishes layout/readability and makes the new elements **editable** by clicking
straight into the relevant entry screen.

Four refinements:

1. **Dedicated marker sub-strip.** Move the food/coffee glyph chips out of the
   bar's vertical center into a **thin strip at the top of the events lane**, above
   the bars (so they no longer overlap the Work/other bars). Keep the horizontal
   side-by-side staggering for items merged into one group.
2. **Food score in the popover.** Surface each food's `food.score` in its
   mouse-over detail row.
3. **Wrap long detail tooltips.** The food (and work) detail tooltip grows too wide
   on long text. Constrain it to ~40ch so long text wraps and the block grows
   taller instead of wider; apply the **same width to Work**.
4. **Click-to-edit.** Clicking a **Work bar**, a **Food/Coffee glyph**, or a
   **Notes chip** opens the matching entry screen **pre-populated** with that
   record for editing (reusing each screen's existing edit-mode plumbing).

This stays **frontend-only** — all data already exists in the bundle, and the
entry screens already support editing an existing row.

## Key existing code reused
- `viewmodel/events.ts` — `buildFoodMarkers`, `KIND_STYLE`, `isZoomableKind`,
  `makeWorkEvent`, `TimelineEvent`.
- `viewmodel/eventDetails.ts` — `foodGroupDetail`, the `DetailRow` helpers.
- `chart/buildDayOption.ts` — `renderEventBar`, `renderMarker`, the `Events` /
  `Markers` custom series + their item tooltips; `eventTooltipHtml`.
- `chart/DayTimeline.tsx` — the `click` handler that maps `dataIndex` back to the
  events/markers arrays.
- Entry screens + their edit helpers: `FoodsEntry`/`editFormFromFood`,
  `WorkEntry`/`workEntryInit`+`editWorkFormFromSession`, `NotesEntry`/
  `editNoteFormFromNote`. Each screen's `onEdit(dto)` already loads a row into the
  form; we just seed that state on mount from a click target.
- `App.tsx` — the `showFoodsEntry`/`showWorkEntry`/`showNotesEntry` full-screen
  swaps.

## Changes

### Refinement 1 + 4 (markers): `viewmodel/events.ts`
`buildFoodMarkers` currently returns one `PointMarker` per **group** holding
`members[]`. Refactor it to return **one item per food/coffee event** so each glyph
is independently clickable, while still grouping for layout + a shared popover:
```ts
export interface FoodMarker {
  atMin: number          // group anchor x (shared by the group)
  slot: number           // 0-based position within the group (stagger)
  slots: number          // group size (for centering)
  kind: 'food' | 'coffee'
  glyph: string
  event: FoodEventDTO    // for click-to-edit
  detail: EventDetail    // the group's combined popover (shared)
}
```
Grouping logic is unchanged (sort by circadian minute, greedily merge within
`MARKER_MERGE_MIN`=15), but each group emits N `FoodMarker`s sharing `atMin`,
`slots`, and `detail`, with incrementing `slot`. Also attach the raw
`WorkSessionDTO` to work `TimelineEvent`s (`source?: WorkSessionDTO`) so a work-bar
click can open its editor.

### Refinement 1 (sub-strip): `chart/buildDayOption.ts`
- Grow the events lane a little (`LAYOUT.events.height` 38 → 52) for a top marker
  strip; `CHART_HEIGHT` derives from it.
- In `renderEventBar`, position bars in the **lower** part of the lane (below a
  `MARKER_STRIP_H` band) instead of the exact vertical center.
- Rewrite `renderMarker` for the new flat item: draw one chip per item at
  `x = (cx - slots*chipW/2) + slot*chipW`, vertically centered in the **top
  strip** (`cs.y … cs.y+MARKER_STRIP_H`). Tooltip stays `marker.detail`.

### Refinement 2 (score): `viewmodel/eventDetails.ts`
In `foodGroupDetail`, read `food.score` off the permissive `food` object and append
it to each item's value (e.g. `Eggs ×2 · score +1 — scrambled`), omitted when null.
Add a tiny `foodScore(f)` accessor + a signed formatter.

### Refinement 3 (wrap): `chart/buildDayOption.ts`
Add `extraCssText: 'max-width: 40ch; white-space: normal; word-break: break-word;'`
to the **Events** and **Markers** item tooltips so long food/work detail text wraps
to ~40 chars and the block grows taller (Work and Food share the same width since
both reuse the same tooltip CSS).

### Refinement 4 (click-to-edit wiring)
- `chart/DayTimeline.tsx` — new props `onEditWork(s: WorkSessionDTO)` and
  `onEditFood(f: FoodEventDTO)`. In `click`: zoomable kinds still zoom; a `work`
  event with a `source` calls `onEditWork`; a `Markers` hit calls
  `onEditFood(markers[dataIndex].event)`.
- Entry screens gain an optional initial-edit prop that seeds edit mode on mount,
  reusing the existing mappers:
  - `FoodsEntry` — `initialEditFood?: FoodEventDTO`; seed `form`/`editingId`/
    `editBaseline`/`dateTimeDirty` via `editFormFromFood` (factor the mapping out
    of `onEdit` into a small helper used by both).
  - `WorkEntry` — `initialEditSession?: WorkSessionDTO`; when present, build the
    outer `init` from it (a new `workEntryEditInit(session)` helper in
    `viewmodel/work.ts` = load the row as a normal edit) instead of the open-session
    resume.
  - `NotesEntry` — `initialEditNote?: NoteDTO`; seed via `editNoteFormFromNote`.
- `components/SummaryChips.tsx` — `onEditNote?: (note: NoteDTO) => void`; make each
  note row in the Notes popover a button (→ edit that note) and the chip body open
  the most-recent note. (Clarifies the multi-note case the chip alone can't.)
- `App.tsx` — replace the three `show*Entry` booleans' open paths so they can carry
  an edit target: add `foodsEdit`/`workEdit`/`noteEdit` state (null = add mode).
  The `+ Foods/Work/Note` buttons open with null; the chart/chip callbacks open
  with the clicked DTO. Pass the edit target into each entry screen; clear on
  close. Wire `onEditWork`/`onEditFood` into `<DayTimeline>` and `onEditNote` into
  `<SummaryChips>`.

### Tests
- `viewmodel/events.test.ts` — update marker assertions to the flat `FoodMarker`
  shape: a within-15-min pair → 2 items sharing `atMin`/`slots: 2`/`detail.title`
  with `slot` 0,1; a >15-min pair → 2 items each `slots: 1`; out-of-window dropped.
- `viewmodel/eventDetails.test.ts` — `foodGroupDetail` row now includes the score.
- `viewmodel/work.test.ts` — `workEntryEditInit` loads a closed session as an edit
  (editingId set, endTime = the row's real end, dirty true).

### Docs
Update `docs/frontend.md` + the `CLAUDE.md` Frontend section: markers in a top
sub-strip; score in the food popover; wrapped detail tooltips; click-to-edit on
Work bars / Food-Coffee glyphs / Notes chip.

## Verification
- From `frontend/`: `npm run lint`, `npm run test`, `npm run build` (tsc).
- `npm run gen:types` not needed (no API change).
- Manual: backend + `npm run dev`, open a day with work/food/coffee/notes —
  - markers sit in a strip above the bars (no overlap); merged glyphs still
    side-by-side; hover shows the combined popover incl. score.
  - a long details string wraps (~40ch) and the tooltip grows taller, not wider;
    work tooltip matches.
  - clicking a Work bar / F or C glyph / a Notes popover row opens the right entry
    screen pre-filled for editing; Update saves and returns to the day view with
    the timeline refreshed.
