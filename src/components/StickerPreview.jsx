import React from 'react'
import '../styles/StickerPreview.css'

export default function StickerPreview({ serialNo, versionNo, onPrint, canPrint }) {
  const today = new Date().toLocaleDateString('en-IN', {
    day: '2-digit', month: '2-digit', year: 'numeric'
  })

  return (
    <div className="sticker-wrap">
      <div className="sticker-header">
        <span className="sticker-title">STICKER PREVIEW</span>
        <button
          className={`sticker-print-btn ${canPrint ? 'enabled' : ''}`}
          disabled={!canPrint}
          onClick={onPrint}
        >
          🖨 PRINT STICKER
        </button>
      </div>

      {/* The actual sticker — this zone is what prints via @media print */}
      <div className="sticker-body printable-sticker">
        <div className="sk-company">DYNOLT TECHNOLOGIES</div>
        <div className="sk-product">750W RIVER GEN3</div>
        <div className="sk-divider" />
        <div className="sk-row">
          <span className="sk-field">S.No</span>
          <span className="sk-val">{serialNo ? String(serialNo).padStart(6, '0') : '——————'}</span>
        </div>
        <div className="sk-row">
          <span className="sk-field">S.W Ver</span>
          <span className="sk-val">{versionNo ?? '—'}</span>
        </div>
        <div className="sk-row">
          <span className="sk-field">DOP</span>
          <span className="sk-val">{today}</span>
        </div>
        <div className="sk-qr-placeholder">
          <div className="sk-qr-inner">QR</div>
        </div>
      </div>
    </div>
  )
}
