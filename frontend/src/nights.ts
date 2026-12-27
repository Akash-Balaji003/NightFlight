// Small helpers to turn the API data into something we can show.

import type { Forecast, Night, Weather } from './api'

// what the top of the page and the map show: a night from the replay or the live forecast
export type View = {
  night: string
  stop: boolean
  expected: number
  busierThan: number
  weather: Weather
  radars: Record<string, { predicted: number; measured?: number }>
  measured?: number // only known afterwards
  reallyBusierThan?: number
}

export const MONTHS = [2, 3, 4, 5, 8, 9, 10, 11] // the migration months

const average = (values: number[]) => values.reduce((sum, v) => sum + v, 0) / values.length

export const expectedBirds = (night: Night) =>
  average(Object.values(night.radars).map((radar) => radar.predicted))

export const measuredBirds = (night: Night) =>
  average(Object.values(night.radars).map((radar) => radar.measured))

export const monthOf = (night: string) => Number(night.slice(5, 7))
export const isAutumn = (night: string) => monthOf(night) >= 8

const asDate = (night: string) => new Date(`${night}T12:00:00`)

export const dayAndMonth = (night: string) =>
  asDate(night).toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })

export const fullDate = (night: string) => `${dayAndMonth(night)} ${night.slice(0, 4)}`

export const monthName = (month: number, style: 'long' | 'short' = 'long') =>
  new Date(2026, month - 1, 1).toLocaleDateString('en-GB', { month: style }).slice(0, style === 'short' ? 3 : 9)

export const replayView = (night: Night): View => ({
  night: night.night,
  stop: night.stop,
  expected: expectedBirds(night),
  busierThan: night.busier_than,
  weather: night.weather,
  radars: night.radars,
  measured: measuredBirds(night),
  reallyBusierThan: night.real_busier_than,
})

// null when there is no forecast for tonight or later: outside the season, or when it is late
export function liveView(forecast: Forecast | undefined): View | null {
  const today = new Date().toISOString().slice(0, 10)
  if (!forecast?.in_season || !forecast.night || forecast.night < today) return null
  if (!forecast.radars || !forecast.weather) return null
  return {
    night: forecast.night,
    stop: forecast.stop ?? false,
    expected: average(Object.values(forecast.radars)),
    busierThan: forecast.busier_than ?? 0,
    weather: forecast.weather,
    radars: Object.fromEntries(
      Object.entries(forecast.radars).map(([radar, predicted]) => [radar, { predicted }]),
    ),
  }
}
