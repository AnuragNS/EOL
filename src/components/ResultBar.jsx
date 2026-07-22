import React from 'react'
import '../styles/ResultBar.css'

const CONFIG = {
  pending: { label: 'RESULT: PENDING',  cls: 'pending', pulse: false },
  pass:    { label: 'RESULT: ALL PASS', cls: 'pass',    pulse: true  },
  fail:    { label: 'RESULT: FAIL',     cls: 'fail',    pulse: true  },
}

export default function ResultBar({ result }) {
  const cfg = CONFIG[result] || CONFIG.pending
  return (
    <div className={`result-bar ${cfg.cls} ${cfg.pulse ? 'pulse' : ''}`}>
      <span className="rb-dot" />
      <span className="rb-label">{cfg.label}</span>
    </div>
  )
}
