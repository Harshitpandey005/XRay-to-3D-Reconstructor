# XRay-to-3D-Reconstructor

# XRay → 3D Reconstructor

A full-stack web application that converts multiple uploaded X-ray images into a 3D mesh and exports it as an STL file.

```
Multi-view X-rays ──→ Preprocessing ──→ Alignment ──→ Volume ──→ Marching Cubes ──→ STL
```

---

## Features

- **Drag-and-drop** image upload (PNG / JPG / TIFF, up to 20 MB each)
- **Drag-to-reorder** slices before reconstruction
- **Bone vs Soft-tissue** segmentation mode
- **Quality slider** (fast draft ↔ high-res)
- **Intensity threshold** slider
- **Real-time progress** tracking with per-step pipeline display
- **Interactive 3D viewer** (Three.js, orbit/zoom/pan)
- **One-click STL download**

---

## Folder Structure

```
xray-3d/
├── backend/
│   ├── main.py             ← FastAPI app (endpoints)
│   ├── reconstruction.py   ← Full pipeline (preprocess→STL)
│   └── requirements.txt
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── vite.config.js
│   └── src/
│       ├── main.jsx
│       ├── App.jsx / App.css
│       ├── index.css
│       └── components/
│           ├── UploadZone.jsx / .css
│           ├── ImageGrid.jsx / .css
│           ├── ControlPanel.jsx / .css
│           ├── ProgressOverlay.jsx / .css
│           └── ModelViewer.jsx / .css
├── models/                 ← Generated STL files (auto-created)
├── uploads/                ← Temp uploaded images (auto-created)
├── generate_test_xrays.py  ← Helper: create synthetic test images
└── README.md
```

---

## Prerequisites

| Tool    | Version |
|---------|---------|
| Python  | ≥ 3.10  |
| Node.js | ≥ 18    |
| npm     | ≥ 9     |

---

## Quick Start

### 1 — Clone / unzip the project

```bash
cd xray-3d
```

### 2 — Backend Setup

```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Start FastAPI server
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at **http://localhost:8000**  
Swagger UI: **http://localhost:8000/docs**

### 3 — Frontend Setup

Open a **new terminal**:

```bash
cd frontend

# Install Node dependencies
npm install

# Start Vite dev server (proxies /api → localhost:8000)
npm run dev
```

The app will open at **http://localhost:5173**

---

## Generate Test Images (optional)

If you don't have real X-ray images, generate synthetic bone slices:

```bash
# From the project root (activate backend venv first)
python generate_test_xrays.py --count 12 --out test_xrays/
```

Then upload the files from `test_xrays/` via the web UI.

---

## API Reference

| Method | Endpoint              | Description                             |
|--------|-----------------------|-----------------------------------------|
| GET    | `/health`             | Health check                            |
| POST   | `/upload-images`      | Upload X-ray files (multipart/form-data)|
| GET    | `/sessions/{id}`      | Get session image list                  |
| DELETE | `/sessions/{id}`      | Delete session & files                  |
| POST   | `/generate-3d`        | Start reconstruction job (async)        |
| GET    | `/status/{job_id}`    | Poll job progress                       |
| GET    | `/download-stl`       | Download STL (`?job_id=...`)            |

### POST /generate-3d — Request Body

```json
{
  "session_id":  "abc123",
  "image_order": [0, 2, 1, 3],   // optional, re-orders slices
  "quality":     0.5,             // 0.0–1.0
  "threshold":   0.5,             // 0.0–1.0
  "mode":        "bone",          // "bone" | "tissue"
  "smooth_iter": 5                // 0–20
}
```

---

## Reconstruction Pipeline (reconstruction.py)

```
Step 1  PREPROCESS    → grayscale, normalise [0,1], Gaussian denoise
Step 2  ALIGN         → ORB keypoints + RANSAC homography per image pair
Step 3  THRESHOLD     → binary mask (bone = bright; tissue = mid-range)
Step 4  BUILD VOLUME  → resize slices, stack into 3-D numpy array
Step 5  INTERPOLATE   → scipy.ndimage.zoom along Z axis (quality × 4)
Step 6  MARCHING CUBES→ skimage.measure.marching_cubes (iso = 0.5)
Step 7  SMOOTH MESH   → trimesh Laplacian smoothing
Step 8  EXPORT STL    → trimesh .export()
```

---

## Production Considerations

- Replace in-memory `sessions`/`jobs` dicts with Redis or a DB
- Use a task queue (Celery + Redis) instead of FastAPI BackgroundTasks
- Add authentication & per-user rate limiting
- Store uploads in S3/GCS instead of local disk
- Add STL file expiry / cleanup job
- HTTPS + CORS locked to your domain

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| "Marching Cubes produced no surface" | Lower threshold slider or switch mode |
| Upload fails with 413 | Resize images before uploading |
| 3D viewer blank | Check browser console; ensure STL download succeeded |
| ORB alignment warning | Images may be too different — reconstruction still works without alignment |

---

## License

MIT — for research/educational use. Not for clinical diagnosis.
