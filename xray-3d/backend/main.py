"""
X-Ray → 3D  FastAPI Backend
============================
Endpoints:
  POST /upload-images   – upload one or more X-ray images
  POST /generate-3d     – kick off reconstruction for a session
  GET  /status/{job_id} – poll job progress (SSE-compatible JSON)
  GET  /download-stl    – download the finished STL file
  GET  /sessions/{id}   – retrieve session image list
  DELETE /sessions/{id} – cleanup a session
"""

import os
import uuid
import shutil
import asyncio
import logging
from pathlib import Path
from typing import Optional
from concurrent.futures import ProcessPoolExecutor

from fastapi import (
    FastAPI, File, UploadFile, HTTPException, BackgroundTasks, Query
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from reconstruction import reconstruct

# ─── Config ───────────────────────────────────────────────────────────────────

BASE_DIR    = Path(__file__).parent.parent
UPLOAD_DIR  = BASE_DIR / "uploads"
MODEL_DIR   = BASE_DIR / "models"
MAX_IMAGES  = 50
MAX_MB      = 20          # per-file size limit in megabytes
ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif"}

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# ─── FastAPI app ──────────────────────────────────────────────────────────────
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

# Allow frontend to connect
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def home():
    return {"status": "Backend running"}

# In-memory stores (use Redis / DB for production)
sessions: dict[str, dict]  = {}   # session_id → {images: [...], created_at}
jobs:     dict[str, dict]  = {}   # job_id     → {status, progress, message, result}

# Process pool for CPU-bound reconstruction
_executor = ProcessPoolExecutor(max_workers=2)


# ─── Pydantic models ──────────────────────────────────────────────────────────

class GenerateRequest(BaseModel):
    session_id : str
    image_order: list[int] = Field(default_factory=list,
                                   description="Indices into the session image list, "
                                               "in the desired reconstruction order.")
    quality    : float = Field(default=0.5, ge=0.0, le=1.0,
                               description="0=fast/low-res, 1=slow/high-res")
    threshold  : float = Field(default=0.5, ge=0.0, le=1.0,
                               description="Intensity threshold for segmentation")
    mode       : str   = Field(default="bone",
                               description="'bone' or 'tissue'")
    smooth_iter: int   = Field(default=5, ge=0, le=20,
                               description="Laplacian smoothing iterations")


class JobStatus(BaseModel):
    job_id  : str
    status  : str          # queued | running | done | error
    progress: int          # 0–100
    message : str
    result  : Optional[dict] = None


# ─── Helper utilities ─────────────────────────────────────────────────────────

def _validate_extension(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(ALLOWED_EXT)}"
        )
    return ext


def _session_dir(session_id: str) -> Path:
    return UPLOAD_DIR / session_id


# ─── Endpoints ────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok", "version": "1.0.0"}


# ── 1. Upload images ──────────────────────────────────────────────────────────

@app.post("/upload-images")
async def upload_images(
    files     : list[UploadFile] = File(...),
    session_id: Optional[str]    = Query(default=None,
                                         description="Reuse an existing session"),
):
    """
    Accept one or more X-ray images and store them under a session folder.
    Returns session_id and metadata for each uploaded image.
    """
    if len(files) > MAX_IMAGES:
        raise HTTPException(status_code=400,
                            detail=f"Maximum {MAX_IMAGES} images per upload.")

    # Create or reuse session
    if session_id and session_id in sessions:
        sess = sessions[session_id]
    else:
        session_id = uuid.uuid4().hex
        sess = {"images": [], "created_at": asyncio.get_event_loop().time()}
        sessions[session_id] = sess

    sess_dir = _session_dir(session_id)
    sess_dir.mkdir(parents=True, exist_ok=True)

    uploaded = []
    for f in files:
        _validate_extension(f.filename)

        # Check size
        content = await f.read()
        size_mb = len(content) / (1024 * 1024)
        if size_mb > MAX_MB:
            raise HTTPException(status_code=400,
                                detail=f"'{f.filename}' exceeds {MAX_MB} MB limit.")

        # Save to disk with a unique name to avoid collisions
        safe_name = f"{uuid.uuid4().hex[:8]}_{Path(f.filename).name}"
        dest      = sess_dir / safe_name
        dest.write_bytes(content)

        img_meta = {
            "index"      : len(sess["images"]),
            "filename"   : f.filename,
            "stored_name": safe_name,
            "path"       : str(dest),
            "size_kb"    : round(size_mb * 1024, 1),
        }
        sess["images"].append(img_meta)
        uploaded.append(img_meta)

    return {
        "session_id": session_id,
        "uploaded"  : uploaded,
        "total"     : len(sess["images"]),
    }


