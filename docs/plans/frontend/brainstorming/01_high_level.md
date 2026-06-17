# Phase 1 UI Elements

Let's define the Phase 1 UI to be "inspired" by the TUI daychart, e.g. docs/plans/frontend/brainstorming/daychart_2026-02-26.txt. It should convey much of the same information as the daychart, but using the capabilities of a modern frontend and charting package (React/Vite/ECharts).

Looking at a daychart, here are the elements to carry over/discard: 

X-axis showing circadian time from 4 am to 4 am of the next day. These labels can go on the bottom of the screen. 

HR Panel. Vertical axis is dynamically adjusted to range of HR samples for all events for that day. HR samples are plotted using the highest resolution source for any given time. 

HRV Panel. Vertical axis is dynamically adjusted to range of HRV samples for all events for that day. HRV samples are plotted using the highest resolution source for any given time. 

Horizontal Rulers "012345012345..." were needed to be able to see exactly what time any given sample or event glyph occurred at. Not needed for the frontend.

Vertical Rulers "|" every 3 hours with hour labels at top. Something like this may still be useful so that the user can see at a glance, roughly when any event occurred. 

Events Panel. In the TUI these are shown as runs of glyphs for events with a time range: sleep 's', meditation (session) 'm', work session '#' (and other glyphs for different work types), apple workouts runs 'r' and walks 'w'. Point events are shown with a single glyphs: food (meals) 'f', coffee 'c', notes 'n'. 

In Phase 1, only support sleep, meditation, runs, walks.  Phase 2 will add support for work, meals, coffee, and notes. 

On the TUI, under the sleep glyphs are usually found the sleep hypnogram data (1, 2, 3, or 4). This can be considered Phase 2.

On the TUI, Stress Levels are represented as 'R' (restored), 'L' (relaxed), 'E' (engaged), 'S' (stressed). Instead of showing them in the Event Panel of the frontend, they can be represented as lightly shaded vertical regions across all the HR and HRV panels. See the sample report HTML, docs/plans/frontend/brainstorming/report_2026-02-22.html, for a prototype rendering of this idea and the color choices that work for a light mode display.

On the TUI Daychart, the final two rows of the Events Panel contain glyphs representing experimental ideas ('o', '+', '!', '~', etc). These are not needed for the frontend.

On the TUI, different events were rendered on different rows so there was no possibility of overlap. On the UI, Events will be rendered as 'fat bars' of different colors. Point events will be rendered as glyphs. So an order of precedence needs to be in place in case of overlap. It should go like this from lowest to highest:  work (for Phase 2), sleep, meditations, runs, walks, food, coffee. 

In Phase 1, we should be able to "mouseover" events and get a short popup showing some details about the event (maybe just event type, start time, end time). 

We also need a way to select the next/previous day that has bundle data (right and left arrow keys). Something missing from the TUI that should be in the UI is the Day/Date shown, perhaps in a title bar or somewhere near the top.

Phase 2 will add additional elements. The ability to select an event. A 'details' panel that shows all the details (from the database) about the selected event. An 'overview' panel giving an overview of all the events in the given day. An ability to go into "zoom" mode, were the HR and HRV panels are replaced with a single graph of the selected event's HR, HRV, or Hypnogram (when available). I mention some Phase 2 elements here to ensure whatever UI/Charting package selected can support the ideas.

# Phase 1 High-level shape

 **One ECharts instance** with:

- **1 shared X-axis** (circadian day, transformed)
- **3 stacked grids** (HR, HRV, Events)
- **3 Y-axes** (one per grid)
- **Multiple series** bound to those grids
- **Global stress shading** via `visualMap` or a background series
- **Shared hover** via `axisPointer.link`

Think: **one `option` object, many coordinated parts.**

---

# What each event type needs to communicate

Let’s map your event types to the _actual semantic load_ they carry:

### **Sleep**

- Long intervals
- High importance
- Should be visually dominant
- Should be instantly recognizable
- Should not require reading a glyph

### **Meditation**

- Medium-length intervals
- High semantic meaning
- Should be visually distinct from workouts
- Glyph optional

### **Workouts**

- Short to medium intervals
- Type matters (run vs walk vs cycle)
- Color alone may not be enough
- Glyph or icon helps

### **Meals**

- Point or short interval
- Semantically distinct
- Color alone is ambiguous
- Glyph helps

### **Coffee**

- Point event
- Color alone is ambiguous
- Glyph helps

### **Notes**

- Rare
- High semantic meaning
- Glyph required

### **Work sessions**

- Long intervals
- Type matters
- Color + initial letter works well

---

# The unified canvas changes the calculus

Using **ECharts with a unified canvas**, you get:

- **full-color bars**
- **rounded rectangles**
- **layering**
- **opacity control**
- **icons via rich text or custom series**

This means you can choose the _simplest_ representation that still communicates meaning.

---

# Recommendation: A hybrid model (color-first, glyph-second)

This is the sweet spot for Daystar:

## **1. Sleep → fat blue bar (no glyph)**

Sleep is visually obvious by duration alone.  
A glyph adds nothing.

## **2. Meditation → green bar (no glyph)**

Meditation is also obvious by color + duration.  
A glyph is optional but not necessary.

## **3. Workouts → colored bar + tiny glyph**

Why?  
Because “green bar” vs “yellow bar” vs “orange bar” is not enough to distinguish:

- run
- walk

A tiny glyph (🏃) or a letter (“R”, “W”) solves this cleanly.

## **4. Meals → small icon (🍽)**

Meals are point events.  
A bar is misleading.  
A glyph is necessary.

## **5. Coffee → small icon (☕)**

Same reasoning as meals.

## **6. Notes → small icon (📝)**

Notes are semantically important.  
Glyph required.

## **7. Work sessions → colored bar + initial letter**

This matches your TUI semantics and scales well.

---

# Why this hybrid works

### **1. Minimal cognitive load**

Most events are recognized by **color + shape**, not by reading.

### **2. Glyphs only where necessary**

You avoid clutter by only adding glyphs for:

- point events
- ambiguous events
- semantically important events

### **3. Clean ECharts implementation**

ECharts supports:

- **custom series** for bars
- **rich text** for glyphs
- **layering** so glyphs sit on top
- **opacity** so bars don’t overwhelm the chart
