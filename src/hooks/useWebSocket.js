import { useEffect, useRef, useCallback } from 'react'

/**
 * WebSocket hook — connects to the Python backend bridge.
 * The Python side should run a small ws server (e.g. websockets library)
 * on ws://localhost:8765 and push JSON frames like:
 *   { type: 'readings', data: { vin, iin, vout, iout, freq, power, eff } }
 *   { type: 'log',      data: { msg, level } }
 *   { type: 'step',     data: { id, status } }
 *   { type: 'serial',   data: { sn, ver } }
 */
export function useWebSocket({ onMessage, url = 'ws://localhost:8765' }) {
  const wsRef       = useRef(null)
  const retryRef    = useRef(null)
  const mountedRef  = useRef(true)

  const connect = useCallback(() => {
    if (!mountedRef.current) return
    try {
      const ws = new WebSocket(url)
      wsRef.current = ws

      ws.onopen = () => {
        onMessage({ type: 'ws_status', connected: true })
        clearTimeout(retryRef.current)
      }

      ws.onmessage = (e) => {
        try {
          const parsed = JSON.parse(e.data)
          onMessage(parsed)
        } catch { /* ignore malformed */ }
      }

      ws.onclose = () => {
        onMessage({ type: 'ws_status', connected: false })
        // retry every 3 s
        if (mountedRef.current) {
          retryRef.current = setTimeout(connect, 3000)
        }
      }

      ws.onerror = () => ws.close()
    } catch { /* WebSocket not available */ }
  }, [url, onMessage])

  useEffect(() => {
    connect()
    return () => {
      mountedRef.current = false
      clearTimeout(retryRef.current)
      wsRef.current?.close()
    }
  }, [connect])

  const send = useCallback((obj) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(obj))
    }
  }, [])

  return { send }
}
