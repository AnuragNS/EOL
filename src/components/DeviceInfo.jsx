import React from 'react'
import '../styles/DeviceInfo.css'

export default function DeviceInfo({ serialNo, versionNo }) {
  return (
    <div className="device-info">
      <div className="di-item">
        <span className="di-label">Serial No.</span>
        <span className={`di-value ${serialNo ? 'di-active' : ''}`}>
          {serialNo ?? '—'}
        </span>
      </div>
      <div className="di-divider" />
      <div className="di-item">
        <span className="di-label">S/W Version</span>
        <span className={`di-value ${versionNo ? 'di-active' : ''}`}>
          {versionNo ?? '—'}
        </span>
      </div>
      <div className="di-divider" />
      <div className="di-item">
        <span className="di-label">Product</span>
        <span className="di-value di-product">RR_750W_GEN3</span>
      </div>
    </div>
  )
}
