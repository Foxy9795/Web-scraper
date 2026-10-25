# Anti-Bot Evasion & Stealth Scraping Cheatsheet

> **Policy & Operational Status**: Bot evasion, stealth browser automation, and automated CAPTCHA solving (local zero-API solvers + token cascade) are explicitly allowed, authorized, and actively enabled across PriceHound (`ENABLE_CAPTCHA_SOLVING=true`).

Quick tactical guide for bypassing modern protections (Cloudflare, Datadome, Akamai, Kasada, PerimeterX).

---

## Defense vs. Solution Matrix

| Protection Target | Best Engine | Secondary Engine | Key Configuration |
| :--- | :--- | :--- | :--- |
| **Cloudflare Turnstile** | **`seleniumbase`** | **`botright`** | `uc=True`, `driver.uc_open_with_reconnect()`, `driver.uc_gui_click_captcha()` |
| **Cloudflare Under Attack (5s)** | **`seleniumbase`** | **`curlcffi`** | Reconnect delay 4.0s, authentic browser headers |
| **Cloudflare TLS Fingerprint** | **`curlcffi`** | **`scrapling`** | `impersonate="chrome124"` |
| **Datadome / Kasada** | **`botright`** | **`camoufox`** | `user_action_layer=True`, `spoof_canvas=True`, `mask_fingerprint=True` |
| **CDP Leak Scanners (CreepJS)** | **`patchright`** | **`drission`** | C++ patched Chromium, `--disable-blink-features=AutomationControlled` |
| **Heavy Single Page App (SPA)** | **`botright`** | **`patchright`** | `wait_until="networkidle"`, 3s post-render pause |
| **Multi-page Traversal / Crawls** | **`crawlee`** | **`scrapling`** | Request queues, session pool, proxy rotation |

---

## Quick Code Recipes

### 1. Bypassing Cloudflare Turnstile with SeleniumBase UC Mode

```python
from engines.seleniumbase_uc_engine import scrape_with_seleniumbase

result = scrape_with_seleniumbase(
    url="https://turnstile-protected.example.com",
    headless=False,
    reconnect_time=4.0,
    screenshot_path="turnstile_bypassed.png"
)
print(result["title"], len(result["content"]))
```

### 2. Undetectable Humanized Scraping with Botright

```python
import asyncio
from engines.botright_engine import scrape_with_botright

async def scrape():
    result = await scrape_with_botright(
        url="https://bot.sannysoft.com",
        headless=True,
        wait_seconds=3.0,
        screenshot_path="sannysoft_clean.png"
    )
    print("Page Title:", result["title"])

asyncio.run(scrape())
```

### 3. High-Speed TLS Spoofing with curl_cffi

```python
from engines.curl_cffi_engine import scrape_with_curl_cffi

result = scrape_with_curl_cffi("https://api.example.com/data", impersonate="chrome124")
print("Status:", result["status"])
```

### 4. Extracting Clean Markdown for LLMs with UnifiedScraper

```python
from unified_scraper import UnifiedScraper

page = UnifiedScraper.fetch("https://news.ycombinator.com", engine="auto")
print(page.markdown)  # Clean markdown ready for LLM context!
```

---

## CAPTCHA & Challenge Solving Reference

| Target Challenge | Recommended Solver Engine | Method / Approach |
| :--- | :--- | :--- |
| **Cloudflare Turnstile** | `solvers.nopecha_solver` or `solvers.capsolver` | Auto token solving injected into `cf-turnstile-response` |
| **Amazon Robot Check** | `solvers.amazon_captcha_solver` | Local OCR (100% accuracy, zero cost, no API keys) |
| **GeeTest / DataDome Slider** | `solvers.puzzle_solver` | PIL edge detection + humanized Bezier mouse trajectory |
| **Google reCAPTCHA v2** | `solvers.audio_captcha_solver` | Free audio download + SpeechRecognition STT |
| **Google reCAPTCHA v3 / Enterprise** | `solvers.capsolver` or `solvers.nopecha_solver` | High-score minScore token solving |
| **hCaptcha (Checkbox/Grid)** | `solvers.nopecha_solver` or `solvers.twocaptcha_solver` | Token API resolution injected into `h-captcha-response` |
| **AWS WAF Challenge** | `solvers.nopecha_solver` | AWS WAF token generation & injection |

### One-Line Universal Auto-Solve in Playwright / Patchright:

```python
from solvers.captcha_manager import captcha_manager

# On any active Playwright / Patchright page:
await captcha_manager.solve_page(page)
```
