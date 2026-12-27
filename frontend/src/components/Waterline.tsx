import type { MouseEvent } from 'react'
import type { Night } from '../api'
import { MONTHS, dayAndMonth, expectedBirds, isAutumn, measuredBirds, monthName, monthOf } from '../nights'
import { useWidth } from '../useWidth'

type Props = {
  nights: Night[]
  year: number
  bigNights: number
  index: number | null // the chosen night, null while the live forecast is shown
  onPick: (night: string) => void
}

const HEIGHT = 400
const MIDDLE = 205 // the waterline
const PER_BIRD = 4.6 // pixels per bird
const SUMMER_GAP = 9 // empty space between spring and autumn, in bars

export default function Waterline({ nights, year, bigNights, index, onPick }: Props) {
  const [ref, width] = useWidth<SVGSVGElement>()
  const places = nights.map((n, i) => i + (isAutumn(n.night) ? SUMMER_GAP : 0))
  const slots = places[places.length - 1] + 1
  const bar = Math.max(1, width / slots - 1)
  const x = (i: number) => (places[i] * width) / slots

  const pick = (event: MouseEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect()
    const slot = ((event.clientX - box.left) / box.width) * slots
    const distance = (i: number) => Math.abs(places[i] + 0.5 - slot)
    const closest = places.reduce((best, _, i) => (distance(i) < distance(best) ? i : best), 0)
    onPick(nights[closest].night)
  }

  const chosen = index === null ? null : nights[index]
  const line = index === null ? 0 : x(index) + bar / 2
  const labelLeft = line > width * 0.7

  return (
    <section>
      <div className="in">
        <h2>Expected above the waterline, measured below it</h2>
        <p className="muted">
          Birds per km² for each of the {nights.length} nights. Where the two halves mirror each other,
          the forecast was right.
        </p>
        <svg
          ref={ref}
          className="waterline"
          viewBox={width ? `0 0 ${width} ${HEIGHT}` : undefined}
          role="img"
          aria-label={`Expected and measured birds per night in ${year}`}
          onClick={pick}
        >
          {width > 0 && (
            <>
              {nights.map((night, i) => {
                const up = expectedBirds(night) * PER_BIRD
                const down = measuredBirds(night) * PER_BIRD
                return (
                  <g key={night.night}>
                    <rect x={x(i)} y={MIDDLE - 2 - up} width={bar} height={up} fill={night.stop ? '#e2523f' : '#58707c'} />
                    <rect x={x(i)} y={MIDDLE + 2} width={bar} height={down} fill={night.big ? '#fff' : '#3c515d'} />
                    {night.official_stop && <rect x={x(i) - 1} y={86} width={bar + 2} height={3} fill="#dfe6e8" />}
                  </g>
                )
              })}
              {MONTHS.map((month) => {
                const first = nights.findIndex((n) => monthOf(n.night) === month)
                return (
                  first >= 0 && (
                    <text key={month} x={x(first)} y={396} fill="#a9b8bf" fontSize={14}>
                      {monthName(month, width < 620 ? 'short' : 'long')}
                    </text>
                  )
                )
              })}
              {chosen && (
                <>
                  <path d={`M${line} 34V376`} stroke="#dfe6e8" />
                  <text x={line + (labelLeft ? -8 : 8)} y={46} fill="#fff" fontSize={15} textAnchor={labelLeft ? 'end' : 'start'}>
                    {dayAndMonth(chosen.night)}: {Math.round(expectedBirds(chosen))} expected,{' '}
                    {Math.round(measuredBirds(chosen))} measured
                  </text>
                </>
              )}
            </>
          )}
        </svg>
        <input
          type="range"
          min={0}
          max={nights.length - 1}
          value={index ?? 0}
          aria-label="Choose a night"
          aria-valuetext={chosen ? dayAndMonth(chosen.night) : 'No night chosen'}
          onChange={(event) => onPick(nights[Number(event.target.value)].night)}
        />
        <div className="legend">
          <span><i className="red" />We advised to stop</span>
          <span><i className="white" />One of the {bigNights} biggest nights</span>
          <span><i className="slate" />Other nights</span>
          <span><i className="line" />Government stopped turbines</span>
        </div>
      </div>
    </section>
  )
}
