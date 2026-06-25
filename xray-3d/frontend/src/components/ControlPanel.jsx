import React from 'react'
import './ControlPanel.css'

function Slider({ label, value, min, max, step, onChange, unit, hint }) {
  const pct = ((value - min) / (max - min)) * 100
  return (
    <div className="slider-group">
      <div className="slider-header">
        <span className="slider-label">{label}</span>
        <span className="slider-value mono">{
          Number.isInteger(value) ? value : value.toFixed(2)
        }{unit}</span>
      </div>
      <div className="slider-track">
        <input
          type="range"
          min={min}
          max={max}
          step={step}
          value={value}
          onChange={e => onChange(parseFloat(e.target.value))}
          style={{ '--pct': `${pct}%` }}
        />
      </div>
      {hint && <p className="slider-hint">{hint}</p>}
    </div>
  )
}

function ModeToggle({ value, onChange }) {
  return (
    <div className="mode-toggle">
      <span className="slider-label">Segmentation Mode</span>
      <div className="toggle-pills">
        {['bone', 'tissue'].map(m => (
          <button
            key={m}
            className={`pill mono ${value === m ? 'active' : ''}`}
            onClick={() => onChange(m)}
          >
            {m === 'bone' ? '🦴 Bone' : '🫀 Soft Tissue'}
          </button>
        ))}
      </div>
    </div>
  )
}

export default function ControlPanel({
  quality,       onQualityChange,
  threshold,     onThresholdChange,
  mode,          onModeChange,
  smoothIter,    onSmoothIterChange,
  imageCount,
  onGenerate,
  onDownload,
  isProcessing,
  isDone,
  isError,
  meshStats,
}) {
  const canGenerate = imageCount >= 2 && !isProcessing

  return (
    <div className="card control-panel">
      <div className="card-title">③ Reconstruction Settings</div>

      <ModeToggle value={mode} onChange={onModeChange} />

      <div className="sliders">
        <Slider
          label="Quality / Speed"
          value={quality}
          min={0} max={1} step={0.05}
          onChange={onQualityChange}
          unit=""
          hint={
            quality < 0.35 ? 'Fast — low resolution (good for testing)'
            : quality < 0.7 ? 'Balanced — moderate detail'
            :                 'High quality — slow, detailed mesh'
          }
        />

        <Slider
          label="Intensity Threshold"
          value={threshold}
          min={0.1} max={0.95} step={0.05}
          onChange={onThresholdChange}
          unit=""
          hint={
            mode === 'bone'
              ? 'Higher → only dense bone structures'
              : 'Lower → include more soft tissue'
          }
        />

        <Slider
          label="Smoothing Iterations"
          value={smoothIter}
          min={0} max={20} step={1}
          onChange={onSmoothIterChange}
          unit=" iter"
          hint={smoothIter === 0 ? 'No smoothing — raw mesh' : null}
        />
      </div>

      {/* Stats */}
      {isDone && meshStats && (
        <div className="mesh-stats mono">
          <div className="stat">
            <span className="stat-val">{meshStats.vertices.toLocaleString()}</span>
            <span className="stat-lbl">vertices</span>
          </div>
          <div className="stat-sep" />
          <div className="stat">
            <span className="stat-val">{meshStats.faces.toLocaleString()}</span>
            <span className="stat-lbl">faces</span>
          </div>
        </div>
      )}

      {/* Action buttons */}
      <div className="action-buttons">
        <button
          className="btn-primary"
          onClick={onGenerate}
          disabled={!canGenerate}
        >
          {isProcessing ? '⟳ Processing…' : '⬡ Generate 3D Model'}
        </button>

        <button
          className="btn-download"
          onClick={onDownload}
          disabled={!isDone}
        >
          ↓ Download STL
        </button>
      </div>

      {imageCount < 2 && !isProcessing && (
        <p className="panel-note">Upload at least 2 X-ray images to enable generation.</p>
      )}
    </div>
  )
}
