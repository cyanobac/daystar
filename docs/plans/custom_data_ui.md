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
