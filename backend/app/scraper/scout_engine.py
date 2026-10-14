"""
Scout: a minimal, in-house Chrome DevTools driver for walled stores (headless only).

Why our own: popular drivers (Playwright, Puppeteer, nodriver and its forks) are the ones bot-protection vendors write detections for, and several of the
tells are properties of the driver, not of the browser. Scout speaks raw CDP over a WebSocket to the user's installed Google Chrome and keeps the footprint
small and consistent:

* It never sends ``Runtime.enable`` (the best-known automation leak) and never injects scripts: HTML is read with ``DOM.getOuterHTML``.
* Headless Chrome sends no ``Sec-CH-UA*`` client hints and exposes empty ``navigator.userAgentData.brands``; Scout sets the user agent AND its client-hint
  metadata (brands, full version list, platform, architecture, bitness) from the browser's real version, so every request and the JS API agree.
* A desktop-sized viewport (headless defaults to 800x600), a persistent profile per site, and human-paced input (curved mouse moves, wheel scrolls).
* A bounded wait for automatic interstitials ("checking your browser") to clear.

It returns HTML only: extraction, page-type gates and the trust gate are the cascade's, as for every other layer. No CAPTCHA solving happens here.
"""
import asyncio
import json
import logging
import math
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("pricehound.scout")

_NAV_TIMEOUT = 40.0


class ScoutError(RuntimeError):
    pass


class _Cdp:
    """Just enough of the DevTools protocol: request/response by id, events by name, one flat session per target."""

    def __init__(self, ws):
        self._ws = ws
        self._next = 0
        self._pending: Dict[int, asyncio.Future] = {}
        self._waiters: List[Tuple[str, Optional[str], asyncio.Future]] = []
        self.events: List[dict] = []
        self._reader = asyncio.ensure_future(self._read())

    async def _read(self) -> None:
        try:
            async for raw in self._ws:
                msg = json.loads(raw)
                if "id" in msg:
                    fut = self._pending.pop(msg["id"], None)
                    if fut and not fut.done():
                        if "error" in msg:
                            fut.set_exception(ScoutError(f"{msg['error'].get('message')}"))
                        else:
                            fut.set_result(msg.get("result", {}))
                else:
                    self.events.append(msg)
                    if len(self.events) > 4000:
                        del self.events[:2000]
                    for waiter in list(self._waiters):
                        method, session, fut = waiter
                        if msg.get("method") == method and (session is None or msg.get("sessionId") == session) and not fut.done():
                            fut.set_result(msg.get("params", {}))
                            self._waiters.remove(waiter)
        except Exception as exc:   # the socket closed (browser exited)
            for fut in self._pending.values():
                if not fut.done():
                    fut.set_exception(ScoutError(f"connection closed: {exc}"))

    async def send(self, method: str, params: Optional[dict] = None, session: Optional[str] = None, timeout: float = 30.0) -> dict:
        self._next += 1
        mid = self._next
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self._pending[mid] = fut
        payload: Dict[str, Any] = {"id": mid, "method": method, "params": params or {}}
        if session:
            payload["sessionId"] = session
        await self._ws.send(json.dumps(payload))
        return await asyncio.wait_for(fut, timeout)

    def wait_event(self, method: str, session: Optional[str] = None) -> asyncio.Future:
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self._waiters.append((method, session, fut))
        return fut

    def close(self) -> None:
        self._reader.cancel()


