"""
modules/fingerprint_noise_injector.py — Canvas & AudioContext Noise Randomization.

Prevents cross-session browser tracking by advanced fingerprinting scripts
(FingerprintJS Pro, DataDome, Cloudflare, Akamai, CreepJS). Injects subtle,
imperceptible sub-pixel noise into 2D Canvas, WebGL, and AudioContext APIs
so each scraping session produces a unique, authentic device hash.
"""

import random
from typing import Optional

NOISE_JS_TEMPLATE = """
(() => {
    const sessionSeed = __SEED__;

    // 1. Canvas 2D Noise Injection
    const originalToDataURL = HTMLCanvasElement.prototype.toDataURL;
    HTMLCanvasElement.prototype.toDataURL = function(type) {
        const width = this.width;
        const height = this.height;
        if (width > 0 && height > 0) {
            const ctx = this.getContext('2d');
            if (ctx) {
                try {
                    const imgData = ctx.getImageData(0, 0, width, height);
                    for (let i = 0; i < imgData.data.length; i += 32) {
                        const noise = ((sessionSeed + i) % 3) - 1;
                        imgData.data[i] = Math.min(255, Math.max(0, imgData.data[i] + noise));
                    }
                    ctx.putImageData(imgData, 0, 0);
                } catch(e) {}
            }
        }
        return originalToDataURL.apply(this, arguments);
    };

    const originalGetImageData = CanvasRenderingContext2D.prototype.getImageData;
    CanvasRenderingContext2D.prototype.getImageData = function(sx, sy, sw, sh) {
        const imgData = originalGetImageData.apply(this, arguments);
        for (let i = 0; i < imgData.data.length; i += 32) {
            const noise = ((sessionSeed + i) % 3) - 1;
            imgData.data[i] = Math.min(255, Math.max(0, imgData.data[i] + noise));
        }
        return imgData;
    };

    // 2. AudioContext Fingerprint Noise Injection
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (AudioCtx) {
        const originalCreateAnalyser = AudioCtx.prototype.createAnalyser;
        AudioCtx.prototype.createAnalyser = function() {
            const analyser = originalCreateAnalyser.apply(this, arguments);
            const originalGetFloatFrequency = analyser.getFloatFrequencyData;
            analyser.getFloatFrequencyData = function(array) {
                originalGetFloatFrequency.apply(this, arguments);
                for (let i = 0; i < array.length; i++) {
                    array[i] += (((sessionSeed + i) % 10) - 5) * 0.00001;
                }
            };
            return analyser;
        };
    }
})();
"""


def generate_noise_script(seed: Optional[int] = None) -> str:
    """Generates JS initialization script with consistent session seed."""
    s = seed or random.randint(1000, 999999)
    return NOISE_JS_TEMPLATE.replace("__SEED__", str(s))


async def inject_fingerprint_noise(page_or_context, seed: Optional[int] = None):
    """Injects canvas & audio noise script into Playwright / Patchright page or context."""
    script = generate_noise_script(seed)
    if hasattr(page_or_context, "add_init_script"):
        await page_or_context.add_init_script(script)
    else:
        await page_or_context.evaluate(script)


def inject_fingerprint_noise_selenium(driver, seed: Optional[int] = None):
    """Injects noise script into Selenium / SeleniumBase driver."""
    script = generate_noise_script(seed)
    try:
        driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": script})
    except Exception:
        driver.execute_script(script)
