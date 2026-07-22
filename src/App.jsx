import React, { useState, useCallback, useRef } from 'react'
import Header from './components/Header'
import DeviceInfo from './components/DeviceInfo'
import TestPanel from './components/TestPanel'
import ResultBar from './components/ResultBar'
import ActionBar from './components/ActionBar'
import LogConsole from './components/LogConsole'
import Gauges from './components/Gauges'
import StickerPreview from './components/StickerPreview'
import { useWebSocket } from './hooks/useWebSocket'
import { useInstrumentSim } from './hooks/useInstrumentSim'
import { exportReport, printSticker } from './utils/reportExport'
import './App.css'

const INITIAL_STEPS = [
  { id: 1, key: 'impedance',     label: 'Impedance Check',    status: 'idle' },
  { id: 2, key: 'earthLeakage',  label: 'Earth Leakage Test', status: 'idle' },
  { id: 3, key: 'serial',        label: 'Serial Check',       status: 'idle' },
  { id: 4, key: 'fan',           label: 'FAN Check',          status: 'idle' },
  { id: 5, key: 'led',           label: 'LED Check',          status: 'idle' },
  { id: 6, key: 'functionality', label: 'Functionality Check', status: 'idle' },
]

const MANUAL_CONFIRM_STEPS = new Set([3, 4, 5])