# ── 2. Get session info ───────────────────────────────────────────────────────

@app.get("/sessions/{session_id}")
async def get_session(session_id: str):
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found.")
    sess = sessions[session_id]
    # Strip internal 'path' for client response
    images = [
        {k: v for k, v in img.items() if k != "path"}
        for img in sess["images"]
    ]
    return {"session_id": session_id, "images": images, "total": len(images)}


@app.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found.")
    sess_dir = _session_dir(session_id)
    if sess_dir.exists():
        shutil.rmtree(sess_dir)
    del sessions[session_id]
    return {"deleted": session_id}


# ── 3. Trigger reconstruction ─────────────────────────────────────────────────

def _run_reconstruction(job_id: str, image_paths: list[str],
                         quality: float, threshold: float,
                         mode: str, smooth_iter: int):
    """
    Runs in a separate process via ProcessPoolExecutor.
    Updates the global `jobs` dict via a progress callback closure.
    """
    def _cb(pct: int, msg: str):
        jobs[job_id]["progress"] = pct
        jobs[job_id]["message"]  = msg

    jobs[job_id]["status"] = "running"

    result = reconstruct(
        image_paths       = image_paths,
        output_dir        = str(MODEL_DIR),
        quality           = quality,
        threshold         = threshold,
        mode              = mode,
        smooth_iter       = smooth_iter,
        progress_callback = _cb,
    )

    if result["success"]:
        jobs[job_id]["status"]   = "done"
        jobs[job_id]["progress"] = 100
        jobs[job_id]["message"]  = "Reconstruction complete!"
        jobs[job_id]["result"]   = result
    else:
        jobs[job_id]["status"]  = "error"
        jobs[job_id]["message"] = result.get("error", "Unknown error")


@app.post("/generate-3d")
async def generate_3d(req: GenerateRequest, background_tasks: BackgroundTasks):
    """
    Kick off asynchronous 3-D reconstruction for a session.
    Returns a job_id to poll via GET /status/{job_id}.
    """
    if req.session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found.")

    sess   = sessions[req.session_id]
    images = sess["images"]

    if len(images) < 2:
        raise HTTPException(status_code=400,
                            detail="Need at least 2 images for reconstruction.")

    # Respect requested order or use default order
    if req.image_order:
        try:
            ordered = [images[i] for i in req.image_order]
        except IndexError:
            raise HTTPException(status_code=400, detail="image_order index out of range.")
    else:
        ordered = images

    image_paths = [img["path"] for img in ordered]

    job_id = uuid.uuid4().hex
    jobs[job_id] = {
        "job_id"    : job_id,
        "status"    : "queued",
        "progress"  : 0,
        "message"   : "Job queued…",
        "result"    : None,
        "session_id": req.session_id,
    }

    # Run reconstruction in background (non-blocking)
    background_tasks.add_task(
        _run_reconstruction,
        job_id, image_paths, req.quality,
        req.threshold, req.mode, req.smooth_iter,
    )

    return {"job_id": job_id, "status": "queued"}


# ── 4. Poll job status ────────────────────────────────────────────────────────

@app.get("/status/{job_id}", response_model=JobStatus)
async def get_status(job_id: str):
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found.")
    j = jobs[job_id]
    return JobStatus(
        job_id   = j["job_id"],
        status   = j["status"],
        progress = j["progress"],
        message  = j["message"],
        result   = j.get("result"),
    )


# ── 5. Download STL ───────────────────────────────────────────────────────────

@app.get("/download-stl")
async def download_stl(job_id: str = Query(...)):
    """
    Stream the generated STL file to the client.
    """
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found.")

    j = jobs[job_id]
    if j["status"] != "done":
        raise HTTPException(status_code=400,
                            detail=f"Job status is '{j['status']}', not 'done'.")

    stl_path = j["result"]["stl_path"]
    if not os.path.exists(stl_path):
        raise HTTPException(status_code=404, detail="STL file missing on disk.")

    return FileResponse(
        path            = stl_path,
        media_type      = "application/octet-stream",
        filename        = j["result"]["stl_filename"],
    )


# ─── Dev runner ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
