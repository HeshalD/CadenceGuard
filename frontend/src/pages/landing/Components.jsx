import { COMPONENTS } from '../../data/components'

const initials = (name) =>
  name
    .split(' ')
    .slice(0, 2)
    .map((w) => w[0])
    .join('')

export default function Components({ active, onChange }) {
  const index = COMPONENTS.findIndex((c) => c.id === active)
  const c = COMPONENTS[index]

  const onKeyDown = (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key]
    if (!step) return
    e.preventDefault()
    const next = COMPONENTS[(index + step + COMPONENTS.length) % COMPONENTS.length]
    onChange(next.id)
    document.getElementById(`tab-${next.id}`)?.focus()
  }

  return (
    <section id="components" className="sec">
      <div className="sec__head" data-reveal>
        <p className="eyebrow">02 — The solution</p>
        <h2 className="sec__title">Four components. One rhythm.</h2>
        <p className="sec__sub">
          One warning — before it breaks. Open a valve to see what flows through each part of the
          system.
        </p>
      </div>

      <div
        className="valves"
        role="tablist"
        aria-label="Research components"
        style={{ '--i': index }}
        onKeyDown={onKeyDown}
        data-reveal
      >
        <div className="valves__pipe" aria-hidden="true">
          <span className="flow flow--x" />
        </div>
        {COMPONENTS.map((item) => {
          const selected = item.id === active
          return (
            <button
              key={item.id}
              id={`tab-${item.id}`}
              type="button"
              role="tab"
              aria-selected={selected}
              aria-controls="cx-panel"
              tabIndex={selected ? 0 : -1}
              className="valve"
              onClick={() => onChange(item.id)}
            >
              <span className="valve__handle" aria-hidden="true" />
              <span className="valve__body">{item.code}</span>
              <span className="valve__label">{item.short}</span>
            </button>
          )
        })}
        <div className="valves__drop" aria-hidden="true">
          <span className="flow flow--y" />
        </div>
      </div>

      <article id="cx-panel" role="tabpanel" aria-labelledby={`tab-${c.id}`} className="cx" key={c.id}>
        <div className="cx__side">
          <span className="cx__code water-text" aria-hidden="true">
            {c.code}
          </span>
          <p className="eyebrow">Component {c.code}</p>
          <h3 className="cx__title">{c.title}</h3>
          <p className="cx__tagline">{c.tagline}</p>
          <div className="cx__owner">
            <span className="avatar">{initials(c.owner)}</span>
            <div>
              <strong>{c.owner}</strong>
              <span>{c.ownerId}</span>
            </div>
          </div>
          <div className="cx__metric">
            <strong>{c.metric[0]}</strong>
            <span>{c.metric[1]}</span>
          </div>
        </div>

        <div className="cx__main">
          <div className="cx__block">
            <p className="eyebrow">Research question</p>
            <blockquote className="cx__question">{c.question}</blockquote>
            <p className="cx__context">{c.context}</p>
          </div>

          <div className="cx__block">
            <p className="eyebrow">{c.signalsLabel}</p>
            <ul className="signals">
              {c.signals.map(([name, desc], i) => (
                <li key={name}>
                  <span className="signals__n">0{i + 1}</span>
                  <strong>{name}</strong>
                  <span>{desc}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="cx__block">
            <p className="eyebrow">{c.stepsLabel}</p>
            <ol className="steps">
              {c.steps.map(([tag, name, desc]) => (
                <li key={tag}>
                  <span className="steps__tag">{tag}</span>
                  <strong>{name}</strong>
                  <span>{desc}</span>
                </li>
              ))}
            </ol>
          </div>

          <div className="cx__block">
            <p className="eyebrow">What it adds</p>
            <ul className="adds">
              {c.adds.map(([name, desc]) => (
                <li key={name}>
                  <strong>{name}</strong>
                  <span>{desc}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </article>
    </section>
  )
}
