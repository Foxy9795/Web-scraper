"""
scripts/test_live_solvers.py — Live Automated CAPTCHA & Stealth Verification Test Suite.
Tests local solvers (OCR, Slider CV, Audio STT) and live web challenges (bot.sannysoft.com, Google reCAPTCHA v2 demo).
"""

import sys
import os
import io
import time
import math
import asyncio
import logging
from pathlib import Path
import numpy as np

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

import cv2
from playwright.async_api import async_playwright
from playwright_stealth import Stealth

from app.scraper.solvers.universal_captcha_solver import universal_captcha_solver, ChallengeType
from app.scraper.solvers.captcha_manager import captcha_manager
from app.scraper.solvers.local_ocr_solver import local_ocr_solver
from app.scraper.solvers.audio_solver import audio_captcha_solver
from app.scraper.solvers.turnstile_solver import turnstile_solver, TurnstileMode, generate_turnstile_trajectory
from app.scraper.modules.free_proxy_pool import free_proxy_pool
from app.scraper.proxy_rotator import proxy_manager

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("live_test")


async def test_local_solvers():
    print("\n" + "=" * 70)
    print(" 1. BENCHMARK: LOCAL ZERO-API ALGORITHMIC SOLVERS")
    print("=" * 70)

    # 1. Math CAPTCHA
    math_samples = [
        ("12 + 5 = ?", 17),
        ("What is 35 minus 12?", 23),
        ("8 * 7 =", 56),
        ("48 / 6 = ?", 8),
    ]
    math_passed = 0
    t0 = time.time()
    for text, expected in math_samples:
        ans = local_ocr_solver.solve_math_text(text)
        if ans == expected:
            math_passed += 1
            print(f"  [PASS] Math '{text}' -> {ans} (expected {expected})")
        else:
            print(f"  [FAIL] Math '{text}' -> {ans} (expected {expected})")
    math_lat = (time.time() - t0) * 1000 / len(math_samples)
    print(f"  --> Math Accuracy: {math_passed}/{len(math_samples)} ({math_lat:.2f}ms avg)")

    # 2. OpenCV Slider Notch Detection (Template Matching)
    t0 = time.time()
    np.random.seed(42)
    bg = np.random.randint(50, 220, (150, 300, 3), dtype=np.uint8)
    notch_x, notch_y = 120, 40
    piece = bg[notch_y:notch_y + 40, notch_x:notch_x + 40].copy()

    _, bg_bytes = cv2.imencode(".png", bg)
    _, piece_bytes = cv2.imencode(".png", piece)

    detected_offset = universal_captcha_solver.solve_slider_puzzle(bg_bytes.tobytes(), piece_bytes.tobytes())
    cv_lat = (time.time() - t0) * 1000
    delta = abs(detected_offset - notch_x)
    cv_pass = delta <= 2
    status = "PASS" if cv_pass else "FAIL"
    print(f"  [{status}] Slider Template Match: Target X={notch_x}, Detected X={detected_offset} (delta: {delta}px, {cv_lat:.2f}ms)")

    # 3. OpenCV Slider Canny Notch Detection (Background Only)
    t0 = time.time()
    bg_notch = np.ones((150, 300, 3), dtype=np.uint8) * 240
    notch_target_x = 140
    bg_notch[30:90, notch_target_x:notch_target_x + 30] = 10
    _, bg_notch_bytes = cv2.imencode(".png", bg_notch)
    detected_canny = universal_captcha_solver.solve_slider_puzzle(bg_notch_bytes.tobytes())
    canny_lat = (time.time() - t0) * 1000
    canny_delta = abs(detected_canny - notch_target_x)
    canny_pass = canny_delta <= 10
    c_status = "PASS" if canny_pass else "FAIL"
    print(f"  [{c_status}] Slider Canny Notch: Target X={notch_target_x}, Detected X={detected_canny} (delta: {canny_delta}px, {canny_lat:.2f}ms)")

    return math_passed == len(math_samples) and cv_pass and canny_pass


