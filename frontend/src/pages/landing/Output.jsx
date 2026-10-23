const FEATURES = [
  ['Real-time pump health', 'Every pump on one board, graded Normal, Watch, Warning or Critical.'],
  ['Conditioned RUL countdowns', 'Days remaining per pump — shortened when the water turns aggressive.'],
  ['Maintenance recommendations', 'The countdown becomes a schedule, so repairs are planned, not panicked.'],
  ['Email & SMS alerts', 'The right engineer hears about it, wherever they are.'],
]

const STATES = ['Normal', 'Watch', 'Warning', 'Critical']

export default function Output() {
  return (
    <section id="dashboard" className="sec">
      <div className="sec__head" data-reveal>
        <p className="eyebrow">04 — Component D · Dashboard</p>
        <h2 className="sec__title">From prediction to action.</h2>
        <p className="sec__sub">
          Built for NWSDB maintenance engineers — the people who have to act on the warning.
        </p>
      </div>

      <div className="output">
        <figure className="dash" data-reveal>
          <div className="dash__top">
            <span>D — Output · Pump A1-014</span>
            <span className="dash__live">
              <i /> Live
            </span>
          </div>
          <p className="dash__label">Estimated life remaining</p>
          <p className="dash__rul">
            18<span>days</span>
          </p>
          <svg viewBox="0 0 400 48" className="dash__ecg" aria-hidden="true">
            <path
              pathLength="1"
              d="M0 30 H90 l8 -16 l9 30 l8 -24 l6 10 H210 l7 -12 l7 20 l6 -8 H300 l8 -18 l9 32 l7 -22 l5 8 H400"
            />
          </svg>
          <div className="dash__row">
            <div>
              <p className="dash__label">Likely cause</p>
              <p className="dash__val">Mechanical wear</p>
            </div>
            <div>
              <p className="dash__label">Recommended</p>
              <p className="dash__val">Inspect bearing</p>
            </div>
          </div>
          <div className="dash__states">
            {STATES.map((s) => (
              <span key={s} className={s === 'Watch' ? 'is-on' : undefined}>
                {s}
              </span>
            ))}
          </div>
          <figcaption>Illustrative example</figcaption>
        </figure>

        <ul className="features" data-reveal>
          {FEATURES.map(([name, desc], i) => (
            <li key={name}>
              <span className="features__n">0{i + 1}</span>
              <div>
                <h3>{name}</h3>
                <p>{desc}</p>
              </div>
            </li>
          ))}
          <li className="features__api">
            <span className="tag">API</span>
            <p>A backend API serves Component C’s predictions straight to the dashboard.</p>
          </li>
        </ul>
      </div>
    </section>
  )
}
