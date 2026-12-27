import type { Night } from '../api'
import { MONTHS, dayAndMonth, monthName } from '../nights'

type Props = {
  nights: Night[]
  year: number
  picked: string | null
  onPick: (night: string) => void
}

const LOOKS = {
  caught: { style: 'stopped', label: 'stopped, big night' },
  false_alarm: { style: 'stopped-small', label: 'stopped, not a big night' },
  missed: { style: '', label: 'kept turning' },
  quiet: { style: '', label: 'kept turning' },
}

export default function Calendar({ nights, year, picked, onPick }: Props) {
  const byDate = new Map(nights.map((n) => [n.night, n]))

  return (
    <section>
      <div className="in">
        <h2>Every night of {year}</h2>
        <p className="muted">Pick a night to see it above. A change to the limit changes the calendar too.</p>
        <div className="legend days">
          <span><i className="stopped" />Stopped, big night</span>
          <span><i className="stopped-small" />Stopped, not a big night</span>
          <span><i />Kept turning</span>
          <span><i className="line" />Government stopped turbines</span>
        </div>
        <div className="calendar">
          {MONTHS.map((month) => {
            const days = new Date(year, month, 0).getDate()
            const emptyBefore = (new Date(year, month - 1, 1).getDay() + 6) % 7 // weeks start on Monday
            return (
              <div key={month}>
                <h3>{monthName(month)}</h3>
                <div className="month days">
                  {Array.from({ length: days }, (_, i) => {
                    const day = i + 1
                    const date = `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`
                    const night = byDate.get(date)
                    const start = day === 1 ? { gridColumnStart: emptyBefore + 1 } : undefined
                    if (!night) return <i key={day} style={start} title="No radar data" />
                    const { style, label } = LOOKS[night.result]
                    return (
                      <button
                        key={day}
                        style={start}
                        className={`${style} ${night.official_stop ? 'official' : ''}`}
                        aria-label={`${dayAndMonth(date)}, ${label}`}
                        aria-current={date === picked ? 'true' : undefined}
                        onClick={() => onPick(date)}
                      >
                        {day}
                      </button>
                    )
                  })}
                </div>
              </div>
            )
          })}
        </div>
      </div>
    </section>
  )
}
