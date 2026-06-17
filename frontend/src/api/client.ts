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

// Contract types, re-exported from the codegen'd OpenAPI schemas so the rest of
// the app imports from one place and stays locked to BundleResponse.
export type DayIndexEntry = components['schemas']['DayIndexEntry']
export type BundleResponse = components['schemas']['BundleResponse']
export type Summary = components['schemas']['Summary']

export const api = {
  /** GET /days — ordered index of circadian days that have data. */
  listDays: () => getJson<DayIndexEntry[]>('/days'),
  /** GET /days/{day}/bundle — the full v1 bundle for one day. */
  getBundle: (day: string) => getJson<BundleResponse>(`/days/${day}/bundle`),
  /** GET /days/{day}/summary — just the derived summary block. */
  getSummary: (day: string) => getJson<Summary>(`/days/${day}/summary`),
}
