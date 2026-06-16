# Daystar — Session Handoff

_Last updated: 2026-06-15_

Running log to resume the Nightstar→Daystar rebuild between sessions. The
authoritative architecture reference is `CLAUDE.md`; this file is the "where we
left off and what's next" note.

## Status

Phases 1–5 (and 7) complete; Phase 6 (tests + CI) started. Both Oura and Apple
pipelines are decoupled and verified end-to-end against the dev DB with real
data. A **Phase 7 bundler** now builds semantic per-day JSON bundles from
the imported DB state -- intended to be ingested by a future renderer.
A **3rd data source** (OCR'd Oura "Daytime Stress" zone CSVs → `stress_samples`,
`daystar-import-stress`) is now imported and wired into the bundle
(`timeseries.stress_samples` + derived `summary.stress`).
The codebase is the `daystar` package under `backend/`.

### Commits this rebuild (newest first)
- `       ` Phase 7 — initial bundler adaptation from Nightstar.
- `b303526` Phase 6 starter — pytest scaffold + CI; made schema.sql database-agnostic
- `ff1036c` Phase 5 — pruned dead Nightstar relic modules/functions
- `93fa58a` Phase 4B — decoupled Oura/Apple into per-source pipelines
- `e6ba9aa` Phase 4A — split daily_metrics into per-source tables; schema applier
- `70f0a74` Phase 3 — print() → logging
- `0ddca9c` DB host + assembler path fixes
- `1a8c611` Phases 1 & 2 — packaging + P0 bug fixes

## How to run (from `backend/`, venv active)

```bash
docker compose up -d                              # MariaDB on host port 3307
python -m daystar.assembler.oura --force <DAY>    # -> assemblies/oura/
python -m daystar.importer.oura  --force <DAY>    # -> DB (sleeps, sessions, oura_metrics)
python -m daystar.assembler.apple --force <DAY>   # -> assemblies/apple/ (needs files in workouts/)
python -m daystar.importer.apple  --force <DAY>   # -> DB (workouts, apple_metrics, daily_hr_samples)
python -m daystar.bundler.build --summary <DAY>   # -> bundles/bundle_<DAY>.json
python -m daystar.bundler.build --force <START> <END>
python -m daystar.tools.apply_schema              # apply schema.sql to the configured DB
pytest                                            # offline unit tests
pytest -m db                                      # DB tests (need daystar_test; auto-skip otherwise)
```

## Environment facts

