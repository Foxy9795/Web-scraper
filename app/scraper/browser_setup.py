"""
Browser readiness for the cascade's browser layers (L4A Camoufox, L4B Playwright Chromium).

The Python packages install with `pip`, but the browsers they drive are separate downloads (`camoufox fetch`,
`playwright install chromium`). Without them a browser layer used to fail inside a broad `except` and log at DEBUG, so a
fresh install quietly lost its strongest layers. This module answers "can this layer run?" cheaply, tells the operator
exactly once what to run when it cannot, and can install the browsers (`python scripts/install_browsers.py`).
"""
import logging
import os
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path
from typing import Dict, Optional

logger = logging.getLogger("pricehound.browsers")

FIX_COMMANDS = {
    "camoufox": "python -m camoufox fetch",
    "playwright": "python -m playwright install chromium",
}
_warned: set = set()


def _playwright_browser_dirs() -> list:
    explicit = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if explicit and explicit != "0":
        return [Path(explicit)]
    return [Path.home() / ".cache" / "ms-playwright", Path.home() / "Library" / "Caches" / "ms-playwright", Path(os.environ.get("LOCALAPPDATA", "~")).expanduser() / "ms-playwright"]


@lru_cache(maxsize=1)
def camoufox_ready() -> bool:
    try:
        from camoufox.pkgman import installed_verstr
        installed_verstr()
        return True
    except Exception:
        return False


@lru_cache(maxsize=1)
def _expected_chromium_dirs() -> tuple:
    """Where THIS playwright package wants its Chromium builds (they are versioned: a pip upgrade changes the build it needs)."""
    try:
        proc = subprocess.run([sys.executable, "-m", "playwright", "install", "--dry-run", "chromium"], capture_output=True, text=True, timeout=60)
        dirs = [Path(m.group(1).strip()) for m in re.finditer(r"Install location:\s*(.+)", proc.stdout or "")]
        return tuple(d for d in dirs if re.search(r"chromium", d.name))
    except Exception:
        return ()


@lru_cache(maxsize=1)
def _fallback_chromium_executable() -> Optional[str]:
    """Any installed Chromium that is not the exact build: used when a playwright upgrade left an older build on disk."""
    explicit = os.environ.get("PRICEHOUND_CHROMIUM_PATH") or os.environ.get("CHROME_PATH")
    if explicit and Path(explicit).exists():
        return explicit
    for root in _playwright_browser_dirs():
        if not root.exists():
            continue
        for pattern in ("chromium-*/chrome-linux*/chrome", "chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium", "chromium-*/chrome-win*/chrome.exe"):
            found = sorted(root.glob(pattern), reverse=True)
            if found:
                return str(found[0])
    return None


@lru_cache(maxsize=1)
def playwright_ready() -> bool:
    try:
        import playwright  # noqa: F401
    except Exception:
        return False
    expected = _expected_chromium_dirs()
    if expected and all(d.exists() for d in expected):
        return True
    return _fallback_chromium_executable() is not None


def _chrome_binary_in(build_dir: Path) -> Optional[str]:
    for pattern in ("chrome-linux*/chrome", "chrome-mac*/Chromium.app/Contents/MacOS/Chromium", "chrome-win*/chrome.exe"):
        found = sorted(build_dir.glob(pattern))
        if found:
            return str(found[0])
    return None


@lru_cache(maxsize=1)
def chromium_executable() -> Optional[str]:
    """A full Chromium binary for the engines that need an explicit path (patchright, zendriver): the exact build Playwright expects, else any installed one."""
    for build_dir in _expected_chromium_dirs():
        if build_dir.exists():
            binary = _chrome_binary_in(build_dir)
            if binary:
                return binary
    return _fallback_chromium_executable()


@lru_cache(maxsize=1)
def patchright_available() -> bool:
    """patchright is a stealth-patched drop-in for Playwright (fixes the CDP Runtime.enable leak etc.). Used for the Chromium tier when installed."""
    try:
        import patchright  # noqa: F401
        return True
    except Exception:
        return False


def real_chrome_executable() -> Optional[str]:
    """The user's own installed Google Chrome (else Edge): a genuine, branded browser build, which a wall treats very differently from Playwright's Chromium."""
    explicit = os.environ.get("PRICEHOUND_CHROME_PATH")
    if explicit and Path(explicit).exists():
        return explicit
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    return None


