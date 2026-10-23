import Logo from '../../components/Logo'

const LINKS = [
  ['Problem', '#problem'],
  ['Components', '#components'],
  ['Architecture', '#architecture'],
  ['Dashboard', '#dashboard'],
  ['Team', '#team'],
]

export function Nav() {
  return (
    <header className="nav">
      <a href="#top" className="brand" aria-label="CadenceGuard — back to top">
        <Logo size={30} stroke={11} />
        <span>CadenceGuard</span>
      </a>
      <nav className="nav__links" aria-label="Sections">
        {LINKS.map(([label, href]) => (
          <a key={href} href={href}>
            {label}
          </a>
        ))}
      </nav>
      <a href="/dashboard" className="btn btn--solid nav__cta">
        Live dashboard
      </a>
    </header>
  )
}

export function Footer() {
  return (
    <footer className="footer">
      <div className="footer__brand">
        <Logo size={64} stroke={8} />
        <div>
          <p className="footer__word">CadenceGuard</p>
          <p className="footer__tag">Warning Before Wear</p>
        </div>
      </div>
      <nav className="footer__links" aria-label="Footer">
        {LINKS.map(([label, href]) => (
          <a key={href} href={href}>
            {label}
          </a>
        ))}
      </nav>
      <p className="footer__meta">
        IoT-Enabled Early Warning System for water pump infrastructure · IT4010 Research Project ·
        Group J26-DS-325 · Data Science
      </p>
    </footer>
  )
}

// A riser pipe pinned to the page edge that fills with water as you scroll.
export function FlowRail({ railRef }) {
  return (
    <div className="rail" aria-hidden="true" ref={railRef}>
      <span className="rail__water" />
      <span className="rail__drop" />
    </div>
  )
}
