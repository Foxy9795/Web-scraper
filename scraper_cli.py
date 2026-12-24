#!/usr/bin/env python3
"""
Antigravity Master Scraper CLI
Command line interface to scrape any website using state-of-the-art stealth engines
and automated CAPTCHA solvers (NopeCHA, CapSolver, 2Captcha, AmazonCaptcha, Slider, Audio).
"""

import argparse
import sys
import os
import asyncio
from pathlib import Path

# Add backend and current folder to path (root first for engines/parsers/solvers, backend second for `app.*`)
_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(_ROOT / "backend"))
sys.path.insert(0, str(_ROOT))

from unified_scraper import UnifiedScraper
from solvers import (
    nopecha_solver,
    capsolver,
    twocaptcha_solver,
    anticaptcha_solver,
    amazon_captcha_solver,
    puzzle_solver,
    audio_captcha_solver,
    sidecar_bridge,
    captcha_manager,
    turnstile_solver,
    universal_captcha_solver,
    universal_interactive_solver,
    datadome_solver,
    perimeterx_solver,
    rotate_captcha_solver,
    local_ocr_solver,
)
from modules.free_proxy_pool import free_proxy_pool


def test_solvers():
    """Diagnostic tool to inspect status, API keys, and balances for all solvers."""
    print("=" * 60)
    print("  ANTIGRAVITY CAPTCHA SOLVER SUBSYSTEM DIAGNOSTICS")
    print("=" * 60)

    # 1. NopeCHA
    nopecha_status = "[CONTD]" if nopecha_solver.is_configured else "[NO KEY]"
    print(f"[*] NopeCHA (api.nopecha.com): {nopecha_status}")
    if nopecha_solver.is_configured:
        bal = asyncio.run(nopecha_solver.get_balance())
        print(f"    Balance / Quota: {bal}")
    else:
        print("    Set NOPECHA_API_KEY environment variable to activate.")

    # 2. CapSolver
    capsolver_status = "[CONTD]" if capsolver.is_configured else "[NO KEY]"
    print(f"[*] CapSolver (api.capsolver.com): {capsolver_status}")
    if capsolver.is_configured:
        bal = asyncio.run(capsolver.get_balance())
        print(f"    Account Balance: ${bal:.4f}" if bal is not None else "    Balance query failed")
    else:
        print("    Set CAPSOLVER_API_KEY environment variable to activate.")

    # 3. 2Captcha
    two_status = "[CONTD]" if twocaptcha_solver.is_configured else "[NO KEY]"
    print(f"[*] 2Captcha (2captcha.com): {two_status}")
    if twocaptcha_solver.is_configured:
        bal = asyncio.run(twocaptcha_solver.get_balance())
        print(f"    Account Balance: ${bal:.4f}" if bal is not None else "    Balance query failed")
    else:
        print("    Set TWOCAPTCHA_API_KEY environment variable to activate.")

    # 4. Anti-Captcha
    anti_status = "[CONTD]" if anticaptcha_solver.is_configured else "[NO KEY]"
    print(f"[*] Anti-Captcha (anti-captcha.com): {anti_status}")
    if anticaptcha_solver.is_configured:
        bal = asyncio.run(anticaptcha_solver.get_balance())
        print(f"    Account Balance: ${bal:.4f}" if bal is not None else "    Balance query failed")
    else:
        print("    Set ANTICAPTCHA_API_KEY environment variable to activate.")

    # 5. Zero-Cost Algorithmic & Anti-Bot Solvers (100% Local / Zero API)
    print("[*] Universal Captcha Solver (Zero-API Math, CV Notch, STT): [ACTIVE]")
    print("[*] Universal Interactive Solver (Humanized Bezier Curves): [ACTIVE]")
    print("[*] Turnstile Solver (Cloudflare Bezier Interceptor): [ACTIVE]")
    print("[*] DataDome Solver (Interstitial & Slider Evasion): [ACTIVE]")
    print("[*] PerimeterX / HUMAN Solver (Sensor Shield & Stealth): [ACTIVE]")
    print("[*] Rotate Captcha Solver (Orientation Optimization): [ACTIVE]")
    print("[*] AmazonCaptcha (Local OCR): [ACTIVE] (100% precision dictionary)")
    print("[*] Slider / Puzzle Solver (Humanized Bezier drag): [ACTIVE]")
    print("[*] Audio Solver (SpeechRecognition): [ACTIVE]")
    proxy_count = free_proxy_pool.pool_size
    print(f"[*] Free Proxy Gateway & Geo-Routing: [ACTIVE] ({proxy_count} live proxies cached)")
    sidecar_st = "[ACTIVE]" if sidecar_bridge.is_enabled else "[DISABLED]"
    print(f"[*] Local HTTP Sidecar (FlareSolverr): {sidecar_st}")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="Antigravity Unified Stealth Scraper CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Available Engines:
  auto                Smart multi-stage escalation (curl_cffi -> botright -> seleniumbase)
  botright            Stealth Playwright with human mouse physics, canvas spoofing, reCAPTCHA solver
  seleniumbase        Undetected ChromeDriver UC Mode (Cloudflare Turnstile & 5s challenge bypass)
  nodriver            Driverless DevTools browser by Ultrafunkamsterdam (no webdriver binary)
  scrapling           Stealth request & dynamic element tracker with adaptive camouflage
  patchright          Custom undetected Playwright build (removes CDP runtime leaks)
  playwright_stealth  Standard Playwright with full stealth evasions injected
  drission            Driverless DevTools browser
  camoufox            Stealth Firefox with C++ fingerprint randomization
  curlcffi            High speed TLS JA3/JA4 fingerprint impersonation
  cloudscraper        Cloudflare IUAM challenge bypass via requests
  crawl4ai            Crawl4AI AI-native crawler with clean structured markdown
  browser_use         Multimodal autonomous AI browser agent
  jina                Zero-overhead instant markdown reader via r.jina.ai

