# Daystar frontend

A single-user web UI for the Daystar bundle API (React + Vite + TypeScript +
ECharts). See `../docs/plans/frontend/phase1_spec.md` for the Phase 1 design and
milestones.

## Run locally

The frontend talks to the FastAPI backend through Vite's dev proxy (`/api/*` →
`127.0.0.1:8000`), so start the backend first:

```bash
# from repo root
docker compose up -d            # MariaDB on 3307
cd backend && daystar-api       # FastAPI on 127.0.0.1:8000

# in another shell
cd frontend
npm install
npm run dev                     # http://localhost:5173
```

Point the proxy elsewhere with `VITE_API_TARGET` if the API isn't on `:8000`.

## Scripts

- `npm run dev` — dev server with HMR.
- `npm run build` — type-check (`tsc -b`) + production build.
- `npm run test` — vitest unit tests.
- `npm run gen:types` — regenerate `src/api/types.gen.ts` from the live API's
  `/openapi.json`. **Run this whenever the bundle/API contract changes**; the
  generated file is committed and the app imports its types from it, so the
  frontend stays locked to `BundleResponse`. (Requires the backend running.)

## Layout

```
src/
  api/        client.ts, queries.ts (TanStack hooks), types.gen.ts (generated)
  viewmodel/  bundle -> ECharts numeric-offset transforms (added per milestone)
  chart/      buildDayOption.ts, DayTimeline.tsx
  components/  hooks/  theme/
```
