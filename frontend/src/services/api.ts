import axios, { AxiosError } from 'axios'
import type { ApiErrorBody, DayRouteInfo, DayRouteResponse, RouteType, StreamEvent, TripFormData, TripPlan } from '@/types'

export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? ''

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 180000,
  headers: { 'Content-Type': 'application/json' },
})

function toError(error: unknown): Error {
  const err = error as AxiosError<ApiErrorBody>
  const body = err.response?.data
  const detail = body?.detail
  const msg = (typeof detail === 'string' ? detail : undefined) ?? body?.message ?? err.message ?? '请求失败'
  return new Error(msg)
}

function parseSSEBlock(block: string): StreamEvent | null {
  const dataLines = block.split('\n').map((l) => l.trimStart()).filter((l) => l.startsWith('data:')).map((l) => l.slice(5).trimStart())
  const raw = dataLines.join('\n')
  if (!raw || raw === '{}') return null
  try { return JSON.parse(raw) as StreamEvent } catch { return null }
}

export async function streamTripPlan(formData: TripFormData, onEvent: (event: StreamEvent) => void, signal?: AbortSignal): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/trip/plan/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(formData),
    signal,
  })
  if (!response.ok) {
    let message = `请求失败（HTTP ${response.status}）`
    try {
      const body = (await response.json()) as ApiErrorBody
      message = body.message || (typeof body.detail === 'string' ? body.detail : message)
    } catch { /* ignore */ }
    throw new Error(message)
  }
  if (!response.body) throw new Error('浏览器不支持流式响应')

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let idx = buffer.indexOf('\n\n')
      while (idx !== -1) {
        const parsed = parseSSEBlock(buffer.slice(0, idx))
        if (parsed) onEvent(parsed)
        buffer = buffer.slice(idx + 2)
        idx = buffer.indexOf('\n\n')
      }
    }
  } finally {
    reader.releaseLock()
  }
}

export async function fetchDayRoute(
  waypoints: Array<{ longitude: number; latitude: number }>,
  routeType: RouteType = 'walking',
  signal?: AbortSignal,
): Promise<DayRouteInfo | null> {
  try {
    const res = await apiClient.post<DayRouteResponse>(
      '/api/map/day-route',
      { waypoints: waypoints.map((i) => ({ longitude: i.longitude, latitude: i.latitude })), route_type: routeType },
      { signal },
    )
    return res.data.data ?? null
  } catch (error) {
    throw toError(error)
  }
}

export function cacheTripPlan(plan: TripPlan): void {
  sessionStorage.setItem('tripPlan', JSON.stringify(plan))
}

export function readCachedTripPlan(): TripPlan | null {
  try {
    const raw = sessionStorage.getItem('tripPlan')
    return raw ? (JSON.parse(raw) as TripPlan) : null
  } catch { return null }
}

export default apiClient
