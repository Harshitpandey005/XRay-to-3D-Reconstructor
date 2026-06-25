#!/usr/bin/env python3
"""
generate_test_xrays.py
======================
Creates a set of synthetic "X-ray" slices of a simple bone-like shape
(cylinder + sphere) that can be used to test the reconstruction pipeline
without real medical images.

Usage:
    python generate_test_xrays.py --count 10 --out test_xrays/
"""

import argparse
import os
import numpy as np
import cv2

def make_xray_slice(idx: int, total: int, size: int = 256) -> np.ndarray:
    """
    Generate one synthetic X-ray slice.
    The shape transitions from an ellipse (top) to a circle (middle) to empty (bottom),
    mimicking a bone cross-section at different heights.
    """
    img = np.zeros((size, size), dtype=np.float32)
    cx, cy = size // 2, size // 2

    # Normalise position along the stack: 0.0 → 1.0
    t = idx / max(total - 1, 1)

    # Outer radius shrinks toward ends (like an ellipsoid)
    r_outer = int(size * 0.35 * np.sin(np.pi * t) + 4)
    r_inner = max(int(r_outer * 0.55), 0)

    # Draw cortical bone shell (bright ring)
    cv2.circle(img, (cx, cy), r_outer, 1.0, thickness=-1)
    # Hollow out medullary canal (darker centre)
    if r_inner > 0:
        cv2.circle(img, (cx, cy), r_inner, 0.25, thickness=-1)

    # Add trabecular texture inside medullary canal
    noise = np.random.normal(0, 0.08, (size, size)).astype(np.float32)
    mask  = img > 0.2
    img[mask] += noise[mask]
    img = np.clip(img, 0, 1)

    # Gaussian blur to soften (simulate X-ray blurring)
    img = cv2.GaussianBlur(img, (7, 7), 1.5)

    # Convert to uint8
    return (img * 255).astype(np.uint8)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--count', type=int, default=12, help='Number of slices')
    parser.add_argument('--size',  type=int, default=256, help='Image size (px)')
    parser.add_argument('--out',   type=str, default='test_xrays', help='Output dir')
    args = parser.parse_args()

    os.makedirs(args.out, exist_ok=True)

    for i in range(args.count):
        img  = make_xray_slice(i, args.count, args.size)
        path = os.path.join(args.out, f'slice_{i:03d}.png')
        cv2.imwrite(path, img)
        print(f'  Wrote {path}')

    print(f'\n✓ {args.count} synthetic X-ray slices saved to ./{args.out}/')
    print('  Upload these via the web UI to test reconstruction.')


if __name__ == '__main__':
    np.random.seed(42)
    main()
