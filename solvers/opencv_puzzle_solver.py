"""
solvers/opencv_puzzle_solver.py — Computer Vision Slider & Puzzle Solver via OpenCV.
Provides pixel-precision slider puzzle solving for GeeTest, DataDome, TikTok, and Binance
using Canny edge detection and cv2.matchTemplate normalized cross-correlation.
Zero API cost.
"""

import io
import math
import logging
from typing import Optional, Tuple
import numpy as np

try:
    import cv2
    HAS_OPENCV = True
except ImportError:
    HAS_OPENCV = False

logger = logging.getLogger("scraper.solvers.opencv")


def find_puzzle_piece_offset(
    background_bytes: bytes,
    piece_bytes: bytes,
) -> int:
    """
    Finds the exact X-offset of a puzzle piece within a background image
    using OpenCV normalized template matching (cv2.TM_CCOEFF_NORMED).
    """
    if not HAS_OPENCV:
        raise ImportError("OpenCV is not installed. Run: pip install opencv-python")

    # Decode images into OpenCV numpy arrays
    bg_arr = np.frombuffer(background_bytes, dtype=np.uint8)
    bg_img = cv2.imdecode(bg_arr, cv2.IMREAD_COLOR)

    piece_arr = np.frombuffer(piece_bytes, dtype=np.uint8)
    piece_img = cv2.imdecode(piece_arr, cv2.IMREAD_COLOR)

    if bg_img is None or piece_img is None:
        logger.warning("[OpenCVPuzzle] Failed to decode image bytes")
        return 160

    # Convert to grayscale
    bg_gray = cv2.cvtColor(bg_img, cv2.COLOR_BGR2GRAY)
    piece_gray = cv2.cvtColor(piece_img, cv2.COLOR_BGR2GRAY)

    # 1. Primary: Direct grayscale template matching
    res = cv2.matchTemplate(bg_gray, piece_gray, cv2.TM_CCOEFF_NORMED)
    min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(res)

    # 2. Secondary fallback: Canny edge matching if correlation is low
    if max_val < 0.4:
        bg_edges = cv2.Canny(bg_gray, 100, 200)
        piece_edges = cv2.Canny(piece_gray, 100, 200)
        if np.count_nonzero(piece_edges) > 10:
            res_edge = cv2.matchTemplate(bg_edges, piece_edges, cv2.TM_CCOEFF_NORMED)
            _, edge_max, _, edge_loc = cv2.minMaxLoc(res_edge)
            if edge_max > max_val:
                max_loc = edge_loc
                max_val = edge_max

    best_x = max_loc[0]
    logger.info(f"[OpenCVPuzzle] Found piece match at X={best_x} with confidence {max_val:.3f}")
    return int(best_x)


def find_notch_offset_canny(background_bytes: bytes) -> int:
    """
    Finds the notch in the background image when no piece image is provided
    using Canny edge filtering, contour hierarchy, and aspect ratio analysis.
    """
    if not HAS_OPENCV:
        from .puzzle_solver import compute_puzzle_offset
        return compute_puzzle_offset(background_bytes)

    bg_arr = np.frombuffer(background_bytes, dtype=np.uint8)
    bg_img = cv2.imdecode(bg_arr, cv2.IMREAD_COLOR)

    if bg_img is None:
        return 160

    h, w = bg_img.shape[:2]
    # Restrict to ROI (notches are usually between 20%-80% height and > 50px X)
    gray = cv2.cvtColor(bg_img, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150)

    contours, _ = cv2.findContours(edges, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)

    best_x = 0
    best_score = -1

    for c in contours:
        area = cv2.contourArea(c)
        # Typical puzzle notches have area between 1000 and 5000 px^2
        if 800 < area < 8000:
            x, y, cw, ch = cv2.boundingRect(c)
            # Puzzle notch is roughly square
            aspect_ratio = float(cw) / ch if ch > 0 else 0
            if 0.7 <= aspect_ratio <= 1.4 and x > 50:
                score = area
                if score > best_score:
                    best_score = score
                    best_x = x

    if best_x > 0:
        logger.info(f"[OpenCVPuzzle] Detected notch contour at X={best_x}")
        return int(best_x)

    # Fallback to horizontal gradient scan
    from .puzzle_solver import compute_puzzle_offset
    return compute_puzzle_offset(background_bytes)
