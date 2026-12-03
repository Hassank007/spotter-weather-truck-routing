import type { Place, TripPlan, TripRequest } from './types'

export class ApiError extends Error {}

async function parse<T>(resp: Response): Promise<T> {
  let body: unknown = null
  try {
    body = await resp.json()
  } catch {
    // fall through to the generic message below
  }
  if (!resp.ok) {
    throw new ApiError(describeError(body) ?? `Request failed (${resp.status}). Please try again.`)
  }
  return body as T
}

/** Turn DRF error bodies ({detail} or {field: [msg]}) into one readable sentence. */
function describeError(body: unknown): string | null {
  if (!body || typeof body !== 'object') return null
  const b = body as Record<string, unknown>
  if (typeof b.detail === 'string') return b.detail
  const parts: string[] = []
  const walk = (value: unknown, path: string) => {
    if (typeof value === 'string')
      parts.push(path && !value.toLowerCase().includes(path.toLowerCase()) ? `${path}: ${value}` : value)
    else if (Array.isArray(value)) value.forEach((v) => walk(v, path))
    else if (value && typeof value === 'object')
      Object.entries(value).forEach(([k, v]) => walk(v, k === 'non_field_errors' ? path : k.replace('_', ' ')))
  }
  walk(b, '')
  return parts.length ? parts.join(' ') : null
}

export async function searchPlaces(query: string, signal: AbortSignal): Promise<Place[]> {
  const resp = await fetch(`/api/geocode/?q=${encodeURIComponent(query)}`, { signal })
  return (await parse<{ results: Place[] }>(resp)).results
}

export async function planTrip(req: TripRequest, signal?: AbortSignal): Promise<TripPlan> {
  const resp = await fetch('/api/plan/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
    signal,
  })
  return parse<TripPlan>(resp)
}
