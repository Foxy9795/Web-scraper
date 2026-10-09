"""
PriceHound Gen 6 — Human Telemetry Pacer, Organic Keystroke Simulator & Anti-Detect Engine.
Simulates realistic human Bezier mouse physics, organic typing with variable cadence and natural typos,
kinetic stepped scrolling, and interstitial waiting/transition loops for Cloudflare, PerimeterX, and Newegg.
"""

import math
import random
import asyncio
import logging
from typing import Tuple, List, Optional, Union, Any
from bs4 import BeautifulSoup


logger = logging.getLogger("pricehound.pacer")

# Adjacent key layout for realistic human typo simulation
ADJACENT_KEYS = {
    'a': ['s', 'q', 'z'],
    'b': ['v', 'g', 'h', 'n'],
    'c': ['x', 'd', 'v'],
    'd': ['s', 'e', 'r', 'f', 'c'],
    'e': ['w', 'r', 'd', 's'],
    'f': ['d', 'r', 't', 'g', 'v'],
    'g': ['f', 't', 'y', 'h', 'b'],
    'h': ['g', 'y', 'u', 'j', 'n'],
    'i': ['u', 'o', 'k', 'j'],
    'j': ['h', 'u', 'i', 'k', 'm'],
    'k': ['j', 'i', 'o', 'l'],
    'l': ['k', 'o', 'p'],
    'm': ['n', 'j', 'k'],
    'n': ['b', 'h', 'j', 'm'],
    'o': ['i', 'p', 'k', 'l'],
    'p': ['o', 'l'],
    'q': ['w', 'a'],
    'r': ['e', 't', 'f', 'd'],
    's': ['a', 'w', 'e', 'd', 'x', 'z'],
    't': ['r', 'y', 'g', 'f'],
    'u': ['y', 'i', 'j', 'h'],
    'v': ['c', 'f', 'g', 'b'],
    'w': ['q', 'e', 's', 'a'],
    'x': ['z', 's', 'd', 'c'],
    'y': ['t', 'u', 'h', 'g'],
    'z': ['a', 's', 'x'],
    '0': ['9', '-'],
    '1': ['2', 'q'],
    '2': ['1', '3', 'w'],
    '3': ['2', '4', 'e'],
    '4': ['3', '5', 'r'],
    '5': ['4', '6', 't'],
    '6': ['5', '7', 'y'],
    '7': ['6', '8', 'u'],
    '8': ['7', '9', 'i'],
    '9': ['8', '0', 'o'],
}


def generate_bezier_points(
    start: Tuple[int, int],
    end: Tuple[int, int],
    steps: int = 25
) -> List[Tuple[int, int]]:
    """
    Generates cubic Bezier curve points with organic human acceleration and deceleration.
    Includes subtle randomized tremor/jitter simulating natural hand movement.
    """
    x0, y0 = start
    x3, y3 = end

    dx = x3 - x0
    dy = y3 - y0
    dist = math.hypot(dx, dy)

    offset_factor = min(dist * 0.35, 150)
    x1 = x0 + dx * 0.25 + random.uniform(-offset_factor, offset_factor)
    y1 = y0 + dy * 0.25 + random.uniform(-offset_factor, offset_factor)
    x2 = x0 + dx * 0.75 + random.uniform(-offset_factor, offset_factor)
    y2 = y0 + dy * 0.75 + random.uniform(-offset_factor, offset_factor)

    points = []
    for i in range(steps + 1):
        t = i / float(steps)
        t_eased = t * t * (3.0 - 2.0 * t)

        cx = (1 - t_eased)**3 * x0 + 3 * (1 - t_eased)**2 * t_eased * x1 + 3 * (1 - t_eased) * t_eased**2 * x2 + t_eased**3 * x3
        cy = (1 - t_eased)**3 * y0 + 3 * (1 - t_eased)**2 * t_eased * y1 + 3 * (1 - t_eased) * t_eased**2 * x2 + t_eased**3 * x3

        jitter_x = random.gauss(0, 0.8)
        jitter_y = random.gauss(0, 0.8)

        points.append((int(cx + jitter_x), int(cy + jitter_y)))

    return points


