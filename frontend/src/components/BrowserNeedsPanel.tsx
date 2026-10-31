"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import { ExternalLink, RefreshCw, ShieldAlert } from "lucide-react";
import type { BrowserNeed } from "@/hooks/useBrowserNeeds";
import { markerHref, requestOwnerRead, requestExtensionStatus, requestExtensionRun, pingExtension, versionOlder, MIN_EXTENSION_VERSION, type ExtensionStatus } from "@/lib/ownerBrowser";
import { cleanStoreUrl } from "@/lib/urlUtils";
import { RollingNumber, ThinkingGlyph, ThinkingLine } from "@/components/Thinking";

const REASON: Record<string, string> = {
  server_failed: "The server could not read this page",
  unverified: "Only a store search result showed this price",
  stock_unconfirmed: "The server saw it out of stock; your own address may see it in stock (unverified)",
};

/**
 * The "N to verify" button and its list. Each row is a tracked price that still needs the store's own product page read in the person's browser;
 * "Read in my browser" opens that page and asks the PriceHound extension to read it, and the list refreshes by itself afterwards.
 */
export function BrowserNeedsPanel({ rows, onChanged }: { rows: BrowserNeed[]; onChanged: () => void }) {
  const [open, setOpen] = useState(false);
  const [status, setStatus] = useState<ExtensionStatus | null | undefined>(undefined); // undefined = asking, null = the extension did not answer
  const [ext, setExt] = useState<{ version: string | null } | null | undefined>(undefined);     // undefined = asking, null = no extension answered at all
  const [asked, setAsked] = useState<Record<number, boolean>>({});
  const [runState, setRunState] = useState<"idle" | "asking" | "started" | "failed">("idle");
  const box = useRef<HTMLDivElement>(null);
  const startedAt = useRef(0);
  const [startTotal, setStartTotal] = useState(0);      // how many were open when "Verify all now" was pressed: the bar fills as the list shrinks
  const changedRef = useRef(onChanged);      // the parent passes a new function every render: keep the timer steady
  useEffect(() => {
    changedRef.current = onChanged;
  });

  useEffect(() => {
    if (!open) return;
    let live = true;
    void pingExtension().then((v) => live && setExt(v));
    void requestExtensionStatus().then((v) => live && setStatus(v));
    const away = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => {
      live = false;
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  // while the panel is open, or a run was started, the list is re-read every few seconds so the count falls as each page is verified
  useEffect(() => {
    if (!open && runState !== "started") return;
    const t = window.setInterval(() => {
      changedRef.current();
      if (rows.length === 0) setRunState((s) => (s === "started" ? "idle" : s));      // everything verified: the run is over
      void requestExtensionStatus().then((v) => {
        setStatus(v);
        // a finished run newer than the press ends the "Verifying" state, so the button works again
        if (v?.lastRun?.finishedAt && Date.parse(v.lastRun.finishedAt) > startedAt.current) setRunState("idle");
      });
    }, 8000);
    return () => window.clearInterval(t);
  }, [open, runState, rows.length]);

  const verifyAll = async () => {
    setRunState("asking");
    startedAt.current = Date.now();
    setStartTotal(rows.length);
    const ok = await requestExtensionRun();
    setRunState(ok ? (rows.length === 0 ? "idle" : "started") : "failed");      // nothing to verify: no run to wait for
    if (ok) window.setTimeout(onChanged, 60_000);      // the list refreshes by itself a minute later
  };

  // Automatic: with the dashboard open and prices waiting to be verified, the extension is asked to verify them without a click (at most once every 2 hours per
  // browser, and only when the extension answers), so "Verify all now" is no longer something the person has to remember.
  const hasRows = rows.length > 0;
  useEffect(() => {
    if (!hasRows || runState !== "idle") return;
    let last = 0;
    try { last = Number(window.localStorage.getItem("ph_auto_verify_at") || 0); } catch { /* storage unavailable: no throttle */ }
    if (Date.now() - last < 2 * 60 * 60 * 1000) return;
    let live = true;
    void pingExtension().then((v) => {
      if (!live || !v) return;
      try { window.localStorage.setItem("ph_auto_verify_at", String(Date.now())); } catch { /* ignore */ }
      void verifyAll();
    });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hasRows]);

  const readNow = (n: BrowserNeed) => {
    const clean = cleanStoreUrl(n.url);
    if (!clean) return;
    window.open(markerHref(clean, n.listing_id), "_blank", "noopener,noreferrer");
    void requestOwnerRead(n.listing_id).then((ack) => setAsked((a) => ({ ...a, [n.listing_id]: ack })));
    window.setTimeout(onChanged, 45_000);
  };

  return (
    <div ref={box} className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-label={`${rows.length} unverified prices: open the list`}
        className="inline-flex min-h-9 items-center gap-1.5 rounded-full border border-amber-500/40 bg-amber-500/10 px-3 text-xs font-semibold text-amber-500 transition-transform active:scale-95"
      >
        <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
        <RollingNumber value={rows.length} />
        <span className="hidden md:inline">unverified</span>
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            role="dialog"
            aria-label="Prices waiting to be verified"
            initial={{ opacity: 0, y: -8, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{
              opacity: 0,
              y: -6,
              scale: 0.97,
              transition: { duration: 0.18, ease: [0.32, 0.72, 0, 1] },
            }}
            transition={{ type: "spring", stiffness: 420, damping: 28, mass: 0.9 }}
            style={{ transformOrigin: "top right", willChange: "transform, opacity" }}
            className="fixed inset-x-2 top-14 z-50 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-3 shadow-xl sm:absolute sm:inset-x-auto sm:right-0 sm:top-11 sm:w-[420px]"
          >
            <div className="flex items-start justify-between gap-2 px-1 pb-2">
              <div>
                <p className="text-sm font-semibold text-white">Prices to verify</p>
                <p className="text-xs text-zinc-400">
                  These prices come from a store&apos;s search results, or the server could not read the store&apos;s own product page. They are not counted as confirmed until the page is read, which your browser extension does.
                </p>
                <p className="mt-1.5 text-xs text-zinc-300">
                  {ext === undefined && status === undefined
                    ? "Asking the extension..."
                    : ext === null && status === null
                      ? "No extension answered on this page. Check that PriceHound's extension is enabled in your browser's extensions page, then reload this page."
                      : (ext && versionOlder(ext.version, MIN_EXTENSION_VERSION)) || (ext && status === null)
                        ? `Your extension is ${ext?.version ? `version ${ext.version}` : "an older version"}; this dashboard needs ${MIN_EXTENSION_VERSION} or newer. Press Reload on the extensions page for the extension that was loaded from this project's "extension" folder (a copy loaded from somewhere else, or from an old zip, stays old).`
                        : status && status.lastRun
                          ? `Last ${status.lastRun.source === "auto" ? "automatic" : "manual"} run ${status.lastRun.finishedAt ? new Date(status.lastRun.finishedAt).toLocaleString() : "(unfinished)"}: read ${status.lastRun.rowsRead}, failed ${status.lastRun.rowsFailed}.${status.autoEveryMinutes ? ` It runs by itself every ${Math.round(status.autoEveryMinutes / 60 * 10) / 10} h${status.nextAutoRunAt ? `, next ${new Date(status.nextAutoRunAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : ""}.` : ""}`
                          : `The extension${ext?.version ? ` (version ${ext.version})` : ""} is connected and has not finished a run yet.${status?.autoEveryMinutes ? ` It runs by itself every ${Math.round(status.autoEveryMinutes / 60 * 10) / 10} h.` : ""}`}
                </p>
                {status?.lastRun && status.lastRun.failures.length > 0 && (
                  <ul className="mt-1 space-y-0.5 text-[11px] text-amber-400">
                    {Array.from(status.lastRun.failures.reduce((m, f) => m.set(`${f.host}: ${f.reason}`, (m.get(`${f.host}: ${f.reason}`) ?? 0) + 1), new Map<string, number>())).map(([text, n]) => (
                      <li key={text}>{text}{n > 1 ? ` (${n} pages)` : ""}</li>
                    ))}
                  </ul>
                )}
              </div>
              <button type="button" onClick={onChanged} aria-label="Refresh the list" className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--pill-bg)] text-zinc-300 hover:text-white">
                <RefreshCw className="h-3.5 w-3.5" />
              </button>
            </div>
            <div className="mb-2 flex items-center gap-2 px-1">
              <button type="button" onClick={() => void verifyAll()} disabled={runState === "asking" || runState === "started"} className="inline-flex min-h-9 items-center rounded-full bg-accent px-4 text-xs font-semibold text-[var(--pill-active-text)] disabled:opacity-60">
                {runState === "asking" ? <span className="inline-flex items-center gap-2"><ThinkingGlyph className="text-sm" />Asking</span> : runState === "started" ? "Verifying" : "Verify all now"}
              </button>
              {runState === "failed" && <span className="text-xs text-amber-400">The extension did not answer. If you just reloaded it, reload THIS page too (F5): a page opened before the reload cannot talk to the new copy of the extension.</span>}
              {runState === "started" && <ThinkingLine className="text-emerald-400" verbs={["Verifying in your browser", "Opening the next page", "Reading the price"]} detail={`${rows.length} left`} />}
            </div>
            <AnimatePresence initial={false}>
              {runState === "started" && startTotal > 0 && (
                <motion.div key="bar" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 14 }} exit={{ opacity: 0, height: 0 }} transition={{ type: "spring", stiffness: 380, damping: 34 }} className="mx-1 mb-2 overflow-hidden">
                  <div className="h-1.5 overflow-hidden rounded-full bg-[var(--pill-bg)]" role="progressbar" aria-label="Verified so far" aria-valuemin={0} aria-valuemax={startTotal} aria-valuenow={Math.max(0, startTotal - rows.length)}>
                    <motion.div className="h-full rounded-full bg-accent" initial={false} animate={{ width: `${Math.min(100, Math.max(4, ((startTotal - rows.length) / startTotal) * 100))}%` }} transition={{ type: "spring", stiffness: 120, damping: 22 }} />
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
            <ul className="max-h-[50vh] space-y-1.5 overflow-y-auto">
              <AnimatePresence initial={false}>
              {rows.map((n) => (
                <motion.li layout key={n.listing_id} exit={{ opacity: 0, height: 0, marginTop: 0, scale: 0.96 }} transition={{ duration: 0.28 }} className="overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--pill-bg)] p-2.5">
                  <p className="truncate text-xs font-semibold text-white">{n.product_title ?? `Listing ${n.listing_id}`}</p>
                  <p className="text-xs text-zinc-400">
                    {n.store_name ?? "Store"} · {REASON[n.reason] ?? n.reason}
                  </p>
                  <div className="mt-2 flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => readNow(n)}
                      className="inline-flex min-h-8 items-center gap-1 rounded-full bg-accent px-3 text-xs font-semibold text-[var(--pill-active-text)]"
                    >
                      Read in my browser <ExternalLink className="h-3 w-3" aria-hidden="true" />
                    </button>
                    {n.product_id ? (
                      <Link href={`/products/${n.product_id}`} onClick={() => setOpen(false)} className="text-xs font-medium text-accent underline">
                        Open product
                      </Link>
                    ) : null}
                    {asked[n.listing_id] === true && <span className="text-xs text-emerald-400">Asked the extension</span>}
                    {asked[n.listing_id] === false && <span className="text-xs text-amber-400">Extension did not answer</span>}
                  </div>
                </motion.li>
              ))}
              </AnimatePresence>
            </ul>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
