import { useCallback, useEffect, useRef, useState } from 'react'
import { Nav, Footer, FlowRail } from './landing/Chrome'
import Hero from './landing/Hero'
import Problem from './landing/Problem'
import Components from './landing/Components'
import Architecture from './landing/Architecture'
import Output from './landing/Output'
import Impact from './landing/Impact'
import Team from './landing/Team'
import './landing/landing.css'

// `ready` flips once the splash has cleared, which starts the hero entrance.
export default function Landing({ ready }) {
  const [active, setActive] = useState('a1')
  const railRef = useRef(null)

  const openComponent = useCallback((id) => {
    setActive(id)
    document.getElementById('components')?.scrollIntoView({ behavior: 'smooth' })
  }, [])

  // Fade sections in as they enter the viewport.
  useEffect(() => {
    const io = new IntersectionObserver(
      (entries) =>
        entries.forEach((e) => {
          if (!e.isIntersecting) return
          e.target.classList.add('is-in')
          io.unobserve(e.target)
        }),
      { threshold: 0.15, rootMargin: '0px 0px -40px 0px' },
    )
    document.querySelectorAll('[data-reveal]').forEach((el) => io.observe(el))
    return () => io.disconnect()
  }, [])

  // Scroll progress drives the water level in the rail, without re-rendering.
  useEffect(() => {
    const update = () => {
      const max = document.documentElement.scrollHeight - window.innerHeight
      railRef.current?.style.setProperty('--fill', max > 0 ? window.scrollY / max : 0)
    }
    update()
    window.addEventListener('scroll', update, { passive: true })
    window.addEventListener('resize', update)
    return () => {
      window.removeEventListener('scroll', update)
      window.removeEventListener('resize', update)
    }
  }, [])

  return (
    <div className={`ln${ready ? ' is-ready' : ''}`}>
      <Nav />
      <FlowRail railRef={railRef} />
      <Hero onSelect={openComponent} />
      <Problem />
      <Components active={active} onChange={setActive} />
      <Architecture />
      <Output />
      <Impact />
      <Team onSelect={openComponent} />
      <Footer />
    </div>
  )
}
