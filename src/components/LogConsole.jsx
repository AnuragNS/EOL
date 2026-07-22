import React, { useEffect, useRef } from 'react'
import '../styles/LogConsole.css'

const TYPE_COLOR = {
  info:  'var(--text)',
  pass:  'var(--green)',
  error: 'var(--red)',
  warn:  'var(--orange)',
  data:  'var(--cyan)',
  muted: 'var(--muted)',
}

export default function LogConsole({ logs }) {
  const bottomRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [logs])

  return (
    <div className="log-console">
      <div className="lc-header">
        <span className="lc-title">CONSOLE OUTPUT</span>
        <span className="lc-count">{logs.length} entries</span>
      </div>
      <div className="lc-body">
        {logs.length === 0 && (
          <span className="lc-empty">Waiting for test output…</span>
        )}
        {logs.map((entry, i) => (
          <div key={i} className="lc-row">
            <span className="lc-ts">{entry.ts}</span>
            <span className="lc-msg" style={{ color: TYPE_COLOR[entry.type] || TYPE_COLOR.info }}>
              {entry.msg}
            </span>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>
    </div>
  )
}
