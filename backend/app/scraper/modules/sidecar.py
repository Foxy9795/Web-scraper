"""
Sidecar runner: use fetch tools whose dependencies must not share the app's virtualenv.

Scrapling, Crawl4AI, Crawlee, VoidCrawl, Brimp and wreq pull in their own pinned copies of Playwright, pydantic, httpx and more; installed into the app's
environment they would break its pinned versions. Each lives in a separate "tools" virtualenv instead (``PRICEHOUND_TOOLS_PYTHON`` /
``settings.TOOLS_PYTHON``; default ``~/phtools``), and a small adapter script per tool in ``backend/tools_sidecar`` fetches ONE url and prints one marked JSON
line. This module starts that script as a subprocess, with a hard timeout, and returns the same ``ToolResult`` as every other registry tool.

Safety: the url is passed as an argument (no shell), the child inherits no secrets beyond the environment it is given (only PATH/TEMP/SYSTEMROOT), its output
is parsed as JSON and capped, and the returned HTML goes through the same gates as any page.
"""
import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Dict, Optional

from app.core.config import settings
from app.scraper import binary_tools, browser_setup

logger = logging.getLogger("pricehound.sidecar")

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "tools_sidecar"
MARK = "@@PRICEHOUND_RESULT@@"
MAX_OUTPUT = 12 * 1024 * 1024

# registry name -> (script, extra args)
TOOLS: Dict[str, tuple] = {
    "scrapling_stealth": ("scrapling_stealth.py", ()),
    "scrapling_dynamic": ("scrapling_dynamic.py", ()),
    "scrapling_http": ("scrapling_http.py", ()),
    "voidcrawl": ("voidcrawl_fetch.py", ()),
    "brimp": ("brimp_fetch.py", ()),
    "wreq": ("wreq_fetch.py", ()),
    "crawl4ai": ("crawl4ai_fetch.py", ()),
    "crawl4ai_undetected": ("crawl4ai_fetch.py", ("--undetected",)),
    "crawlee": ("crawlee_fetch.py", ()),
    "seleniumbase": ("seleniumbase_fetch.py", ()),
}
# Tools that need an environment of their own (their pins collide with the shared tools environment): registry name -> folder under the home directory.
OWN_VENV: Dict[str, str] = {"seleniumbase": "phtools_sb"}
_PASS_ENV = ("PATH", "TEMP", "TMP", "SYSTEMROOT", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "HOME", "LANG", "DISPLAY", "PLAYWRIGHT_BROWSERS_PATH")


def tools_python() -> Optional[str]:
    """The tools virtualenv's interpreter, or None when it is not set up."""
    candidates = [settings.TOOLS_PYTHON, os.environ.get("PRICEHOUND_TOOLS_PYTHON", "")]
    home = Path.home() / "phtools"
    candidates += [str(home / "Scripts" / "python.exe"), str(home / "bin" / "python")]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return None


def python_for(name: str) -> Optional[str]:
    """Interpreter that runs tool ``name``: its own environment when it has one, else the shared tools environment."""
    folder = OWN_VENV.get(name)
    if not folder:
        return tools_python()
    home = Path.home() / folder
    for c in (home / "Scripts" / "python.exe", home / "bin" / "python"):
        if c.exists():
            return str(c)
    return None


def available(name: str) -> bool:
    return name in TOOLS and (SCRIPTS_DIR / TOOLS[name][0]).exists() and python_for(name) is not None


async def run(name: str, url: str, proxy: Optional[str], timeout: float = 150.0):
    """Fetch ``url`` with sidecar tool ``name``. Returns browser_tools.ToolResult; raises RuntimeError on a failure the caller should log."""
    from app.scraper.browser_tools import ToolResult
    py = python_for(name)
    if py is None or name not in TOOLS:
        raise RuntimeError(f"sidecar tool {name} is not available")
    script, extra = TOOLS[name]
    args = [py, str(SCRIPTS_DIR / script), "--url", url, *extra]
    chrome = browser_setup.real_chrome_executable()
    if chrome:
        args += ["--chrome", chrome]   # tools that drive Chrome use the installed one (no browser download in the tools environment)
    if proxy:
        args += ["--proxy", proxy]
    env = {k: v for k, v in os.environ.items() if k in _PASS_ENV}
    env["PYTHONIOENCODING"] = "utf-8"
    out = await binary_tools.run_cancellable(args, timeout, env, str(SCRIPTS_DIR))
    text = out[:MAX_OUTPUT].decode("utf-8", "replace")
    if MARK not in text:
        raise RuntimeError(f"{name} produced no result")
    payload = json.loads(text.rsplit(MARK, 1)[1].strip().splitlines()[0])
    if payload.get("error") and not payload.get("html"):
        raise RuntimeError(f"{name}: {payload['error']}")
    return ToolResult(payload.get("html") or "", payload.get("final_url") or url, payload.get("cookies") or {}, status=int(payload.get("status") or 200))


def register(adapters: dict, requires: dict) -> None:
    """Add every sidecar tool to the browser_tools registry (called once by browser_tools at import)."""
    for tool in TOOLS:
        async def _adapter(url, proxy, is_challenge, _tool=tool):   # noqa: ARG001 - the registry's adapter signature
            return await run(_tool, url, proxy)
        adapters[tool] = _adapter
        requires[tool] = "sidecar"
