"use client";

import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AlertTriangle, CheckCircle2, Search, ShoppingBag, Sparkles, Store, X } from "lucide-react";
import type { JobEvent, ScrapeJob } from "@/lib/api";

interface JobProgressProps {
  kind: "rescrape" | "discover";
  job: ScrapeJob | null;
  events: JobEvent[];
  running: boolean;
  finishedWhileAway: boolean;
  error: string | null;
  accentText: string;
  accentBorder: string;
  onCancel: () => void;
  onDismiss: () => void;
}

const str = (v: unknown) => (typeof v === "string" ? v : "");
const num = (v: unknown) => (typeof v === "number" ? v : null);
const money = (price: number | null, currency: string) =>
  price === null ? "" : `${currency || ""} ${price.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`.trim();

/** Short, true remarks about price tracking, shown one at a time while a long search runs, so waiting is not staring at a bar. */
const TIPS = [
  "The same product often costs different amounts in different countries, even before shipping.",
  "Stores change prices when they like; every reading you see here has its own time.",
  "A used copy can look like a bargain: PriceHound labels used and refurbished offers so they never pose as the price.",
  "A struck-through price is only the store's own claim. A real price drop is one PriceHound saw happen.",
  "An item that is out of stock keeps the price the store lists, clearly marked, and is never counted as the best price.",
  "Prices are read on each store's own page, in the store's own currency, then converted with live exchange rates.",
];

function useElapsed(startedAt: string | undefined, running: boolean, finishedAt: string | null | undefined): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(t);
  }, [running]);
  if (!startedAt) return 0;
  const end = !running && finishedAt ? Date.parse(finishedAt) : now;
  return Math.max(0, Math.round((end - Date.parse(startedAt)) / 1000));
}

const clock = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

/** A thin conic ring that turns: calmer than the stock spinner and the same size everywhere. */
function Spin({ className = "" }: { className?: string }) {
  return <span aria-hidden="true" className={`ph-spin inline-block shrink-0 ${className}`} />;
}

/**
 * Holds the card's height as an explicit pixel value measured before the first paint (so it never snaps from "auto"), and eases between sizes.
 * The ease is off while a job is running (the content is fixed-size then, and per-event animation would only make the page shake), except for
 * the opening from zero, so the card slides in instead of shoving the table below it.
 */
function SmoothHeight({ children, animate, className = "" }: { children: React.ReactNode; animate: boolean; className?: string }) {
  const inner = useRef<HTMLDivElement>(null);
  const [height, setHeight] = useState<number | null>(null);
  const [ready, setReady] = useState(false);
  const prev = useRef(0);
  useLayoutEffect(() => {
    const el = inner.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    setHeight(el.offsetHeight);
    const raf = requestAnimationFrame(() => setReady(true));
    const ro = new ResizeObserver(() => setHeight(el.offsetHeight));
    ro.observe(el);
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
    };
  }, []);
  const opening = prev.current === 0;
  useEffect(() => {
    prev.current = height ?? 1;
  }, [height]);
  return (
    <div className={className} style={{ height: height ?? "auto", overflow: "hidden", transition: ready && (animate || opening) ? "height 260ms ease" : "none" }}>
      <div ref={inner} style={{ display: "flow-root" }}>{children}</div>
    </div>
  );
}

function Ring({ percent, done }: { percent: number; done: boolean }) {
  const r = 34;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative w-[84px] h-[84px] shrink-0" role="progressbar" aria-valuenow={Math.round(percent)} aria-valuemin={0} aria-valuemax={100} aria-label="Progress">
      <svg viewBox="0 0 84 84" className="w-full h-full -rotate-90">
        <circle cx="42" cy="42" r={r} fill="none" stroke="currentColor" strokeOpacity="0.12" strokeWidth="7" />
        <motion.circle
          cx="42" cy="42" r={r} fill="none" strokeWidth="7" strokeLinecap="round" stroke={done ? "#10b981" : "#22c55e"}
          strokeDasharray={c} initial={false} animate={{ strokeDashoffset: c * (1 - Math.min(100, percent) / 100) }} transition={{ type: "spring", stiffness: 70, damping: 18 }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center leading-none">
        <span className="text-xl font-black tabular-nums">{Math.round(percent)}</span>
        <span className="text-[10px] font-semibold opacity-70 mt-0.5">percent</span>
      </div>
    </div>
  );
}

