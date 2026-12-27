import type { Forecast, TrackRecord } from '../api'
import { fullDate, isAutumn } from '../nights'
import type { View } from '../nights'
import Scene from './Scene'

type Props = {
  view: View
  year: number
  live: View | null
  showsLive: boolean
  forecast: Forecast | undefined
  record: TrackRecord
  seed: number
  onStep: (by: number) => void
  onReplay: () => void
  onLive: () => void
}

function status({ year, showsLive, live, forecast }: Props) {
  if (showsLive && forecast?.made_at) {
    const made = new Date(forecast.made_at)
    const day = made.toLocaleDateString('en-GB', { day: 'numeric', month: 'long' })
    const time = made.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
    return `Live forecast, made on ${day} at ${time}.`
  }
  if (forecast?.in_season === false && forecast.season_starts)
    return `Replay of ${year}. Live forecasts start on ${fullDate(forecast.season_starts)}.`
  if (forecast?.in_season && !live) return `Replay of ${year}. Today's live forecast is late.`
  return `Replay of ${year}.`
}

function facts(view: View): [string, string][] {
  const { tailwind, rain, temperature } = view.weather
  const wind: [string, string] = [
    tailwind !== null && tailwind < 0 ? 'Headwind' : 'Tailwind',
    tailwind === null ? 'unknown' : `${Math.abs(tailwind).toFixed(1)} m/s`,
  ]
  const wet: [string, string] = [
    'Rain',
    rain === null ? 'unknown' : rain < 0.05 ? 'dry' : `${rain.toFixed(1)} mm/h`,
  ]
  const expected: [string, string] = ['Expected', `${Math.round(view.expected)}`]
  const share = (percentage: number) => `${Math.min(percentage, 99)}% of nights`

  if (view.measured === undefined || view.reallyBusierThan === undefined) {
    const warmth: [string, string] = [
      'Temperature',
      temperature === null ? 'unknown' : `${Math.round(temperature)} °C`,
    ]
    return [expected, ['Busier than', share(view.busierThan)], wind, wet, warmth]
  }
  return [
    expected,
    ['Measured', `${Math.round(view.measured)}`],
    ['Busier than', share(view.reallyBusierThan)],
    wind,
    wet,
  ]
}

export default function Hero(props: Props) {
  const { view, year, live, showsLive, record, seed, onStep, onReplay, onLive } = props
  const caught =
    record.caught === record.big_nights
      ? `all ${record.big_nights}`
      : `${record.caught} of the ${record.big_nights}`

  return (
    <div className="hero">
      <Scene
        stop={view.stop}
        birds={Math.round(view.expected)}
        autumn={isAutumn(view.night)}
        seed={seed}
      />
      <div className="in">
        <div className="nav">
          <b>NightFlight</b>
          <span>{status(props)}</span>
        </div>
        <p className="what">
          NightFlight forecasts bird migration two days ahead, so wind turbines on the North Sea can
          stop on the nights that matter.
        </p>
        <p className="what result">
          In {year} it caught {caught} biggest nights.
        </p>
        <p className="when">Night of {fullDate(view.night)}</p>
        <h1 aria-live="polite">{view.stop ? 'Stop the turbines' : 'Keep turning'}</h1>
        <p className="say">
          We {showsLive ? 'expect' : 'expected'} {Math.round(view.expected)} birds per km². That is
          busier than {Math.min(view.busierThan, 99)}% of migration nights.
        </p>
        <div className="buttons">
          {showsLive ? (
            <button onClick={onReplay}>See the replay of {year}</button>
          ) : (
            <>
              <button onClick={() => onStep(-1)}>Previous night</button>
              <button onClick={() => onStep(1)}>Next night</button>
              {live && <button onClick={onLive}>Back to the live forecast</button>}
            </>
          )}
        </div>
      </div>
      <dl className="facts">
        <div className="in">
          {facts(view).map(([name, value]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </div>
      </dl>
    </div>
  )
}