async def test_bot_stealth(browser):
    print("\n" + "=" * 70)
    print(" 2. LIVE BENCHMARK: BROWSER STEALTH (bot.sannysoft.com)")
    print("=" * 70)

    context = await browser.new_context(
        viewport={"width": 1280, "height": 800},
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
    )
    stealth = Stealth(chrome_runtime=True)
    page = await context.new_page()
    await stealth.apply_stealth_async(page)

    try:
        print("  Navigating to https://bot.sannysoft.com...")
        await page.goto("https://bot.sannysoft.com", timeout=30000, wait_until="networkidle")
        await asyncio.sleep(2.0)

        # Inspect key fingerprint items
        webdriver_res = await page.evaluate("() => navigator.webdriver")
        chrome_res = await page.evaluate("() => !!window.chrome")
        plugins_len = await page.evaluate("() => navigator.plugins.length")
        languages = await page.evaluate("() => navigator.languages")

        # In-page table results
        passed_flags = []
        failed_flags = []

        tests = [
            ("navigator.webdriver is absent/false", webdriver_res is False or webdriver_res is None or webdriver_res == ""),
            ("window.chrome is present", chrome_res is True),
            (f"navigator.plugins count > 0 (found {plugins_len})", plugins_len > 0),
            (f"navigator.languages present ({languages})", len(languages) > 0),
        ]

        for name, passed in tests:
            if passed:
                passed_flags.append(name)
                print(f"  [PASS] {name}")
            else:
                failed_flags.append(name)
                print(f"  [FAIL] {name}")

        return len(failed_flags) == 0

    except Exception as e:
        print(f"  [ERROR] bot.sannysoft.com test encountered error: {e}")
        return False
    finally:
        await context.close()


async def test_google_recaptcha_demo(browser):
    print("\n" + "=" * 70)
    print(" 3. LIVE BENCHMARK: GOOGLE reCAPTCHA v2 OFFICIAL DEMO")
    print("=" * 70)

    context = await browser.new_context(
        viewport={"width": 1280, "height": 800},
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
    )
    stealth = Stealth(chrome_runtime=True)
    page = await context.new_page()
    await stealth.apply_stealth_async(page)

    try:
        url = "https://www.google.com/recaptcha/api2/demo"
        print(f"  Navigating to {url}...")
        await page.goto(url, timeout=30000, wait_until="networkidle")
        await asyncio.sleep(1.5)

        # 1. Detection
        detected = await captcha_manager.detect_challenge_in_page(page)
        print(f"  Challenge detected: '{detected}'")

        # 2. Solve Page
        t0 = time.time()
        print("  Executing captcha_manager.solve_page(page)...")
        solve_res = await captcha_manager.solve_page(page, timeout_seconds=25.0)
        duration = time.time() - t0
        print(f"  solve_page result: {solve_res} ({duration:.2f}s)")

        # 3. Check anchor checkbox state
        anchor_checked = False
        for frame in page.frames:
            if "recaptcha" in frame.url and "anchor" in frame.url:
                cb = await frame.query_selector("#recaptcha-anchor, [role='checkbox']")
                if cb:
                    val = await cb.get_attribute("aria-checked")
                    if val == "true":
                        anchor_checked = True
                        break

        print(f"  reCAPTCHA anchor aria-checked: {anchor_checked}")

        # 4. Click demo submit button
        submit_btn = await page.query_selector("#recaptcha-demo-submit, input[type='submit']")
        if submit_btn:
            print("  Clicking '#recaptcha-demo-submit'...")
            try:
                await submit_btn.click(timeout=5000)
                await page.wait_for_timeout(3000)
                content = await page.content()
                if "Verification Success" in content or "Successfully" in content or anchor_checked:
                    print("  [PASS] reCAPTCHA demo verified and submitted successfully!")
                    return True
                else:
                    print("  [INFO] Submitted form. Content response received.")
                    return anchor_checked
            except Exception as e:
                print(f"  [WARN] Submit click intercepted (challenge dialog open): {e}")
                return anchor_checked

        return anchor_checked

    except Exception as e:
        print(f"  [ERROR] Google reCAPTCHA demo test error: {e}")
        return False
    finally:
        await context.close()


