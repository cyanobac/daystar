Here’s the **clean, idiomatic React wiring** for your `ViewState` + reducers — exactly the shape that fits your architecture, keeps `App.tsx` readable, and makes every state transition explicit and testable.

This is **React’s built‑in `useReducer`**, which is perfect for a small, well‑defined state machine like Daystar’s view state.

---

# 1. Define the state + actions

Put this in `src/state/viewState.ts` (or wherever you keep small pure modules):

```ts
export type ViewMode = '24h' | '36h' | '48h';

export interface ZoomState {
  eventId: string;
  kind: string;        // 'sleep' | 'meditation' | 'run' | ...
  startTs: string;
  endTs: string;
}

export interface ViewState {
  date: string;        // "2026-02-26"
  viewMode: ViewMode;
  offsetHours: number; // multiples of 3
  zoom: ZoomState | null;
}
```

### Actions

```ts
export type Action =
  | { type: 'setDate'; date: string }
  | { type: 'setViewMode'; mode: ViewMode }
  | { type: 'offset'; deltaHours: number }
  | { type: 'zoom'; zoom: ZoomState }
  | { type: 'exitZoom' };
```

---

# 2. The reducer (pure state transitions)

This is the heart of the state machine:

```ts
export function viewReducer(state: ViewState, action: Action): ViewState {
  switch (action.type) {
    case 'setDate':
      return {
        ...state,
        date: action.date,
        zoom: null, // leaving zoom mode
      };

    case 'setViewMode':
      return {
        ...state,
        viewMode: action.mode,
      };

    case 'offset':
      return {
        ...state,
        offsetHours: state.offsetHours + action.deltaHours,
      };

    case 'zoom':
      return {
        ...state,
        zoom: action.zoom,
      };

    case 'exitZoom':
      return {
        ...state,
        zoom: null,
      };
  }
}
```

This reducer is tiny, explicit, and matches your architecture perfectly.

---

# 3. Wiring it into `App.tsx`

This is the part you asked for — the actual React wiring.

```tsx
import { useReducer } from 'react';
import { viewReducer, ViewState } from './state/viewState';
import { DayTimeline } from './chart/DayTimeline';
import { DayHeader } from './components/DayHeader';

const initialState: ViewState = {
  date: '2026-02-26',
  viewMode: '24h',
  offsetHours: 0,
  zoom: null,
};

export function App() {
  const [state, dispatch] = useReducer(viewReducer, initialState);

  // Derived values
  const { date, viewMode, offsetHours, zoom } = state;

  return (
    <div className="app">
      {!zoom && (
        <DayHeader
          date={date}
          viewMode={viewMode}
          offsetHours={offsetHours}
          onPrevDay={() => dispatch({ type: 'setDate', date: /* prev */ '' })}
          onNextDay={() => dispatch({ type: 'setDate', date: /* next */ '' })}
          onSetViewMode={(mode) => dispatch({ type: 'setViewMode', mode })}
          onOffsetMinus={() => dispatch({ type: 'offset', deltaHours: -3 })}
          onOffsetPlus={() => dispatch({ type: 'offset', deltaHours: +3 })}
        />
      )}

      <DayTimeline
        date={date}
        viewMode={viewMode}
        offsetHours={offsetHours}
        zoom={zoom}
        onZoom={(zoomState) => dispatch({ type: 'zoom', zoom: zoomState })}
        onExitZoom={() => dispatch({ type: 'exitZoom' })}
      />
    </div>
  );
}
```

This is **exactly the right level of wiring**:

- `App` owns the view state
- `DayHeader` triggers state transitions
- `DayTimeline` receives derived values
- Zoom mode hides the header
- Everything is explicit and predictable

---

# 4. Why this wiring is so clean

### ✔ No prop drilling

Only two components need the state: `DayHeader` and `DayTimeline`.

### ✔ No global state library

Your state machine is small and well‑defined — `useReducer` is perfect.

### ✔ No accidental coupling

All transitions go through the reducer.

### ✔ Easy to test

You can unit‑test the reducer in isolation.

### ✔ Easy to extend

Adding a new view mode or offset step is trivial.

### ✔ Matches your view‑model

Your view‑model already expects:

- a date
- an effective anchor
- a window size
- a zoom window

This wiring feeds those inputs cleanly.

---

# 5. Optional: Derived helpers (recommended)

You can add helpers like:

```ts
export function computeEffectiveStart(bundleDayStart: Date, offsetHours: number) {
  return new Date(bundleDayStart.getTime() - offsetHours * 3600_000);
}

export function windowMinutes(viewMode: ViewMode) {
  return viewMode === '24h' ? 1440 :
         viewMode === '36h' ? 2160 : 2880;
}
```

These plug directly into your chart builders.
