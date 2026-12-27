import coastline from '../coastline.json'
import type { View } from '../nights'

const RADARS = [
  ['bejab', 'Jabbeke'],
  ['bewid', 'Wideumont'],
  ['nldhl', 'Den Helder'],
  ['nlhrw', 'Herwijnen'],
] as const

const radius = (birds: number) => 8 + Math.sqrt(birds) * 8

export default function RadarMap({ radars }: { radars: View['radars'] }) {
  return (
    <svg viewBox={`0 40 ${coastline.width} ${coastline.height - 34}`} role="img" aria-label="Map of the four radars">
      {Object.entries(coastline.countries).map(([country, shape]) => (
        <path
          key={country}
          d={shape}
          fill={country === 'Netherlands' || country === 'Belgium' ? '#2c404c' : '#1d2d38'}
          stroke="#101c25"
          strokeWidth={2}
        />
      ))}
      <text x={60} y={215} fill="#dfe6e8" fontSize={26}>North Sea</text>
      {RADARS.map(([code, name]) => {
        const [x, y] = coastline.radars[code]
        const birds = radars[code]
        const size = birds ? radius(Math.max(birds.predicted, birds.measured ?? 0)) : 9
        const text = !birds
          ? 'no usable data'
          : `${Math.round(birds.predicted)} expected` +
            (birds.measured === undefined ? '' : `, ${Math.round(birds.measured)} measured`)
        return (
          <g key={code} fill="#dfe6e8" textAnchor="middle">
            {!birds && <circle cx={x} cy={y} r={9} />}
            {birds?.measured !== undefined && (
              <circle cx={x} cy={y} r={radius(birds.measured)} fill="#8fa3ad" fillOpacity={0.85} />
            )}
            {birds && (
              <circle cx={x} cy={y} r={radius(birds.predicted)} fill="none" stroke="#fff" strokeWidth={4} />
            )}
            <text x={x} y={y + size + 26} fontSize={23} fontWeight={700}>{name}</text>
            <text x={x} y={y + size + 50} fontSize={20}>{text}</text>
          </g>
        )
      })}
    </svg>
  )
}
