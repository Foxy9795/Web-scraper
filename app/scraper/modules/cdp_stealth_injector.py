"""
modules/cdp_stealth_injector.py — Rebrowser-Grade CDP Stealth Scripts.

Provides initialization scripts injected into browser contexts (Playwright,
Patchright, Selenium, Camoufox) to eliminate Chrome DevTools Protocol (CDP)
leakage flags, normalize navigator properties, and fool advanced anti-bot
auditors like Brotector, CreepJS, and Incolumitas.
"""

from typing import Dict, Any

CDP_STEALTH_JS = """
(() => {
    // 1. Mask navigator.webdriver
    Object.defineProperty(navigator, 'webdriver', {
        get: () => undefined,
        configurable: true
    });

    // 2. Ensure window.chrome and chrome.runtime exist authentically
    try {
        const fakeChrome = {
            runtime: {
                id: undefined,
                connect: function() {},
                sendMessage: function() {},
                onMessage: { addListener: function() {}, removeListener: function() {} }
            },
            loadTimes: function() {
                return {
                    requestTime: performance.now(),
                    startLoadTime: performance.now(),
                    commitLoadTime: performance.now(),
                    finishDocumentLoadTime: performance.now(),
                    firstPaintTime: performance.now(),
                    navigationType: "Other"
                };
            },
            csi: function() {},
            app: {}
        };
        Object.defineProperty(window, 'chrome', {
            value: fakeChrome,
            writable: true,
            configurable: true,
            enumerable: true
        });
    } catch(e) {}

    // 3. Populate authentic navigator.plugins
    const fakePlugins = [
        { name: "PDF Viewer", filename: "internal-pdf-viewer", description: "Portable Document Format" },
        { name: "Chrome PDF Viewer", filename: "internal-pdf-viewer", description: "Portable Document Format" },
        { name: "Chromium PDF Viewer", filename: "internal-pdf-viewer", description: "Portable Document Format" },
        { name: "Microsoft Edge PDF Viewer", filename: "internal-pdf-viewer", description: "Portable Document Format" },
        { name: "WebKit built-in PDF", filename: "internal-pdf-viewer", description: "Portable Document Format" }
    ];
    try {
        Object.defineProperty(navigator, 'plugins', {
            get: () => fakePlugins,
            configurable: true
        });
    } catch(e) {}

    // 4. Harmonize Permissions API
    if (navigator.permissions && navigator.permissions.query) {
        const originalQuery = navigator.permissions.query.bind(navigator.permissions);
        navigator.permissions.query = function(params) {
            if (params && params.name === 'notifications') {
                return Promise.resolve({ state: Notification.permission === 'granted' ? 'granted' : 'prompt' });
            }
            return originalQuery(params);
        };
    }

    // 5. Preserve Function.prototype.toString
    const originalToString = Function.prototype.toString;
    Function.prototype.toString = function() {
        if (this === navigator.permissions.query || this === window.chrome.loadTimes) {
            return 'function () { [native code] }';
        }
        return originalToString.call(this);
    };

    // 6. Remove CDC / Selenium artifacts
    const cdcRegex = /cdc_[a-zA-Z0-9]+/;
    for (let prop in window) {
        if (cdcRegex.test(prop)) {
            try { delete window[prop]; } catch(e) {}
        }
    }

    // 7. Spoof WebGL Vendor and Renderer (Eliminate SwiftShader detection)
    try {
        const getParam = WebGLRenderingContext.prototype.getParameter;
        WebGLRenderingContext.prototype.getParameter = function(param) {
            if (param === 37445) return "Google Inc. (NVIDIA)";
            if (param === 37446) return "ANGLE (NVIDIA, NVIDIA GeForce RTX 4070 Direct3D11 vs_5_0 ps_5_0, D3D11)";
            return getParam.call(this, param);
        };
        if (typeof WebGL2RenderingContext !== "undefined") {
            const getParam2 = WebGL2RenderingContext.prototype.getParameter;
            WebGL2RenderingContext.prototype.getParameter = function(param) {
                if (param === 37445) return "Google Inc. (NVIDIA)";
                if (param === 37446) return "ANGLE (NVIDIA, NVIDIA GeForce RTX 4070 Direct3D11 vs_5_0 ps_5_0, D3D11)";
                return getParam2.call(this, param);
            };
        }
    } catch(e) {}
})();
"""


async def inject_stealth_into_context(context):
    """Injects stealth script into Playwright / Patchright browser context."""
    await context.add_init_script(CDP_STEALTH_JS)


def inject_stealth_into_selenium(driver):
    """Executes stealth CDP override in Selenium / SeleniumBase via CDP."""
    try:
        driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": CDP_STEALTH_JS})
    except Exception:
        driver.execute_script(CDP_STEALTH_JS)
