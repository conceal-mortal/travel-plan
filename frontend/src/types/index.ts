export interface Location { longitude: number; latitude: number }

export interface Attraction {
  name: string; address: string; location: Location; visit_duration: number
  description: string; category: string; rating?: number | null
  photos: string[]; poi_id: string; image_url?: string | null; ticket_price: number
}

export type MealType = 'breakfast' | 'lunch' | 'dinner' | 'snack'
export interface Meal { type: MealType; name: string; address?: string | null; location?: Location | null; description?: string | null; estimated_cost: number }

export interface Hotel {
  name: string; address: string; location?: Location | null; price_range: string
  rating: string; distance: string; type: string; estimated_cost: number; tel?: string | null; poi_id: string
}

export interface Budget {
  total_attractions: number; total_hotels: number; total_meals: number
  total_transportation: number; total: number; currency: string
}

export interface DayPlan {
  date: string; day_index: number; description: string; transportation: string
  accommodation: string; hotel?: Hotel | null; attractions: Attraction[]; meals: Meal[]; tips: string[]
}

export interface WeatherInfo {
  date: string; day_weather: string; night_weather: string
  day_temp: number; night_temp: number; wind_direction: string; wind_power: string
}

export interface TripPlanMeta {
  engine?: string; attractions_available?: number; hotels_available?: number
  weather_days?: number; request_id?: string; warnings?: string[]; elapsed_ms?: number; cache_hit?: boolean
}

export interface TripPlan {
  city: string; start_date: string; end_date: string; days: DayPlan[]
  weather_info: WeatherInfo[]; overall_suggestions: string; budget?: Budget | null; meta: TripPlanMeta
}

export interface TripFormData {
  city: string; start_date: string; end_date: string
  transportation: string; accommodation: string; preferences: string[]; free_text_input: string
}

export type RouteType = 'driving' | 'walking' | 'bicycling'
export interface RouteSegment { distance: number; duration: number; polyline: [number, number][] }
export interface DayRouteInfo {
  route_type: string; distance: number; duration: number
  polyline: [number, number][]; segments: RouteSegment[]; degraded: boolean; description: string
}
export interface DayRouteResponse { success: boolean; message: string; data?: DayRouteInfo | null }
export interface ApiErrorBody { success?: false; code?: string; message?: string; detail?: unknown; request_id?: string | null }

export type StreamEvent =
  | { type: 'progress'; stage: string; message: string; progress: number; data: { completed?: string[]; request_id?: string; elapsed_ms?: number } }
  | { type: 'result'; data: TripPlan }
  | { type: 'error'; message: string; code?: string; detail?: unknown }
