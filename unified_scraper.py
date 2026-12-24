import sys
from pathlib import Path
_ROOT_DIR = Path(__file__).resolve().parent
_BACKEND_DIR = _ROOT_DIR / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))
if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))
"""
Unified Antigravity Scraper SDK
Master facade orchestrating Botright, SeleniumBase UC, Nodriver, Scrapling, Patchright,
Playwright-Stealth, DrissionPage, Camoufox, Cloudscraper, and curl_cffi.
Includes lazy-loading and multi-tier anti-bot challenge escalation.
"""

import asyncio
from typing import Optional, Dict, Any, List
from pathlib import Path
import json

from parsers.trafilatura_parser import html_to_markdown, html_to_metadata
from parsers.selectolax_parser import FastDOMParser


class ScrapedPage:
    def __init__(
        self,
        url: str,
        content: str,
        title: str = "",
        status: int = 200,
        engine: str = "unknown",
        screenshot: Optional[str] = None,
    ):
        self.url = url
        self.content = content
        self.title = title
        self.status = status
        self.engine = engine
        self.screenshot = screenshot
        self._markdown: Optional[str] = None
        self._metadata: Optional[Dict[str, Any]] = None
        self._dom: Optional[FastDOMParser] = None
        self._semantic: Optional[Dict[str, Any]] = None

    @property
    def semantic(self) -> Dict[str, Any]:
        """Extracts all structured data (JSON-LD, OpenGraph, Twitter, Microdata)."""
        if self._semantic is None:
            from parsers.semantic_extractor import semantic_extractor
            self._semantic = semantic_extractor.extract_all(self.content, base_url=self.url)
        return self._semantic

    @property
    def json_ld(self) -> List[Dict[str, Any]]:
        """Convenience property for JSON-LD schemas."""
        return self.semantic.get("json_ld", [])

    @property
    def markdown(self) -> str:
        """Lazily extracts clean, LLM-ready markdown from page content."""
        if self._markdown is None:
            self._markdown = html_to_markdown(self.content, url=self.url)
        return self._markdown

    @property
    def metadata(self) -> Dict[str, Any]:
        """Extracts OpenGraph, JSON-LD, and publication metadata."""
        if self._metadata is None:
            self._metadata = html_to_metadata(self.content, url=self.url)
        return self._metadata

    @property
    def dom(self) -> FastDOMParser:
        """Fast C-based DOM parser for CSS queries."""
        if self._dom is None:
            self._dom = FastDOMParser(self.content)
        return self._dom

    def css(self, selector: str) -> List[Any]:
        return self.dom.css(selector)

    def css_first(self, selector: str) -> Optional[Any]:
        return self.dom.css_first(selector)

    def text(self, selector: str) -> str:
        return self.dom.text(selector)

    def links(self) -> List[str]:
        return self.dom.links()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "url": self.url,
            "title": self.title,
            "status": self.status,
            "engine": self.engine,
            "content_length": len(self.content),
            "markdown_length": len(self.markdown),
            "screenshot": self.screenshot,
            "metadata": self.metadata,
        }

    def save(self, filepath: str) -> None:
        p = Path(filepath)
        p.parent.mkdir(parents=True, exist_ok=True)
        if filepath.endswith(".md"):
            with open(p, "w", encoding="utf-8") as f:
                f.write(self.markdown)
        elif filepath.endswith(".json"):
            with open(p, "w", encoding="utf-8") as f:
                json.dump(self.to_dict(), f, indent=2, ensure_ascii=False)
        else:
            with open(p, "w", encoding="utf-8") as f:
                f.write(self.content)