def _bezier(p0, p1, steps: int):
    """A gently curved path (quadratic Bezier with a random control point), eased so the pointer speeds up and slows down like a hand."""
    cx = (p0[0] + p1[0]) / 2 + random.uniform(-120, 120)
    cy = (p0[1] + p1[1]) / 2 + random.uniform(-80, 80)
    for i in range(1, steps + 1):
        t = i / steps
        t = t * t * (3 - 2 * t)
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * cx + t ** 2 * p1[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * cy + t ** 2 * p1[1]
        yield x, y


class Scout:
    def __init__(self, chrome_path: str, profile_dir: Optional[str] = None, proxy: Optional[str] = None, headless: bool = True, flags: Optional[List[str]] = None, identity: bool = True,
                 reuse_tab: bool = False, enable_domains: bool = True, endpoint: Optional[str] = None, transition: str = "link"):
        self.chrome_path = chrome_path
        self.profile_dir = profile_dir or tempfile.mkdtemp(prefix="scout_")
        self._temp_profile = profile_dir is None
        self.proxy = proxy
        self.headless = headless
        self.flags = flags
        self.identity = identity
        self.reuse_tab = reuse_tab
        self.transition = transition   # Page.navigate transitionType: "link" is what an ordinary click produces
        self.endpoint = endpoint   # http://host:port of an already-running Chromium-compatible browser (Rayobrowse, Lightpanda, Browserless...): attach instead of launching
        self.enable_domains = enable_domains
        self._proc: Optional[subprocess.Popen] = None
        self._cdp: Optional[_Cdp] = None
        self._session: Optional[str] = None
        self._target_id: Optional[str] = None
        self._pointer = (random.uniform(200, 600), random.uniform(150, 400))

    # ---- lifecycle -------------------------------------------------------------------------------------------------------------------------
    async def start(self) -> None:
        import websockets
        if self.endpoint:
            ws_url = await self._remote_ws_url(self.endpoint)
            ws = await websockets.connect(ws_url, max_size=64 * 1024 * 1024, open_timeout=15)
            await self._after_connect(ws)
            return
        os.makedirs(self.profile_dir, exist_ok=True)
        port_file = os.path.join(self.profile_dir, "DevToolsActivePort")
        if os.path.exists(port_file):
            os.remove(port_file)
        args = [
            self.chrome_path, *(["--headless=new"] if self.headless else ["--window-position=-2400,-2400"]), "--remote-debugging-port=0", f"--user-data-dir={self.profile_dir}",
            *(self.flags if self.flags is not None else ["--no-first-run", "--no-default-browser-check", "--window-size=1920,1080", "--lang=en-US", "--password-store=basic"]),
            "about:blank",
        ]
        if self.proxy:
            args.append(f"--proxy-server={self.proxy}")
        self._proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and not os.path.exists(port_file):
            if self._proc.poll() is not None:
                raise ScoutError("Chrome exited during start-up")
            await asyncio.sleep(0.1)
        if not os.path.exists(port_file):
            raise ScoutError("Chrome did not publish its debugging port")
        await asyncio.sleep(0.2)
        lines = open(port_file, encoding="utf8").read().split()
        port, path = lines[0], lines[1]
        ws = await websockets.connect(f"ws://127.0.0.1:{port}{path}", max_size=64 * 1024 * 1024, open_timeout=15)
        await self._after_connect(ws)

    @staticmethod
    async def _remote_ws_url(endpoint: str) -> str:
        if endpoint.startswith(("ws://", "wss://")):
            return endpoint
        import urllib.request
        def _get() -> str:
            with urllib.request.urlopen(endpoint.rstrip("/") + "/json/version", timeout=10) as resp:   # noqa: S310 - operator-configured endpoint
                return json.loads(resp.read().decode())["webSocketDebuggerUrl"]
        return await asyncio.to_thread(_get)

    async def _after_connect(self, ws) -> None:
        self._cdp = _Cdp(ws)
        if self.reuse_tab:
            targets = (await self._cdp.send("Target.getTargets"))["targetInfos"]
            target = next(x for x in targets if x.get("type") == "page")
        else:
            target = await self._cdp.send("Target.createTarget", {"url": "about:blank"})
        attached = await self._cdp.send("Target.attachToTarget", {"targetId": target["targetId"], "flatten": True})
        self._session = attached["sessionId"]
        self._target_id = target["targetId"]
        if self.enable_domains:
            await self._send("Page.enable")
            await self._send("Network.enable")          # request/response events only; never Runtime.enable
        if self.identity:
            await self._apply_identity()

    async def close(self) -> None:
        try:
            if self._cdp:
                try:
                    if self.endpoint:   # a browser we did not start stays up: only our own tab is closed
                        await self._cdp.send("Target.closeTarget", {"targetId": self._target_id}, timeout=5)
                    else:
                        await self._cdp.send("Browser.close", timeout=5)
                except Exception:
                    pass
                self._cdp.close()
        finally:
            if self._proc and self._proc.poll() is None:
                self._proc.terminate()
                try:
                    self._proc.wait(timeout=5)
                except Exception:
                    self._proc.kill()
            if self._temp_profile:
                shutil.rmtree(self.profile_dir, ignore_errors=True)

    async def __aenter__(self) -> "Scout":
        try:
            await self.start()
        except BaseException:   # also a cancellation (a race loser): `async with` never calls __aexit__ when __aenter__ raises, so the browser would stay running
            await self.close()
            raise
        return self

    async def __aexit__(self, *exc) -> None:
        await self.close()

    # ---- protocol helpers ------------------------------------------------------------------------------------------------------------------
    async def _send(self, method: str, params: Optional[dict] = None, timeout: float = 30.0) -> dict:
        assert self._cdp is not None
        return await self._cdp.send(method, params, session=self._session, timeout=timeout)

    async def _apply_identity(self) -> None:
        assert self._cdp is not None
        info = await self._cdp.send("Browser.getVersion")
        ua = (info.get("userAgent") or "").replace("HeadlessChrome", "Chrome")
        m = re.search(r"Chrome/(\d+)\.(\d+)\.(\d+)\.(\d+)", ua)
        if not m:
            return
        major, full = m.group(1), ".".join(m.groups())
        meta = {
            "brands": [{"brand": "Chromium", "version": major}, {"brand": "Google Chrome", "version": major}, {"brand": "Not A(Brand", "version": "99"}],
            "fullVersionList": [{"brand": "Chromium", "version": full}, {"brand": "Google Chrome", "version": full}, {"brand": "Not A(Brand", "version": "99.0.0.0"}],
            "fullVersion": full, "platform": "Windows", "platformVersion": "15.0.0", "architecture": "x86", "model": "", "mobile": False, "bitness": "64", "wow64": False,
        }
        # No acceptLanguage here: passing it moves the accept-language header up next to user-agent, and Akamai-style edges compare header ORDER with a
        # real Chrome's (accept-encoding, then accept-language). The --lang=en-US flag already gives the right value in the right place.
        await self._send("Emulation.setUserAgentOverride", {"userAgent": ua, "platform": "Win32", "userAgentMetadata": meta})
        # viewport AND screen: headless reports an 800x600 screen unless told otherwise (a real desktop never does)
        await self._send("Emulation.setDeviceMetricsOverride", {"width": 1920, "height": 969, "deviceScaleFactor": 1, "mobile": False,
                                                                "screenWidth": 1920, "screenHeight": 1080, "positionX": 0, "positionY": 0})
        await self._send("Emulation.setFocusEmulationEnabled", {"enabled": True})   # the page believes its window has focus, as a foreground tab does

    # ---- human-paced input -----------------------------------------------------------------------------------------------------------------
    async def _move_to(self, x: float, y: float) -> None:
        dist = math.hypot(x - self._pointer[0], y - self._pointer[1])
        steps = max(8, min(40, int(dist / 18)))
        for px, py in _bezier(self._pointer, (x, y), steps):
            await self._send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": px, "y": py})
            await asyncio.sleep(random.uniform(0.006, 0.02))
        self._pointer = (x, y)

    async def _wander(self) -> None:
        await self._move_to(random.uniform(300, 1500), random.uniform(200, 800))
        for _ in range(random.randint(1, 3)):
            await self._send("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": self._pointer[0], "y": self._pointer[1], "deltaX": 0, "deltaY": random.randint(120, 420)})
            await asyncio.sleep(random.uniform(0.25, 0.7))

    # ---- fetching --------------------------------------------------------------------------------------------------------------------------
    async def _html(self) -> str:
        doc = await self._send("DOM.getDocument", {"depth": 0, "pierce": False})
        out = await self._send("DOM.getOuterHTML", {"nodeId": doc["root"]["nodeId"]})
        return out.get("outerHTML", "")

    async def _final_url(self) -> str:
        try:
            hist = await self._send("Page.getNavigationHistory")
            return hist["entries"][hist["currentIndex"]]["url"]
        except Exception:
            return ""

    async def cookies(self, site: Optional[str] = None) -> Dict[str, str]:
        """The session's cookies (name -> value), e.g. the clearance cookies a wall issued after the page passed. With ``site`` only that site's own cookies are
        returned: a shared browser profile holds the cookies of every site it ever visited and they must not travel to another store."""
        try:
            from app.scraper.trust import registrable_site
            out = await self._send("Network.getAllCookies")
            wanted = registrable_site(site) if site else None
            return {c["name"]: c["value"] for c in out.get("cookies", [])
                    if "name" in c and "value" in c and (wanted is None or registrable_site(str(c.get("domain", "")).lstrip(".")) == wanted)}
        except Exception:
            return {}

    async def captured_json(self, site_suffix: str, limit: int = 15, max_bytes: int = 400_000) -> List[str]:
        """Bodies only, see captured_responses."""
        return [body for _url, body in await self.captured_responses(site_suffix, limit, max_bytes)]

    async def captured_responses(self, site_suffix: str, limit: int = 15, max_bytes: int = 400_000) -> List[Tuple[str, str]]:
        """Bodies of the JSON responses this page fetched from its own site (the XHR/fetch calls a storefront renders prices from). Never a price source on
        its own: the cascade hands them to the same-id corroboration (embedded_by_id)."""
        assert self._cdp is not None
        out: List[Tuple[str, str]] = []
        for ev in list(self._cdp.events):
            if len(out) >= limit:
                break
            if ev.get("method") != "Network.responseReceived" or ev.get("sessionId") != self._session:
                continue
            resp = ev["params"].get("response", {})
            host = re.sub(r"^https?://([^/:]+).*$", r"\1", resp.get("url", "")).lower()   # host without the port
            if "json" not in (resp.get("mimeType") or "") or not (host == site_suffix or host.endswith("." + site_suffix)):
                continue
            try:
                body = await self._send("Network.getResponseBody", {"requestId": ev["params"]["requestId"]}, timeout=5)
                text = body.get("body") or ""
                if text and len(text) < max_bytes:
                    out.append((resp.get("url", ""), text))
            except Exception:   # the body was evicted or the request was cancelled: skip it
                continue
        return out

    async def fetch(self, url: str, is_challenge) -> Tuple[Optional[str], str]:
        """Navigate and return (html, final_url). ``is_challenge(html)`` tells whether the page is still an interstitial."""
        assert self._cdp is not None
        loaded = self._cdp.wait_event("Page.loadEventFired", self._session)
        await self._send("Page.navigate", {"url": url, "transitionType": self.transition}, timeout=_NAV_TIMEOUT)
        try:
            await asyncio.wait_for(loaded, _NAV_TIMEOUT)
        except asyncio.TimeoutError:
            logger.debug("Scout: load event not seen for %s; reading what is there", url)
        await asyncio.sleep(random.uniform(1.0, 2.0))
        await self._wander()
        html = await self._html()
        for _ in range(8):   # an automatic interstitial usually clears within ~15 s while the page keeps seeing a live pointer
            if not is_challenge(html):
                break
            await asyncio.sleep(random.uniform(1.6, 2.6))
            await self._move_to(random.uniform(300, 1500), random.uniform(200, 800))
            html = await self._html()
        else:
            if is_challenge(html):
                return html, await self._final_url()
        await asyncio.sleep(random.uniform(0.8, 1.6))   # let late price widgets settle
        return await self._html(), await self._final_url()


async def scout_fetch(url: str, chrome_path: str, profile_dir: Optional[str], proxy: Optional[str], is_challenge) -> Tuple[Optional[str], str, Dict[str, str]]:
    """One-shot helper used by the cascade layer: start, fetch, collect the session's cookies, always close. Returns (html, final_url, cookies)."""
    async with Scout(chrome_path, profile_dir, proxy) as scout:
        html, final_url = await scout.fetch(url, is_challenge)
        return html, final_url, await scout.cookies()
