
# Circadian Day

A primary design decision of Daystar is to assign events according to a Circadian Day, rather than calendar day. 

## Timeline Structure

- Dynamic 24-Hour Windows: Daystar replaces rigid midnight-to-midnight tracking with customized, continuous 24-hour periods.
- Late-Chronotype Alignment: Designed specifically for late sleepers, the "circadian day" anchor runs from 4:00 AM to 4:00 AM the following morning.
- All-Inclusive Visualization: The timeline acts as a single canvas, instantly mapping every event that occurred or overlapped within that specific 4:00 AM window.

## Event Allocation Rules

- Sleep Events: Assigned to a circadian day based on waketime (must end inside the 4:00 AM boundary).
- Nap Events: Assigned to a circadian day only if the entire nap is fully contained within that 4:00 AM window.
- Activity Events: Meditations, workouts, and other behaviors are assigned strictly by their start time. If an event starts at 3 am on Tuesday,  it belongs to Monday's circadian day. 

## Database Architecture

- Dedicated Day Indexing: Every event table includes a hardcoded `day` string column entirely separate from timestamps.
- High-Speed Queries: This dedicated column allows the database to instantly fetch timeline views without processing slow timestamp mathematics.
