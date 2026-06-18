Once you introduce **multi‑day windows** and **offset controls**, the app needs a *coherent, explicit state model* that captures:

- what day you’re anchored on  
- how wide the window is  
- how far the window is shifted  
- whether you’re zoomed into an event  
- and which lanes should be visible  

---

# The Daystar View State Model  
This is the state that `App.tsx` should own, because it controls:

- which bundle to load  
- how to transform timestamps  
- how to build the chart option  
- what UI chrome to show/hide  

Below is the model I recommend.

---

# **1. Core view state**

```ts
interface ViewState {
  date: string;                 // "2026-02-26"
  viewMode: ViewMode;           // '24h' | '36h' | '48h'
  offsetHours: number;          // multiples of 3, e.g. -6, -3, 0, +3, +6
  zoom: ZoomState | null;       // null = day view, otherwise zoomed
}
```

### **ViewMode**
```ts
type ViewMode = '24h' | '36h' | '48h';
```

### **ZoomState**
```ts
interface ZoomState {
  eventId: string;              // stable identifier from viewmodel
  kind: EventKind;              // 'sleep' | 'meditation' | 'run' | ...
  startTs: string;              // raw timestamps for windowing
  endTs: string;
}
```

This is the *entire* state machine.  
Everything else is derived.

---

# **2. Derived state (computed, not stored)**

These are pure functions in your view‑model layer.

### **Effective circadian anchor**
```ts
effectiveStart = dayStart - offsetHours * 60 * 60 * 1000;
```

### **Window length**
```ts
windowMinutes = viewMode === '24h' ? 1440 :
                viewMode === '36h' ? 2160 :
                                     2880;
```

### **X‑axis range**
```ts
xMin = 0;
xMax = windowMinutes;
```

### **Zoom window**
If zoomed:

```ts
xMin = toCircadianMinutes(zoom.startTs, effectiveStart);
xMax = toCircadianMinutes(zoom.endTs, effectiveStart);
```

### **Visible lanes**
```ts
lanes = zoom
  ? lanesForKind(zoom.kind)     // already implemented
  : ['hypno', 'hr', 'hrv', 'events'];
```

This keeps your chart builders simple and declarative.

---

# **3. UI controls that mutate this state**

### **Day navigation**
- ← / → changes `date`
- resets `zoom` to null

### **View mode selector**
- clicking 24h / 36h / 48h updates `viewMode`
- preserves `offsetHours`
- preserves `zoom` (optional — you can decide)

### **Offset controls**
- clicking offset− subtracts 3 from `offsetHours`
- clicking offset+ adds 3
- clamp to a reasonable range (e.g. ±12h)

### **Zoom**
- clicking an event sets `zoom`
- pressing Esc clears `zoom`
- clicking “Back” clears `zoom`

### **Theme toggle**
- orthogonal to view state

---

# **4. How this feels in the UI**

### **Header**
- Date  
- ← / →  
- Offset: ◀︎ −3h | +3h ▶︎  
- View mode: 24h | 36h | 48h  
- Theme toggle  
