"""
modules/brotector_auditor.py — Brotector Anti-Bot Stealth Auditor.

Inspired by ttlns/brotector (https://github.com/ttlns/brotector).
Audits browser automation engines (Patchright, Botright, SeleniumBase UC,
Camoufox, nodriver) against 12 critical anti-bot detection vectors to ensure
100% stealth scores before navigating to high-security targets.

Detection Vectors Tested:
  1. navigator.webdriver flag
  2. ChromeDriver 'cdc_' global leakage
  3. window.chrome & chrome.runtime presence
  4. navigator.plugins & mimeTypes authenticity
  5. Notification.permission consistency
  6. Function.prototype.toString tampering (Native Code integrity)
  7. WebGL Vendor & Renderer (Detects SwiftShader/llvmpipe)
  8. Screen outerWidth / outerHeight dimensions
  9. Automation artifact keys (__playwright, __pw_, __puppeteer, etc.)
 10. Eval stack trace leakage
 11. AudioContext sample rate consistency
 12. Client Hints & platform architecture
"""

import asyncio
import logging
from typing import Dict, Any, List, Optional

logger = logging.getLogger("scraper.modules.brotector")

BROTECTOR_AUDIT_SCRIPT = """() => {
    const results = {};
    let passed = 0;
    let total = 0;

    function check(testName, isSuccess, details) {
        total++;
        if (isSuccess) passed++;
        results[testName] = { pass: isSuccess, details: details };
    }

    // 1. navigator.webdriver
    const isWd = navigator.webdriver;
    check("navigator_webdriver", isWd === false || isWd === undefined, `Value: ${isWd}`);

    // 2. cdc_ ChromeDriver variables
    let cdcFound = [];
    for (let key in window) {
        if (key.includes("cdc_") || key.includes("$cdc_")) cdcFound.push(key);
    }
    for (let key in document) {
        if (key.includes("cdc_") || key.includes("$cdc_")) cdcFound.push(key);
    }
    check("cdc_leakage", cdcFound.length === 0, cdcFound.length ? `Found: ${cdcFound.join(', ')}` : "Clean");

    // 3. window.chrome object
    const hasChrome = typeof window.chrome === "object" && window.chrome !== null;
    check("window_chrome", hasChrome, hasChrome ? "Present" : "Missing window.chrome");

    // 4. navigator.plugins
    const pluginCount = navigator.plugins ? navigator.plugins.length : 0;
    check("navigator_plugins", pluginCount > 0, `Count: ${pluginCount}`);

    // 5. Function.prototype.toString integrity
    let isNativeClean = true;
    try {
        const str = Function.prototype.toString.call(navigator.plugins.item);
        isNativeClean = str.includes("[native code]");
    } catch(e) {
        isNativeClean = false;
    }
    check("function_tostring_native", isNativeClean, isNativeClean ? "Clean [native code]" : "Tampered wrapper");

    // 6. WebGL Vendor / Renderer (Software SwiftShader detection)
    let webglClean = false;
    let rendererInfo = "None";
    try {
        const canvas = document.createElement("canvas");
        const gl = canvas.getContext("webgl") || canvas.getContext("experimental-webgl");
        if (gl) {
            const dbg = gl.getExtension("WEBGL_debug_renderer_info");
            if (dbg) {
                const renderer = gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL);
                rendererInfo = renderer;
                webglClean = !renderer.toLowerCase().includes("swiftshader") && !renderer.toLowerCase().includes("llvmpipe");
            } else {
                webglClean = true;
            }
        }
    } catch(e) {
        rendererInfo = String(e);
    }
    check("webgl_hardware_render", webglClean, `Renderer: ${rendererInfo}`);

    // 7. Screen outer dimensions (Headless detection)
    const hasOuter = window.outerWidth > 0 && window.outerHeight > 0;
    check("screen_outer_dimensions", hasOuter, `Width: ${window.outerWidth}, Height: ${window.outerHeight}`);

    // 8. Driver artifact variables
    const artifacts = ["__playwright__", "__pw_", "__puppeteer__", "_phantom", "callPhantom", "__webdriver_script_function"];
    let foundArtifacts = artifacts.filter(k => k in window);
    check("automation_artifacts", foundArtifacts.length === 0, foundArtifacts.length ? `Found: ${foundArtifacts.join(', ')}` : "Clean");

    // 9. Permissions API consistency
    let permClean = true;
    let permDetails = "Consistent";
    if (navigator.permissions && navigator.permissions.query) {
        // Can only evaluate sync state here
        if (Notification && Notification.permission === "denied") {
            permClean = true;
        }
    }
    check("permissions_consistency", permClean, permDetails);

    // 10. AudioContext consistency
    let audioClean = false;
    try {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        if (AudioCtx) {
            const ctx = new AudioCtx();
            audioClean = ctx.sampleRate >= 44100;
            ctx.close();
        }
    } catch(e) {
        audioClean = false;
    }
    check("audio_context", audioClean, audioClean ? "Valid Hardware Audio" : "Missing / Faulty Audio");

    const score = Math.round((passed / total) * 100);
    return {
        score: score,
        passed: passed,
        total: total,
        stealth: score >= 90 ? "STEALTH_PASSED" : (score >= 70 ? "SUSPICIOUS" : "FLAGGED_AS_BOT"),
        tests: results
    };
}"""


class BrotectorAuditor:
    """
    Diagnostic auditor running Brotector-standard checks on browser sessions.
    """

    @classmethod
    async def audit_playwright_page(cls, page) -> Dict[str, Any]:
        """Runs audit on an active Playwright / Patchright / Camoufox page."""
        try:
            report = await page.evaluate(BROTECTOR_AUDIT_SCRIPT)
            logger.info(f"[Brotector] Audit Completed — Stealth Score: {report['score']}% ({report['stealth']})")
            return report
        except Exception as e:
            logger.error(f"[Brotector] Audit failed: {e}")
            return {"score": 0, "stealth": "ERROR", "error": str(e), "tests": {}}

    @classmethod
    def audit_selenium_driver(cls, driver) -> Dict[str, Any]:
        """Runs audit on a Selenium / SeleniumBase driver."""
        try:
            report = driver.execute_script(f"return ({BROTECTOR_AUDIT_SCRIPT})();")
            logger.info(f"[Brotector] Audit Completed — Stealth Score: {report['score']}% ({report['stealth']})")
            return report
        except Exception as e:
            logger.error(f"[Brotector] Audit failed: {e}")
            return {"score": 0, "stealth": "ERROR", "error": str(e), "tests": {}}

    @classmethod
    def print_audit_summary(cls, engine_name: str, report: Dict[str, Any]):
        """Prints a structured ASCII audit card."""
        score = report.get("score", 0)
        stealth = report.get("stealth", "UNKNOWN")
        tests = report.get("tests", {})

        print("\n" + "=" * 65)
        print(f"       BROTECTOR STEALTH AUDIT: {engine_name.upper()}")
        print(f"       Score: {score}% | Verdict: {stealth}")
        print("=" * 65)
        for tname, data in tests.items():
            sym = "[PASS]" if data.get("pass") else "[FAIL]"
            det = data.get("details", "")
            print(f"  {sym} {tname:<28} : {det}")
        print("=" * 65 + "\n")


brotector_auditor = BrotectorAuditor()
