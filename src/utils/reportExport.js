/**
 * Builds a CSV report string from test results and downloads it.
 */
export function exportReport({ steps, serialNo, versionNo, readings, logs, overallResult }) {
  const now    = new Date()
  const dateStr = now.toLocaleDateString('en-IN')
  const timeStr = now.toLocaleTimeString('en-IN')

  const lines = []

  // Header block
  lines.push(`DYNOLT TECHNOLOGIES Pvt. Ltd. — 750W RIVER GEN3 EOL REPORT`)
  lines.push(`Date,${dateStr}`)
  lines.push(`Time,${timeStr}`)
  lines.push(`Serial No.,${serialNo ?? 'N/A'}`)
  lines.push(`S/W Version,${versionNo ?? 'N/A'}`)
  lines.push(`Product,RR_750W_GEN3`)
  lines.push(`Overall Result,${overallResult.toUpperCase()}`)
  lines.push(``)

  // Test results table
  lines.push(`Test Step,Status`)
  steps.forEach(s => lines.push(`${s.label},${s.status.toUpperCase()}`))
  lines.push(``)

  // Final readings
  if (readings) {
    lines.push(`Instrument Readings`)
    lines.push(`Vin (V),${readings.vin}`)
    lines.push(`Iin (A),${readings.iin}`)
    lines.push(`Vout (V),${readings.vout}`)
    lines.push(`Iout (A),${readings.iout}`)
    lines.push(`Power (W),${readings.power}`)
    lines.push(`Efficiency (%),${readings.eff}`)
    lines.push(`Frequency (Hz),${readings.freq}`)
    lines.push(``)
  }

  // Console log
  lines.push(`Console Log`)
  lines.push(`Timestamp,Type,Message`)
  logs.forEach(l => lines.push(`${l.ts},${l.type},"${l.msg.replace(/"/g, "'")}"`) )

  const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' })
  const url  = URL.createObjectURL(blob)
  const a    = document.createElement('a')
  a.href     = url
  a.download = `EOL_${serialNo ?? 'UNKNOWN'}_${dateStr.replace(/\//g, '-')}.csv`
  a.click()
  URL.revokeObjectURL(url)
}

/**
 * Triggers browser print of the sticker panel (uses CSS @media print).
 * For real TSC/Godex printer: send { type: 'print_sticker', sn, ver } via WS.
 */
export function printSticker({ serialNo, versionNo, send }) {
  // If WS backend is alive, delegate to it
  if (send) {
    send({ type: 'print_sticker', sn: serialNo, ver: versionNo })
    return
  }
  // Fallback: browser print
  window.print()
}