/** Live view of a background job: a percentage ring, counters, the stores being read right now, matches as they arrive, and an honest summary at the end. */
export function JobProgress({ kind, job, events, running, finishedWhileAway, error, accentText, accentBorder, onCancel, onDismiss }: JobProgressProps) {
  const elapsed = useElapsed(job?.started_at, running, job?.finished_at);
  const [tip, setTip] = useState(0);

  // A finished re-read closes itself: it is a confirmation, not a report to keep. One that had problems stays a little longer so the link can be used.
  const autoClose = !running && job?.status === "done" && (kind === "rescrape" || finishedWhileAway);
  const hadProblems = events.some((e) => e.type === "store_done" && str(e.error));
  useEffect(() => {
    if (!autoClose) return;
    const t = setTimeout(onDismiss, kind === "discover" ? 30000 : hadProblems ? 20000 : 6000);
    return () => clearTimeout(t);
  }, [autoClose, hadProblems, kind, onDismiss]);
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => setTip((n) => (n + 1) % TIPS.length), 5000);
    return () => clearInterval(t);
  }, [running]);

  const derived = useMemo(() => {
    const searching = events.filter((e) => e.type === "searching").map((e) => str(e.source));
    const searched = new Set(events.filter((e) => e.type === "search_done").map((e) => str(e.source)));
    const stillSearching = searching.filter((s) => !searched.has(s));
    const found = events.filter((e) => e.type === "store_found");
    const rejected = new Map(events.filter((e) => e.type === "candidate_rejected").map((e) => [str(e.domain), str(e.reason)]));
    const candidateByDomain = new Map<string, JobEvent>();
    events.filter((e) => e.type === "candidate" && !found.some((f) => str(f.domain) === str(e.domain))).forEach((e) => candidateByDomain.set(str(e.domain), e));
    const candidates = Array.from(candidateByDomain.values());
    const marketPhase = events.some((e) => e.type === "market_views");
    const verifying = events.filter((e) => e.type === "verifying").pop();
    const total = num(events.find((e) => e.type === "start")?.total);
    const storesDone = events.filter((e) => e.type === "store_done");
    const scope = events.filter((e) => e.type === "scope").pop();
    const progress = events.filter((e) => e.type === "stores_progress");
    const lastProgress = progress[progress.length - 1];
    const recentStores = progress.slice(-6).reverse();
    return { searching, searched, stillSearching, found, rejected, candidates, verifying, total, storesDone, scope, lastProgress, recentStores, marketPhase };
  }, [events]);

  const hasContent = !!(job || error);
  const { searching, searched, stillSearching, found, rejected, candidates, verifying, total, storesDone, scope, lastProgress, recentStores, marketPhase } = derived;
  const status = job?.status;
  const added = found.filter((e) => e.is_update !== true);
  const updated = found.filter((e) => e.is_update === true);
  const telemetry = (job?.result?.telemetry ?? null) as Record<string, unknown> | null;

  // Percent. Discovery has three honest phases: the dedicated searches (a few seconds), the sweep over every registered store (the bulk), and opening the
  // product pages of the matches (the tail). Each phase fills its own share, so the ring moves steadily instead of sitting low and then jumping at the end.
  const sweepFrac = lastProgress ? Math.min(1, (num(lastProgress.done) ?? 0) / Math.max(1, num(lastProgress.total) ?? 1)) : 0;
  const namedFrac = searching.length ? searched.size / searching.length : 0;
  let rawPercent = 0;
  if (kind === "rescrape") rawPercent = total ? (storesDone.length / total) * 100 : 0;
  else {
    rawPercent = 3 + namedFrac * 7 + sweepFrac * 75;
    if (verifying) {
      // opening the matches' product pages: the tail fills slowly from where the sweep ended, by the time since that began (events carry their own timestamps)
      const sinceVerify = job?.started_at ? Math.max(0, elapsed - (Date.parse(str(verifying.at)) - Date.parse(job.started_at)) / 1000) : 0;
      rawPercent = Math.max(rawPercent, 85) + Math.min(12, sinceVerify * 0.3);
    }
  }
  if (running) rawPercent = Math.min(rawPercent, 99);
  const percent = !running && status === "done" ? 100 : rawPercent;

  const storesAsked = kind === "discover" ? (num(lastProgress?.done) ?? 0) : storesDone.length;
  const storesOf = kind === "discover" ? (num(lastProgress?.total) ?? num(scope?.searchable) ?? 0) : (total ?? 0);

  let headline: string;
  if (running && kind === "rescrape") headline = total ? `Re-reading ${total} store${total === 1 ? "" : "s"}: ${storesDone.length} done` : "Starting the re-read...";
  else if (running) headline = found.length ? `Searching every store: ${found.length} match${found.length === 1 ? "" : "es"} so far` : "Searching every store with a search box...";
  else if (status === "cancelled") headline = "Stopped. What was found is kept.";
  else if (status === "failed") headline = job?.error || "The job failed.";
  else if (kind === "rescrape") headline = `Done: ${storesDone.filter((e) => !str(e.error)).length} of ${storesDone.length} stores read.`;
  else headline = found.length ? (added.length ? `Done: ${added.length} new store${added.length === 1 ? "" : "s"} added${updated.length ? `, ${updated.length} already tracked store${updated.length === 1 ? "" : "s"} refreshed` : ""}.` : `Done: nothing new. ${updated.length} already tracked store${updated.length === 1 ? "" : "s"} refreshed.`) : rejected.size > 0 ? `Done: nothing added. ${rejected.size} store${rejected.size === 1 ? "" : "s"} looked at, each with its reason below.` : "Done: no other store with this exact product was found.";

  return (
    <SmoothHeight animate={!running}>
      {hasContent ? (
      <div className={`apple-glass rounded-2xl mb-4 border ${accentBorder}`}>
      <div className="p-4 sm:p-5">
      <div className="flex items-start gap-4">
        <div className={accentText}>
          {running || status === "done" ? <Ring percent={percent} done={!running} /> : status === "failed" ? <AlertTriangle className="w-8 h-8 text-amber-400" /> : <CheckCircle2 className="w-8 h-8 text-emerald-400" />}
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-start justify-between gap-3">
            <p role="status" aria-live="polite" className={`text-sm sm:text-base font-semibold ${accentText}`}>{headline}</p>
            {running ? (
              <button type="button" onClick={onCancel} className="text-xs px-3.5 py-2 rounded-full border border-white/15 text-zinc-300 hover:text-white shrink-0">Stop</button>
            ) : (
              <button type="button" aria-label="Close this progress message" onClick={onDismiss} className="p-2.5 -m-1 rounded-full text-zinc-500 hover:text-white shrink-0"><X className="w-4 h-4" /></button>
            )}
          </div>
          {finishedWhileAway && !running && <p className="text-[11px] text-zinc-400 mt-0.5">This finished while you were away.</p>}

          {/* counters */}
          <div className="mt-3 grid grid-cols-3 gap-2 text-center">
            <div className="rounded-xl bg-white/[0.05] border border-white/10 py-2">
              <div className="text-lg font-black tabular-nums text-white">{storesAsked.toLocaleString()}{storesOf ? <span className="text-xs font-semibold text-zinc-400"> / {storesOf.toLocaleString()}</span> : null}</div>
              <div className="text-[10px] uppercase tracking-wider text-zinc-400">{kind === "discover" ? "stores searched" : "stores read"}</div>
            </div>
            <div className="rounded-xl bg-white/[0.05] border border-white/10 py-2">
              <div className="text-lg font-black tabular-nums text-white">{kind === "discover" ? candidates.filter((e) => !rejected.has(str(e.domain))).length + found.length : storesDone.filter((e) => !str(e.error)).length}</div>
              <div className="text-[10px] uppercase tracking-wider text-zinc-400">{kind === "discover" ? "possible matches" : "prices updated"}</div>
            </div>
            <div className="rounded-xl bg-white/[0.05] border border-white/10 py-2">
              <div className="text-lg font-black tabular-nums text-white">{clock(elapsed)}</div>
              <div className="text-[10px] uppercase tracking-wider text-zinc-400">elapsed</div>
            </div>
          </div>
          {kind === "discover" && scope && num(scope.without_search) ? (
            <p className="mt-2 text-[11px] text-zinc-500">{num(scope.registered) !== null ? `${num(scope.registered)!.toLocaleString()} stores are registered; ` : "Some registered stores: "}{num(scope.without_search)} have no search that can be read automatically (they are still checked through the search page and the product page when a link is known).</p>
          ) : null}

          {/* the stores read just now */}
          {running && kind === "discover" && (
            <ul className="mt-3 space-y-1 min-h-[8.5rem]" aria-label="Stores just read">
              <AnimatePresence initial={false}>
                {recentStores.map((e, i) => (
                  <motion.li key={`${str(e.domain)}-${e.seq}`} layout initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1 - i * 0.14, x: 0 }} exit={{ opacity: 0 }} className="flex items-center gap-2 text-xs text-zinc-300">
                    <Store className="w-3.5 h-3.5 text-zinc-500" />
                    <span className="font-mono truncate">{str(e.domain)}</span>
                    {(num(e.hits) ?? 0) > 0 ? <span className="text-emerald-500 font-semibold">{num(e.hits)} hit{num(e.hits) === 1 ? "" : "s"}</span> : <span className="text-zinc-500">read</span>}
                  </motion.li>
                ))}
              </AnimatePresence>
            </ul>
          )}

          <ul className={`mt-3 space-y-1.5 ${kind === "discover" ? `overflow-y-auto pr-1 overscroll-contain ${running ? "h-56" : "max-h-64"}` : ""}`} style={{ scrollbarWidth: "thin" }}>
            <AnimatePresence initial={false}>
              {kind === "discover" && running && stillSearching.slice(0, 3).map((s) => (
                <motion.li key={`s-${s}`} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="flex items-center gap-2 text-xs text-zinc-400">
                  <Search className="w-3.5 h-3.5 animate-pulse" /> Searching {s}...
                </motion.li>
              ))}
              {kind === "discover" && verifying && running && (
                <motion.li key="verifying" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="flex items-center gap-2 text-xs text-zinc-400">
                  <Spin className="w-3.5 h-3.5" /> Opening {num(verifying.count)} product page{num(verifying.count) === 1 ? "" : "s"} to check price and model...
                </motion.li>
              )}
              {kind === "discover" && candidates.map((e) => {
                const why = rejected.get(str(e.domain));
                return (
                  <motion.li key={`c-${e.seq}`} layout="position" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.25 }} className="flex items-start gap-2 text-xs text-zinc-400">
                    {why ? <X className="w-3.5 h-3.5 mt-0.5 shrink-0 text-zinc-500" /> : running ? <Spin className="w-3.5 h-3.5 mt-0.5" /> : <ShoppingBag className="w-3.5 h-3.5 mt-0.5 shrink-0" />}
                    <span>
                      {str(e.store)} {money(num(e.price), str(e.currency))}
                      {why ? <span className="text-zinc-500"> · not added: {why}</span> : running ? <span className="text-zinc-500"> · opening its page to check</span> : <span className="text-zinc-500"> · the search ended before its page could be checked</span>}
                    </span>
                  </motion.li>
                );
              })}
              {found.map((e) => (
                <motion.li key={`f-${e.seq}`} layout="position" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.25 }} className="flex items-center gap-2 text-xs font-semibold text-emerald-500">
                  <CheckCircle2 className="w-3.5 h-3.5" /> {e.is_update === true ? "Refreshed" : "Added"} {str(e.store_name)} {money(num(e.price), str(e.currency))}{e.verified_on_product_page === false ? " (price from search results; its page could not be read)" : ""}
                </motion.li>
              ))}
              {kind === "rescrape" && storesDone.map((e) => (
                <motion.li key={`d-${e.seq}`} layout="position" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.25 }} className={`flex items-center gap-2 text-xs ${str(e.error) ? "text-amber-500" : "text-emerald-500"}`}>
                  {str(e.error) ? <AlertTriangle className="w-3.5 h-3.5" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
                  <span>
                    {str(e.store)}: {str(e.error) ? str(e.error) : e.in_stock === false ? "not available right now" : money(num(e.price), str(e.currency))}
                    {str(e.error) && str(e.url) ? <> <a href={str(e.url)} target="_blank" rel="noopener noreferrer" className="underline">Open its page</a></> : null}
                  </span>
                </motion.li>
              ))}
              {kind === "rescrape" && running && marketPhase && (
                <li key="market" className="flex items-center gap-2 text-xs text-zinc-300">
                  <Spin className="w-3.5 h-3.5" /> Reading what the international stores show for your country...
                </li>
              )}
              {kind === "rescrape" && running && total
                ? Array.from({ length: Math.min(4, Math.max(0, total - storesDone.length)) }).map((_, i) => (
                    <li key={`sk-${i}`} className="flex items-center gap-2" aria-hidden="true">
                      <span className="w-3.5 h-3.5 rounded-full bg-white/10 animate-pulse" />
                      <span className="h-2.5 rounded bg-white/10 animate-pulse" style={{ width: `${46 - i * 7}%`, animationDelay: `${i * 120}ms` }} />
                    </li>
                  ))
                : null}
            </AnimatePresence>
          </ul>

          {running && (
            <AnimatePresence mode="wait">
              <motion.p key={tip} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="mt-3 flex items-start gap-1.5 text-[11px] text-zinc-500 min-h-[2.25rem]">
                <Sparkles className="w-3 h-3 mt-0.5 shrink-0 text-amber-500" />{TIPS[tip]}
              </motion.p>
            </AnimatePresence>
          )}

          {!running && kind === "discover" && telemetry && (
            <p className="text-[11px] text-zinc-500 mt-3">
              {num(telemetry.sources_searched) ?? 0} search sources ran, {num(telemetry.sources_with_results) ?? 0} returned products, in {Math.round(num(telemetry.scan_duration_seconds) ?? elapsed)}s.
            </p>
          )}
          {error && <p className="text-xs text-amber-500 mt-2">{error}</p>}
        </div>
      </div>
      </div>
      </div>
      ) : null}
    </SmoothHeight>
  );
}
