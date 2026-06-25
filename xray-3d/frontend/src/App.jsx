import React, { useState, useCallback, useRef } from 'react'
import axios from 'axios'
import UploadZone    from './components/UploadZone.jsx'
import ImageGrid     from './components/ImageGrid.jsx'
import ControlPanel  from './components/ControlPanel.jsx'
import ProgressOverlay from './components/ProgressOverlay.jsx'
import ModelViewer   from './components/ModelViewer.jsx'
import './App.css'

const API = '/api'   // proxied by Vite to http://localhost:8000

export default function App() {
  // ── Session state ──────────────────────────────────────────────────────────
  const [sessionId,   setSessionId  ] = useState(null)
  const [images,      setImages     ] = useState([])    // [{index,filename,stored_name,size_kb,preview}]
  const [imageOrder,  setImageOrder ] = useState([])    // ordered indices

  // ── Job / progress state ───────────────────────────────────────────────────
  const [jobId,       setJobId      ] = useState(null)
  const [jobStatus,   setJobStatus  ] = useState(null)  // queued|running|done|error
  const [progress,    setProgress   ] = useState(0)
  const [progressMsg, setProgressMsg] = useState('')

  // ── Result state ───────────────────────────────────────────────────────────
  const [stlBlob,     setStlBlob    ] = useState(null)  // Blob for Three.js & download
  const [stlFilename, setStlFilename] = useState('reconstruction.stl')
  const [meshStats,   setMeshStats  ] = useState(null)  // {face_count,vertex_count}

  // ── Settings ───────────────────────────────────────────────────────────────
  const [quality,     setQuality    ] = useState(0.5)
  const [threshold,   setThreshold  ] = useState(0.5)
  const [mode,        setMode       ] = useState('bone')
  const [smoothIter,  setSmoothIter ] = useState(5)

  const pollRef = useRef(null)

  // ── Upload ─────────────────────────────────────────────────────────────────
  const handleUpload = useCallback(async (acceptedFiles) => {
    const formData = new FormData()
    acceptedFiles.forEach(f => formData.append('files', f))

    const params = sessionId ? `?session_id=${sessionId}` : ''
    const { data } = await axios.post(`${API}/upload-images${params}`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })

    // Attach local preview URLs
    const withPreviews = data.uploaded.map((img, i) => ({
      ...img,
      preview: URL.createObjectURL(acceptedFiles[i]),
    }))

    setSessionId(data.session_id)
    setImages(prev => {
      const next = [...prev, ...withPreviews]
      setImageOrder(next.map((_, idx) => idx))
      return next
    })
  }, [sessionId])

  // ── Remove image ───────────────────────────────────────────────────────────
  const handleRemove = useCallback((idx) => {
    setImages(prev => {
      const next = prev.filter((_, i) => i !== idx)
      setImageOrder(next.map((_, i) => i))
      return next
    })
  }, [])

  // ── Reorder images (drag-and-drop in ImageGrid) ────────────────────────────
  const handleReorder = useCallback((newOrder) => {
    setImageOrder(newOrder)
  }, [])

  // ── Poll job status ────────────────────────────────────────────────────────
  const startPolling = useCallback((jid) => {
    if (pollRef.current) clearInterval(pollRef.current)
    pollRef.current = setInterval(async () => {
      try {
        const { data } = await axios.get(`${API}/status/${jid}`)
        setProgress(data.progress)
        setProgressMsg(data.message)
        setJobStatus(data.status)

        if (data.status === 'done') {
          clearInterval(pollRef.current)
          setMeshStats({
            faces   : data.result.face_count,
            vertices: data.result.vertex_count,
          })
          // Fetch STL blob for inline viewer + download
          const stlResp = await axios.get(`${API}/download-stl?job_id=${jid}`, {
            responseType: 'blob',
          })
          setStlBlob(stlResp.data)
          setStlFilename(data.result.stl_filename)
        }
        if (data.status === 'error') {
          clearInterval(pollRef.current)
        }
      } catch (e) {
        console.error('Polling error', e)
      }
    }, 800)
  }, [])

  // ── Generate 3D ────────────────────────────────────────────────────────────
  const handleGenerate = useCallback(async () => {
    if (!sessionId || images.length < 2) return

    // Reset result state
    setStlBlob(null)
    setMeshStats(null)
    setJobStatus('queued')
    setProgress(0)
    setProgressMsg('Queuing job…')

    const { data } = await axios.post(`${API}/generate-3d`, {
      session_id : sessionId,
      image_order: imageOrder,
      quality,
      threshold,
      mode,
      smooth_iter: smoothIter,
    })

    setJobId(data.job_id)
    startPolling(data.job_id)
  }, [sessionId, images, imageOrder, quality, threshold, mode, smoothIter, startPolling])

  // ── Download STL ───────────────────────────────────────────────────────────
  const handleDownload = useCallback(() => {
    if (!stlBlob) return
    const url = URL.createObjectURL(stlBlob)
    const a   = document.createElement('a')
    a.href     = url
    a.download = stlFilename
    a.click()
    URL.revokeObjectURL(url)
  }, [stlBlob, stlFilename])

  // ── Reset session ──────────────────────────────────────────────────────────
  const handleReset = useCallback(async () => {
    if (pollRef.current) clearInterval(pollRef.current)
    if (sessionId) {
      try { await axios.delete(`${API}/sessions/${sessionId}`) } catch (_) {}
    }
    images.forEach(img => URL.revokeObjectURL(img.preview))
    setSessionId(null); setImages([]); setImageOrder([])
    setJobId(null); setJobStatus(null); setProgress(0); setProgressMsg('')
    setStlBlob(null); setMeshStats(null)
  }, [sessionId, images])

  const isProcessing = jobStatus === 'queued' || jobStatus === 'running'

  return (
    <div className="app-shell">
      {/* ── Header ── */}
      <header className="app-header">
        <div className="header-logo">
          <span className="logo-icon">⬡</span>
          <span className="logo-text mono">XRay<span className="accent">→3D</span></span>
        </div>
        <p className="header-tagline">Multi-view X-ray reconstruction · STL export</p>
        {sessionId && (
          <button className="btn-ghost" onClick={handleReset}>New Session</button>
        )}
      </header>

      <main className="app-main">
        {/* ── Left Column ── */}
        <section className="col-left">
          <UploadZone
            onUpload={handleUpload}
            disabled={isProcessing}
            imageCount={images.length}
          />

          {images.length > 0 && (
            <ImageGrid
              images={images}
              order={imageOrder}
              onReorder={handleReorder}
              onRemove={handleRemove}
              disabled={isProcessing}
            />
          )}
        </section>

        {/* ── Right Column ── */}
        <section className="col-right">
          <ControlPanel
            quality={quality}       onQualityChange={setQuality}
            threshold={threshold}   onThresholdChange={setThreshold}
            mode={mode}             onModeChange={setMode}
            smoothIter={smoothIter} onSmoothIterChange={setSmoothIter}
            imageCount={images.length}
            onGenerate={handleGenerate}
            onDownload={handleDownload}
            isProcessing={isProcessing}
            isDone={jobStatus === 'done'}
            isError={jobStatus === 'error'}
            meshStats={meshStats}
          />

          {/* Progress overlay inside right col */}
          {isProcessing && (
            <ProgressOverlay progress={progress} message={progressMsg} />
          )}

          {/* Error banner */}
          {jobStatus === 'error' && (
            <div className="error-banner">
              ⚠ Reconstruction failed — {progressMsg}
            </div>
          )}

          {/* 3D viewer */}
          {stlBlob && (
            <ModelViewer stlBlob={stlBlob} meshStats={meshStats} />
          )}
        </section>
      </main>

      <footer className="app-footer mono">
        <span>XRay→3D Reconstructor v1.0</span>
        <span className="sep">·</span>
        <span>FastAPI · OpenCV · scikit-image · Three.js</span>
      </footer>
    </div>
  )
}
