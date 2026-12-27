import { useEffect, useState } from 'react'
import { getForecast, getLimits, getReplay } from './api'
import type { Forecast, Replay, Share, TrackRecord } from './api'
import { liveView, replayView } from './nights'
import About from './components/About'
import Calendar from './components/Calendar'
import Hero from './components/Hero'
import LimitSection from './components/LimitSection'
import Waterline from './components/Waterline'

const LIVE = 'live'

export default function App() {
  const [share, setShare] = useState<Share>('0.10')
  const [replay, setReplay] = useState<Replay>()
  const [limits, setLimits] = useState<TrackRecord[]>()
  const [forecast, setForecast] = useState<Forecast>()
  const [picked, setPicked] = useState<string>() // a date, or LIVE
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)

  // once: the results of all limits and the live forecast
  useEffect(() => {
    const stop = new AbortController()
    getLimits(stop.signal)
      .then(setLimits)
      .catch(() => !stop.signal.aborted && setFailed(true))
    // without a forecast the replay still works, so this may fail quietly
    getForecast(stop.signal).then(setForecast).catch(() => {})
    return () => stop.abort()
  }, [attempt])

  // again for every other limit: the advice for each night
  useEffect(() => {
    const stop = new AbortController()
    getReplay(share, stop.signal)
      .then(setReplay)
      .catch(() => !stop.signal.aborted && setFailed(true))
    return () => stop.abort() // a newer choice makes this answer useless
  }, [share, attempt])

  const chooseShare = (next: Share) => {
    setFailed(false)
    setShare(next)
  }

  const retry = () => {
    setFailed(false)
    setAttempt(attempt + 1)
  }

  if (!replay || !limits) {
    return (
      <main className="waiting">
        <h1>NightFlight</h1>
        {failed ? (
          <>
            <p role="alert">The bird data could not be loaded. Check your connection and try again.</p>
            <button onClick={retry}>Try again</button>
          </>
        ) : (
          <p role="status">Loading the nights…</p>
        )}
      </main>
    )
  }

  const { nights, year } = replay
  const live = liveView(forecast)
  const busiest = nights.reduce((a, b) => (b.level > a.level ? b : a))
  const choice = picked ?? (live ? LIVE : busiest.night)
  const showsLive = choice === LIVE && live !== null
  const index = Math.max(0, nights.findIndex((n) => n.night === (showsLive ? busiest.night : choice)))
  const night = nights[index]
  const view = showsLive ? live : replayView(night)
  const step = (by: number) => setPicked(nights[(index + by + nights.length) % nights.length].night)

  return (
    <>
      <main>
        <Hero
          view={view}
          year={year}
          live={live}
          showsLive={showsLive}
          forecast={forecast}
          record={limits.find((l) => l.share === share)!}
          seed={index}
          onStep={step}
          onReplay={() => setPicked(busiest.night)}
          onLive={() => setPicked(LIVE)}
        />
        <LimitSection
          nights={nights}
          limits={limits}
          share={share}
          onShare={chooseShare}
          failed={failed}
          onRetry={retry}
        />
        <Waterline
          nights={nights}
          year={year}
          bigNights={limits[0].big_nights}
          index={showsLive ? null : index}
          onPick={setPicked}
        />
        <Calendar nights={nights} year={year} picked={showsLive ? null : night.night} onPick={setPicked} />
        <About view={view} standard={limits.find((l) => l.share === '0.10')!} />
      </main>
      <footer>
        <div className="in">
          <span>Built by Akash Balaji, MSc Artificial Intelligence, University of Amsterdam</span>
          <span>
            Data from <a href="https://aloftdata.eu">Aloft</a>,{' '}
            <a href="https://open-meteo.com">Open-Meteo</a> and{' '}
            <a href="https://noordzeeloket.nl">Noordzeeloket</a>
          </span>
        </div>
      </footer>
    </>
  )
}
