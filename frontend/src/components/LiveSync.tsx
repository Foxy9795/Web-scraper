"use client";

import { useEffect } from "react";
import { API_BASE, getAuthHeaders } from "@/lib/api";
import { announceChange } from "@/lib/liveSync";

/** Raises the shared "something changed" signal after every successful change (POST / PATCH / PUT / DELETE) sent to PriceHound's own server. */
export function LiveSync() {
  useEffect(() => {
    const original = window.fetch.bind(window);
    window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
      const res = await original(input, init);
      try {
        const method = (init?.method || (input instanceof Request ? input.method : "GET")).toUpperCase();
        const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
        if (method !== "GET" && method !== "HEAD" && res.ok && url.startsWith(API_BASE) && !/\/(images|search\/live|extension\/ingest)/.test(url)) announceChange("write");
      } catch {
        /* never let the signal break a request */
      }
      return res;
    };
    // Changes made by someone else (the browser extension, the scheduler, another tab's re-read): the server's change counter is asked every 8 s while the tab is
    // visible, and the shared signal is raised when it moved, so every open page re-reads what was saved.
    let last: number | null = null;
    const poll = async () => {
      if (document.visibilityState !== "visible") return;
      try {
        const res = await original(`${API_BASE}/changes`, { headers: getAuthHeaders(), cache: "no-store" });
        if (!res.ok) return;
        const body = (await res.json()) as { version?: number };
        if (typeof body.version !== "number") return;
        if (last !== null && body.version !== last) announceChange("server");
        last = body.version;
      } catch {
        /* the server is busy or restarting: the next poll tries again */
      }
    };
    void poll();
    const timer = window.setInterval(() => void poll(), 8000);
    return () => {
      window.clearInterval(timer);
      window.fetch = original;
    };
  }, []);
  return null;
}
