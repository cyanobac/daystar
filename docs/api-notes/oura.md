# Oura API Notes

Oura does not use midnight-to-midnight. Instead, they use a dynamic concept called "Sleep Day" to anchor data. According to the official Oura API V2 Documentation, Oura handles days using these specific mechanics:

## 1. The Sleep Day Boundary (The 6 PM Rule)

Oura assigns a sleep period to a specific calendar date based on when the main sleep episode concludes.

- A standard sleep block that starts at 11 PM on Monday and ends at 7 AM on Tuesday is assigned to Tuesday (the `day` field in the API response will read Tuesday's date).

- To handle late/early sleepers, Oura defines a strict cutoff: any sleep episode that concludes before 6 PM is counted toward that current calendar day. If you sleep from 3 AM to 11 AM on Tuesday, Oura marks it as Tuesday's sleep.

- If you sleep during the day and wake up _after_ 6 PM, that sleep is pushed and assigned to the _following_ calendar day.

## 2. The Multi-Sleep / Naps

The Oura V2 `/usercollection/sleep` endpoint returns both primary sleep periods and recognized naps. If you take a nap on Tuesday afternoon and wake up at 4 PM, it gets tagged with Tuesday's date. If your main sleep also ends on Tuesday at 11 AM, both events will have the exact same `day` string in Oura's payload.

## 3. End-date is Exclusive

Oura's API treats the `end_date` parameter as **exclusive or offset** depending on how the third-party client library parses it. Developers interacting with Oura V2 have noted that providing an `end_date` of `2026-06-12` often only yields records up to `2026-06-11`.
