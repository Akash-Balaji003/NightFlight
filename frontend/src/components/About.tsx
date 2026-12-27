import type { TrackRecord } from '../api'
import type { View } from '../nights'
import RadarMap from './RadarMap'

export default function About({ view, standard }: { view: View; standard: TrackRecord }) {
  return (
    <section>
      <div className="in about">
        <RadarMap radars={view.radars} />
        <div>
          <h2>What this is based on</h2>
          <p>
            Four weather radars in Belgium and the Netherlands, seven years of bird counts, and the
            weather forecast as it was three days before each night.
          </p>
          <p>
            In {standard.year}, a year the model had never seen, its standard limit advised{' '}
            {standard.alarms} stops and caught {standard.caught} of the {standard.big_nights} biggest
            nights.
          </p>
          <p>The radars stand on land. We assume that birds over the nearby sea behave the same way.</p>
          <p>
            Since 29 June 2026 the public counts of both Dutch radars are faulty, so autumn is judged on
            the two Belgian ones.
          </p>
        </div>
      </div>
    </section>
  )
}
