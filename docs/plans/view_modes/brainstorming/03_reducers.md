“reducers" : the **small, pure state‑transition functions** that define how the `ViewState` evolves in response to user actions.

Because the view state is so clean and orthogonal, you can express every UI action as a **pure function**:

> **old state → action → new state**

This gives you:

- predictable behavior
- no accidental coupling
- easy unit testing
- easy AI‑assisted evolution
- a rock‑solid mental model

Below is the state model, expressed as reducers.

---

# Why reducers are the right abstraction for Daystar

Your view state is small, explicit, and has clear transitions:

- date changes
- view mode changes
- offset changes
- zoom enters/exits

Reducers let you encode these transitions as **pure functions**, which is exactly how your view‑model layer already works.

They also prevent UI code from mutating state in ad‑hoc ways.

---

# The ViewState (recap)

```ts
interface ViewState {
  date: string;                 // "2026-02-26"
  viewMode: ViewMode;           // '24h' | '36h' | '48h'
  offsetHours: number;          // multiples of 3
  zoom: ZoomState | null;       // null = day view
}
```

---

# The Reducers (pure state transitions)

Each reducer is a **pure function** that takes the current state and returns a new one.

## 1. **Change day**

```ts
function setDate(state: ViewState, date: string): ViewState {
  return {
    ...state,
    date,
    zoom: null,   // leaving zoom mode
  };
}
```

### Why?

Changing days should always exit zoom mode.

---

## 2. **Change view mode (24h / 36h / 48h)**

```ts
function setViewMode(state: ViewState, mode: ViewMode): ViewState {
  return {
    ...state,
    viewMode: mode,
  };
}
```

### Why?

View mode is orthogonal to zoom and date.

---

## 3. **Offset the circadian anchor**

```ts
function offset(state: ViewState, deltaHours: number): ViewState {
  return {
    ...state,
    offsetHours: state.offsetHours + deltaHours,
  };
}
```

### Why?

Offsetting is independent of everything else.

You can clamp if you want:

```ts
offsetHours: clamp(state.offsetHours + deltaHours, -12, +12)
```

---

## 4. **Enter zoom mode**

```ts
function zoomIntoEvent(
  state: ViewState,
  zoom: ZoomState
): ViewState {
  return {
    ...state,
    zoom,
  };
}
```

---

## 5. **Exit zoom mode**

```ts
function exitZoom(state: ViewState): ViewState {
  return {
    ...state,
    zoom: null,
  };
}
```

---

# Why reducers matter for your architecture

### ✔ They keep `App.tsx` clean

Instead of:

```ts
setState(prev => ({
  ...prev,
  offsetHours: prev.offsetHours + 3,
  zoom: null,
  maybeSomethingElse: ...
}));
```

You write:

```ts
setState(prev => offset(prev, +3));
```

### ✔ They make the state machine explicit

You can literally read the reducers and understand the entire UI behavior.

### ✔ They make unit testing trivial

You can write:

```ts
expect(offset({offsetHours: 0}, +3).offsetHours).toBe(3);
```

### ✔ They prevent accidental coupling

No UI component can “accidentally” mutate multiple fields.

### ✔ They match your view‑model philosophy

Your view‑model is already pure and testable.  
Reducers extend that purity to the UI state.

---

# 🧩 Optional: A single `viewReducer` (if you want)

You can combine all reducers into one:

```ts
type Action =
  | { type: 'setDate'; date: string }
  | { type: 'setViewMode'; mode: ViewMode }
  | { type: 'offset'; deltaHours: number }
  | { type: 'zoom'; zoom: ZoomState }
  | { type: 'exitZoom' };
```

Then:

```ts
function viewReducer(state: ViewState, action: Action): ViewState {
  switch (action.type) {
    case 'setDate': return setDate(state, action.date);
    case 'setViewMode': return setViewMode(state, action.mode);
    case 'offset': return offset(state, action.deltaHours);
    case 'zoom': return zoomIntoEvent(state, action.zoom);
    case 'exitZoom': return exitZoom(state);
  }
}
```

And in React:

```ts
const [state, dispatch] = useReducer(viewReducer, initialState);
```

But you don’t _need_ this — your current architecture works fine with simple `setState(prev => reducer(prev))`.
