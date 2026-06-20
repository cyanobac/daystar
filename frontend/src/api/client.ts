import type { components } from './types.gen'

// All requests go through the Vite dev proxy at /api (see vite.config.ts), so the
// browser stays same-origin. In a future non-dev build this base can come from an
// env var; for now the proxy prefix is the only thing the app needs to know.
const API_BASE = '/api'

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`)
  if (!res.ok) {
    throw new ApiError(res.status, `GET ${path} failed: ${res.status} ${res.statusText}`)
  }
  return (await res.json()) as T
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    throw new ApiError(res.status, `POST ${path} failed: ${res.status} ${res.statusText}`)
  }
  return (await res.json()) as T
}

async function putJson<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    throw new ApiError(res.status, `PUT ${path} failed: ${res.status} ${res.statusText}`)
  }
  return (await res.json()) as T
}

async function deleteJson(path: string): Promise<void> {
  const res = await fetch(`${API_BASE}${path}`, { method: 'DELETE' })
  if (!res.ok) {
    throw new ApiError(res.status, `DELETE ${path} failed: ${res.status} ${res.statusText}`)
  }
}

// Contract types, re-exported from the codegen'd OpenAPI schemas so the rest of
// the app imports from one place and stays locked to BundleResponse.
export type DayIndexEntry = components['schemas']['DayIndexEntry']
export type BundleResponse = components['schemas']['BundleResponse']
export type Summary = components['schemas']['Summary']
export type FoodEventDTO = components['schemas']['FoodEventDTO']
export type FoodTypeDTO = components['schemas']['FoodTypeDTO']
export type FoodCreateRequest = components['schemas']['FoodCreateRequest']
export type WorkSessionDTO = components['schemas']['WorkSessionDTO']
export type WorkTypeDTO = components['schemas']['WorkTypeDTO']
export type WorkCreateRequest = components['schemas']['WorkCreateRequest']
export type NoteDTO = components['schemas']['NoteDTO']
export type NoteCreateRequest = components['schemas']['NoteCreateRequest']
export type EnsureStatusResponse = components['schemas']['EnsureStatusResponse']

export const api = {
  /** GET /days — ordered index of circadian days that have data. */
  listDays: () => getJson<DayIndexEntry[]>('/days'),
  /** GET /days/{day}/bundle — the full v1 bundle for one day. */
  getBundle: (day: string) => getJson<BundleResponse>(`/days/${day}/bundle`),
  /** GET /days/{day}/summary — just the derived summary block. */
  getSummary: (day: string) => getJson<Summary>(`/days/${day}/summary`),
  /** POST /days/{day}/ensure — start a background assemble+import for a day. */
  ensureDay: (day: string, force = false) =>
    postJson<EnsureStatusResponse>(`/days/${day}/ensure`, { force }),
  /** GET /days/{day}/ensure — poll the on-demand fetch job's status. */
  getEnsureStatus: (day: string) =>
    getJson<EnsureStatusResponse>(`/days/${day}/ensure`),
  /** GET /food-types — the food catalog, ordered food_type, food_name. */
  getFoodTypes: () => getJson<FoodTypeDTO[]>('/food-types'),
  /** GET /foods — recent food events, newest first, paged by limit/offset. */
  getRecentFoods: (limit: number, offset: number) =>
    getJson<FoodEventDTO[]>(`/foods?limit=${limit}&offset=${offset}`),
  /** POST /foods — log one food event. */
  createFood: (body: FoodCreateRequest) => postJson<FoodEventDTO>('/foods', body),
  /** PUT /foods/{id} — replace one food event's fields. */
  updateFood: (id: number, body: FoodCreateRequest) =>
    putJson<FoodEventDTO>(`/foods/${id}`, body),
  /** DELETE /foods/{id} — remove one food event. */
  deleteFood: (id: number) => deleteJson(`/foods/${id}`),
  /** GET /work-types — the work catalog, ordered by item. */
  getWorkTypes: () => getJson<WorkTypeDTO[]>('/work-types'),
  /** GET /work-sessions — recent work sessions, newest first, paged. */
  getRecentWorkSessions: (limit: number, offset: number) =>
    getJson<WorkSessionDTO[]>(`/work-sessions?limit=${limit}&offset=${offset}`),
  /** GET /work-sessions/open — the currently-open session, or null. */
  getOpenWorkSession: () => getJson<WorkSessionDTO | null>('/work-sessions/open'),
  /** POST /work-sessions — log one work session. */
  createWorkSession: (body: WorkCreateRequest) =>
    postJson<WorkSessionDTO>('/work-sessions', body),
  /** PUT /work-sessions/{id} — replace one work session's fields. */
  updateWorkSession: (id: number, body: WorkCreateRequest) =>
    putJson<WorkSessionDTO>(`/work-sessions/${id}`, body),
  /** DELETE /work-sessions/{id} — remove one work session. */
  deleteWorkSession: (id: number) => deleteJson(`/work-sessions/${id}`),
  /** GET /notes — recent notes, newest first, paged by limit/offset. */
  getRecentNotes: (limit: number, offset: number) =>
    getJson<NoteDTO[]>(`/notes?limit=${limit}&offset=${offset}`),
  /** POST /notes — log one note. */
  createNote: (body: NoteCreateRequest) => postJson<NoteDTO>('/notes', body),
  /** PUT /notes/{id} — replace one note's fields. */
  updateNote: (id: number, body: NoteCreateRequest) => putJson<NoteDTO>(`/notes/${id}`, body),
  /** DELETE /notes/{id} — remove one note. */
  deleteNote: (id: number) => deleteJson(`/notes/${id}`),
}
