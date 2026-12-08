// 类型定义：与 backend/app/models/schemas.py 保持一致

export interface Location {
  longitude: number
  latitude: number
}

/** 高德 POI 原始信息 */
export interface POIInfo {
  id: string
  name: string
  type: string
  address: string
  location: Location
  tel?: string | null
  rating?: number | null
  cost?: number | null
  photos: string[]
}

export interface Attraction {
  name: string
  address: string
  location: Location
  visit_duration: number
  description: string
  category: string
  rating?: number | null
  photos: string[]
  poi_id: string
  image_url?: string | null
  ticket_price: number
}

export type MealType = 'breakfast' | 'lunch' | 'dinner' | 'snack'

export interface Meal {
  type: MealType
  name: string
  address?: string | null
  location?: Location | null
  description?: string | null
  estimated_cost: number
}

export interface Hotel {
  name: string
  address: string
  location?: Location | null
  price_range: string
  rating: string
  distance: string
  type: string
  estimated_cost: number
  tel?: string | null
  poi_id: string
}

export interface Budget {
  total_attractions: number
  total_hotels: number
  total_meals: number
  total_transportation: number
  total: number
  currency: string
}

export interface DayPlan {
  date: string
  day_index: number
  description: string
  transportation: string
  accommodation: string
  hotel?: Hotel | null
  attractions: Attraction[]
  meals: Meal[]
  tips: string[]
}

export interface WeatherInfo {
  date: string
  day_weather: string
  night_weather: string
  day_temp: number
  night_temp: number
  wind_direction: string
  wind_power: string
}

/** 行程生成元数据（后端回填的诊断信息） */
export interface TripPlanMeta {
  engine?: string
  attractions_available?: number
  hotels_available?: number
  weather_days?: number
  request_id?: string
  warnings?: string[]
  elapsed_ms?: number
}

export interface TripPlan {
  city: string
  start_date: string
  end_date: string
  days: DayPlan[]
  weather_info: WeatherInfo[]
  overall_suggestions: string
  budget?: Budget | null
  meta: TripPlanMeta
}

export interface TripFormData {
  city: string
  start_date: string
  end_date: string
  transportation: string
  accommodation: string
  preferences: string[]
  free_text_input: string
}

export interface TripPlanResponse {
  success: boolean
  message: string
  data?: TripPlan | null
  request_id?: string | null
}

export interface POISearchResponse {
  success: boolean
  message: string
  data: POIInfo[]
}

export interface PhotoResponse {
  success: boolean
  message: string
  data: {
    name?: string
    photo_url?: string | null
  }
}

export interface RouteInfo {
  distance: number
  duration: number
  route_type: string
  description: string
  /** 沿真实道路的路径点 [经度, 纬度] */
  polyline?: [number, number][]
}

export interface RouteResponse {
  success: boolean
  message: string
  data?: RouteInfo | null
}

/** 一天行程中相邻两个景点之间的一段路线 */
export interface RouteSegment {
  distance: number
  duration: number
  polyline: [number, number][]
}

/** 一天行程的完整路线（后端把当天景点串联后的结果） */
export interface DayRouteInfo {
  route_type: string
  distance: number
  duration: number
  polyline: [number, number][]
  segments: RouteSegment[]
  /** 有分段规划失败，前端应画虚线示意 */
  degraded: boolean
  description: string
}

export interface DayRouteResponse {
  success: boolean
  message: string
  data?: DayRouteInfo | null
}

export type RouteType = 'driving' | 'walking' | 'bicycling'

export interface WeatherResponse {
  success: boolean
  message: string
  data: WeatherInfo[]
}

/** 统一错误响应体 */
export interface ApiErrorBody {
  success?: false
  code?: string
  message?: string
  detail?: unknown
  request_id?: string | null
}

/** SSE 进度事件 */
export interface ProgressEvent {
  type: 'progress'
  stage: string
  message: string
  progress: number
  data: {
    completed?: string[]
    request_id?: string
    elapsed_ms?: number
  }
}

export interface ResultEvent {
  type: 'result'
  data: TripPlan
}

export interface ErrorEvent {
  type: 'error'
  message: string
  code?: string
  detail?: unknown
}

export type StreamEvent = ProgressEvent | ResultEvent | ErrorEvent
