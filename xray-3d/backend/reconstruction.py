"""
X-Ray to 3D Reconstruction Pipeline
=====================================
Converts a stack of X-ray images into a 3D volumetric mesh (STL).

Pipeline:
  1. Preprocessing  – grayscale, normalize, denoise
  2. Alignment      – ORB feature matching to register images
  3. Thresholding   – separate bone/tissue based on intensity
  4. Volume Build   – stack 2-D slices into a 3-D numpy array
  5. Interpolation  – upsample slices for smoother volume
  6. Marching Cubes – extract isosurface from volume
  7. Mesh Smoothing – Laplacian + noise reduction
  8. STL Export     – save via trimesh
"""

import os
import uuid
import logging
import numpy as np
import cv2
from scipy.ndimage import gaussian_filter, zoom
from skimage import measure, morphology
from skimage.filters import gaussian
import trimesh

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# STEP 1 – Preprocessing
# ─────────────────────────────────────────────────────────────────────────────

def preprocess_image(img: np.ndarray, blur_sigma: float = 1.5) -> np.ndarray:
    """
    Convert to grayscale, normalise intensity to [0,1], and apply
    Gaussian noise-reduction blur.
    """
    # Convert BGR/BGRA → grayscale if necessary
    if img.ndim == 3:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    else:
        gray = img.copy()

    # Normalise to float32 in [0, 1]
    gray = gray.astype(np.float32)
    gray = (gray - gray.min()) / (gray.max() - gray.min() + 1e-8)

    # Gaussian blur for denoising
    gray = gaussian(gray, sigma=blur_sigma)

    return gray.astype(np.float32)


# ─────────────────────────────────────────────────────────────────────────────
# STEP 2 – Alignment (ORB feature matching)
# ─────────────────────────────────────────────────────────────────────────────

