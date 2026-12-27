// Everything the site asks from the API. The types match backend/models.py.

export type Share = '0.05' | '0.10' | '0.15' | '0.20' | '0.25' | '0.30'

export type Weather = {
  tailwind: number | null
  rain: number | null
  temperature: number | null
}

export type Night = {
  night: string // 2026-10-17
  stop: boolean
  level: number
  busier_than: number
  real_busier_than: number
  big: boolean
  result: 'caught' | 'false_alarm' | 'missed' | 'quiet'
  official_stop: boolean
  radars: Record<string, { predicted: number; measured: number }>
  weather: Weather
}

export type Replay = { year: number; share: Share; nights: Night[] }

export type TrackRecord = {
  year: number
  share: Share
  nights: number
  big_nights: number
  alarms: number
  caught: number
}

export type Forecast = {
  in_season: boolean
  season_starts: string | null
  night: string | null
  made_at: string | null
  stop: boolean | null
  busier_than: number | null
  radars: Record<string, number> | null
  weather: Weather | null
}

async function get<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(`/api/${path}`, { signal })
  if (!response.ok) throw new Error(`${path} answered with ${response.status}`)
  return response.json()
}

export const getReplay = (share: Share, signal: AbortSignal) =>
  get<Replay>(`replay?share=${share}`, signal)

export const getLimits = (signal: AbortSignal) => get<TrackRecord[]>('limits', signal)

export const getForecast = (signal: AbortSignal) => get<Forecast>('forecast', signal)
