import { useEffect, useRef } from 'react'

/**
 * Simulates live instrument readings when no real WS backend is connected.
 * Call stopSim() when real data starts coming in.
 */
export function useInstrumentSim(setReadings, active) {
  const timerRef = useRef(null)

  useEffect(() => {
    if (!active) {
      clearInterval(timerRef.current)
      return
    }
    timerRef.current = setInterval(() => {
      const vin   = +(229 + (Math.random() - 0.5) * 2).toFixed(2)
      const iin   = +(3.1 + (Math.random() - 0.5) * 0.4).toFixed(2)
      const vout  = +(52 + (Math.random() - 0.5) * 1).toFixed(2)
      const iout  = +(14.8 + (Math.random() - 0.5) * 0.6).toFixed(2)
      const power = +(vout * iout).toFixed(1)
      const eff   = +(power / (vin * iin) * 100).toFixed(1)
      const freq  = +(50 + (Math.random() - 0.5) * 0.1).toFixed(2)
      setReadings({ vin, iin, vout, iout, power, eff, freq })
    }, 800)
    return () => clearInterval(timerRef.current)
  }, [active, setReadings])
}
