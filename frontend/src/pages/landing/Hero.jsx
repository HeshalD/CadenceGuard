import { useEffect, useState } from 'react'
import PipelineNetwork from './PipelineNetwork'

// Illustrative readings for the ticker — not live data.
const FEED = [
  ['Vibration', '2.10 mm/s'],
  ['pH', '7.24'],
  ['Turbidity', '1.3 NTU'],
  ['TDS', '412 ppm'],
  ['Flow', '18.2 L/s'],
  ['Motor current', '3.42 A'],
  ['Bearing temp', '41.8 °C'],
  ['Rainfall · Badulla', '12 mm'],
  ['WAI', '0.42'],
  ['PSI', '0.31'],
  ['RUL · Pump A1-014', '18 days'],
]

function wave(width, wl, y, amp) {
  let d = `M0 ${y}`
  for (let x = 0; x < width; x += wl) d += ` q${wl / 4} ${-amp} ${wl / 2} 0 t${wl / 2} 0`
  return `${d} V80 H0 Z`
}

const jitter = (base, spread) => base + (Math.random() - 0.5) * spread

export default function Hero({ onSelect }) {
  const [readings, setReadings] = useState({ wai: 0.42, psi: 0.31 })

  useEffect(() => {
    const id = setInterval(
      () => setReadings({ wai: jitter(0.42, 0.06), psi: jitter(0.31, 0.05) }),
      1600,
    )
    return () => clearInterval(id)
  }, [])

  return (
    <section className="hero" id="top">
      <div className="hero__grid">
        <div className="hero__copy">
          <p className="eyebrow hero__in" style={{ '--d': 0 }}>
            IoT early warning · water pump infrastructure
          </p>
          <h1 className="hero__title">
            <span className="hero__line hero__in" style={{ '--d': 1 }}>Warning</span>
            <span className="hero__line hero__in" style={{ '--d': 2 }}>before</span>
            <span className="hero__line hero__in" style={{ '--d': 3 }}>
              <span className="water-text">wear.</span>
            </span>
          </h1>
          <p className="hero__lede hero__in" style={{ '--d': 4 }}>
            Pumps don’t fail without warning — the warning just isn’t heard. CadenceGuard
            listens to the rhythm of every pump: its vibration, its heat, and the chemistry of
            the water running through it. Then it tells engineers what will fail, why, and
            when.
          </p>
          <div className="hero__cta hero__in" style={{ '--d': 5 }}>
            <a className="btn btn--solid" href="#components">
              Explore the four components
            </a>
            <a className="btn" href="#problem">
              Follow the flow
            </a>
          </div>
          <dl className="hero__meta hero__in" style={{ '--d': 6 }}>
            <div>
              <dt>Project</dt>
              <dd>IT4010 Research</dd>
            </div>
            <div>
              <dt>Group</dt>
              <dd>J26-DS-325</dd>
            </div>
            <div>
              <dt>Specialization</dt>
              <dd>Data Science</dd>
            </div>
          </dl>
        </div>

        <div className="hero__pipes hero__in" style={{ '--d': 2 }}>
          <PipelineNetwork readings={readings} onSelect={onSelect} />
          <p className="hero__hint">Hover a source to trace its flow · click a stage to open it</p>
        </div>
      </div>

      <div className="surface">
        <svg className="surface__waves" viewBox="0 0 2880 80" preserveAspectRatio="none" aria-hidden="true">
          <path d={wave(2880, 240, 34, 12)} className="surface__wave surface__wave--back" />
          <path d={wave(2880, 360, 40, 10)} className="surface__wave" />
        </svg>
        <div className="surface__body">
          <span className="surface__tag">Sample feed</span>
          <div className="marquee">
            <div className="marquee__track">
              {[...FEED, ...FEED].map(([k, v], i) => (
                <span key={i} className="marquee__item" aria-hidden={i >= FEED.length}>
                  {k} <b>{v}</b>
                </span>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
