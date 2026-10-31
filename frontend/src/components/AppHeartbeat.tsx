"use client";

import { useEffect } from "react";
import { API_BASE, getAuthHeaders } from "@/lib/api";

/** Tells the local server this tab is open (every 10 s) and when it closes, so the server can stop itself when the last tab is gone (Settings -> Run in the background). */
export function AppHeartbeat() {
  useEffect(() => {
    const id = Math.random().toString(36).slice(2, 12);
    const url = `${API_BASE}/app/heartbeat`;
    const send = (closing: boolean) => {
      const body = JSON.stringify({ tab: id, closing });
      if (closing && navigator.sendBeacon) {
        navigator.sendBeacon(url, new Blob([body], { type: "application/json" }));
        return;
      }
      void fetch(url, { method: "POST", headers: { "Content-Type": "application/json", ...getAuthHeaders() }, body, keepalive: true, cache: "no-store" }).catch(() => {
        /* the server is busy or restarting: the next beat tries again */
      });
    };
    send(false);
    const timer = window.setInterval(() => send(false), 10000);
    const onHide = () => send(true);
    window.addEventListener("pagehide", onHide);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("pagehide", onHide);
    };
  }, []);
  return null;
}
