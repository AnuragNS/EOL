import React from 'react'
import '../styles/Gauges.css'

const GAUGES = [
  { key: 'vin',   label: 'V in',    unit: 'V',  lo: 205, hi: 255,  warn: [179, 275],  decimals: 1 },
  { key: 'iin',   label: 'I in',    unit: 'A',  lo: 0,   hi: 5,    warn: [0, 4.5],    decimals: 2 },
  { key: 'vout',  label: 'V out',   unit: 'V',  lo: 29,  hi: 62,   warn: [35, 57],    decimals: 1 },
  { key: 'iout',  label: 'I out',   unit: 'A',  lo: 0,   hi: 20,   warn: [14.5, 15.5],decimals: 2 },
  { key: 'power', label: 'Power',   unit: 'W',  lo: 0,   hi: 800,  warn: [620, 780],  decimals: 0 },
  { key: 'eff',   label: 'Eff.',    unit: '%',  lo: 80,  hi: 100,  warn: [89, 100],   decimals: 1 },
  { key: 'freq',  label: 'Freq.',   unit: 'Hz', lo: 47,  hi: 53,   warn: [47, 53],    decimals: 2 },
]

function GaugeCard({ cfg, value }) {
  const hasValue = value !== undefined && value !== null
  const pct      = hasValue ? Math.min(100, Math.max(0, ((value - cfg.lo) / (cfg.hi - cfg.lo)) * 100)) : 0
  const inRange  = hasValue && value >= cfg.warn[0] && value <= cfg.warn[1]
  const color    = !hasValue ? 'var(--muted)' : inRange ? 'var(--cyan)' : 'var(--red)'

  return (
    <div className={`gauge-card ${!hasValue ? 'gauge-idle' : inRange ? 'gauge-ok' : 'gauge-warn'}`}>
      <div className="gc-label">{cfg.label}</div>
      <div className="gc-value" style={{ color }}>
        {hasValue ? value.toFixed(cfg.decimals) : '—'}
        <span className="gc-unit">{cfg.unit}</span>
      </div>
      <div className="gc-bar-track">
        <div
          className="gc-bar-fill"
          style={{ width: `${pct}%`, background: color, boxShadow: hasValue ? `0 0 6px ${color}` : 'none' }}
        />
      </div>
      <div className="gc-range">
        <span>{cfg.lo}</span><span>{cfg.hi}</span>
      </div>
    </div>
  )
}

export default function Gauges({ readings, wsConnected, simActive }) {
  return (
    <div className="gauges-wrap">
      <div className="gauges-header">
        <span className="gauges-title">LIVE READINGS</span>
        <div className="gauges-status">
          <span className={`ws-dot ${wsConnected ? 'ws-on' : 'ws-off'}`} />
          <span className="ws-label">
            {wsConnected ? 'WS Connected' : simActive ? 'Simulation' : 'No Signal'}
          </span>
        </div>
      </div>
      <div className="gauges-grid">
        {GAUGES.map(cfg => (
          <GaugeCard key={cfg.key} cfg={cfg} value={readings?.[cfg.key]} />
        ))}
      </div>
    </div>
  )
}
