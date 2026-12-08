import axios, { AxiosError } from 'axios'
import type {
  ApiErrorBody,
  DayRouteInfo,
  DayRouteResponse,
  PhotoResponse,
  RouteType,
  StreamEvent,
  TripFormData,
  TripPlan,
  TripPlanResponse
} from '@/types'

/**
 * 后端地址。
 *
 * 默认走相对路径（空字符串），由 Vite dev server 的 `/api` 代理转发到
 * 后端；生产环境由 Nginx 等反向代理转发。这样换域名/端口无需改代码，
 * 也避免了旧版把 `http://localhost:8000` 硬编码进构建产物。
 */
export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? ''

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 180000,
  headers: { 'Content-Type': 'application/json' }
})

/** 从 axios 错误里提取后端的统一错误信息 */
function toError(error: unknown): Error {
  const axiosError = error as AxiosError<ApiErrorBody>
  const body = axiosError.response?.data
  const detail = body?.detail
  const message =
    (typeof detail === 'string' ? detail : undefined) ??
    body?.message ??
    axiosError.message ??
    '请求失败'
  const wrapped = new Error(message)
  ;(wrapped as Error & { code?: string; status?: number }).code = body?.code
  ;(wrapped as Error & { code?: string; status?: number }).status =
    axiosError.response?.status
  return wrapped
}

/** 生成旅行计划（一次性返回，非流式） */
export async function generateTripPlan(
  formData: TripFormData
): Promise<TripPlanResponse> {
  try {
    const response = await apiClient.post<TripPlanResponse>(
      '/api/trip/plan',
      formData
    )
    return response.data
  } catch (error) {
    throw toError(error)
  }
}

/**
 * 以 SSE 流式生成旅行计划。
 *
 * 用 `fetch` + `ReadableStream` 而不是 `EventSource`：EventSource 只支持
 * GET 且无法发送请求体，而规划请求需要 POST 一个 JSON。
 *
 * @param formData 表单数据
 * @param onEvent  每收到一个事件回调一次
 * @param signal   用于取消（组件卸载时 abort）
 */
export async function streamTripPlan(
  formData: TripFormData,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal
): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/trip/plan/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(formData),
    signal
  })

  if (!response.ok) {
    let message = `请求失败（HTTP ${response.status}）`
    try {
      const body = (await response.json()) as ApiErrorBody & {
        detail?: unknown
      }
      if (typeof body.detail === 'string') message = body.detail
      else if (body.message) message = body.message
      else if (Array.isArray(body.detail)) {
        message = '请求参数不合法，请检查输入'
      }
    } catch {
      /* 响应体不是 JSON，保留默认文案 */
    }
    throw new Error(message)
  }

  if (!response.body) {
    throw new Error('浏览器不支持流式响应')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })

      // SSE 以空行分隔事件块
      let boundary = buffer.indexOf('\n\n')
      while (boundary !== -1) {
        const rawBlock = buffer.slice(0, boundary)
        buffer = buffer.slice(boundary + 2)
        boundary = buffer.indexOf('\n\n')

        const parsed = parseSSEBlock(rawBlock)
        if (parsed) onEvent(parsed)
      }
    }
  } finally {
    reader.releaseLock()
  }
}

/** 解析单个 SSE 事件块，返回其中的 JSON payload */
function parseSSEBlock(block: string): StreamEvent | null {
  const dataLines: string[] = []
  for (const line of block.split('\n')) {
    const trimmed = line.trimStart()
    if (trimmed.startsWith('data:')) {
      dataLines.push(trimmed.slice(5).trimStart())
    }
  }
  if (dataLines.length === 0) return null

  const raw = dataLines.join('\n')
  if (!raw || raw === '{}') return null

  try {
    return JSON.parse(raw) as StreamEvent
  } catch {
    return null
  }
}

/**
 * 按天规划路线：把当天景点按游览顺序一次提交，拿回沿真实道路的 polyline。
 *
 * 为什么批量而不是前端逐段调用：高德个人 key 约 3 QPS，一天 3-4 个景点
 * 并发发 3 个请求必然撞限流；后端已有全局限速与分段缓存，切天时也能复用。
 *
 * @param waypoints 当天景点坐标，按游览顺序
 * @param routeType 出行方式，默认步行
 * @param signal    用于取消（切换天数时 abort 上一次请求）
 */
export async function fetchDayRoute(
  waypoints: Array<{ longitude: number; latitude: number }>,
  routeType: RouteType = 'walking',
  signal?: AbortSignal
): Promise<DayRouteInfo | null> {
  try {
    const response = await apiClient.post<DayRouteResponse>(
      '/api/map/day-route',
      {
        waypoints: waypoints.map((item) => ({
          longitude: item.longitude,
          latitude: item.latitude
        })),
        route_type: routeType
      },
      { signal }
    )
    return response.data.data ?? null
  } catch (error) {
    throw toError(error)
  }
}

/** 查询景点图片（失败返回 null，不阻塞渲染） */
export async function fetchAttractionPhoto(name: string): Promise<string | null> {
  try {
    const response = await apiClient.get<PhotoResponse>('/api/poi/photo', {
      params: { name },
      timeout: 15000
    })
    return response.data.data.photo_url ?? null
  } catch {
    return null
  }
}

/** 健康检查 */
export async function healthCheck(): Promise<{ status: string }> {
  const response = await apiClient.get<{ status: string }>('/health')
  return response.data
}

/** 把 TripPlan 存入 sessionStorage，供结果页读取 */
export function cacheTripPlan(plan: TripPlan): void {
  sessionStorage.setItem('tripPlan', JSON.stringify(plan))
}

/** 从 sessionStorage 读取 TripPlan */
export function readCachedTripPlan(): TripPlan | null {
  const raw = sessionStorage.getItem('tripPlan')
  if (!raw) return null
  try {
    return JSON.parse(raw) as TripPlan
  } catch {
    return null
  }
}

export default apiClient
