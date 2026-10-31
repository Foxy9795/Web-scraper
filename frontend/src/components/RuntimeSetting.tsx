"use client";

import { useCallback, useEffect, useState } from "react";
import { API_BASE, getAuthHeaders } from "@/lib/api";

type Runtime = { stop_when_closed: boolean; open_mode: "app" | "tab"; store_all_data: boolean; launcher_managed: boolean; grace_seconds: number; open_tabs: number };

/** Reads and saves the launcher / developer choices kept by the local server (`/app/runtime`). */
function useRuntime() {
  const [state, setState] = useState<Runtime | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let alive = true;
    fetch(`${API_BASE}/app/runtime`, { headers: getAuthHeaders(), cache: "no-store" })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((s: Runtime) => alive && setState(s))
      .catch(() => alive && setFailed(true));
    return () => {
      alive = false;
    };
  }, []);

  const change = useCallback(
    async (patch: Partial<Pick<Runtime, "stop_when_closed" | "open_mode" | "store_all_data">>) => {
      if (!state) return;
      const before = state;
      setState({ ...state, ...patch });
      try {
        const r = await fetch(`${API_BASE}/app/runtime`, { method: "PUT", headers: { "Content-Type": "application/json", ...getAuthHeaders() }, body: JSON.stringify(patch) });
        if (!r.ok) throw new Error(String(r.status));
        setState((await r.json()) as Runtime);
        setFailed(false);
      } catch {
        setState(before);
        setFailed(true);
      }
    },
    [state],
  );

  return { state, failed, change };
}

/** Settings -> Run in the background: what happens when the website is closed, and how PriceHound opens. */
export function RuntimeSetting() {
  const { state, failed, change } = useRuntime();
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-base font-bold text-white tracking-tight">Run in the background</h2>
        <p className="text-sm text-[#9a9aa6] mt-1">PriceHound&apos;s server and dashboard run without a window. Choose how it opens and what happens when you close it.</p>
      </div>
      {failed && <p className="text-sm text-amber-300">Could not read or save this setting. Is the server running?</p>}
      {state && (
        <>
          <fieldset className="rounded-2xl border border-white/10 p-4 space-y-3">
            <legend className="px-1 text-sm font-semibold text-white">Open PriceHound as</legend>
            {(
              [
                ["app", "An app window", "Its own window with no address bar or tabs. Uses your default browser when it can, otherwise Edge or Chrome."],
                ["tab", "A browser tab", "A normal tab in your default browser."],
              ] as const
            ).map(([value, label, text]) => (
              <label key={value} className="flex items-start gap-3 cursor-pointer">
                <input type="radio" name="open-mode" className="mt-1 h-5 w-5" checked={state.open_mode === value} onChange={() => void change({ open_mode: value })} />
                <span>
                  <span className="block text-sm font-semibold text-white">{label}</span>
                  <span className="block text-sm text-[#9a9aa6]">{text}</span>
                </span>
              </label>
            ))}
            <p className="text-sm text-[#9a9aa6]">Takes effect the next time you open PriceHound from its shortcut. Price verification runs in the same browser, so the PriceHound extension must be installed there.</p>
          </fieldset>
          <label className="flex items-start gap-3 rounded-2xl border border-white/10 p-4 cursor-pointer">
            <input type="checkbox" className="mt-1 h-5 w-5" checked={state.stop_when_closed} onChange={(e) => void change({ stop_when_closed: e.target.checked })} />
            <span>
              <span className="block text-sm font-semibold text-white">Stop PriceHound when I close the website</span>
              <span className="block text-sm text-[#9a9aa6] mt-1">
                About {state.grace_seconds} seconds after the last PriceHound window or tab closes, the server and the dashboard end. Open PriceHound from its shortcut to start them again. Turn this
                off to keep checking prices and sending alerts while the browser is closed.
              </span>
              {!state.launcher_managed && (
                <span className="block text-sm text-[#9a9aa6] mt-2">This copy was not started from the PriceHound shortcut, so it never stops by itself; the choice applies to copies started from the shortcut.</span>
              )}
            </span>
          </label>
        </>
      )}
    </div>
  );
}

/** Settings -> Developer: keep everything the scraper reads. Off by default. */
export function StoreAllDataSetting() {
  const { state, failed, change } = useRuntime();
  return (
    <div className="space-y-3">
      {failed && <p className="text-sm text-amber-300">Could not read or save this setting. Is the server running?</p>}
      {state && (
        <label className="flex items-start gap-3 rounded-2xl border border-white/10 p-4 cursor-pointer">
          <input type="checkbox" className="mt-1 h-5 w-5" checked={state.store_all_data} onChange={(e) => void change({ store_all_data: e.target.checked })} />
          <span>
            <span className="block text-sm font-semibold text-white">Store all scraped data</span>
            <span className="block text-sm text-[#9a9aa6] mt-1">
              Keep everything: every reading the scraper saves, every page your browser extension sends, every store search page (whole, for every search) and every product the new-arrivals
              sweep reads, in <code>all_scraped</code> inside the data folder (one dated folder per month). Off by default. Nothing is deleted automatically, so this grows without limit: expect tens of megabytes a day while many stores are checked.
            </span>
          </span>
        </label>
      )}
    </div>
  );
}
