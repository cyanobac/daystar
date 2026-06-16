# Daystar — Data Endpoints + Bundle Contract Plan

_Status: ready to implement. Self-contained — no other documents required._

This is **Phase 8, items 2–4**: turn the per-day bundle into an enforced HTTP
contract. It adds Pydantic schemas mirroring `docs/bundle-contract.md`, a `/days`
index, and `/days/{date}/bundle` + `/days/{date}/summary`, building on the
FastAPI skeleton and the pooled `get_db` seam already in place.

---

## 1. Goals

1. **Pydantic bundle schemas** so the OpenAPI document encodes the v1 contract the
   frontend can codegen TS types from. Top-level shape and `summary` are typed
   strictly; the per-event payloads/series are typed but **permissive** (see D3).
2. **`GET /days`** — index of circadian days that have data, each with the same
   `sources` presence flags the bundle carries, for navigation.
3. **`GET /days/{date}/bundle`** — the full per-day bundle, built **on demand**
   from the DB via `build_bundle(date, session=db)`, shipped in **one response**
   (full HR/stage series included).
4. **`GET /days/{date}/summary`** — just the `summary` block (cheap dashboard
   payload), reusing the same build.
5. **Narrow the DB error handler** so a connection outage is a 503 but a query
   bug surfaces as a 500 (carry-over from the skeleton review).
6. Tests via `TestClient` + the golden fixture as the contract oracle; offline by
   default, with opt-in `@pytest.mark.db` coverage.

### Non-goals (later)

- Auth, CORS hardening, pagination of `/days`, ETag/caching, build+cache.
- A backend-side merged full-day HR lane (deferred per the bundle contract).
- `metrics.derived` content (still not populated upstream).

---

## 2. Current state (facts the implementer needs)

- **Bundle builder:** `daystar/bundler/builder.py:build_bundle(day, *, session=None)`
  returns the full bundle `dict` for any circadian day (an empty day yields a
  well-formed bundle with all `sources` false). Pass the request's `DbSession` so
  the whole build runs on one connection. The dict holds native `date`/`datetime`
  objects; the file writer serializes them via
  `assembler/common.py:serialize_for_json` (naive-local ISO-8601, no offset).
- **Bundle shape** is documented in `docs/bundle-contract.md` and produced by
  `bundler/normalize.py` (the DTO field names are the source of truth). Key DTOs:
  - **series** (`normalize_series`): `{start, interval_seconds, items, source}` —
    `start` is the timestamp of `items[0]`; `items` may contain `null`; the whole
    series is `null` when absent.
  - **sleep DTO:** `id, source_day, source, session_type, start, end,
    durations{in_bed/sleep/light/deep/rem/awake_seconds}, metrics{efficiency,
    avg_hr, avg_hrv, lowest_hr, restless_periods}, series{hr,hrv,motion,stages}`.
  - **session DTO:** `id, source_day, type, start, end, mood, metrics{lowest_hr,
    avg_hr, avg_hrv}, series{hr,hrv,motion}`.
  - **workout DTO:** `id, source_day, type, start, end, distance_mi,
    pace_min_per_mile, metrics{avg_hr,max_hr,hr_drift,elevation_gain,calories,
    cal_per_min,cal_per_mile,avg_cadence,avg_power}, series{splits,hr}`
    (`series.splits` is the raw `splits_array`, not a normalized series).
  - **food event:** `id, start, end, qty, details, food{id,name,type,qualifiers,
    score}`.
  - **note:** `id, timestamp, note_id, note_type, text`.
  - **work session:** `id, start, end, context, details,
    work_type{id,name,description}`.
  - **metrics rows** (`normalize_metrics_row`): the DB row minus bookkeeping
    columns (`day`, `*_at`), or `null`. Column sets are dynamic per source.
  - **timeseries:** `daily_hr_samples: [{timestamp,bpm,source}]`,
    `stress_samples: [{timestamp,zone,source}]`.
  - **top level:** `bundle_version, generated_at, day, day_start, day_end,
    sources{oura,apple,stress}, sleep{all,primary_id,nap_ids,carryover_ids},
    sessions, workouts, meals, coffee, notes, work, metrics{oura,apple,derived},
    timeseries, summary`.
  - **summary** sub-shape is enumerated in `docs/bundle-contract.md §summary`
    (`sources, sleep, sessions, workouts, meals, coffee, notes, work, physiology,
    stress`).