async def simulate_human_mouse_movement(page, start_pos: Optional[Tuple[int, int]] = None, target_pos: Optional[Tuple[int, int]] = None, steps: int = 20):
    """
    Dispatches organic mouse move events across the viewport to satisfy
    PerimeterX, Cloudflare Turnstile, and Akamai client-side mouse entropy collectors.
    """
    try:
        start_x, start_y = start_pos if start_pos else (random.randint(100, 400), random.randint(100, 300))
        end_x, end_y = target_pos if target_pos else (random.randint(500, 1100), random.randint(400, 800))

        points = generate_bezier_points((start_x, start_y), (end_x, end_y), steps=steps)
        for x, y in points:
            await page.mouse.move(x, y)
            await asyncio.sleep(random.uniform(0.006, 0.020))

        await asyncio.sleep(random.uniform(0.08, 0.25))
    except Exception as e:
        logger.debug(f"Pacer mouse movement skipped: {e}")


async def simulate_human_click(page, selector_or_element: Union[str, Any] = None):
    """
    Moves mouse organically in a Bezier curve to the target element's bounding box,
    hovers momentarily, and executes a natural mouse down/up click with realistic button press duration.
    """
    try:
        if isinstance(selector_or_element, str):
            el = await page.query_selector(selector_or_element)
        else:
            el = selector_or_element

        if el:
            box = await el.bounding_box()
            if box:
                target_x = box["x"] + box["width"] * random.uniform(0.3, 0.7)
                target_y = box["y"] + box["height"] * random.uniform(0.3, 0.7)
                await simulate_human_mouse_movement(page, target_pos=(int(target_x), int(target_y)), steps=18)
                await asyncio.sleep(random.uniform(0.08, 0.18))
                await page.mouse.down()
                await asyncio.sleep(random.uniform(0.06, 0.12))
                await page.mouse.up()
                await asyncio.sleep(random.uniform(0.1, 0.25))
                return True
        # Fallback click
        if isinstance(selector_or_element, str):
            await page.click(selector_or_element)
            return True
    except Exception as e:
        logger.debug(f"Pacer human click error: {e}")
    return False


async def simulate_human_typing(page, selector_or_element: Union[str, Any], text: str, clear_first: bool = False):
    """
    Simulates human typing into an input field with natural variable keystroke delays,
    infrequent natural typos with immediate backspace correction, and cognitive micro-pauses.
    """
    try:
        # First click on input element with natural human motion
        await simulate_human_click(page, selector_or_element)
        await asyncio.sleep(random.uniform(0.12, 0.28))

        if clear_first:
            await page.keyboard.press("Control+A")
            await asyncio.sleep(random.uniform(0.05, 0.1))
            await page.keyboard.press("Backspace")
            await asyncio.sleep(random.uniform(0.08, 0.15))

        for char in text:
            # 4% chance of accidental typo on alphabet characters
            lower_char = char.lower()
            if lower_char in ADJACENT_KEYS and random.random() < 0.04:
                wrong_char = random.choice(ADJACENT_KEYS[lower_char])
                await page.keyboard.type(wrong_char)
                # Cognitive pause realizing mistake
                await asyncio.sleep(random.uniform(0.12, 0.25))
                await page.keyboard.press("Backspace")
                await asyncio.sleep(random.uniform(0.08, 0.16))

            # Type actual character
            await page.keyboard.type(char)

            # Variable typing rhythm: base delay between 45ms and 150ms
            delay = random.gauss(0.085, 0.03)
            delay = max(0.040, min(0.180, delay))

            # Extra cognitive pause after spaces or punctuation
            if char in " ,.-_":
                delay += random.uniform(0.10, 0.25)

            await asyncio.sleep(delay)

        # Final pause after typing
        await asyncio.sleep(random.uniform(0.2, 0.45))
        return True
    except Exception as e:
        logger.debug(f"Pacer human typing error: {e}")
        return False


async def simulate_human_scroll(page):
    """
    Performs realistic stepped scrolling with variable speed and deceleration.
    """
    try:
        scroll_amount = random.randint(350, 700)
        steps = random.randint(4, 7)
        chunk = scroll_amount // steps

        for _ in range(steps):
            await page.evaluate(f"window.scrollBy(0, {chunk + random.randint(-20, 30)})")
            await asyncio.sleep(random.uniform(0.06, 0.18))

        await asyncio.sleep(random.uniform(0.3, 0.6))
    except Exception as e:
        logger.debug(f"Pacer scroll skipped: {e}")