export default function App() {
  const [steps, setSteps]             = useState(INITIAL_STEPS)
  const [activeStep, setActiveStep]   = useState(1)
  const [awaitingPass, setAwaitingPass] = useState(false)
  const [serialNo, setSerialNo]       = useState(null)
  const [versionNo, setVersionNo]     = useState(null)
  const [overallResult, setOverallResult] = useState('pending')
  const [logs, setLogs]               = useState([])
  const [faultMsg, setFaultMsg]       = useState(null)
  const [readings, setReadings]       = useState(null)
  const [wsConnected, setWsConnected] = useState(false)

  const stepsRef = useRef(steps)
  stepsRef.current = steps

  const addLog = useCallback((msg, type = 'info') => {
    setLogs(prev => [...prev.slice(-299), { msg, type, ts: new Date().toLocaleTimeString() }])
  }, [])

  const updateStep = useCallback((id, patch) =>
    setSteps(prev => prev.map(s => s.id === id ? { ...s, ...patch } : s)), [])

  // ── WebSocket handler ─────────────────────────────────────────────────────
  const handleWsMessage = useCallback((msg) => {
    switch (msg.type) {
      case 'ws_status':
        setWsConnected(msg.connected)
        addLog(msg.connected ? '🔌 Backend connected' : '🔌 Backend disconnected', msg.connected ? 'pass' : 'warn')
        break
      case 'readings':
        setReadings(msg.data)
        break
      case 'log':
        addLog(msg.data.msg, msg.data.level || 'info')
        break
      case 'step':
        updateStep(msg.data.id, { status: msg.data.status })
        if (msg.data.status === 'running') {
          setActiveStep(msg.data.id)
        }
        if (msg.data.status === 'fail') {
          setFaultMsg(`Step ${msg.data.id} FAILED`)
          setOverallResult('fail')
        }
        if (msg.data.status === 'awaiting') {
          setAwaitingPass(true)
          setActiveStep(msg.data.id)
        }
        if (msg.data.status === 'pass') {
          setAwaitingPass(false)
        }
        break
      case 'step_confirmed':
        // backend confirmed operator pass — advance
        setAwaitingPass(false)
        updateStep(msg.data.id, { status: 'pass' })
        setActiveStep(msg.data.id + 1)
        addLog(`✓  Step ${msg.data.id} operator confirmed`, 'pass')
        break
      case 'serial':
        if (msg.data.sn) setSerialNo(msg.data.sn)
        if (msg.data.ver) setVersionNo(msg.data.ver)
        addLog(`   Serial No: ${msg.data.sn}  |  S/W Ver: ${msg.data.ver}`, 'data')
        break
      case 'fault':
        setFaultMsg(msg.data.msg)
        setOverallResult('fail')
        addLog(`✗  Fault: ${msg.data.msg}`, 'error')
        break
      case 'prompt':
        // operator instruction popup via log
        addLog(`⏸  ${msg.data.msg}`, 'warn')
        break
      case 'all_pass':
        setOverallResult('pass')
        addLog('🏁  All tests completed — OVERALL PASS', 'pass')
        break
      case 'cleared':
        addLog('─── Backend cleared ───', 'muted')
        break
      case 'fault_logged':
        addLog(`📋  Fault logged: ${msg.data.ref}`, 'data')
        break
      default: break
    }
  }, [addLog, updateStep])

  const { send } = useWebSocket({ onMessage: handleWsMessage })

  // ── Simulation (runs when WS is not connected) ────────────────────────────
  useInstrumentSim(setReadings, !wsConnected)

  // ── Test step logic ───────────────────────────────────────────────────────
  const advanceToNext = useCallback((currentId) => {
    const nextId = currentId + 1
    if (nextId <= INITIAL_STEPS.length) {
      setActiveStep(nextId)
      addLog(`   → Next: ${INITIAL_STEPS[nextId - 1].label}`, 'info')
    } else {
      setOverallResult('pass')
      addLog('🏁  All tests completed — OVERALL PASS', 'pass')
    }
  }, [addLog])

  const runStep = useCallback((stepId) => {
    const step = stepsRef.current.find(s => s.id === stepId)
    if (!step || step.status === 'running') return

    // If WS connected, delegate to backend
    if (wsConnected) {
      send({ type: 'run_step', id: stepId })
      updateStep(stepId, { status: 'running' })
      addLog(`▶  Starting: ${step.label} (via backend)`, 'info')
      return
    }

    // Simulation mode
    updateStep(stepId, { status: 'running' })
    addLog(`▶  Starting: ${step.label} [SIM]`, 'info')

    setTimeout(() => {
      const passed = Math.random() > 0.12

      if (!passed) {
        updateStep(stepId, { status: 'fail' })
        const msg = `${step.label} FAILED`
        setFaultMsg(msg)
        setOverallResult('fail')
        addLog(`✗  ${msg}`, 'error')
        return
      }

      if (MANUAL_CONFIRM_STEPS.has(stepId)) {
        updateStep(stepId, { status: 'awaiting' })
        setAwaitingPass(true)
        addLog(`⏸  ${step.label} — awaiting operator confirmation`, 'warn')
        if (stepId === 3) {
          const sn = Math.floor(50000 + Math.random() * 10000)
          setSerialNo(sn)
          setVersionNo('0.2')
          addLog(`   Serial No: ${sn}   |   S/W Ver: 0.2`, 'data')
        }
        return
      }

      updateStep(stepId, { status: 'pass' })
      addLog(`✓  ${step.label} passed`, 'pass')
      advanceToNext(stepId)
    }, 1600 + Math.random() * 1200)
  }, [wsConnected, send, updateStep, addLog, advanceToNext])

  const handlePass = useCallback(() => {
    const step = stepsRef.current.find(s => s.status === 'awaiting')
    if (!step) return
    setAwaitingPass(false)
    updateStep(step.id, { status: 'pass' })
    addLog(`✓  ${step.label} confirmed by operator`, 'pass')
    // Tell backend operator confirmed
    if (wsConnected) {
      send({ type: 'operator_pass', id: step.id })
    }
    advanceToNext(step.id)
  }, [updateStep, addLog, advanceToNext, wsConnected, send])

  const handleRecordFault = useCallback(() => {
    const msg = faultMsg || 'Unknown'
    addLog(`⚠  Fault recorded: ${msg}  |  S/N: ${serialNo ?? 'N/A'}`, 'error')
    if (wsConnected) {
      send({ type: 'record_fault', fault: msg, sn: serialNo })
    }
    setFaultMsg(null)
  }, [faultMsg, serialNo, addLog, wsConnected, send])

  const handleClear = useCallback(() => {
    setSteps(INITIAL_STEPS.map(s => ({ ...s, status: 'idle' })))
    setActiveStep(1)
    setAwaitingPass(false)
    setSerialNo(null)
    setVersionNo(null)
    setOverallResult('pending')
    setFaultMsg(null)
    addLog('─── Session cleared ───', 'muted')
    if (wsConnected) send({ type: 'clear' })
  }, [addLog, wsConnected, send])

  const handleExport = useCallback(() => {
    exportReport({ steps, serialNo, versionNo, readings, logs, overallResult })
    addLog('📄  Report exported to CSV', 'data')
  }, [steps, serialNo, versionNo, readings, logs, overallResult])

  const handlePrintSticker = useCallback(() => {
    printSticker({ serialNo, versionNo, send: wsConnected ? send : null })
    addLog(`🖨  Sticker sent: S/N ${serialNo}`, 'data')
  }, [serialNo, versionNo, wsConnected, send])

  const hasFail     = steps.some(s => s.status === 'fail')
  const canPrintSticker = overallResult === 'pass' && serialNo !== null

  return (
    <div className="app-layout">
      <Header wsConnected={wsConnected} />
      <main className="app-main">

        {/* ── Left column ── */}
        <div className="left-col">
          <DeviceInfo serialNo={serialNo} versionNo={versionNo} />
          <TestPanel
            steps={steps}
            activeStep={activeStep}
            awaitingPass={awaitingPass}
            overallResult={overallResult}
            onRun={runStep}
          />
          <ResultBar result={overallResult} />
          <ActionBar
            awaitingPass={awaitingPass}
            hasFail={hasFail}
            faultMsg={faultMsg}
            canExport={steps.some(s => s.status !== 'idle')}
            onPass={handlePass}
            onRecordFault={handleRecordFault}
            onClear={handleClear}
            onExport={handleExport}
          />
          <StickerPreview
            serialNo={serialNo}
            versionNo={versionNo}
            canPrint={canPrintSticker}
            onPrint={handlePrintSticker}
          />
        </div>

        {/* ── Right column ── */}
        <div className="right-col">
          <Gauges readings={readings} wsConnected={wsConnected} simActive={!wsConnected} />
          <LogConsole logs={logs} />
        </div>

      </main>
    </div>
  )
}