def edge_executable() -> Optional[str]:
    """The user's own installed Microsoft Edge (a genuine, branded browser build), or None."""
    for candidate in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                      "/usr/bin/microsoft-edge", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"):
        if Path(candidate).exists():
            return candidate
    return None


def display_available() -> bool:
    """A visible browser window needs a display: always on Windows and macOS, on Linux only with an X/Wayland display (or Xvfb)."""
    if sys.platform in ("win32", "darwin"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def headed_ready(enabled: bool) -> bool:
    """True when the headed real-Chrome mode is switched on AND possible here (zendriver, a real Chrome and a display)."""
    if not enabled or not display_available() or real_chrome_executable() is None:
        return False
    try:
        import zendriver  # noqa: F401
    except Exception:
        return False
    return True


@lru_cache(maxsize=1)
def zendriver_ready() -> bool:
    """zendriver drives an installed Chromium over CDP with no webdriver; optional, so a missing one is not a warning."""
    try:
        import zendriver  # noqa: F401
    except Exception:
        return False
    return (real_chrome_executable() or chromium_executable()) is not None


@lru_cache(maxsize=1)
def rnet_chrome_profile() -> Optional[str]:
    """Name of the newest `ChromeNNN` profile in rnet (a Rust/BoringSSL HTTP client: a second, independent TLS stack next to curl_cffi), or None if rnet is missing."""
    try:
        import rnet
        names = [m for m in dir(rnet.Impersonate) if re.fullmatch(r"Chrome\d+", m)]
        return max(names, key=lambda m: int(m[6:])) if names else None
    except Exception:
        return None


def rnet_available() -> bool:
    return rnet_chrome_profile() is not None


@lru_cache(maxsize=4)
def rust_client_available(kind: str) -> bool:
    """primp / impit: two more Rust HTTP clients with their own browser TLS profiles (cascade layers L2D / L2E). Optional."""
    try:
        if kind == "primp":
            import primp  # noqa: F401
        elif kind == "impit":
            import impit  # noqa: F401
        else:
            return False
        return True
    except Exception:
        return False


def playwright_executable_path() -> Optional[str]:
    """None when Playwright's own build is installed (let it choose); otherwise a compatible Chromium to launch explicitly."""
    expected = _expected_chromium_dirs()
    if expected and all(d.exists() for d in expected):
        return None
    return _fallback_chromium_executable()


def status() -> Dict[str, bool]:
    return {"camoufox": camoufox_ready(), "playwright": playwright_ready(), "zendriver": zendriver_ready(), "patchright": patchright_available(), "rnet": rnet_available()}


def warn_once(engine: str) -> None:
    """One WARNING per missing engine per process, with the command that fixes it."""
    if engine in _warned:
        return
    _warned.add(engine)
    logger.warning("Browser layer '%s' is unavailable because its browser is not installed. Run: %s", engine, FIX_COMMANDS[engine])


def log_startup_status() -> None:
    from app.core.config import settings
    if not settings.ENABLE_BROWSER_FALLBACK:
        logger.info("Browser layers are disabled (ENABLE_BROWSER_FALLBACK=false).")
        return
    for engine, ready in status().items():
        if ready:
            logger.info("Browser layer '%s' is ready.", engine)
        elif engine in FIX_COMMANDS:
            warn_once(engine)
        else:
            logger.info("Optional browser tool '%s' is not available.", engine)


def install_browsers(engines=("camoufox", "playwright")) -> Dict[str, bool]:
    """Download the browsers. Returns {engine: succeeded}. Safe to re-run."""
    results = {}
    for engine in engines:
        cmd = [sys.executable] + FIX_COMMANDS[engine].split()[1:]
        try:
            proc = subprocess.run(cmd, check=False, timeout=1800)
            results[engine] = proc.returncode == 0
        except Exception as exc:
            logger.error("Installing %s failed: %s", engine, exc)
            results[engine] = False
    for cached in (camoufox_ready, playwright_ready, _expected_chromium_dirs, _fallback_chromium_executable, chromium_executable, zendriver_ready, rnet_chrome_profile):
        cached.cache_clear()
    return results
