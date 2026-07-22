import React, { useState, useEffect } from 'react'
import '../styles/Header.css'

export default function Header({ wsConnected }) {
  const [now, setNow] = useState(new Date())

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000)
    return () => clearInterval(t)
  }, [])

  const dateStr = now.toLocaleDateString('en-IN', { day: '2-digit', month: '2-digit', year: 'numeric' })
  const timeStr = now.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })

  return (
    <header className="header">
      <div className="header-left">
        <div className="company-logo">
          <span className="logo-d">D</span>
          <span className="logo-rest">YNOLT</span>
        </div>
        <div className="header-titles">
          <span className="header-company">DYNOLT TECHNOLOGIES Pvt. Ltd.</span>
          <span className="header-product">RIDE RIVER ASSY. EOL — 750W RIVER GEN3</span>
        </div>
      </div>
      <div className="header-right">
        <div className={`header-badge ${wsConnected ? 'badge-live' : ''}`}>
          {wsConnected ? '● LIVE' : 'ATE v2.1'}
        </div>
        <div className="header-datetime">
          <span className="header-date">{dateStr}</span>
          <span className="header-time">{timeStr}</span>
        </div>
      </div>
    </header>
  )
}
