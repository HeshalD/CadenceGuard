const SUPERVISORS = [
  ['Dr. Kapila Dissanayaka', 'Supervisor'],
  ['Mr. Amila Nuwan Alexander', 'Co-supervisor'],
]

const MEMBERS = [
  ['Sanjana P V A', 'IT23306554', 'c', 'C', 'Team leader · ML engine'],
  ['Dissanayake H.K', 'IT23289116', 'a1', 'A1', 'Mechanical sensing'],
  ['Perera H J A M', 'IT23309074', 'a2', 'A2', 'Water-quality sensing'],
  ['Masimbula M V P P', 'IT23188204', 'b', 'B', 'Data fusion'],
]

export default function Team({ onSelect }) {
  return (
    <section id="team" className="sec">
      <div className="sec__head" data-reveal>
        <p className="eyebrow">06 — The team</p>
        <h2 className="sec__title">Four hands on one pipe.</h2>
      </div>

      <ul className="supervisors" data-reveal>
        {SUPERVISORS.map(([name, role]) => (
          <li key={name}>
            <span className="eyebrow">{role}</span>
            <strong>{name}</strong>
          </li>
        ))}
      </ul>

      <ul className="members" data-reveal>
        {MEMBERS.map(([name, id, key, code, role]) => (
          <li key={id}>
            <button type="button" className="member" onClick={() => onSelect(key)}>
              <span className="member__code">{code}</span>
              <strong>{name}</strong>
              <span className="member__role">{role}</span>
              <span className="member__id">{id}</span>
              <span className="member__go">View component →</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
