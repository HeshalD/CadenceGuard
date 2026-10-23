const TIMELINE = [
  ['Today', 'Pumps are inspected by ear or by hand.'],
  ['Too late', 'A fault is caught only after it’s already audible or visible.'],
  ['Too costly', 'By then the cheap fix is gone — only the expensive one remains.'],
]

const COST = [
  {
    who: 'NWSDB & engineers',
    items: [
      'Faults are diagnosed reactively — only after damage is done.',
      'Emergency repairs strain budgets meant for planned maintenance.',
      'Decades of tacit knowledge walk out the door when experienced staff retire.',
      'No tool today to act before a pump fails — only after.',
    ],
  },
  {
    who: 'Communities & society',
    items: [
      'Supply disruption hits households, schools, hospitals and industry.',
      'Repeated outages erode public trust in essential services.',
      'Emergency-repair costs are ultimately passed on to the public.',
      'Every unplanned outage is a step back from SDG 6, 9 and 11.',
    ],
  },
]

const gearTeeth = Array.from({ length: 8 }, (_, i) => {
  const a = (i * Math.PI) / 4
  const p = (r) => `${(28 + Math.cos(a) * r).toFixed(1)} ${(28 + Math.sin(a) * r).toFixed(1)}`
  return `M${p(14)} L${p(20)}`
}).join(' ')

const CAUSES = [
  {
    label: 'Rain falls',
    icon: (
      <g className="cause__rain">
        <path d="M18 6 l-5 12 M32 2 l-5 12 M46 6 l-5 12 M24 26 l-5 12 M38 26 l-5 12 M30 44 l-4 9" />
      </g>
    ),
  },
  {
    label: 'Chemistry shifts',
    icon: (
      <g>
        <path d="M28 6 C36 18 42 24 42 32 A14 14 0 0 1 14 32 C14 24 20 18 28 6 Z" />
        <circle cx="24" cy="34" r="2.4" className="cause__fizz" />
        <circle cx="31" cy="28" r="1.8" className="cause__fizz" style={{ animationDelay: '.6s' }} />
        <circle cx="32" cy="38" r="1.4" className="cause__fizz" style={{ animationDelay: '1.1s' }} />
      </g>
    ),
  },
  {
    label: 'Metal pays for it',
    icon: (
      <g>
        <circle cx="28" cy="28" r="14" />
        <circle cx="28" cy="28" r="5" />
        <path d={gearTeeth} />
        <path d="M36 16 l-4 7 l5 3 l-4 7" className="cause__crack" />
      </g>
    ),
  },
]

export default function Problem() {
  return (
    <section id="problem" className="sec">
      <div className="sec__head" data-reveal>
        <p className="eyebrow">01 — The problem</p>
        <h2 className="sec__title">“A fault only speaks when it’s already too loud.”</h2>
      </div>

      <div className="problem">
        <ol className="timeline" data-reveal>
          {TIMELINE.map(([tag, text], i) => (
            <li key={tag} style={{ '--i': i }}>
              <span className="timeline__tag">{tag}</span>
              <p>{text}</p>
            </li>
          ))}
        </ol>

        <div className="cause" data-reveal>
          <p className="eyebrow">The invisible cause</p>
          <div className="cause__chain">
            {CAUSES.map(({ label, icon }, i) => (
              <figure key={label} className="cause__step" style={{ '--i': i }}>
                <svg viewBox="0 0 56 56" aria-hidden="true">
                  {icon}
                </svg>
                <figcaption>{label}</figcaption>
              </figure>
            ))}
          </div>
          <p className="cause__text">
            Rainfall changes the water. The water changes the chemistry. The chemistry wears the
            metal — slowly, invisibly, long before anyone can hear it.
          </p>
        </div>
      </div>

      <div className="gap" data-reveal>
        <p className="gap__lead">
          This causal chain has never been measured for Sri Lankan water infrastructure.
        </p>
        <p className="gap__name">
          That gap has a name — <span className="water-text">CadenceGuard.</span>
        </p>
      </div>

      <div className="cost" data-reveal>
        <p className="eyebrow">The cost of waiting · who feels it</p>
        <div className="cost__grid">
          {COST.map(({ who, items }) => (
            <div key={who} className="cost__col">
              <h3>{who}</h3>
              <ul>
                {items.map((t) => (
                  <li key={t}>{t}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
        <blockquote className="cost__quote">
          “A pump failure isn’t just a maintenance ticket — it’s someone’s tap running dry.”
        </blockquote>
      </div>
    </section>
  )
}