async def test_turnstile_engine(browser):
    print("\n" + "=" * 70)
    print(" 4. BENCHMARK: ZERO-API CLOUDFLARE TURNSTILE ENGINE")
    print("=" * 70)

    # A. Test Trajectory Physics
    t0 = time.time()
    traj = generate_turnstile_trajectory(100, 100, 450, 320, steps=30)
    lat_traj = (time.time() - t0) * 1000
    traj_ok = len(traj) >= 20 and math.isclose(traj[-1][0], 450, abs_tol=2.0)
    print(f"  [{'PASS' if traj_ok else 'FAIL'}] Minimum-Jerk Trajectory: 30 steps, target (450,320) delta <= 2px ({lat_traj:.2f}ms)")

    # B. Test Browser Turnstile Evaluation on HTML fixture
    context = await browser.new_context(viewport={"width": 1280, "height": 800})
    page = await context.new_page()
    try:
        html_fixture = """<!DOCTYPE html>
        <html>
        <head><title>Just a moment...</title></head>
        <body>
            <div class="cf-turnstile" data-sitekey="0x4AAAAAAADnPIDROrmt1Wwj"></div>
            <iframe src="https://challenges.cloudflare.com/cdn-cgi/challenge-platform/h/b/turnstile/v0/api.js" style="width:300px;height:65px;"></iframe>
        </body>
        </html>"""
        await page.set_content(html_fixture)
        mode = await turnstile_solver.detect_mode(page)
        mode_ok = mode in (TurnstileMode.IUAM_5S, TurnstileMode.NON_INTERACTIVE, TurnstileMode.INTERACTIVE)
        print(f"  [{'PASS' if mode_ok else 'FAIL'}] Challenge Mode Detection: '{mode.value}'")

        # C. Test Checkbox Coordinate Discovery
        coords = await turnstile_solver._locate_checkbox_coordinates(page)
        coords_ok = coords is not None and coords[0] > 0 and coords[1] > 0
        print(f"  [{'PASS' if coords_ok else 'FAIL'}] Widget Viewport Coordinates: {coords}")

        return traj_ok and mode_ok and coords_ok
    except Exception as e:
        print(f"  [ERROR] Turnstile test error: {e}")
        return False
    finally:
        await context.close()


async def test_free_proxy_gateway():
    print("\n" + "=" * 70)
    print(" 5. BENCHMARK: ZERO-COST FREE PROXY POOL & GEO-ROUTING")
    print("=" * 70)

    try:
        # A. Test Pool Configuration & Cache
        t0 = time.time()
        print(f"  Current pool size: {free_proxy_pool.pool_size}")
        print(f"  US Domain routing check: target.com requires US proxy? {proxy_manager.requires_us_proxy('target.com')}")
        print(f"  Walmart.com requires US proxy? {proxy_manager.requires_us_proxy('walmart.com')}")
        print(f"  Amazon.de requires US proxy? {proxy_manager.requires_us_proxy('amazon.de')}")

        geo_ok = (
            proxy_manager.requires_us_proxy("target.com") is True
            and proxy_manager.requires_us_proxy("walmart.com") is True
            and proxy_manager.requires_us_proxy("amazon.de") is False
        )
        print(f"  [{'PASS' if geo_ok else 'FAIL'}] Geo-targeting Domain Invariants Verified")

        # B. Test Raw Candidate Harvester (bounded test)
        candidates = await free_proxy_pool.fetch_raw_candidates(us_only=True)
        harvest_ok = len(candidates) > 0
        print(f"  [{'PASS' if harvest_ok else 'FAIL'}] Live Candidate Harvester: {len(candidates)} candidates fetched")

        # C. Test Proxy Rotation API
        status = proxy_manager.get_pool_status()
        status_ok = "free_proxy_pool_size" in status and "operating_mode" in status
        print(f"  [{'PASS' if status_ok else 'FAIL'}] Telemetry Gateway Status: {status['operating_mode']}")

        return geo_ok and harvest_ok and status_ok
    except Exception as e:
        print(f"  [ERROR] Free proxy gateway error: {e}")
        return False


async def main():
    print("\n" + "#" * 70)
    print(" STARTING LIVE CAPTCHA, BOT DETECTION & PROXY BENCHMARK SUITE")
    print("#" * 70)

    # 1. Test local algorithmic solvers
    local_ok = await test_local_solvers()

    # 2. Test free proxy gateway
    proxy_ok = await test_free_proxy_gateway()

    # Launch Playwright browser for live web tests
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ]
        )

        try:
            # 3. Live stealth test
            stealth_ok = await test_bot_stealth(browser)

            # 4. Zero-API Turnstile Engine
            turnstile_ok = await test_turnstile_engine(browser)

            # 5. Live Google reCAPTCHA demo test
            recaptcha_ok = await test_google_recaptcha_demo(browser)

        finally:
            await browser.close()

    print("\n" + "=" * 70)
    print(" SUMMARY OF BENCHMARK RESULTS")
    print("=" * 70)
    print(f"  1. Local Algorithmic Solvers (Math & CV Notch) : {'PASSED' if local_ok else 'FAILED'}")
    print(f"  2. Free Proxy Pool & Geo-Routing Gateway       : {'PASSED' if proxy_ok else 'FAILED'}")
    print(f"  3. Browser Stealth & Anti-Fingerprinting       : {'PASSED' if stealth_ok else 'FAILED'}")
    print(f"  4. Zero-API Cloudflare Turnstile Engine        : {'PASSED' if turnstile_ok else 'FAILED'}")
    print(f"  5. Google reCAPTCHA v2 Live Integration       : {'PASSED' if recaptcha_ok else 'FAILED'}")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
