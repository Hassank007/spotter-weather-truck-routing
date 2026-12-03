// Shapes returned by the Django API (backend/routing/planner.py).

export type LevelKey = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel'
export type CheckpointLevel = LevelKey | 'unknown'
export type LatLng = [number, number]

export interface Place {
  label: string
  lat: number
  lon: number
}

export interface Weather {
  wind_mph: number
  gust_mph: number
  rain_in_hr: number
  snow_in_hr: number
}

export interface Checkpoint {
  index: number
  mile: number
  represents_mi: number
  lat: number
  lon: number
  eta: string
  kind: 'origin' | 'checkpoint' | 'destination'
  level: CheckpointLevel
  weather: Weather | null
  wind_level?: LevelKey
  rain_level?: LevelKey
  snow_level?: LevelKey
  load_rule?: string | null
  reasons: string[]
}

export interface RouteStats {
  miles_by_level: Record<LevelKey, number>
  unknown_miles: number
  average_risk: number | null
  worst_level: LevelKey | null
}

export interface TruckPosition {
  state: 'not_departed' | 'driving' | 'arrived'
  at: LatLng
}

export interface RouteOption {
  id: string
  name: string
  via: string
  source: 'osrm' | 'via-point'
  notes: string[]
  distance_mi: number
  duration_s: number
  router_duration_s: number
  arrival: string
  path: LatLng[]
  segments: { level: CheckpointLevel; path: LatLng[] }[]
  checkpoints: Checkpoint[]
  stats: RouteStats
  positions: TruckPosition[]
  rank: number
  recommended: boolean
  reasons: string[]
}

export type HeatmapLayer = 'risk' | 'wind' | 'rain' | 'snow'

export interface Heatmap {
  bounds: [LatLng, LatLng]
  rows: number
  cols: number
  cells: number
  start: string
  hours: number
  /** One string per hour; one char per grid cell (row-major, row 0 = north). */
  layers: Record<HeatmapLayer, string[]>
}

export interface TripPlan {
  origin: Place
  destination: Place
  timezone: string
  departure: string
  load_lb: number
  interval_mi: number
  truck_max_speed_mph: number
  recommended_id: string
  warnings: string[]
  routes: RouteOption[]
  heatmap: Heatmap | null // null when the weather API quota ran out for the corridor grid
}

export interface TripRequest {
  origin: Place
  destination: Place
  departure: string // "YYYY-MM-DDTHH:mm", wall-clock time at the origin
  load_lb: number
  interval_mi: 10 | 25 | 50
}