async def simulate_human_reading_gestures(page, duration_seconds: float = 3.0):
    """
    Executes a cohesive sequence of human reading behaviors (small cursor shifts,
    hesitations, and light scroll gestures) to maintain an active human behavioral trail.
    """
    t_end = asyncio.get_event_loop().time() + duration_seconds
    while asyncio.get_event_loop().time() < t_end:
        await simulate_human_mouse_movement(page, steps=random.randint(8, 14))
        await asyncio.sleep(random.uniform(0.4, 0.9))
        if random.random() < 0.35:
            await page.evaluate(f"window.scrollBy(0, {random.randint(80, 220)})")
            await asyncio.sleep(random.uniform(0.2, 0.5))


async def wait_for_interstitial_and_transition(page, domain: str, max_wait_seconds: float = 12.0) -> bool:
    """
    Monitors and actively paces through transitional challenge / interstitial pages
    (Newegg 'Please wait', Cloudflare 'Just a moment...', PerimeterX waiting rooms).
    Executes active human telemetry, Press & Hold automation, and Cloudflare Turnstile
    solvers to ensure the target retailer redirects to the actual live store page.
    """
    import time
    logger.info(f"[Pacer] Monitoring interstitial transition for {domain} (max {max_wait_seconds}s)...")
    start_time = time.time()

    while (time.time() - start_time) < max_wait_seconds:
        try:
            cur_time = time.time() - start_time

            # 1. Safe title & URL inspection with 1.5s timeout
            try:
                title = (await asyncio.wait_for(page.title(), timeout=1.5) or "").lower()
            except Exception:
                title = ""

            try:
                current_url = page.url.lower()
            except Exception:
                current_url = ""

            # 2. Dismiss common overlay modals / country pickers if visible
            try:
                modal_btn = await page.query_selector(
                    "button.close, .modal-header button, .btn-secondary, [data-dismiss='modal'], "
                    "button:has-text('Dismiss'), button:has-text('Stay on'), .modal-close"
                )
                if modal_btn:
                    await modal_btn.click()
                    await asyncio.sleep(0.2)
            except Exception:
                logger.debug("pacer.wait_for_interstitial_and_transition: ignored error", exc_info=True)

            # 3. Active PerimeterX / Human Press & Hold Solver
            if "areyouahuman" in current_url or any(k in title for k in ["captcha", "human", "security check"]):
                try:
                    px_btn = await page.query_selector(
                        "#px-captcha, div[aria-label*='Hold'], div[aria-label*='Press'], "
                        "#px-captcha-wrapper, .button-primary, a.button-primary"
                    )
                    if px_btn:
                        box = await px_btn.bounding_box()
                        if box:
                            target_x = int(box["x"] + box["width"] / 2)
                            target_y = int(box["y"] + box["height"] / 2)
                            logger.info(f"[Pacer] Detected PerimeterX challenge for {domain}. Performing Press & Hold at ({target_x}, {target_y})...")
                            await simulate_human_mouse_movement(page, target_pos=(target_x, target_y), steps=20)
                            await asyncio.sleep(0.2)
                            await page.mouse.down()
                            await asyncio.sleep(4.2)
                            await page.mouse.up()
                            logger.info(f"[Pacer] Released Press & Hold. Waiting for transition...")
                            await asyncio.sleep(2.0)
                except Exception as px_err:
                    logger.debug(f"[Pacer PX solver error] {px_err}")

            # 4. Active Cloudflare Turnstile Checkbox Solver
            try:
                for f in page.frames:
                    if "challenges.cloudflare.com" in f.url or "turnstile" in f.url:
                        cb = await f.query_selector("input[type='checkbox'], span.mark, div#challenge-stage, .ctp-checkbox-label, body")
                        if cb:
                            box = await cb.bounding_box()
                            if box:
                                target_x = int(box["x"] + 28)
                                target_y = int(box["y"] + box["height"] / 2)
                                logger.info(f"[Pacer] Clicking Turnstile checkbox at ({target_x}, {target_y})...")
                                await simulate_human_mouse_movement(page, target_pos=(target_x, target_y), steps=18)
                                await asyncio.sleep(0.15)
                                await page.mouse.click(target_x, target_y)
                                await asyncio.sleep(2.0)
                                break
            except Exception as cf_err:
                logger.debug(f"[Pacer Turnstile solver error] {cf_err}")

            # 5. Check if we have transitioned to real store product page
            is_interstitial = any(
                sig in title for sig in ["just a moment", "captcha", "checking your browser", "loading https", "please wait", "access denied", "are you a human"]
            ) or any(sig in current_url for sig in ["__cf_chl_", "challenge-platform", "areyouahuman"])

            if not is_interstitial:
                try:
                    content = await asyncio.wait_for(page.content(), timeout=1.5)
                    soup = BeautifulSoup(content, "lxml")
                    h1 = soup.select_one("h1.product-title, h1#grpDescrip_h, h1[data-selenium='productTitle'], h1")
                    h1_text = h1.get_text(strip=True).lower() if h1 else ""

                    has_product = bool(
                        soup.select_one(
                            ".product-pane, .product-buy-box, div#product-buy-box, h1.product-title, "
                            "li.price-current, .price-current, [class*='price-current'], [itemprop='price'], "
                            ".item-cell, .item-container, .goods-container, .item-cells-wrap, .list-wrap, "
                            "div[data-component-type='s-search-result'], div[data-item-id], "
                            "[class*='productCard'], [class*='product-card'], [class*='product-item'], [class*='ProductCard'], "
                            "li.slContainer, li.product-list-item, div[data-selenium='miniProductPage'], div[data-selenium='pricingPrice']"
                        )
                        or (h1 and len(h1_text) > 3 and not any(k in h1_text for k in ["human", "moment", "blocked", "captcha", "security", "denied"]))
                    )

                    if has_product:
                        logger.info(f"[Pacer] Successfully transitioned to real store page for {domain} ({cur_time:.1f}s)")
                        await simulate_human_scroll(page)
                        await simulate_human_mouse_movement(page, steps=10)
                        return True
                except Exception:
                    logger.debug("pacer.wait_for_interstitial_and_transition: ignored error", exc_info=True)

            # 6. Humanized mouse drift while waiting
            try:
                rx = 250 + int((cur_time * 45) % 400)
                ry = 250 + int((cur_time * 30) % 300)
                await page.mouse.move(rx, ry)
            except Exception:
                logger.debug("pacer.wait_for_interstitial_and_transition: ignored error", exc_info=True)

            await asyncio.sleep(0.8)
        except Exception as e:
            logger.debug(f"[Pacer Transition Monitor Error] {e}")
            await asyncio.sleep(0.5)

    logger.warning(f"[Pacer] Interstitial wait timed out for {domain} after {max_wait_seconds}s")
    return False



