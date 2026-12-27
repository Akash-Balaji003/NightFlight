import type { PointerEvent } from 'react'
import type { Night, Share, TrackRecord } from '../api'
import { useWidth } from '../useWidth'

type Props = {
  nights: Night[]
  limits: TrackRecord[]
  share: Share
  onShare: (share: Share) => void
}

const HEIGHT = 270
const BASE = 226 // the line the bars stand on

/** All nights from most to fewest expected birds. Drag the white line to change the limit. */
export default function RankChart({ nights, limits, share, onShare }: Props) {
  const [ref, width] = useWidth<SVGSVGElement>()
  const ranked = [...nights].sort((a, b) => b.level - a.level)
  const highest = ranked[0].level
  const lowest = ranked[ranked.length - 1].level
  const { alarms, big_nights } = limits.find((l) => l.share === share)!
  const bar = width / ranked.length
  const cut = alarms * bar
  const labelLeft = cut > width * 0.55

  // jump to the limit that is closest to the pointer
  const drag = (event: PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect()
    const position = ((event.clientX - box.left) / box.width) * ranked.length
    const distance = (l: TrackRecord) => Math.abs(l.alarms - position)
    const closest = limits.reduce((a, b) => (distance(b) < distance(a) ? b : a))
    if (closest.share !== share) onShare(closest.share)
  }

  return (
    <svg
      ref={ref}
      className="rank"
      viewBox={width ? `0 0 ${width} ${HEIGHT}` : undefined}
      role="img"
      aria-label={`All ${nights.length} nights ordered by expected birds. The turbines stop on the first ${alarms}. The white marks are the ${big_nights} biggest nights.`}
      onPointerDown={(event) => {
        event.currentTarget.setPointerCapture(event.pointerId)
        drag(event)
      }}
      onPointerMove={(event) => event.buttons > 0 && drag(event)}
    >
      {width > 0 && (
        <>
          <rect width={cut} y={34} height={BASE - 34} fill="#e2523f" fillOpacity={0.13} />
          {ranked.map((night, i) => {
            const height = 12 + ((night.level - lowest) / (highest - lowest)) * 153
            return (
              <g key={night.night}>
                <rect
                  x={i * bar}
                  y={BASE - height}
                  width={Math.max(1, bar - 1)}
                  height={height}
                  fill={i < alarms ? '#e2523f' : '#58707c'}
                />
                {night.big && (
                  <rect x={i * bar} y={BASE + 5} width={Math.max(2, bar - 1)} height={9} fill="#fff" />
                )}
              </g>
            )
          })}
          <path d={`M${cut} 14V${BASE + 18}`} stroke="#fff" strokeWidth={2} />
          <text
            x={cut + (labelLeft ? -10 : 10)}
            y={26}
            fill="#fff"
            fontSize={15}
            textAnchor={labelLeft ? 'end' : 'start'}
          >
            {alarms} nights stopped
          </text>
          <text x={0} y={262} fill="#a9b8bf" fontSize={14}>Most birds expected</text>
          <text x={width} y={262} fill="#a9b8bf" fontSize={14} textAnchor="end">Fewest birds expected</text>
        </>
      )}
    </svg>
  )
}