- **Golden fixture:** `backend/tests/fixtures/bundle/golden_bundle_2026-02-27.json`
  is the serialized v1 bundle, pinned by `tests/unit/bundler/test_golden_bundle.py`.
  Use it as the schema oracle (§6).
- **API skeleton:** `daystar/api/` has `create_app()`, the `health` router,
  `schemas.py`, a `routers/` package, and `errors.py` with an app-wide
  `mariadb.Error → 503` handler. Endpoints inject `DbSession` via
  `Annotated[DbSession, Depends(get_db)]` (Annotated form keeps ruff `B008` happy).
- **DB error classes:** a connection failure raises `mariadb.OperationalError`
  (verified). `ProgrammingError`/`IntegrityError` (query/constraint bugs) are
  sibling subclasses of `mariadb.Error`.
- **Date path params:** typing a path param as `datetime.date` makes FastAPI parse
  and validate `YYYY-MM-DD`, returning 422 on a malformed date for free.
- **Query layer:** `bundler/queries.py` holds the DB reads, each taking a
  `DbSession` first arg. There is **no** "days with data" query yet — add one.

---

## 3. Decisions (settled — recommendations from the prior discussion)

- **D1 — Build on demand.** `/days/{date}/bundle` calls `build_bundle(date,
  session=db)` per request. The builder is cheap and always fresh; no reading or
  caching of `backend/bundles/*.json`.
- **D2 — Ship the full bundle in one response.** Full HR/stage series included; no
  splitting series behind a separate endpoint for now.
- **D3 — Pydantic strictness: strict top-level + `summary`, permissive payloads.**
  Model the top-level keys, `sources`, `series`, and the full `summary` tree with
  precise types. Model event DTOs (sleep/session/workout/food/note/work) with
  their documented fields **but `model_config = ConfigDict(extra="allow")`**, and
  type `metrics.{oura,apple,derived}` as `dict | None`. This enforces the contract
  shape the frontend depends on without brittle full enumeration of every metric
  column, and—crucially—**never drops bundle fields** (extra-allow preserves them).
