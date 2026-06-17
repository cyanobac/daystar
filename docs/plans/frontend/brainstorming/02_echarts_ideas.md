### 1. Data model → view model

**Backend bundle → frontend view model:**

- **Input:**
    - `series.hr`, `series.hrv`, `series.stages`, `series.motion`, `stress_samples`
    - events: sleep, workouts, meditation sessions
    
- **Transform step (TS):**
    - Compute `t_circadian` = minutes (or seconds) since circadian start (04:00)
    - Build arrays like:
    
    ```ts
    type Point = { t: number; value: number };
    type Interval = { start: number; end: number; kind: 'sleep' | 'workout' | 'meditation' };
    type StressSample = { tStart: number; tEnd: number; zone: 'restored' | 'stressed' | ... };
    ```
    
- **Goal:** ECharts never sees timestamps, only **numeric offsets**.

---

### 2. Layout: grids and axes

**Grids:**

```ts
const grids = [
  { top: 40,  height: 80 },   // HR
  { top: 140, height: 80 },   // HRV
  { top: 240, height: 60 },   // Events
];
```

In `option`:

```ts
grid: grids.map(g => ({
  left: 60,
  right: 20,
  top: g.top,
  height: g.height,
})),
```

**X-axis (shared):**

```ts
xAxis: [{
  type: 'value',
  min: 0,
  max: 24 * 60, // minutes in circadian day
  axisLabel: {
    formatter: (val: number) => formatCircadianLabel(val), // e.g. "04:00", "08:00", ...
  },
}],
```

All series reference `xAxisIndex: 0`.

**Y-axes (one per grid):**

```ts
yAxis: [
  { type: 'value', gridIndex: 0, name: 'HR' },
  { type: 'value', gridIndex: 1, name: 'HRV' },
  { type: 'category', gridIndex: 2, data: ['Sleep', 'Workout', 'Meditation'] },
],
```

---

### 3. Series: HR, HRV, events

**HR lane (grid 0):**

```ts
{
  type: 'line',
  name: 'HR',
  xAxisIndex: 0,
  yAxisIndex: 0,
  data: hrPoints.map(p => [p.t, p.value]),
  showSymbol: false,
  smooth: true,
}
```

**HRV lane (grid 1):**

```ts
{
  type: 'line',
  name: 'HRV',
  xAxisIndex: 0,
  yAxisIndex: 1,
  data: hrvPoints.map(p => [p.t, p.value]),
  showSymbol: false,
  smooth: true,
}
```

**Events lane (grid 2):**

Represent each event as a horizontal bar:

```ts
{
  type: 'custom',
  name: 'Events',
  xAxisIndex: 0,
  yAxisIndex: 2,
  renderItem: (params, api) => {
    const start = api.value(0);
    const end   = api.value(1);
    const cat   = api.value(2); // index into category axis
    const x0 = api.coord([start, cat])[0];
    const x1 = api.coord([end,   cat])[0];
    const y  = api.coord([start, cat])[1];
    const h  = 12;

    return {
      type: 'rect',
      shape: { x: x0, y: y - h / 2, width: x1 - x0, height: h },
      style: api.style(),
    };
  },
  data: eventIntervals.map(ev => [ev.start, ev.end, categoryIndex(ev.kind)]),
}
```

---

### 4. Stress shading (global background)

Two main patterns:

#### Option A: `visualMap` on a background series

Create a dense stress series:

```ts
{
  type: 'line',
  name: 'StressBackground',
  xAxisIndex: 0,
  yAxisIndex: 0, // any; we’ll hide it
  data: stressSamples.map(s => [s.tStart, zoneToNumeric(s.zone)]),
  lineStyle: { opacity: 0 },
  areaStyle: { opacity: 0 }, // we don’t use the line visually
}
```

Then:

```ts
visualMap: {
  show: false,
  dimension: 1,
  seriesIndex: stressSeriesIndex,
  pieces: [
    { value: 0, color: 'rgba(173, 216, 230, 0.15)' }, // Restored
    { value: 1, color: 'rgba(255, 255, 0,   0.12)' }, // Stressed
    // ...
  ],
},
```

And use `zlevel`/`z` to ensure this series renders behind others.

#### Option B: dedicated background `custom` series

Render full-height rects per stress interval:

```ts
{
  type: 'custom',
  name: 'StressBackground',
  xAxisIndex: 0,
  yAxisIndex: 0,
  renderItem: (params, api) => {
    const start = api.value(0);
    const end   = api.value(1);
    const x0 = api.coord([start, 0])[0];
    const x1 = api.coord([end,   0])[0];

    return {
      type: 'rect',
      shape: { x: x0, y: 0, width: x1 - x0, height: params.coordSys.height },
      style: { fill: zoneToColor(api.value(2)) },
      silent: true,
    };
  },
  data: stressSamples.map(s => [s.tStart, s.tEnd, s.zone]),
  z: 0,
  zlevel: 0,
}
```

This uses the full coordinate system height—so it spans all grids if you use a shared `grid` or a dedicated background grid.

---

### 5. Shared hover and tooltips

Use `axisPointer`:

```ts
axisPointer: {
  link: [{ xAxisIndex: 'all' }],
  snap: true,
},
tooltip: {
  trigger: 'axis',
  axisPointer: { type: 'cross' },
  formatter: (params) => formatMultiLaneTooltip(params),
},
```

This gives you:

- one vertical crosshair
- synchronized across all lanes
- one combined tooltip payload

---

### 6. Circadian transform

All of this assumes you’ve done:

```ts
function toCircadianMinutes(ts: string | number, dayStart: Date): number {
  return (new Date(ts).getTime() - dayStart.getTime()) / 60000;
}
```

Where `dayStart` is the 04:00 anchor for that circadian day.

Every series uses `t = toCircadianMinutes(...)`.

---

### 7. React integration

At the React level, keep it boring:

```tsx
import ReactECharts from 'echarts-for-react';

export function DayTimeline({ bundle }: { bundle: BundleResponse }) {
  const option = useMemo(() => buildDayOption(bundle), [bundle]);
  return <ReactECharts option={option} style={{ height: 480, width: '100%' }} />;
}
```

All the complexity lives in `buildDayOption(bundle)` and the view-model transforms.
