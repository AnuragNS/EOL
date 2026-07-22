import React from 'react'
import '../styles/ActionBar.css'

export default function ActionBar({
  awaitingPass, hasFail, faultMsg, canExport,
  onPass, onRecordFault, onClear, onExport
}) {
  return (
    <div className="action-bar">
      <button
        className={`ab-btn pass-btn ${awaitingPass ? 'enabled' : ''}`}
        disabled={!awaitingPass}
        onClick={onPass}
      >
        <span className="ab-icon">✓</span> PASS
      </button>

      <button
        className={`ab-btn fault-btn ${faultMsg ? 'enabled' : ''}`}
        disabled={!faultMsg}
        onClick={onRecordFault}
        title={faultMsg || ''}
      >
        <span className="ab-icon">⚠</span> FAULT
      </button>

      <button
        className={`ab-btn export-btn ${canExport ? 'enabled' : ''}`}
        disabled={!canExport}
        onClick={onExport}
      >
        <span className="ab-icon">↓</span> EXPORT
      </button>

      <button className="ab-btn clear-btn" onClick={onClear}>
        <span className="ab-icon">↺</span> CLEAR
      </button>
    </div>
  )
}
