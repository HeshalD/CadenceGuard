const STORY = [
  'We started with a heartbeat.',
  'CadenceGuard listens to it continuously, across four layers.',
  'So NWSDB hears the irregular beat weeks before a pump ever fails.',
  'And engineers find out exactly why — through the system itself.',
]

const SDGS = [
  ['6', 'Clean water', 'Reliable water service'],
  ['9', 'Infrastructure', 'Resilient infrastructure'],
  ['11', 'Communities', 'Reduced risk to community water supply'],
]

export default function Impact() {
  return (
    <section id="impact" className="sec impact">
      <div className="impact__story" data-reveal>
        <p className="eyebrow">05 — The impact</p>
        {STORY.map((line, i) => (
          <p key={line} className="impact__line" style={{ '--i': i }}>
            {line}
          </p>
        ))}
        <svg viewBox="0 0 1200 80" preserveAspectRatio="none" className="impact__ecg" aria-hidden="true">
          <path
            pathLength="1"
            d="M0 50 H300 l14 -30 l14 54 l14 -40 l10 16 H620 l10 -20 l10 30 l8 -10 H860 l16 -44 l14 64 l12 -34 l8 14 H1200"
          />
        </svg>
      </div>

      <ul className="sdgs" data-reveal>
        {SDGS.map(([n, short, long]) => (
          <li key={n}>
            <span className="sdgs__n">
              <small>SDG</small>
              {n}
            </span>
            <strong>{short}</strong>
            <span>{long}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