class UnifiedScraper:
    """Master Scraper with multi-engine support and automated challenge escalation."""

    @staticmethod
    def is_anti_bot_challenge(content: str, status: int) -> bool:
        """Detect whether a response is a Cloudflare, Datadome, or PerimeterX challenge."""
        if status in [403, 503, 429]:
            return True
        lower = content.lower()
        signatures = [
            "just a moment...",
            "cf-chl-bypass",
            "cf-chl",
            "challenge-platform",
            "cloudflare turnstile",
            "challenges.cloudflare.com",
            "checking your browser",
            "please verify you are human",
            "datadome",
            "geo.captcha-delivery.com",
            "captcha-delivery",
            "dd_cookie_test",
            "perimeterx",
            "px-captcha",
            "_pxhd",
            "incapsula",
            "_incap_",
            "errors.edgesuite.net",
            "_abck",
            "robot check",
            "are you a human",
            "access denied",
        ]
        return any(sig in lower for sig in signatures)

    @classmethod
    def fetch(
        cls,
        url: str,
        engine: str = "auto",
        headless: bool = True,
        wait_seconds: float = 3.0,
        solve_captcha: bool = True,
        captcha_prefer: Optional[str] = None,
        screenshot_path: Optional[str] = None,
    ) -> ScrapedPage:
        """
        Fetch a page using the requested engine or automatic escalation.

        Available engines:
          - 'auto': Starts with fast TLS (curl_cffi), auto-escalates to Botright / SeleniumBase if challenged.
          - 'botright': Stealth Playwright with canvas spoofing and mouse physics.
          - 'seleniumbase': Undetected ChromeDriver with UC Mode (Turnstile solver).
          - 'nodriver': Driverless DevTools browser by Ultrafunkamsterdam.
          - 'scrapling': Stealth request & dynamic DOM tracker.
          - 'patchright': Custom undetected Playwright without CDP leaks.
          - 'playwright_stealth': Standard Playwright with full stealth evasions.
          - 'drission': Driverless DevTools browser.
          - 'camoufox': Anti-detect Firefox.
          - 'curlcffi': Fast TLS JA3/JA4 impersonation.
          - 'cloudscraper': Cloudflare IUAM challenge bypass.
          - 'crawl4ai': High-speed AI crawler with structured markdown.
          - 'browser_use': Autonomous AI vision browser agent.
          - 'jina': Zero-overhead instant markdown reader (r.jina.ai).
        """
        selected = engine.lower()

        if selected == "auto":
            # Pass 1: Ultra-fast TLS impersonation
            try:
                from engines.curl_cffi_engine import scrape_with_curl_cffi
                res = scrape_with_curl_cffi(url)
                if not cls.is_anti_bot_challenge(res["content"], res["status"]):
                    return ScrapedPage(
                        url=res["url"],
                        content=res["content"],
                        title=res["title"],
                        status=res["status"],
                        engine="curl_cffi (auto)",
                    )
            except Exception:
                pass

            # Pass 2: Escalated to Botright
            try:
                from engines.botright_engine import scrape_with_botright
                res = asyncio.run(
                    scrape_with_botright(
                        url=url,
                        headless=headless,
                        wait_seconds=wait_seconds,
                        solve_captcha=solve_captcha,
                        screenshot_path=screenshot_path,
                    )
                )
                if not cls.is_anti_bot_challenge(res["content"], res["status"]):
                    return ScrapedPage(
                        url=res["url"],
                        content=res["content"],
                        title=res["title"],
                        status=res["status"],
                        engine="botright (auto-escalated)",
                        screenshot=res.get("screenshot"),
                    )
            except Exception:
                pass

            # Pass 3: Ultimate escalation to SeleniumBase UC Mode
            from engines.seleniumbase_uc_engine import scrape_with_seleniumbase
            res = scrape_with_seleniumbase(
                url=url,
                headless=False,
                wait_seconds=wait_seconds,
                screenshot_path=screenshot_path,
            )
            return ScrapedPage(
                url=res["url"],
                content=res["content"],
                title=res["title"],
                status=res["status"],
                engine="seleniumbase_uc (max-escalated)",
                screenshot=res.get("screenshot"),
            )

        elif selected in ["botright"]:
            from engines.botright_engine import scrape_with_botright
            res = asyncio.run(
                scrape_with_botright(
                    url=url,
                    headless=headless,
                    wait_seconds=wait_seconds,
                    solve_captcha=solve_captcha,
                    screenshot_path=screenshot_path,
                )
            )
            return ScrapedPage(
                url=res["url"],
                content=res["content"],
                title=res["title"],
                status=res["status"],
                engine="botright",
                screenshot=res.get("screenshot"),
            )

        elif selected in ["seleniumbase", "uc", "seleniumbase_uc"]:
            from engines.seleniumbase_uc_engine import scrape_with_seleniumbase
            res = scrape_with_seleniumbase(
                url=url,
                headless=headless,
                wait_seconds=wait_seconds,
                screenshot_path=screenshot_path,
            )
            return ScrapedPage(
                url=res["url"],
                content=res["content"],
                title=res["title"],
                status=res["status"],
                engine="seleniumbase_uc",
                screenshot=res.get("screenshot"),
            )

        elif selected in ["nodriver", "uc_driverless"]:
            from engines.nodriver_engine import scrape_with_nodriver
            res = asyncio.run(
                scrape_with_nodriver(
                    url=url,
                    headless=headless,
                    wait_seconds=wait_seconds,
                    screenshot_path=screenshot_path,
                )
            )
            return ScrapedPage(
                url=res["url"],
                content=res["content"],
                title=res["title"],
                status=res["status"],
                engine="nodriver",
                screenshot=res.get("screenshot"),
            )

        elif selected in ["scrapling"]:
            from engines.scrapling_engine import scrape_with_scrapling
            res = scrape_with_scrapling(url)
            return ScrapedPage(
                url=res["url"],
                content=res["content"],
                title=res["title"],
                status=res["status"],
                engine="scrapling",
            )

        elif selected in ["patchright"]:
            from engines.patchright_engine import scrape_with_patchright
            res = asyncio.run(
                scrape_with_patchright(
                    url=url,
                    headless=headless,
                    wait_seconds=wait_seconds,
                    solve_captcha=solve_captcha,
                    screenshot_path=screenshot_path,
                )
            )
            return ScrapedPage(
                url=res["url"],
                content=res["content"],
                title=res["title"],
                status=res["status"],
                engine="patchright",
                screenshot=res.get("screenshot"),
            )

        elif selected in ["playwright_stealth", "playwright-stealth"]:
            from engines.playwright_stealth_engine import scrape_with_playwright_stealth
            res = asyncio.run(
                scrape_with_playwright_stealth(
                    url=url,
                    headless=headless,
                    wait_seconds=wait_seconds,
                    solve_captcha=solve_captcha,
                    screenshot_path=screenshot_path,
                )
            )
            return ScrapedPage(
                url=res["url"],
                content=res["content"],
                title=res["title"],
                status=res["status"],
                engine="playwright_stealth",
                screenshot=res.get("screenshot"),
            )

        elif selected in ["drission", "drissionpage"]:
            from engines.drission_engine import scrape_with_drission
            res = scrape_with_drission(
                url=url,
                headless=headless,
                wait_seconds=wait_seconds,
                screenshot_path=screenshot_path,
            )
            return ScrapedPage(
                url=res["url"],
                content=res["content"],
                title=res["title"],
                status=res["status"],
                engine="drissionpage",
                screenshot=res.get("screenshot"),
            )

        elif selected in ["camoufox"]:
            from engines.camoufox_engine import scrape_with_camoufox
            res = asyncio.run(
                scrape_with_camoufox(
                    url=url,
                    headless=headless,
                    wait_seconds=wait_seconds,
                    screenshot_path=screenshot_path,
                )
            )
            return ScrapedPage(
                url=res["url"],
                content=res["content"],
                title=res["title"],
                status=res["status"],
                engine="camoufox",
                screenshot=res.get("screenshot"),
            )

        elif selected in ["curlcffi", "curl_cffi"]:
            from engines.curl_cffi_engine import scrape_with_curl_cffi
            res = scrape_with_curl_cffi(url)
            return ScrapedPage(
                url=res["url"],
                content=res["content"],
                title=res["title"],
                status=res["status"],
                engine="curl_cffi",
            )

        elif selected in ["cloudscraper"]:
            from engines.cloudscraper_engine import scrape_with_cloudscraper
            res = scrape_with_cloudscraper(url)
            return ScrapedPage(
                url=res["url"],
                content=res["content"],
                title=res["title"],
                status=res["status"],
                engine="cloudscraper",
            )

        elif selected in ["crawl4ai", "crawl_4ai"]:
            from engines.crawl4ai_engine import scrape_with_crawl4ai
            res = asyncio.run(
                scrape_with_crawl4ai(
                    url=url,
                    headless=headless,
                    wait_seconds=wait_seconds,
                    screenshot_path=screenshot_path,
                )
            )
            page = ScrapedPage(
                url=res["url"],
                content=res["content"],
                title=res["title"],
                status=res["status"],
                engine="crawl4ai",
                screenshot=res.get("screenshot"),
            )
            if res.get("markdown"):
                page._markdown = res["markdown"]
            return page

        elif selected in ["browser_use", "browseruse", "agent"]:
            from engines.browser_use_engine import BrowserUseEngine
            engine_inst = BrowserUseEngine(headless=headless)
            res = asyncio.run(
                engine_inst.fetch(
                    url=url,
                    wait_seconds=wait_seconds,
                    screenshot_path=screenshot_path,
                )
            )
            return ScrapedPage(
                url=res["url"],
                content=res["content"],
                title=res["title"],
                status=res["status"],
                engine="browser_use",
                screenshot=res.get("screenshot"),
            )

        elif selected in ["jina", "jina_reader", "reader"]:
            from engines.jina_reader_engine import scrape_with_jina
            res = scrape_with_jina(url)
            page = ScrapedPage(
                url=res["url"],
                content=res["content"],
                title=res["title"],
                status=res["status"],
                engine="jina_reader",
            )
            if res.get("markdown"):
                page._markdown = res["markdown"]
            return page

        else:
            raise ValueError(f"Unknown scraper engine: '{engine}'.")