PERIMETERX_STEALTH_INIT_SCRIPT = """
(() => {
    // 1. Remove automation markers
    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
    delete navigator.__proto__.webdriver;

    // 2. Spoof Hardware Specifications
    Object.defineProperty(navigator, 'hardwareConcurrency', { get: () => 8 });
    Object.defineProperty(navigator, 'deviceMemory', { get: () => 8 });
    Object.defineProperty(navigator, 'maxTouchPoints', { get: () => 0 });

    // 3. Spoof Plugins & MimeTypes
    const fakePlugins = [
        { name: "PDF Viewer", filename: "internal-pdf-viewer", description: "Portable Document Format" },
        { name: "Chrome PDF Viewer", filename: "internal-pdf-viewer", description: "Portable Document Format" },
        { name: "Chromium PDF Viewer", filename: "internal-pdf-viewer", description: "Portable Document Format" },
        { name: "Microsoft Edge PDF Viewer", filename: "internal-pdf-viewer", description: "Portable Document Format" },
        { name: "WebKit built-in PDF", filename: "internal-pdf-viewer", description: "Portable Document Format" }
    ];
    Object.defineProperty(navigator, 'plugins', { get: () => fakePlugins });

    // 4. Spoof WebGL Vendor & Renderer (Intel / NVIDIA)
    const getParameter = WebGLRenderingContext.prototype.getParameter;
    WebGLRenderingContext.prototype.getParameter = function(parameter) {
        if (parameter === 37445) return 'Google Inc. (Intel)';
        if (parameter === 37446) return 'ANGLE (Intel, Intel(R) Iris(TM) Xe Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)';
        return getParameter.apply(this, arguments);
    };
    if (window.WebGL2RenderingContext) {
        const getParameter2 = WebGL2RenderingContext.prototype.getParameter;
        WebGL2RenderingContext.prototype.getParameter = function(parameter) {
            if (parameter === 37445) return 'Google Inc. (Intel)';
            if (parameter === 37446) return 'ANGLE (Intel, Intel(R) Iris(TM) Xe Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)';
            return getParameter2.apply(this, arguments);
        };
    }

    // 5. Spoof AudioContext Fingerprinting
    if (window.AudioContext || window.webkitAudioContext) {
        const AudioContextClass = window.AudioContext || window.webkitAudioContext;
        const origGetChannelData = AudioBuffer.prototype.getChannelData;
        AudioBuffer.prototype.getChannelData = function(channel) {
            const data = origGetChannelData.apply(this, arguments);
            for (let i = 0; i < data.length; i += 100) {
                data[i] += (Math.random() - 0.5) * 0.0000001;
            }
            return data;
        };
    }

    // 6. Canvas Fingerprint Noise Jitter (Anti-Canvas-Hash Ban)
    const origToDataURL = HTMLCanvasElement.prototype.toDataURL;
    HTMLCanvasElement.prototype.toDataURL = function(type) {
        const ctx = this.getContext('2d');
        if (ctx) {
            try {
                const imgData = ctx.getImageData(0, 0, Math.min(this.width, 16), Math.min(this.height, 16));
                for (let i = 0; i < imgData.data.length; i += 32) {
                    imgData.data[i] = (imgData.data[i] + 1) % 255;
                }
                ctx.putImageData(imgData, 0, 0);
            } catch(e) {}
        }
        return origToDataURL.apply(this, arguments);
    };

    // 7. Navigator UserAgentData & Languages
    Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
    if (!navigator.userAgentData) {
        navigator.userAgentData = {
            brands: [
                { brand: 'Chromium', version: '124' },
                { brand: 'Google Chrome', version: '124' },
                { brand: 'Not-A.Brand', version: '99' }
            ],
            mobile: false,
            platform: 'Windows'
        };
    }

    // 8. Fix Chrome Runtime & Permissions
    window.chrome = {
        runtime: {
            connect: () => {},
            sendMessage: () => {},
            id: undefined
        },
        app: {
            isInstalled: false,
            InstallState: { DISABLED: 'disabled', INSTALLED: 'installed', NOT_INSTALLED: 'not_installed' },
            RunningState: { CANNOT_RUN: 'cannot_run', READY_TO_RUN: 'ready_to_run', RUNNING: 'running' }
        }
    };

    const originalQuery = window.navigator.permissions.query;
    window.navigator.permissions.query = (parameters) =>
        parameters.name === 'notifications'
            ? Promise.resolve({ state: Notification.permission })
            : originalQuery(parameters);

    // 9. Navigator Connection Emulation (4G broadband)
    if (!navigator.connection) {
        Object.defineProperty(navigator, 'connection', {
            get: () => ({
                effectiveType: '4g',
                rtt: 50,
                downlink: 10,
                saveData: false,
                addEventListener: () => {},
                removeEventListener: () => {}
            })
        });
    }

    // 10. Clean up CDP / Automation markers
    const cdpProps = Object.getOwnPropertyNames(window).filter(p => p.startsWith('cdc_') || p.startsWith('__$webdriver'));
    cdpProps.forEach(p => { try { delete window[p]; } catch(e) {} });

    // 11. Preserve native Function.prototype.toString for spoofed wrappers
    const nativeToString = Function.prototype.toString;
    const customFns = new Set([
        WebGLRenderingContext.prototype.getParameter,
        window.navigator.permissions.query,
        HTMLCanvasElement.prototype.toDataURL
    ]);
    Function.prototype.toString = function() {
        if (customFns.has(this)) {
            return `function ${this.name || ''}() { [native code] }`;
        }
        return nativeToString.apply(this, arguments);
    };
})();
"""
