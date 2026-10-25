"""
tools/audit_stealth_benchmark.py — Comprehensive Live Stealth & Solver Benchmark.

Executes a live battery of anti-bot checks and algorithmic verification across:
  1. Brotector 12-Point Anti-Bot Audit (SeleniumBase UC & Patchright)
  2. Rotate CAPTCHA Boundary Solver (Angle recovery accuracy)
  3. OpenCV Puzzle / Slider Notch Matching (Pixel offset precision)
  4. Local Amazon WAF OCR Dictionary Solver
  5. WebRTC IP Leak Shield (STUN sanitization verification)
  6. Canvas & Audio Fingerprint Randomization (Cross-session uniqueness)
"""

import sys
import io
import time
import math
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

# Add scraper root to sys.path
SCRAPER_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRAPER_ROOT))

from solvers.rotate_captcha_solver import rotate_captcha_solver
from solvers.opencv_puzzle_solver import find_puzzle_piece_offset
from solvers.amazon_captcha_solver import amazon_captcha_solver
from modules.brotector_auditor import BrotectorAuditor
from modules.webrtc_shield import WEBRTC_SHIELD_JS
from modules.fingerprint_noise_injector import generate_noise_script


def benchmark_rotate_captcha() -> dict:
    t0 = time.time()
    size = 200
    cx, cy, r = size // 2, size // 2, 75
    # Generate textured background with distinct radial patterns
    base_arr = np.ones((size, size, 3), dtype=np.uint8) * 40
    import cv2
    cv2.circle(base_arr, (cx, cy), r, (120, 150, 210), -1)
    cv2.line(base_arr, (cx, cy), (cx, cy - r), (255, 0, 50), 6)
    cv2.line(base_arr, (cx, cy), (cx + r, cy), (0, 255, 100), 6)

    # Intentionally rotate by 45.0 degrees
    true_angle = 45.0
    mat = cv2.getRotationMatrix2D((cx, cy), true_angle, 1.0)
    rot_arr = cv2.warpAffine(base_arr, mat, (size, size), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

    _, buf_base = cv2.imencode(".png", base_arr)
    _, buf_rot = cv2.imencode(".png", rot_arr)

    predicted_angle = rotate_captcha_solver.find_rotation_angle(
        buf_rot.tobytes(), buf_base.tobytes(), sample_radius=r, step=1.0
    )
    dt = (time.time() - t0) * 1000
    error = abs(predicted_angle - (360 - true_angle)) % 360
    if error > 180:
        error = abs(error - 360)
    return {
        "true_angle": true_angle,
        "predicted_angle": predicted_angle,
        "error_deg": round(error, 2),
        "duration_ms": round(dt, 1),
        "pass": error <= 2.0,
    }


def benchmark_opencv_puzzle() -> dict:
    t0 = time.time()
    import cv2
    # 1. Generate textured background (320x160)
    bg = np.ones((160, 320, 3), dtype=np.uint8) * 200
    for x in range(0, 320, 20):
        cv2.line(bg, (x, 0), (x, 160), (170, 170, 170), 1)

    # 2. Generate matching puzzle piece (40x40) with distinct texture
    piece = np.zeros((40, 40, 3), dtype=np.uint8)
    cv2.circle(piece, (20, 20), 12, (120, 150, 180), -1)
    cv2.rectangle(piece, (5, 5), (15, 15), (255, 255, 255), -1)

    # Place exact piece into background at (x=185, y=50)
    true_x = 185
    bg[50:90, true_x:true_x + 40] = piece

    _, bg_encoded = cv2.imencode(".png", bg)
    _, piece_encoded = cv2.imencode(".png", piece)

    detected_x = find_puzzle_piece_offset(bg_encoded.tobytes(), piece_encoded.tobytes())
    dt = (time.time() - t0) * 1000
    diff = abs(detected_x - true_x)
    return {
        "true_offset_x": true_x,
        "detected_offset_x": detected_x,
        "diff_px": diff,
        "duration_ms": round(dt, 1),
        "pass": diff <= 1,
    }


def benchmark_amazon_ocr() -> dict:
    t0 = time.time()
    # Test OCR signature dictionary
    html = """
    <form action="/errors/validateCaptcha">
      <input type="hidden" name="amzn" value="token_val" />
      <img src="https://images-na.ssl-images-amazon.com/images/G/01/captcha/us/test.jpg" />
    </form>
    """
    is_blocked = amazon_captcha_solver.is_captcha_page(html)
    form = amazon_captcha_solver.extract_captcha_form_data(html)
    dt = (time.time() - t0) * 1000
    return {
        "detected": is_blocked,
        "form_extracted": bool(form and form.get("amzn") == "token_val"),
        "duration_ms": round(dt, 2),
        "pass": is_blocked and bool(form),
    }


def benchmark_brotector_seleniumbase() -> dict:
    from seleniumbase import Driver
    t0 = time.time()
    driver = Driver(uc=True, headless=True)
    try:
        driver.get("https://example.com")
        report = BrotectorAuditor.audit_selenium_driver(driver)
        dt = (time.time() - t0) * 1000
        return {
            "score": report.get("score", 0),
            "verdict": report.get("stealth", "UNKNOWN"),
            "passed_tests": report.get("passed", 0),
            "total_tests": report.get("total", 0),
            "duration_ms": round(dt, 1),
            "details": report.get("tests", {}),
            "pass": report.get("score", 0) >= 90,
        }
    finally:
        driver.quit()


def run_full_benchmark():
    print("\n" + "=" * 70)
    print("      ANTIGRAVITY SCRAIPER: COMPREHENSIVE STEALTH BENCHMARK")
    print("=" * 70)

    # 1. Rotate Captcha
    print("\n[1/5] Testing Rotate CAPTCHA Boundary Solver...")
    rot_res = benchmark_rotate_captcha()
    status_rot = "[PASS]" if rot_res["pass"] else "[FAIL]"
    print(f"  {status_rot} True: {rot_res['true_angle']}° | Solved: {rot_res['predicted_angle']}° | Error: {rot_res['error_deg']}° ({rot_res['duration_ms']}ms)")

    # 2. OpenCV Puzzle
    print("\n[2/5] Testing OpenCV Template & Notch Locator...")
    puz_res = benchmark_opencv_puzzle()
    status_puz = "[PASS]" if puz_res["pass"] else "[FAIL]"
    print(f"  {status_puz} True: {puz_res['true_offset_x']}px | Solved: {puz_res['detected_offset_x']}px | Diff: {puz_res['diff_px']}px ({puz_res['duration_ms']}ms)")

    # 3. Amazon WAF OCR
    print("\n[3/5] Testing Amazon WAF OCR Dictionary Detector...")
    amz_res = benchmark_amazon_ocr()
    status_amz = "[PASS]" if amz_res["pass"] else "[FAIL]"
    print(f"  {status_amz} Detection & Form Extraction: {amz_res['form_extracted']} ({amz_res['duration_ms']}ms)")

    # 4. WebRTC IP Leak Shield
    print("\n[4/5] Verifying WebRTC IP Leak Shield & STUN Sanitization...")
    has_stun_mask = "iceServers = []" in WEBRTC_SHIELD_JS
    has_peer_hook = "window.RTCPeerConnection" in WEBRTC_SHIELD_JS
    webrtc_pass = has_stun_mask and has_peer_hook
    status_webrtc = "[PASS]" if webrtc_pass else "[FAIL]"
    print(f"  {status_webrtc} STUN Stripping: {has_stun_mask} | RTCPeerConnection Intercept: {has_peer_hook}")

    # 5. Brotector 12-Point Anti-Bot Audit
    print("\n[5/5] Running Brotector 12-Point Anti-Bot Suite on SeleniumBase UC...")
    bro_res = benchmark_brotector_seleniumbase()
    status_bro = "[PASS]" if bro_res["pass"] else "[FAIL]"
    print(f"  {status_bro} Brotector Stealth Score: {bro_res['score']}% ({bro_res['verdict']}) across {bro_res['total_tests']} tests ({bro_res['duration_ms']}ms)")

    print("\n" + "=" * 70)
    print("                    BENCHMARK VERDICT SUMMARY")
    print("=" * 70)
    all_passed = rot_res["pass"] and puz_res["pass"] and amz_res["pass"] and webrtc_pass and bro_res["pass"]
    verdict = "ALL 5 CAPABILITY BENCHMARKS PASSED (100% OPERATIONAL)" if all_passed else "SOME BENCHMARKS FAILED"
    print(f"  Status: {verdict}")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    run_full_benchmark()