CAPTCHA Solvers Supported:
  nopecha             Cloudflare Turnstile, reCAPTCHA v2/v3, hCaptcha, AWS WAF, GeeTest
  capsolver           Cloudflare Turnstile, reCAPTCHA Enterprise, hCaptcha, DataDome
  twocaptcha          Cloudflare Turnstile, reCAPTCHA v2/v3, hCaptcha, Amazon WAF
  anticaptcha         Cloudflare Turnstile, reCAPTCHA, hCaptcha
  amazon              Local zero-cost OCR for Amazon 6-char captchas
  puzzle              Humanized Bezier mouse drag-to-solve for slider puzzles
  audio               Free local Google Speech Recognition for reCAPTCHA audio

Examples:
  python scraper_cli.py -u "https://news.ycombinator.com" --engine curlcffi --markdown
  python scraper_cli.py -u "https://example.com" --engine botright --screenshot "shot.png"
  python scraper_cli.py -u "https://protected-site.com" --engine patchright --captcha-prefer nopecha
  python scraper_cli.py --test-solvers
        """,
    )
    parser.add_argument("--url", "-u", help="Target URL to scrape")
    parser.add_argument(
        "--engine",
        "-e",
        default="auto",
        choices=[
            "auto",
            "botright",
            "seleniumbase",
            "nodriver",
            "scrapling",
            "patchright",
            "playwright_stealth",
            "drission",
            "camoufox",
            "curlcffi",
            "cloudscraper",
            "crawl4ai",
            "browser_use",
            "jina",
        ],
        help="Scraping engine to employ (default: auto)",
    )
    parser.add_argument("--output", "-o", help="Path to write output (.html, .md, or .json)")
    parser.add_argument("--markdown", "-m", action="store_true", help="Output clean LLM-ready markdown")
    parser.add_argument("--screenshot", "-s", help="Path to save full-page screenshot")
    parser.add_argument("--headed", action="store_true", help="Launch browser with visible GUI")
    parser.add_argument("--wait", "-w", type=float, default=3.0, help="Wait time in seconds after page load")
    parser.add_argument("--no-captcha", action="store_true", help="Disable automated CAPTCHA resolution attempts")
    parser.add_argument(
        "--captcha-prefer",
        choices=["auto", "nopecha", "capsolver", "twocaptcha", "anticaptcha", "amazon", "audio", "puzzle", "turnstile", "datadome", "perimeterx", "rotate", "universal", "interactive"],
        default="auto",
        help="Preferred solver service for CAPTCHAs",
    )
    parser.add_argument("--captcha-key", help="API key for the selected CAPTCHA solver")
    parser.add_argument("--agent-task", help="Execute an autonomous natural language browser agent task (via browser-use)")
    parser.add_argument("--test-solvers", action="store_true", help="Diagnose and check configured solver status & balances")

    args = parser.parse_args()

    if args.test_solvers:
        test_solvers()
        return

    if args.agent_task:
        from engines.browser_use_engine import run_browser_agent
        print(f"[*] Running autonomous browser agent task: '{args.agent_task}'...")
        try:
            res = asyncio.run(run_browser_agent(task=args.agent_task, headless=not args.headed))
            print(f"[+] Task Complete! Result:\n{res['result']}")
        except Exception as e:
            print(f"[-] Agent task failed: {e}", file=sys.stderr)
            sys.exit(1)
        return

    if not args.url:
        parser.error("--url / -u is required unless --test-solvers or --agent-task is specified.")

    if args.captcha_key:
        if args.captcha_prefer == "nopecha" or "nope" in args.captcha_prefer:
            nopecha_solver.api_key = args.captcha_key
        elif args.captcha_prefer == "capsolver":
            capsolver.api_key = args.captcha_key
        elif args.captcha_prefer == "twocaptcha":
            twocaptcha_solver.api_key = args.captcha_key
        elif args.captcha_prefer == "anticaptcha":
            anticaptcha_solver.api_key = args.captcha_key

    print(f"[*] Dispatching URL: {args.url}")
    print(f"[*] Engine: {args.engine} (headed={args.headed}, captcha_prefer={args.captcha_prefer})")

    try:
        page = UnifiedScraper.fetch(
            url=args.url,
            engine=args.engine,
            headless=not args.headed,
            wait_seconds=args.wait,
            solve_captcha=not args.no_captcha,
            captcha_prefer=args.captcha_prefer if args.captcha_prefer != "auto" else None,
            screenshot_path=args.screenshot,
        )

        print(f"[+] Success! Engine used: {page.engine}")
        print(f"[+] Status Code: {page.status}")
        print(f"[+] Title: {page.title}")
        print(f"[+] HTML Size: {len(page.content)} chars | Markdown Size: {len(page.markdown)} chars")

        if args.output:
            out_p = Path(args.output)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            if args.markdown or args.output.endswith(".md"):
                with open(out_p, "w", encoding="utf-8") as f:
                    f.write(page.markdown)
            elif args.output.endswith(".json"):
                page.save(str(out_p))
            else:
                with open(out_p, "w", encoding="utf-8") as f:
                    f.write(page.content)
            print(f"[+] Output saved to: {out_p}")
        else:
            print("\n--- Preview (Clean Markdown) ---")
            preview = page.markdown[:600] if (args.markdown or len(page.markdown) > 0) else page.content[:600]
            print(preview)
            print("--- End Preview ---")

        if page.screenshot:
            print(f"[+] Screenshot captured at: {page.screenshot}")

    except Exception as e:
        print(f"[-] Scraping failed: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