- **D4 — `/days` from a DB presence query**, not the `bundles/` directory.
- **D5 — `/days/{date}/bundle` returns 200 for any valid date**, including days
  with no data (a well-formed empty bundle). `/days` is the source of truth for
  which days exist; this keeps the bundle a total function of the date and avoids
  an extra presence round-trip. (Alternative — 404 on empty days — is noted in §8
  if you'd prefer it.)
- **D6 — Narrow the DB error handler.** Map `mariadb.OperationalError` (and
  `InterfaceError`) → 503; let other `mariadb.Error` subclasses fall through to a
  500 so a query/constraint bug isn't masked as "database unavailable."

---

## 4. Target layout

```
backend/daystar/api/
    schemas.py              # extend: add bundle/day schemas alongside HealthResponse
    errors.py               # narrow: OperationalError/InterfaceError -> 503
    routers/
        health.py
        days.py             # NEW: GET /days, /days/{date}/bundle, /days/{date}/summary
backend/daystar/bundler/
    queries.py              # add fetch_days_with_data(session)
```

> Keep all schemas in `api/schemas.py` for now; split into an `api/schemas/`
> package only if it gets unwieldy. (The bundle schema is sizable — splitting into
> `schemas/bundle.py`, `schemas/summary.py`, `schemas/day.py` is reasonable if
> preferred; pick one and be consistent.)

---

## 5. Implementation stages

### Stage 1 — `fetch_days_with_data` query

Add to `bundler/queries.py`:

```python
def fetch_days_with_data(session: DbSession) -> list[dict[str, Any]]:
    """Return [{day, oura, apple, stress}] for every day with any data, ascending.

    Source buckets mirror the bundle's `sources` flags: oura = sleeps/sessions/
    oura_metrics; apple = workouts/apple_metrics/daily_hr_samples; stress =
    stress_samples.
    """
    rows = session.query(
        """
        SELECT day,
               MAX(src = 'oura')   AS oura,
               MAX(src = 'apple')  AS apple,
               MAX(src = 'stress') AS stress
        FROM (
            SELECT day, 'oura'   AS src FROM sleeps
            UNION ALL SELECT day, 'oura'   FROM sessions
            UNION ALL SELECT day, 'oura'   FROM oura_metrics
            UNION ALL SELECT day, 'apple'  FROM workouts
            UNION ALL SELECT day, 'apple'  FROM apple_metrics
            UNION ALL SELECT day, 'apple'  FROM daily_hr_samples
            UNION ALL SELECT day, 'stress' FROM stress_samples
        ) AS t
        GROUP BY day
        ORDER BY day
        """
    )
    # MAX(bool) comes back 0/1; coerce to real booleans for the response model.
    for row in rows:
        row["oura"] = bool(row["oura"])
        row["apple"] = bool(row["apple"])
        row["stress"] = bool(row["stress"])
    return rows
```

> Uses only core source tables (matches the bundle's `sources` semantics); `meals`,
> `notes`, `work` are not source buckets and are excluded, consistent with the
> bundle. If a day has *only* meals/notes it won't appear — acceptable (those are
> manual annotations on days that otherwise have data).

### Stage 2 — Pydantic schemas (`api/schemas.py`)

Add (names illustrative; match `normalize.py`/§2 exactly):

- `Sources(BaseModel)`: `oura: bool, apple: bool, stress: bool`.
- `Series(BaseModel)`: `start: datetime | None, interval_seconds: float | None,
  items: list[float | None], source: str | None`. (Stages/motion are ints, which
  validate as floats; keep `float | None` to cover all channels, or `list[float |
  int | None]`.)
- Event DTOs with `model_config = ConfigDict(extra="allow")` and the documented
  fields typed: `SleepDTO, SessionDTO, WorkoutDTO, FoodEventDTO, NoteDTO,
  WorkSessionDTO`. Nested `durations`/`metrics`/`food`/`work_type` can be plain
  `dict` or small models — keep light.
- `SleepBlock(BaseModel)`: `all: list[SleepDTO], primary_id: str | None,
  nap_ids: list[str], carryover_ids: list[str]`.
- `DailyHrSample`/`StressSample` and `Timeseries(BaseModel)`.
- **`Summary` tree, typed strictly** per `docs/bundle-contract.md §summary`:
  `SummarySleep, SummaryCount, SummaryWorkouts, SummaryPhysiology` (+ `HrStats`,
  `HrvStats`), `SummaryStress`, and the `Summary` root.
- `MetricsBlock(BaseModel)`: `oura: dict | None, apple: dict | None,
  derived: dict | None`.
- `BundleResponse(BaseModel)`: all top-level keys typed
  (`bundle_version: Literal["v1"]`, `generated_at/day_start/day_end: datetime`,
  `day: date`, `sources: Sources`, `sleep: SleepBlock`, `sessions:
  list[SessionDTO]`, …, `summary: Summary`).
- `DayIndexEntry(BaseModel)`: `date: date` (alias the query's `day`), plus the
  three source flags or a nested `sources: Sources`. Recommended:
  `{ "date": date, "sources": Sources }`.

> Datetime serialization: FastAPI/Pydantic v2 emits ISO-8601 for `datetime`/`date`.
> The bundle's timestamps are naive (no tzinfo) so output has no offset — matching
> the contract. Verify against the golden fixture in §6 and, if microsecond/format
> differences appear, add a field serializer; do not change the builder.

### Stage 3 — Routers (`api/routers/days.py`)

```python
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends

from daystar.api.schemas import BundleResponse, DayIndexEntry, Summary
from daystar.bundler import queries
from daystar.bundler.builder import build_bundle
from daystar.core.database import DbSession, get_db

router = APIRouter(tags=["days"])


@router.get("/days", response_model=list[DayIndexEntry])
def list_days(db: Annotated[DbSession, Depends(get_db)]):
    return [
        {"date": r["day"], "sources": {"oura": r["oura"], "apple": r["apple"], "stress": r["stress"]}}
        for r in queries.fetch_days_with_data(db)
    ]


@router.get("/days/{day}/bundle", response_model=BundleResponse)
def get_day_bundle(day: date, db: Annotated[DbSession, Depends(get_db)]):
    return build_bundle(day, session=db)


@router.get("/days/{day}/summary", response_model=Summary)
def get_day_summary(day: date, db: Annotated[DbSession, Depends(get_db)]):
    return build_bundle(day, session=db)["summary"]
```

Register in `main.py`: `app.include_router(days.router)`.

> Path param is named `day` (typed `date`) so FastAPI validates `YYYY-MM-DD` and
> 422s on garbage. `response_model` does the validation + serialization; returning
> the raw bundle dict is fine (Pydantic coerces the native `date`/`datetime`).

### Stage 4 — Narrow the error handler (`api/errors.py` + `main.py`)

- Rename/retarget the handler to connection errors and register it for
  `mariadb.OperationalError` and `mariadb.InterfaceError` (both → the same 503
  body). Drop the blanket `mariadb.Error` registration so `ProgrammingError`/
  `IntegrityError` propagate to FastAPI's default 500.
- Keep the response body shape (`{"status":"error","database":"down","detail":
  "database unavailable"}`) and the log line.

### Stage 5 — Tests (§6) and Stage 6 — Docs (§7).

---

## 6. Testing plan

New: `backend/tests/api/test_days.py`. Reuse the `app`/`client` fixtures pattern
from `test_health.py` (fresh `create_app()`, `dependency_overrides.clear()` on
teardown).

**Schema-contract oracle (offline, the most important test):**

- Load `tests/fixtures/bundle/golden_bundle_2026-02-27.json`, validate it through
  `BundleResponse.model_validate(golden)`, then assert
  `model.model_dump(mode="json")` **equals the golden JSON** (no dropped or
  mutated fields). This pins the Pydantic contract to the builder's output and
  fails loudly on drift — the schema analogue of the golden bundle test.

**Endpoint tests (offline, `get_db` overridden / `build_bundle` patched):**

- `GET /days/{date}/bundle`: monkeypatch `routers.days.build_bundle` to return a
  small hand-built bundle (or the golden dict); assert 200 and body matches the
  serialized bundle. Assert a bad date (`/days/2026-13-99/bundle`) → 422.
- `GET /days/{date}/summary`: assert it returns exactly the bundle's `summary`.
- `GET /days`: monkeypatch `queries.fetch_days_with_data` (or override `get_db`
  with a stub whose `query` returns canned rows) and assert the
  `[{date, sources}]` shape and ordering.
- `GET /openapi.json`: assert `components.schemas` now contains `BundleResponse`,
  `Summary`, and `DayIndexEntry`.
- **DB-error mapping:** override `get_db` to raise `mariadb.OperationalError` →
  503; override to raise `mariadb.ProgrammingError` → **500** (verifies D6
  narrowing).

**DB integration (`@pytest.mark.db`):**

- Seed the canonical day (or rely on the dev/test DB state) and hit
  `/days/{date}/bundle` with the real `get_db`; assert 200 and
  `bundle_version == "v1"`. Hit `/days` and assert the seeded day appears with
  correct `sources`. Use `_db_ready`; auto-skip when `daystar_test` is absent.
- An empty-but-valid day → `/days/{date}/bundle` returns 200 with all `sources`
  false (D5).

**Guarantees to re-verify:** `pytest`, `pytest -m db`, `MARIADB_PORT=1 pytest`
(offline), and `ruff check . && ruff format --check .` all green.

---

## 7. Documentation

- **`docs/bundle-contract.md`** — add a short note that the contract is now
  enforced by `daystar/api/schemas.py:BundleResponse` and exposed via OpenAPI;
  the markdown stays the human-readable source, the Pydantic model the machine one.
- **`docs/api.md`** — document the new endpoints (`/days`, `/days/{date}/bundle`,
  `/days/{date}/summary`), the on-demand/full-payload serving model (D1/D2), the
  date path-param 422 behavior, and the narrowed DB-error convention (D6).
- **`CLAUDE.md`** — update the API section: list the data routers and that the
  bundle is served on demand via `build_bundle(date, session=db)`; note the
  `BundleResponse` contract + golden-oracle test.
- **`docs/HANDOFF.md`** — tick Phase 8 items 2–4; note the remaining open
  questions (auth/CORS hardening, payload granularity if the day view gets heavy,
  build+cache) and that the frontend can now codegen TS types from `/openapi.json`.

---

## 8. Risks & notes

- **Schema/builder drift.** The §6 golden round-trip is the guard. If Pydantic
  serialization differs from `serialize_for_json` (datetime microseconds, float
  formatting, key order — order is not semantically significant for JSON equality
  if compared as parsed objects), normalize the comparison by parsing both sides
  to objects rather than string-comparing, and add a field serializer only if a
  real value mismatch appears. Do **not** regenerate the golden or change the
  builder to satisfy the model.
- **`extra="allow"` is load-bearing.** It guarantees the API never silently drops
  a bundle field the model didn't enumerate. Keep it on every permissive
  (event/metrics) model; the round-trip test enforces this.
- **Empty-day semantics (D5).** Returning 200 for any valid date is the
  recommendation. If you prefer 404 for days with no data, add a presence check
  (reuse `fetch_days_with_data` or a single-day `EXISTS`) in `get_day_bundle` and
  raise `HTTPException(404)` — note it costs an extra query per bundle request.
- **`/days` cost.** The `UNION ALL` scan is fine at personal scale; every branch
  hits an indexed `day` column. Revisit only if day counts grow large.
- **Summary endpoint builds the whole bundle.** Acceptable (the build is cheap and
  on one connection). If it ever matters, add a summary-only build path later;
  don't optimize now.

---

## 9. Definition of done

- [ ] `fetch_days_with_data(session)` in `bundler/queries.py`.
- [ ] `BundleResponse` + `Summary` + `DayIndexEntry` (and sub-models) in
      `api/schemas.py`; top-level/summary strict, payloads `extra="allow"`.
- [ ] `routers/days.py` with `/days`, `/days/{date}/bundle`,
      `/days/{date}/summary`; registered in `main.py`.
- [ ] Error handler narrowed to `OperationalError`/`InterfaceError` → 503.
- [ ] Golden round-trip schema test + endpoint tests (incl. 422 and 503/500
      mapping) + `@pytest.mark.db` live tests.
- [ ] `pytest`, `pytest -m db`, `MARIADB_PORT=1 pytest`, and ruff all green;
      `/openapi.json` exposes the new schemas.
- [ ] Docs updated (`bundle-contract.md`, `api.md`, `CLAUDE.md`, `HANDOFF.md`).

---

## 10. Out of scope / next

- React/Vite frontend consuming these endpoints + TS types codegen'd from OpenAPI.
- Auth + CORS hardening for any non-localhost deploy.
- Build+cache / serving prebuilt bundles, ETags, `/days` pagination — only if
  on-demand proves too slow (unlikely at single-user scale).
