"""
Standalone binaries used as tools: Moli (fetch), Katana and GoSpider (discovery crawlers).

* Moli (github.com/lexmount/moli, Apache-2.0, Rust): a headless browser engine for AI agents with its own TLS stack and renderer. ``moli fetch URL`` prints the
  rendered HTML; ``moli serve`` is a DevTools server that Scout can attach to (``REMOTE_CDP_URL``).
* Katana (projectdiscovery, MIT) and GoSpider (MIT): fast crawlers that follow links and parse JavaScript for endpoints. Used only to DISCOVER product-page
  addresses on a store that has no usable sitemap or home-page links; every address still goes through the URL rules and the page/trust gates.

The binaries are NOT part of the repository. Download the official release archives (Windows/macOS/Linux) into ``PRICEHOUND_TOOLS_BIN`` (default ``~/phtools_bin``):
``<dir>/moli/moli(.exe)``, ``<dir>/katana/katana(.exe)``, ``<dir>/gospider/gospider(.exe)``. A missing binary just makes that tool unavailable.
Every invocation is an argument list (no shell), with a hard timeout, and only for URLs that pass the SSRF guard.
"""
import asyncio
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import List, Optional

from app.core.config import settings
from app.services.image_resolver import is_safe_url_host

logger = logging.getLogger("pricehound.binary_tools")
_EXE = ".exe" if sys.platform == "win32" else ""
_MAX_OUTPUT = 12 * 1024 * 1024   # the same as the sidecar's cap, so a long page is not cut in the middle of its JSON
_PASS_ENV = ("PATH", "TEMP", "TMP", "SYSTEMROOT", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "HOME", "LANG", "DISPLAY")


def _bin_dir() -> Path:
    return Path(settings.TOOLS_BIN_DIR or os.environ.get("PRICEHOUND_TOOLS_BIN", "") or (Path.home() / "phtools_bin"))


def binary(name: str) -> Optional[str]:
    """Path of ``<tools bin dir>/<name>/<name>[.exe]`` (any depth below the folder), or None."""
    root = _bin_dir() / name
    if not root.exists():
        return None
    for path in root.rglob(name + _EXE):
        if path.is_file():
            return str(path)
    return None


def available(name: str) -> bool:
    return binary(name) is not None


def _kill_tree(proc: subprocess.Popen) -> None:
    """Stop the child and everything it started (a tool's browser is a grandchild)."""
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        else:
            proc.kill()
    except Exception:
        logger.debug("binary_tools._kill_tree: ignored error", exc_info=True)


def run_blocking(args: List[str], timeout: float, env: Optional[dict] = None, cwd: Optional[str] = None, cancel: Optional[threading.Event] = None) -> bytes:
    """Run a child process to completion (argument list, no shell, hard timeout) and return its capped stdout. A plain subprocess in a worker thread keeps this
    independent of the event-loop type (Windows' selector loop cannot start async subprocesses). ``cancel`` (set by the caller when its task is cancelled)
    kills the child and its descendants, so a race that already has a winner does not leave browsers running."""
    if env is None:
        env = {k: v for k, v in os.environ.items() if k in _PASS_ENV}   # no API keys or secrets from the app's environment
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, cwd=cwd)
    chunks: List[bytes] = []

    def pump() -> None:
        total = 0
        for block in iter(lambda: proc.stdout.read(65536), b""):
            if total < _MAX_OUTPUT:
                chunks.append(block)
                total += len(block)

    reader = threading.Thread(target=pump, daemon=True)
    reader.start()
    deadline = time.monotonic() + timeout
    while proc.poll() is None:
        if cancel is not None and cancel.is_set():
            _kill_tree(proc)
            raise asyncio.CancelledError()
        if time.monotonic() > deadline:
            _kill_tree(proc)
            raise asyncio.TimeoutError(f"{os.path.basename(args[0])} timed out after {timeout:.0f}s")
        time.sleep(0.1)
    reader.join(5)
    return b"".join(chunks)[:_MAX_OUTPUT]


async def run_cancellable(args: List[str], timeout: float, env: Optional[dict] = None, cwd: Optional[str] = None) -> bytes:
    """``run_blocking`` in a worker thread whose child is killed when the awaiting task is cancelled."""
    cancel = threading.Event()
    try:
        return await asyncio.to_thread(run_blocking, args, timeout, env, cwd, cancel)
    except asyncio.CancelledError:
        cancel.set()
        raise


async def _run(args: List[str], timeout: float) -> bytes:
    return await run_cancellable(args, timeout)


async def moli_fetch(url: str, proxy: Optional[str], is_challenge=None):
    """Registry adapter: render ``url`` with ``moli fetch`` and return its HTML."""
    from app.scraper.browser_tools import ToolResult
    exe = binary("moli")
    if exe is None or not is_safe_url_host(url):
        raise RuntimeError("moli is not installed or the URL is not public")
    args = [exe, "fetch", url, "--dump", "html"]
    out = await _run(args, 90)
    return ToolResult(out.decode("utf-8", "replace"), url)


async def crawl_urls(tool: str, start_url: str, limit: int = 300, timeout: float = 120.0) -> List[str]:
    """Same-site URLs found by Katana (``katana``) or GoSpider (``gospider``) starting at ``start_url``. Empty when the tool is missing or the URL is not public."""
    exe = binary(tool)
    if exe is None or not is_safe_url_host(start_url):
        return []
    if tool == "katana":
        args = [exe, "-u", start_url, "-d", "2", "-jc", "-silent", "-ct", "60s", "-fs", "rdn", "-c", "4", "-rl", "10",
                "-ef", "woff,woff2,ttf,eot,css,png,svg,jpg,jpeg,gif,ico,js,map,webp,mp4,pdf"]
    elif tool == "gospider":
        args = [exe, "-s", start_url, "-d", "2", "-c", "4", "-t", "1", "-q"]
    else:
        return []
    try:
        out = await _run(args, timeout)
    except Exception as exc:
        logger.debug("%s could not crawl %s: %s", tool, start_url, exc)
        return []
    urls: List[str] = []
    for line in out.decode("utf-8", "replace").splitlines():
        token = line.strip().split(" ")[-1]
        if token.startswith(("http://", "https://")) and token not in urls:
            urls.append(token)
            if len(urls) >= limit:
                break
    return urls
