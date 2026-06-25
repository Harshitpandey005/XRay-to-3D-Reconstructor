import React from 'react'
import './ProgressOverlay.css'

export default function ProgressOverlay({ progress, message }) {
  return (
    <div className="card progress-card">
      <div className="card-title">⟳ Processing</div>

      <div className="prog-bar-bg">
        <div
          className="prog-bar-fill"
          style={{ width: `${progress}%` }}
        />
        <span className="prog-pct mono">{progress}%</span>
      </div>

      <p className="prog-msg mono">{message}</p>

      <div className="prog-steps">
        {STEPS.map((s, i) => {
          const threshold = (i / STEPS.length) * 100
          const done      = progress > threshold + (100 / STEPS.length)
          const active    = progress >= threshold && !done
          return (
            <div key={i} className={`step ${done ? 'done' : ''} ${active ? 'active' : ''}`}>
              <span className="step-dot">{done ? '✓' : active ? '◉' : '○'}</span>
              <span className="step-name">{s}</span>
            </div>
          )
        })}
      </div>
    </div>
  )
}

const STEPS = [
  'Load Images',
  'Preprocess',
  'Align (ORB)',
  'Threshold',
  'Build Volume',
  'Marching Cubes',
  'Smooth Mesh',
  'Export STL',
]
