import React, { useState } from 'react'
import { useDropzone } from 'react-dropzone'
import './UploadZone.css'

const MAX_FILES = 50
const ACCEPT    = { 'image/*': ['.png', '.jpg', '.jpeg', '.bmp', '.tiff', '.tif'] }

export default function UploadZone({ onUpload, disabled, imageCount }) {
  const [uploading, setUploading] = useState(false)
  const [error,     setError    ] = useState(null)

  const onDrop = async (accepted, rejected) => {
    setError(null)
    if (rejected.length > 0) {
      setError(`${rejected.length} file(s) rejected (unsupported format or too large).`)
      return
    }
    if (accepted.length === 0) return
    if (imageCount + accepted.length > MAX_FILES) {
      setError(`Max ${MAX_FILES} images total.`)
      return
    }

    setUploading(true)
    try {
      await onUpload(accepted)
    } catch (e) {
      setError(e?.response?.data?.detail ?? 'Upload failed.')
    } finally {
      setUploading(false)
    }
  }

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept  : ACCEPT,
    maxSize : 20 * 1024 * 1024,  // 20 MB per file
    disabled: disabled || uploading,
    multiple: true,
  })

  return (
    <div className="card">
      <div className="card-title">① Upload X-rays</div>

      <div
        {...getRootProps()}
        className={`drop-zone ${isDragActive ? 'active' : ''} ${(disabled || uploading) ? 'disabled' : ''}`}
      >
        <input {...getInputProps()} />

        <div className="drop-icon">{uploading ? '⟳' : '⬆'}</div>
        <p className="drop-primary">
          {isDragActive
            ? 'Release to upload…'
            : uploading
            ? 'Uploading…'
            : 'Drag & drop X-ray images here'}
        </p>
        <p className="drop-secondary">
          or <span className="link-text">browse files</span>
          &nbsp;· PNG / JPG / TIFF · max 20 MB · up to {MAX_FILES} images
        </p>
        {imageCount > 0 && (
          <div className="drop-badge">
            {imageCount} image{imageCount > 1 ? 's' : ''} loaded
          </div>
        )}
      </div>

      {error && <p className="drop-error">{error}</p>}

      {imageCount < 2 && (
        <p className="upload-hint">
          ℹ At least 2 images are required for 3-D reconstruction.
        </p>
      )}
    </div>
  )
}