- `.env` lives at the **repo root** (not `backend/`); `config.py` finds it via `load_dotenv`.
- DB connects over TCP to **`127.0.0.1:3307`** (host `localhost` would use a unix socket — don't change it back).
- `daystar_dev` is the dev DB; **`daystar_test`** is provisioned on the same docker MariaDB for DB tests (daystar_user granted). `conftest.py` forces `MARIADB_DATABASE=daystar_test` so tests can't touch dev data.
- Commit attribution is disabled (`includeCoAuthoredBy: false` in user settings) — keep commits free of Co-Authored-By / "Generated with" trailers.
- A real Apple export exists at `backend/workouts/workouts_2025-03-25.json` (and other 2025 days) for exercising the Apple pipeline.
- `2026-02-27` is the current canonical bundle-validation day: it has both Oura and Apple data and is the best live sample for inspecting bundle shape.

## What's next (prioritized)

1. **Grow the test suite** (the scaffold is ready; `db_cursor` fixture rolls back):
   - ✅ `common` timestamp/time-series normalization (`to_naive_local`,
     `normalize_timeseries_array`, `normalize_hr_array`, `normalize_daily_hr_block`,
     `serialize_for_json`) — `tests/unit/assembler/test_common.py`.
   - ✅ `metrics_helpers` per-source builders + `parse_any_timestamp` +
     `extract_daily_hr_samples` circadian bucketing — `tests/unit/importer/test_metrics_helpers.py`.
   - ✅ `import_oura_metrics` / `import_apple_metrics` upsert idempotency, `--force`
     deletes, empty-row skip, and `daily_hr_samples` side-write — DB test
     `tests/db/test_import_metrics.py` (uses `db_cursor`).
   - ✅ Golden fixtures + assembler-level tests:
     - Oura raw API responses for the **2026-06-04** circadian day captured under
       `tests/fixtures/oura/` (`sleep/session/daily_readiness/daily_stress.json`) —
       a rich day (overnight + nap + a sleep waking 00:13 that keys back to 06-03 +
       an end+1 crossover). `tests/unit/assembler/test_fetch_oura_golden.py` patches
       `fetch_oura_range` with these and asserts the wake-/start-time bucketing.
     - Apple `workouts_2025-03-25.json` (walking workout + 524 daily HR samples)
       copied to `tests/fixtures/apple/`; `test_fetch_apple_golden.py` runs the
       workout/daily_hr loaders against it fully offline.
     - To re-capture the Oura fixtures: `fetch_oura_range(<endpoint>, date(2026,6,3),
       date(2026,6,5))` for each of the four endpoints, dump `{"data": [...]}`.
     - Note: these fixtures contain real biometric values for those days (committed
       intentionally as the golden reference).
   - ✅ Bundler query/summary shaping tests: `tests/unit/bundler/test_queries.py`
     (JSON-decode path + the sleep `motion_array` regression) and
     `test_summary.py` (enriched `summary.sleep` architecture).
   - ✅ ruff (lint + format) configured in `backend/pyproject.toml` and gated in
     CI (`ruff check .` + `ruff format --check .`); the codebase is formatted.
   - Note: `parse_any_timestamp`'s manual Z-stripping / strptime fallbacks are dead
     code on Python 3.12 (`datetime.fromisoformat` handles `Z` + offsets + fractional
     seconds natively, returning *aware* datetimes); the tests characterize this.
2. **Phase 7 — bundle contract hardening**: ✅ largely done — event/series fields settled, HR/HRV merge decided (Option C), and a **golden bundle snapshot** now pins the full v1 shape (`tests/unit/bundler/test_golden_bundle.py` + `tests/fixtures/bundle/golden_bundle_2026-02-27.json`; regenerate with `DAYSTAR_REGEN_GOLDEN=1`). The contract is written up in `docs/bundle-contract.md`. Remaining optional: the deferred backend-side merged `timeseries.hr` lane (only if a 2nd client needs it).
   - **Bundler review (done):** most of Pass B was already implemented — DTO
     normalization (`normalize.py`), primary/nap/carryover classification by id,
     source flags, and `hr`/`hrv` series wrapping. The committed-looking
     `backend/bundles/bundle_2026-02-26.json` is a **gitignored local artifact**
     and was stale (pre-`normalize.py`); regenerate with
     `python -m daystar.bundler.build --force <DAY>` rather than trusting it.
   - **Done in part (a):** fixed the sleep `motion_array` corruption (TEXT digit
     string was being JSON-parsed into a giant int; now left raw, like
     `hypnogram`) and enriched `summary.sleep` with `primary_window`,
     `primary_stage_minutes`, efficiency, and avg/lowest HR/HRV.
   - **Part (b) decisions:**
     - **✅ Sleep motion/hypnogram → JSON series (DONE).** Both were
       30-second-epoch strings of codes `1–4` (Oura `sleep_phase_30_sec` /
       `movement_30_sec`) stored as bare TEXT, losing the epoch interval and
       (for motion) being mangled into a giant int by the JSON decoder.
       `assembler/fetch_oura.py:build_phase_series` now parses them into
       `{interval, items: [int|null], timestamp}` (30s preferred over 5-min,
       anchored at `bedtime_start`); `import_sleeps` json.dumps them; schema
       `motion_array`/`hypnogram` are now JSON columns; the bundler decodes all
       four series uniformly and exposes them as `series.{hr,hrv,motion,stages}`
       (top-level `hypnogram` removed). Stage codes are kept raw ints — legend
       `1=deep, 2=light, 3=rem, 4=awake` (verify against
       `docs/api-notes/oura.md` before any UI relies on it). **Migration:** dev
       DB columns were ALTERed to JSON after nulling the stale strings; the
       `daystar_test` `sleeps` table was dropped so `db_ready` recreates it. To
       refresh real days, re-assemble + re-import (`--force`) — un-re-imported
       days have null motion/stages until then.
     - **✅ Physiology summary = day-level scalars, HR + HRV (DONE).**
       `summary.build_physiology_summary` (wired into `build_summary`) emits
       `physiology.{hr,hrv}` + `hrv_sdnn_daily` (+ `daily_hr_sample_count`).
     - **✅ HR for the frontend — Option C, merge in the renderer (DONE/locked).**
       The bundle ships per-event `series.hr`/`hrv` + the `apple_daily` background
       (`timeseries.daily_hr_samples`) and the renderer composes the full-day HR
       panel (background base + event overlays, precedence
       `oura_session > apple_workout > oura_sleep > apple_daily`); the per-event
       view renders an event's series directly; y-axis from
       `summary.physiology.{hr,hrv}.min/max`. No pre-merged lane (would be
       redundant HR; can't replace per-event series since HRV is per-event only).
       Each `series` now carries a `source` label + `interval_seconds` for
       precedence. Full contract written up in **`docs/bundle-contract.md`**. A
       backend-side merged `timeseries.hr` stays deferred unless a 2nd client
       needs the identical merged series.
       - `physiology.hr = {min, max, avg}`: `min`/`max` over the **union** of
         all HR observations (Apple background samples + sleep/session/workout
         arrays); `avg` from **Apple background daily samples only** (evenly
         spaced → unbiased baseline; averaging the union would bias toward the
         densest source). The real time-weighted avg belongs to the future
         merged series.
       - `physiology.hrv = {min, max, avg}` over **Oura sleep + session HRV
         arrays** (the only HRV traces). Surface Apple's daily SDNN separately as
         `physiology.hrv_sdnn_daily` (= `apple_hrv_sdnn`) — do not fold a lone
         scalar into a distribution.
       - **Apple HRV finding:** the Apple export carries HRV only as a single
         daily `hrvSDNN` scalar (already in `apple_metrics.apple_hrv_sdnn`).
         There is **no Apple HRV timeseries**.
       - The merged "highest-resolution-wins" HR lane (event HR preferred over
         Apple background where they overlap) stays a deferred derived
         `timeseries.hr` field, built after the basic bundle is stable.
     - **Keep `sleep.primary_id` id-based design.** `sleep.all` stays the single
       canonical, chronologically-sorted list; `primary_id`/`nap_ids`/
       `carryover_ids` index into it (no duplication / no drift). Resolution in
       React is one line. Escape hatch if it proves annoying in the UI: embed
       resolved objects and drop `all`.
   - **Stress Levels (3rd data source) — ✅ IMPLEMENTED** (schema `stress_samples`,
     `daystar/importer/stress.py` / `daystar-import-stress`, bundle
     `timeseries.stress_samples` + `summary.stress`, `sources.stress` flag; 20
     historical charts backfilled 2026-02-07→03-01; unit+DB tests added). Design
     as built:
     - **Source:** 15-min "Daytime Stress" zones are not in the Oura API; the
       user OCRs app screenshots (OpenCV dots + tesseract for chart start/end)
       into `backend/stresscharts/stress_zones_YYYY-MM-DD.csv` (`timestamp,zone`;
       zones `stressed|engaged|relaxed|restored`). Ad-hoc/async, historical
       backfill. The CSV *is* the assembled artifact — no API/assemble step.
     - **Key fact:** a chart spans the 04:00 boundary (e.g. the 02-19 file runs
       14:00 02-19 → 04:45 02-20), so one file feeds two circadian days and one
       circadian day draws from two files. Bucket **per point** via
       `core/circadian.find_circadian_day(ts, None)` (same rule as
       `daily_hr_samples`), never per-chart.
     - **Schema: one table, derive the rest.** New `stress_samples`
       (`id, day, sample_ts, zone, source`, `UNIQUE(sample_ts)`), modeled on
       `daily_hr_samples`. **Drop** the Nightstar trio `daily_stress` /
       `daily_stress_bins` / `daily_stress_summary` (redundant raw-vs-bins +
       renderer-coupled materialized bins/summary; one was already obsolete in
       Nightstar).
     - **Importer:** new single stage `daystar/importer/stress.py` (console
       `daystar-import-stress`), reads the CSVs, follows `parse_pipeline_flags`.
       **Idempotent additive upsert on `sample_ts`, last-wins**
       (`ON DUPLICATE KEY UPDATE zone=VALUES(zone)`) — NO destructive
       delete-by-day (a day spans two files), and last-wins resolves duplicate
       OCR timestamps + re-OCR corrections. Reuse only Nightstar's per-point
       split logic, not its code (it hardcodes root creds, materializes bins,
       and deletes by day).
     - **Bundle contract:** drop the always-empty `timeseries.stress_bins` /
       `stress_summary`; add `timeseries.stress_samples` (raw points, like
       `daily_hr_samples`) + derived `summary.stress`
       (`{sample_count, zone_minutes:{…}, dominant_zone, transition_count,
       coverage_minutes}`) computed in `summary.py`. Binning is a frontend
       concern, never stored.
     - Oura's own `oura_metrics.stress_high` / `recovery_high` are a separate
       complementary signal and stay as-is.
3. **Phase 8 — API groundwork** before the React/Vite frontend: FastAPI + Pydantic contract, a repository/query layer, and a pooled/request-scoped DB connection to replace the connection-per-query in `core/database.py`. The bundle builder is the first consumer that will benefit from that refactor; add a real injection seam there (today the only test seam is env vars).

## Gotchas / things to remember

- `schema.sql` is now **database-agnostic** (no `CREATE DATABASE`/`USE`) — the connection selects the DB. Don't reintroduce a hardcoded `USE`.
- Circadian day = 04:00→04:00. Sleep keyed by **wake** time, sessions/workouts by **start** time (`core/circadian.py`). Every event table has a denormalized `day DATE`.
- `fetch_sleep`/`fetch_sessions` results dicts span `start … end+1` (crossover day); keep guards and dict init in sync (Phase 2 off-by-one, now covered by a test).
- Bundles live in `backend/bundles/`. They are DB-derived, cross-source artifacts and should stay semantic/timestamp-based rather than renderer-specific.
- First GitHub Actions run: confirm the MariaDB **service container comes up healthy** and the `db` job's env creds match what `conftest` expects.