def align_images(images: list[np.ndarray]) -> list[np.ndarray]:
    """
    Align a list of preprocessed (float32 [0,1]) images using ORB feature
    matching against the first image as the reference frame.

    Falls back to returning images unaligned if feature matching fails
    (e.g. too few keypoints in very sparse X-rays).
    """
    if len(images) < 2:
        return images

    aligned = [images[0]]
    h, w = images[0].shape[:2]

    # ORB detector – fast, patent-free
    orb = cv2.ORB_create(nfeatures=1000)
    bf  = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)

    # Reference: convert to uint8 for ORB
    ref_u8 = (images[0] * 255).astype(np.uint8)
    kp_ref, des_ref = orb.detectAndCompute(ref_u8, None)

    for idx, img in enumerate(images[1:], start=1):
        img_u8 = (img * 255).astype(np.uint8)
        kp, des = orb.detectAndCompute(img_u8, None)

        if des is None or des_ref is None or len(des) < 4 or len(des_ref) < 4:
            logger.warning("Image %d: too few keypoints, skipping alignment.", idx)
            aligned.append(img)
            continue

        matches = bf.match(des_ref, des)
        matches = sorted(matches, key=lambda m: m.distance)

        # Need at least 4 matches for a homography
        if len(matches) < 4:
            logger.warning("Image %d: not enough matches (%d), skipping.", idx, len(matches))
            aligned.append(img)
            continue

        # Use top 50 % of matches for robustness
        good = matches[: max(4, len(matches) // 2)]

        src_pts = np.float32([kp_ref[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
        dst_pts = np.float32([kp[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)

        M, mask = cv2.findHomography(dst_pts, src_pts, cv2.RANSAC, 5.0)

        if M is None:
            logger.warning("Image %d: homography failed, skipping.", idx)
            aligned.append(img)
            continue

        warped = cv2.warpPerspective(img, M, (w, h))
        aligned.append(warped)

    return aligned


# ─────────────────────────────────────────────────────────────────────────────
# STEP 3 – Thresholding (bone vs soft-tissue)
# ─────────────────────────────────────────────────────────────────────────────

def threshold_image(img: np.ndarray, threshold: float, mode: str = "bone") -> np.ndarray:
    """
    Apply intensity threshold.

    mode="bone"   → keep bright regions (bone in X-ray is bright/white)
    mode="tissue" → keep mid-range regions
    """
    if mode == "bone":
        binary = (img >= threshold).astype(np.float32)
    else:  # soft tissue – mid-range
        binary = ((img >= threshold * 0.3) & (img < threshold)).astype(np.float32)

    # Small morphological cleanup: remove tiny speckles
    binary_bool = binary.astype(bool)
    binary_bool = morphology.remove_small_objects(binary_bool, min_size=64)
    return binary_bool.astype(np.float32)


# ─────────────────────────────────────────────────────────────────────────────
# STEP 4 & 5 – Volume construction + interpolation
# ─────────────────────────────────────────────────────────────────────────────

def build_volume(
    slices: list[np.ndarray],
    target_size: tuple[int, int] = (128, 128),
    quality: float = 0.5,
) -> np.ndarray:
    """
    Stack 2-D slice arrays into a 3-D volume.

    quality (0–1) controls:
      - XY resolution   : 64–256 px per side
      - Z interpolation : multiply slice count by 1–4×
    """
    # Map quality to resolution
    xy_res    = int(64  + quality * 192)   # 64 … 256
    z_scale   = 1.0 + quality * 3.0        # 1× … 4× slice upsampling

    # Resize each slice to consistent XY dimensions
    resized = []
    for s in slices:
        s_resized = cv2.resize(s, (xy_res, xy_res), interpolation=cv2.INTER_LINEAR)
        resized.append(s_resized)

    volume = np.stack(resized, axis=0)  # shape: (Z, Y, X)

    # Interpolate along the Z axis for a smoother volume
    if z_scale > 1.0:
        volume = zoom(volume, (z_scale, 1.0, 1.0), order=1)

    # Light Gaussian blur over the full volume to smooth out stacking artefacts
    volume = gaussian_filter(volume, sigma=1.0)

    return volume.astype(np.float32)


# ─────────────────────────────────────────────────────────────────────────────
# STEP 6 – Marching Cubes surface extraction
# ─────────────────────────────────────────────────────────────────────────────

def extract_surface(volume: np.ndarray, iso_level: float = 0.5) -> tuple:
    """
    Run the Marching Cubes algorithm on the volume to extract an isosurface.

    Returns (vertices, faces, normals) ready for mesh construction.
    """
    # Clamp iso_level to valid range inside volume values
    vmin, vmax = volume.min(), volume.max()
    iso_level  = float(np.clip(iso_level, vmin + 0.01, vmax - 0.01))

    verts, faces, normals, _ = measure.marching_cubes(
        volume,
        level=iso_level,
        spacing=(1.0, 1.0, 1.0),
        allow_degenerate=False,
    )
    return verts, faces, normals


# ─────────────────────────────────────────────────────────────────────────────
# STEP 7 – Mesh smoothing & STL export
# ─────────────────────────────────────────────────────────────────────────────
# (same imports and code above unchanged)

# ─────────────────────────────────────────────────────────────────────────────
# STEP 7 – Mesh smoothing & STL export (FIXED)
# ─────────────────────────────────────────────────────────────────────────────

def smooth_and_export(
    verts: np.ndarray,
    faces: np.ndarray,
    output_path: str,
    smooth_iter: int = 5,
) -> str:
    """
    Build a trimesh Mesh, apply Laplacian smoothing, and export as STL.
    """

    mesh = trimesh.Trimesh(vertices=verts, faces=faces, process=True)

    # ✅ FIXED: Safe mesh cleanup (works for all trimesh versions)
    try:
        mesh.process(validate=True)
    except Exception as e:
        logger.warning("Mesh processing warning: %s", e)

    # Optional cleanup (safe)
    try:
        mesh.remove_unreferenced_vertices()
    except Exception:
        pass

    # Laplacian smoothing
    try:
        trimesh.smoothing.filter_laplacian(mesh, lamb=0.5, iterations=smooth_iter)
    except Exception as e:
        logger.warning("Smoothing failed (%s); continuing without it.", e)

    # Center mesh
    mesh.apply_translation(-mesh.centroid)

    # Export STL
    mesh.export(output_path)
    logger.info("STL exported → %s  (%d faces)", output_path, len(mesh.faces))

    return output_path


# ─────────────────────────────────────────────────────────────────────────────
# Main orchestration function
# ─────────────────────────────────────────────────────────────────────────────

def reconstruct(
    image_paths: list[str],
    output_dir: str,
    quality: float = 0.5,
    threshold: float = 0.5,
    mode: str = "bone",
    smooth_iter: int = 5,
    progress_callback=None,
) -> dict:
    """
    Full reconstruction pipeline.

    Parameters
    ----------
    image_paths    : ordered list of file paths to X-ray images
    output_dir     : directory where the STL will be written
    quality        : 0.0 (fast/low-res) … 1.0 (slow/high-res)
    threshold      : intensity cut-off for segmentation (0.0–1.0)
    mode           : "bone" | "tissue"
    smooth_iter    : Laplacian smoothing iterations
    progress_callback : callable(pct: int, msg: str) → None

    Returns
    -------
    dict with keys: stl_path, face_count, vertex_count, success, error
    """

    def _progress(pct: int, msg: str):
        if progress_callback:
            progress_callback(pct, msg)
        logger.info("[%3d%%] %s", pct, msg)

    try:
        if len(image_paths) < 2:
            raise ValueError("At least 2 X-ray images are required for reconstruction.")

        # ── Load images ──────────────────────────────────────────────────────
        _progress(5, "Loading images…")
        raw_images = []
        for p in image_paths:
            img = cv2.imread(p, cv2.IMREAD_UNCHANGED)
            if img is None:
                raise ValueError(f"Could not read image: {os.path.basename(p)}")
            raw_images.append(img)

        # ── Step 1: Preprocess ───────────────────────────────────────────────
        _progress(15, "Preprocessing images (grayscale, normalise, denoise)…")
        preprocessed = [preprocess_image(img, blur_sigma=1.5) for img in raw_images]

        # ── Step 2: Align ────────────────────────────────────────────────────
        _progress(30, "Aligning images (ORB feature matching)…")
        aligned = align_images(preprocessed)

        # ── Step 3: Threshold ────────────────────────────────────────────────
        _progress(45, f"Thresholding images (mode={mode}, thr={threshold:.2f})…")
        thresholded = [threshold_image(img, threshold, mode) for img in aligned]

        # ── Step 4 & 5: Build volume ─────────────────────────────────────────
        _progress(55, "Building 3-D volume (stacking + interpolation)…")
        volume = build_volume(thresholded, quality=quality)

        # ── Step 6: Marching Cubes ───────────────────────────────────────────
        _progress(70, "Extracting isosurface (Marching Cubes)…")
        verts, faces, normals = extract_surface(volume, iso_level=0.5)

        if len(faces) == 0:
            raise ValueError(
                "Marching Cubes produced no surface. "
                "Try lowering the threshold or changing the mode."
            )

        # ── Step 7: Smooth & Export ──────────────────────────────────────────
        _progress(85, "Smoothing mesh and exporting STL…")
        stl_filename = f"reconstruction_{uuid.uuid4().hex[:8]}.stl"
        stl_path     = os.path.join(output_dir, stl_filename)
        smooth_and_export(verts, faces, stl_path, smooth_iter=smooth_iter)

        _progress(100, "Done!")

        return {
            "success"      : True,
            "stl_path"     : stl_path,
            "stl_filename" : stl_filename,
            "face_count"   : len(faces),
            "vertex_count" : len(verts),
            "error"        : None,
        }

    except Exception as exc:
        logger.exception("Reconstruction failed: %s", exc)
        return {
            "success"      : False,
            "stl_path"     : None,
            "stl_filename" : None,
            "face_count"   : 0,
            "vertex_count" : 0,
            "error"        : str(exc),
        }
