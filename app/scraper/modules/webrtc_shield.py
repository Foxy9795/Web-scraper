"""
modules/webrtc_shield.py — WebRTC Real IP Leak Shield & Protection.

Prevents anti-bot scripts from discovering your real ISP IP or local LAN IP
via WebRTC STUN requests (RTCPeerConnection) when scraping through proxies.
"""

from typing import Dict, Any, List

WEBRTC_SHIELD_JS = """
(() => {
    // 1. Disable or sanitize RTCPeerConnection
    if (window.RTCPeerConnection) {
        const OriginalRTCPeerConnection = window.RTCPeerConnection;
        window.RTCPeerConnection = function(config, constraints) {
            if (config && config.iceServers) {
                // Strip out external STUN/TURN servers used for IP resolution
                config.iceServers = [];
            }
            const pc = new OriginalRTCPeerConnection(config, constraints);
            
            // Mask onicecandidate to prevent candidate discovery
            const originalAddEventListener = pc.addEventListener.bind(pc);
            pc.addEventListener = function(type, listener, options) {
                if (type === 'icecandidate') {
                    const sanitizedListener = function(event) {
                        if (event && event.candidate) {
                            // Suppress host / srflx candidate leaks
                            return;
                        }
                        listener.apply(this, arguments);
                    };
                    return originalAddEventListener(type, sanitizedListener, options);
                }
                return originalAddEventListener(type, listener, options);
            };
            return pc;
        };
        window.RTCPeerConnection.prototype = OriginalRTCPeerConnection.prototype;
    }

    if (window.webkitRTCPeerConnection) {
        window.webkitRTCPeerConnection = window.RTCPeerConnection;
    }
})();
"""

# Recommended Chromium launch args to disable WebRTC IP leakage
WEBRTC_CHROMIUM_ARGS = [
    "--disable-webrtc",
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    "--enforce-webrtc-ip-permission-check",
]


async def enable_webrtc_shield(page_or_context):
    """Injects WebRTC shield into Playwright / Patchright page or context."""
    if hasattr(page_or_context, "add_init_script"):
        await page_or_context.add_init_script(WEBRTC_SHIELD_JS)
    else:
        await page_or_context.evaluate(WEBRTC_SHIELD_JS)


def enable_webrtc_shield_selenium(driver):
    """Injects WebRTC shield into Selenium / SeleniumBase driver."""
    try:
        driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": WEBRTC_SHIELD_JS})
    except Exception:
        driver.execute_script(WEBRTC_SHIELD_JS)
