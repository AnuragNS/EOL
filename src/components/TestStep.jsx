import React from 'react'
import '../styles/TestStep.css'

const STATUS_CONFIG = {
  idle:     { icon: '○', color: 'var(--muted)',   label: 'IDLE',    glow: '' },
  running:  { icon: '◉', color: 'var(--yellow)',  label: 'RUNNING', glow: 'glow-yellow' },
  awaiting: { icon: '⏸', color: 'var(--orange)',  label: 'AWAIT',   glow: 'glow-orange' },
  pass:     { icon: '✓', color: 'var(--green)',   label: 'PASS',    glow: 'glow-green' },
  fail:     { icon: '✗', color: 'var(--red)',     label: 'FAIL',    glow: 'glow-red' },
}

export default function TestStep({ step, index, isActive, isDisabled, onRun }) {
  const cfg = STATUS_CONFIG[step.status] || STATUS_CONFIG.idle
  const canRun = (step.status === 'idle' || step.status === 'fail') && !isDisabled

  return (
    <div className={`test-step ${step.status} ${isActive ? 'active-step' : ''}`}>
      {/* Step number */}
      <div className="step-num">{index + 1}</div>

      {/* Status indicator */}
      <div className={`step-indicator ${cfg.glow}`} style={{ color: cfg.color }}>
        {step.status === 'running'
          ? <span className="spinner" />
          : <span className="step-icon">{cfg.icon}</span>
        }
      </div>

      {/* Label */}
      <div className="step-label-wrap">
        <span className="step-label">{step.label}</span>
        <span className="step-status-tag" style={{ color: cfg.color }}>{cfg.label}</span>
      </div>

      {/* Run button */}
      <button
        className={`step-btn ${canRun ? 'btn-active' : ''}`}
        disabled={!canRun}
        onClick={onRun}
      >
        {step.status === 'running' ? 'Running…'
          : step.status === 'awaiting' ? 'Confirm'
          : step.status === 'pass' ? 'Re-run'
          : 'Run'}
      </button>
    </div>
  )
}
