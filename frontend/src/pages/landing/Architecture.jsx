const LAYERS = [
  ['01', 'Edge sensing', 'A1 · A2', 'ESP32-S3 nodes at every pump — mechanical and water-quality — doing first-pass analysis on the device.'],
  ['02', 'Transport', 'MQTT', 'A broker decouples the edge nodes from processing and tolerates intermittent connectivity.'],
  ['03', 'Fusion', 'B', 'Streams are synchronised, joined with the Weather API and NWSDB repair logs, and engineered into WAI, PSI, lag and causal features.'],
  ['04', 'Storage', 'InfluxDB', 'Every reading and feature, time-aligned in a time-series database.'],
  ['05', 'Intelligence', 'C', 'LSTM anomaly detection, a water-conditioned RUL, and failure-mode classification — three model variants compared.'],
  ['→', 'Output', 'D', 'Pump health, RUL countdowns, maintenance recommendations, and SMS & email alerts.'],
]

export default function Architecture() {
  return (
    <section id="architecture" className="sec">
      <div className="sec__head" data-reveal>
        <p className="eyebrow">03 — System architecture</p>
        <h2 className="sec__title">One pipeline. Five layers.</h2>
        <p className="sec__sub">
          Follow a single reading from the pump room to an engineer’s phone.
        </p>
      </div>

      <div className="riser">
        <span className="riser__pipe" aria-hidden="true">
          <span className="flow flow--y" />
        </span>
        <ol>
        {LAYERS.map(([n, name, tag, desc]) => (
          <li key={name} className="riser__layer" data-reveal>
            <span className="riser__flange">{n}</span>
            <div className="riser__name">
              <h3>{name}</h3>
              <span className="tag">{tag}</span>
            </div>
            <p>{desc}</p>
          </li>
        ))}
        </ol>
      </div>
    </section>
  )
}
