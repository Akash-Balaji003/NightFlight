import type { Night, Share, TrackRecord } from '../api'
import RankChart from './RankChart'

type Props = {
  nights: Night[]
  limits: TrackRecord[]
  share: Share
  onShare: (share: Share) => void
  failed: boolean
  onRetry: () => void
}

const percent = (share: Share) => `${Math.round(Number(share) * 100)}%`

export default function LimitSection({ nights, limits, share, onShare, failed, onRetry }: Props) {
  const record = limits.find((l) => l.share === share)!

  return (
    <section className="limit">
      <div className="in">
        <h2>Which nights are worth stopping for?</h2>
        <p className="lead">
          A turbine that stands still saves birds, but makes no electricity. So we line up all nights
          from most to fewest expected birds and stop only the busiest ones. The percentage is how far
          down that line we go.
        </p>
        <div className="choose">
          <span id="limit-label">Stop on the busiest</span>
          <div className="options" role="group" aria-labelledby="limit-label">
            {limits.map((l) => (
              <button key={l.share} aria-pressed={l.share === share} onClick={() => onShare(l.share)}>
                {percent(l.share)}
              </button>
            ))}
          </div>
          <span>of nights</span>
        </div>
        {failed && (
          <p className="problem" role="alert">
            The advice for {percent(share)} could not be loaded.{' '}
            <button onClick={onRetry}>Try again</button>
          </p>
        )}
        <div className="numbers">
          <p className="main">
            <b>
              {record.caught} of {record.big_nights}
            </b>{' '}
            <span>biggest nights caught</span>
          </p>
          <div>
            <b>{record.nights - record.alarms} nights</b>
            <p>the turbines keep turning and making electricity. The other {record.alarms} they stop</p>
          </div>
        </div>
        <RankChart nights={nights} limits={limits} share={share} onShare={onShare} />
        <div className="legend">
          <span><i className="red" />Turbines stop</span>
          <span><i className="slate" />Turbines keep turning</span>
          <span><i className="white low" />Really one of the {record.big_nights} biggest nights</span>
        </div>
        <p className="note">
          The limit is set with past years, because on a real morning nobody knows how busy the rest of
          the year will be. In {record.year} the busiest {percent(share)} came out as {record.alarms} of{' '}
          {record.nights} nights.
        </p>
      </div>
    </section>
  )
}
