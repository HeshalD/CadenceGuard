import { ARCS, VANES, DROP } from './logoPaths'

// `loading` runs the busy animation; otherwise the mark is static.
export default function Logo({ size = 200, loading = false, stroke = 5.5 }) {
  return (
    <svg
      viewBox="0 0 200 200"
      width={size}
      height={size}
      className={`cg-logo${loading ? ' cg-logo--loading' : ''}`}
      aria-hidden="true"
    >
      <g
        fill="none"
        stroke="currentColor"
        strokeWidth={stroke}
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        {ARCS.map((d, i) => (
          <path
            key={i}
            d={d}
            className="cg-arc"
            style={{ animationDelay: `${i * 0.1}s` }}
          />
        ))}
        <g className="cg-vanes">
          {VANES.map((d, i) => (
            <path key={i} d={d} />
          ))}
        </g>
        <path d={DROP} className="cg-drop" />
      </g>
    </svg>
  )
}
