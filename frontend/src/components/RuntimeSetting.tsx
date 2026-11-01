"use client";

import { useCallback, useEffect, useState } from "react";
import { API_BASE, downloadWithAuth, getAuthHeaders } from "@/lib/api";
import { askConfirm } from "@/components/ConfirmHost";
import { showAppleToast } from "@/components/AppleToast";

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

/** Settings -> Developer: download or erase everything personal that belongs to this account. */
export function PersonalDataSetting() {
  const [busy, setBusy] = useState(false);

  const download = async () => {
    setBusy(true);
    try {
      await downloadWithAuth("/personal-data/export", "pricehound-personal-data.json");
    } catch (err) {
      showAppleToast({ type: "error", message: err instanceof Error ? err.message : "Could not download your data" });
    } finally {
      setBusy(false);
    }
  };

  const erase = async () => {
    const ok = await askConfirm(
      "Erase your addresses, alerts, purchases, notes, groups, digests and saved sessions, and clear your webhook, Telegram and API key? Tracked products and prices stay. This cannot be undone.",
      { confirmLabel: "Erase my data", danger: true },
    );
    if (!ok) return;
    setBusy(true);
    try {
      const r = await fetch(`${API_BASE}/personal-data/erase`, { method: "POST", headers: { "Content-Type": "application/json", ...getAuthHeaders() }, body: JSON.stringify({ confirm: "ERASE" }) });
      if (!r.ok) throw new Error(String(r.status));
      showAppleToast({ type: "success", message: "Your personal data was erased" });
    } catch {
      showAppleToast({ type: "error", message: "Could not erase your data" });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-2xl border border-white/10 p-4 space-y-3">
      <div>
        <span className="block text-sm font-semibold text-white">Your data</span>
        <span className="block text-sm text-[#9a9aa6] mt-1">
          Download everything personal that belongs to this account as a file (no passwords or keys), or erase it. Tracked products, store listings and price history are public store data and
          are not part of either.
        </span>
      </div>
      <div className="flex flex-wrap gap-3">
        <button type="button" disabled={busy} onClick={() => void download()} className="min-h-[44px] px-4 rounded-xl border border-white/15 text-sm font-semibold text-white hover:bg-white/5 disabled:opacity-60">
          Download my data
        </button>
        <button type="button" disabled={busy} onClick={() => void erase()} className="min-h-[44px] px-4 rounded-xl border border-red-400/40 text-sm font-semibold text-red-300 hover:bg-red-500/10 disabled:opacity-60">
          Erase my personal data
        </button>
      </div>
    </div>
  );
}


type ReadPairs = { pairs: number; agree: number; agree_pct: number | null; ci95_pct: [number, number]; stores: Record<string, { pairs: number; agree: number; agree_pct: number | null; too_few: boolean }>; note: string };

/** How often the server's reading of a page matched the owner's own browser reading of the same listing (filled in by normal use of the extension; nothing is asked of any store). */
export function ReadAgreementSetting() {
  const [data, setData] = useState<ReadPairs | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let live = true;
    fetch(`${API_BASE}/extension/read-pairs`, { headers: getAuthHeaders() })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((d) => { if (live) setData(d); })
      .catch(() => { if (live) setFailed(true); });
    return () => { live = false; };
  }, []);

  const worst = data ? Object.entries(data.stores).filter(([, v]) => !v.too_few && (v.agree_pct ?? 100) < 100).slice(0, 5) : [];

  return (
    <div className="rounded-2xl border border-white/10 p-4 space-y-2">
      <span className="block text-sm font-semibold text-white">Server reading versus your browser</span>
      <span className="block text-sm text-[#9a9aa6]">
        Each time the extension reads a page the server read within the last 48 hours, the two prices are compared. This is the running record of how often they matched.
      </span>
      {failed ? (
        <span className="block text-sm text-[#9a9aa6]">The record could not be loaded.</span>
      ) : !data ? (
        <span className="block text-sm text-[#9a9aa6]">Loading ...</span>
      ) : data.pairs === 0 ? (
        <span className="block text-sm text-[#9a9aa6]">No pairs yet. They appear as the extension reads pages you track.</span>
      ) : (
        <div className="text-sm text-white">
          <span className="font-mono">{data.agree} of {data.pairs} matched ({data.agree_pct}%, 95% range {data.ci95_pct[0]} to {data.ci95_pct[1]}%)</span>
          {worst.length > 0 && (
            <ul className="mt-2 space-y-1 text-[#9a9aa6]">
              {worst.map(([d, v]) => <li key={d}><span className="text-white">{d}</span>: {v.agree} of {v.pairs} matched</li>)}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
