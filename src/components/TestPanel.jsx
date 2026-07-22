import React from 'react'
import TestStep from './TestStep'
import '../styles/TestPanel.css'

export default function TestPanel({ steps, activeStep, awaitingPass, overallResult, onRun }) {
  return (
    <div className="test-panel">
      <div className="tp-header">
        <span className="tp-title">TEST SEQUENCE</span>
        <span className="tp-subtitle">{steps.length} stages</span>
      </div>
      <div className="tp-steps">
        {steps.map((step, idx) => {
          const isActive   = step.id === activeStep
          const isDisabled = step.id > activeStep || overallResult === 'fail'
          const isAwaiting = step.status === 'awaiting'

          return (
            <TestStep
              key={step.id}
              step={step}
              index={idx}
              isActive={isActive}
              isDisabled={isDisabled && step.status === 'idle'}
              isAwaiting={isAwaiting}
              awaitingPass={awaitingPass}
              onRun={() => onRun(step.id)}
            />
          )
        })}
      </div>
    </div>
  )
}
