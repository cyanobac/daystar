What I'm envisioning is adding a couple "view modes". Right now the view mode is "single circadian day (24 hour mode)". I'm thinking of adding a 36 hour mode and 48 hour mode. (beyond that and I think I'd lose too much resolution on the charts). 

And to complement this mode, I'm thinking of adding an 'offset+' and 'offset-' submode. Where the user can click a 'left' button and it would offset the chart starting time by -3 hours (so instead of starting the display at Day 04:00, it would be Day-1 01:00). and similar but an opposite shift when clicking the 'right' button. 

This way if your sleep spanned two circadian days, you can shift the start until you can get the whole thing displayed on one chart.

---

# Why your architecture already supports this cleanly

The frontend is built around:

- **pure view‑model transforms**
- **circadian minutes**
- **ECharts with a single X‑axis**
- **windowing logic for zoom mode**
- **axisRange helpers**
- **theme‑agnostic data**

This means:

### ✔ Extending the X‑axis from 1440 → 2160 → 2880 minutes is trivial

Your `axisRange` and `toCircadianMinutes` already produce numeric offsets.  
You simply change:

- `max: 1440` → `max: 2160` or `max: 2880`

### ✔ Offsetting the anchor by ±3h is also trivial

You already compute:

```
t = (ts - dayStart) / 60000
```

Offset mode simply changes `dayStart`:

- offset+ → `dayStart - 3h`
- offset− → `dayStart + 3h`

Everything else “just works.”

### ✔ Stress shading, events, HR, HRV, hypnogram all follow automatically

Because all lanes use the same X‑scale, they automatically expand to fill the new window.

### ✔ Zoom mode remains unchanged

Zoom mode already windows the X‑axis to the event’s start/end.  
It doesn’t care about the global view mode.

### ✔ TanStack Query doesn’t need to change

You’re still fetching a single bundle per circadian day.  
The view mode is purely a frontend transform.

---

# How to integrate this cleanly into your UI

### **1. Add a “View Mode” selector**

Options:

- **24h**
- **36h**
- **48h**

This lives in the header next to the theme toggle.

### **2. Add offset controls**

Two small buttons:

- **Offset −3h**
- **Offset +3h**

Or a slider with discrete steps.

# Any concerns or pitfalls?

### **1. Tooltip time formatting**

When offsetting, you must ensure the tooltip still shows _real_ wall‑clock time.

Your `formatCircadianLabel` already handles values outside [0,1440].  
Just ensure it handles [0,2880].

### **2. Day navigation semantics**

When offsetting, the “day” concept becomes fuzzy.  
But since you’re still fetching a single bundle, this is fine.
