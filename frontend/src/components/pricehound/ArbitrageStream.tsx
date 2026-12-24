"use client";

import React, { useState, useEffect, useRef, useCallback } from "react";
import { motion, AnimatePresence } from "framer-motion";
import Link from "next/link";
import { ShieldCheck, Sparkles, Loader2, RefreshCw } from "lucide-react";
import Stars from "@/components/Stars";
import { StoreMark } from "./atoms";
import { FeedImage } from "./FeedImage";
import { AnimatedPrice } from "@/components/AnimatedPrice";
import { useCurrency } from "@/context/CurrencyContext";
import { InterestsPicker } from "@/components/InterestsPicker";
import { ArrivalDialog } from "@/components/ArrivalDialog";
import { showAppleToast } from "@/components/AppleToast";
import { useFocusTrap } from "@/hooks/useFocusTrap";
import { fetchNewArrivals, refreshNewArrivals, verifyNewArrivalPrice, fetchInterests, saveInterests, ArrivalCategory, ArrivalsSweepStatus, NewArrival, scrapeProductUrl, deleteProduct } from "@/lib/api";

const BASE_ITEMS = 6;
const LIKED_ITEMS = 18;
const POLL_MS = 15_000;

const publishedAgo = (iso: string, now: number) => {
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return "recently";
  const s = Math.max(0, Math.floor((now - t) / 1000));
  if (s < 3600) return `${Math.max(1, Math.floor(s / 60))}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  if (s < 86400 * 60) return `${Math.floor(s / 86400)}d ago`;
  return `${Math.floor(s / (86400 * 30))} months ago`;
};

/** The store's own price in the store's own currency, with the ISO code (never a bare "$" for AUD or INR). */
function storePrice(amount: number, currency?: string): string {
  const code = (currency || "").toUpperCase().trim();
  if (!/^[A-Z]{3}$/.test(code)) return amount.toFixed(2);
  try {
    return new Intl.NumberFormat("en-US", { style: "currency", currency: code, currencyDisplay: "code" }).format(amount).replace(/ /g, " ");
  } catch {
    return `${code} ${amount.toFixed(2)}`;
  }
}

/** The amount to show first: in the person's display currency when a real rate exists (INR for this owner), else the store's own price; plus a small note with the store's own price. */
function shownPrice(amount: number, from: string | undefined, to: string, convert: (a?: number | null, f?: string, t?: string) => number | null): { value: number; currency: string; note: string | null } {
  const fromCode = (from || "USD").toUpperCase().trim();
  if (to && fromCode !== to.toUpperCase()) {
    const converted = convert(amount, fromCode, to);
    if (converted !== null && converted > 0) return { value: converted, currency: to, note: `store price ${storePrice(amount, fromCode)}` };
  }
  return { value: amount, currency: fromCode, note: null };
}

const cleanTitle = (t: string) => t.split(" | ")[0].trim();

/** First-visit (and "Change") chooser: what kinds of products the person likes. */
function InterestsDialog({ categories, initial, onSave, onSkip, onClose }: { categories: ArrivalCategory[]; initial: string[]; onSave: (v: string[]) => Promise<void>; onSkip: () => void; onClose: () => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const [value, setValue] = useState<string[]>(initial);
  const [busy, setBusy] = useState(false);
  useFocusTrap(ref, true);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();       // closes without saving; the question is asked again next visit only if it was never answered
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <motion.div className="fixed inset-0 z-[90] flex items-end justify-center bg-black/60 p-0 sm:items-center sm:p-6" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <motion.div
        ref={ref}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label="What do you like?"
        initial={{ opacity: 0, y: 24, scale: 0.96 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        exit={{ opacity: 0, y: 16, scale: 0.97 }}
        transition={{ type: "spring", stiffness: 380, damping: 32 }}
        className="max-h-[92vh] w-full max-w-xl overflow-y-auto rounded-t-3xl border border-[var(--border)] bg-[var(--surface)] p-5 shadow-xl sm:rounded-3xl sm:p-6"
      >
        <h2 className="text-xl font-semibold text-white">What do you like?</h2>
        <p className="mt-1 mb-4 text-sm text-zinc-300">Pick as many as you want. New arrivals will show more of these first. You can change this any time in Settings.</p>
        <InterestsPicker categories={categories} value={value} onChange={setValue} disabled={busy} />
        <div className="mt-5 flex flex-wrap justify-end gap-2">
          <button type="button" onClick={onSkip} disabled={busy} className="min-h-11 rounded-xl border border-[var(--border)] px-4 text-sm font-semibold text-zinc-200 hover:border-[var(--border-hover)] disabled:opacity-60">Skip for now</button>
          <button
            type="button"
            disabled={busy || value.length === 0}
            onClick={async () => {
              setBusy(true);
              await onSave(value);
              setBusy(false);
            }}
            className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-accent px-5 text-sm font-semibold text-[var(--pill-active-text)] disabled:opacity-50"
          >
            {busy && <Loader2 className="h-4 w-4 animate-spin" />} Save my choice
          </button>
        </div>
      </motion.div>
    </motion.div>
  );
}

/**
 * New arrivals: products stores published recently that the user is not tracking yet. Every item is read from the store itself
 * (its own catalog): "published" is the store's date, the price is the store's price in the store's currency. The list refreshes by itself.
 */
export const ArbitrageStream: React.FC<{
  onOpenTrackModal?: () => void;
  className?: string;
}> = ({ className = "" }) => {
  const { currency: displayCurrency, convertPrice } = useCurrency();
  const [items, setItems] = useState<NewArrival[]>([]);
  const [now, setNow] = useState(() => Date.now());
  const [isLoading, setIsLoading] = useState(true);
  const [sweep, setSweep] = useState<ArrivalsSweepStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [categories, setCategories] = useState<ArrivalCategory[]>([]);
  const [interests, setInterests] = useState<string[] | null | undefined>(undefined);      // undefined = not read yet, null = never asked
  const [chooser, setChooser] = useState(false);
  const [detail, setDetail] = useState<NewArrival | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [changed, setChanged] = useState<Record<string, number>>({});                      // url -> when its price last changed on screen
  const [updatedAt, setUpdatedAt] = useState<number | null>(null);
  // per item address: working (tracking), done (tracked, with the product id so it can be untracked), untracking, error
  const [trackState, setTrackState] = useState<Record<string, { s: "working" | "done" | "untracking" | "error"; id?: number; msg?: string }>>({});
  const busyRef = useRef(false);
  const trackedUrls = useRef<Set<string>>(new Set());
  const priceSeen = useRef<Record<string, number>>({});

  // The last list and the chosen interests are shown at once (no "Loading..."), then replaced by the fresh answer.
  useEffect(() => {
    try {
      const c = JSON.parse(window.localStorage.getItem("ph_arrivals_cache") || "null");
      if (c && Array.isArray(c.items) && c.items.length) {
        setItems(c.items);
        setSweep(c.sweep ?? null);
        if (Array.isArray(c.categories)) setCategories(c.categories);
        if (c.interests !== undefined) setInterests(c.interests);
        setIsLoading(false);
      }
    } catch {
      /* no cache: the normal loading state */
    }
  }, []);

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(t);
  }, []);

  // What the person likes (saved on the account); asked once, on the first visit.
  useEffect(() => {
    let live = true;
    fetchInterests()
      .then((v) => {
        if (!live) return;
        setInterests(v);
        if (v === null) setChooser(true);
      })
      .catch(() => live && setInterests([]));
    return () => {
      live = false;
    };
  }, []);

  const liked = interests && interests.length > 0 ? interests : [];
  const likedKey = liked.join(",");
  const wanted = liked.length ? LIKED_ITEMS : BASE_ITEMS;

  const load = useCallback(async () => {
    if (busyRef.current || interests === undefined) return;
    busyRef.current = true;
    try {
      const res = await fetchNewArrivals(wanted, likedKey ? likedKey.split(",") : []);
      setError(null);
      if (res.categories?.length) setCategories(res.categories);
      // a price that changed since the last reading on screen is shown with a brief highlight
      const flash: Record<string, number> = {};
      res.items.forEach((it) => {
        const before = priceSeen.current[it.url];
        if (before !== undefined && before !== it.price) flash[it.url] = Date.now();
        priceSeen.current[it.url] = it.price;
      });
      if (Object.keys(flash).length) setChanged((p) => ({ ...p, ...flash }));
      // An item the person tracked stays where it was (so it can still be untracked) even though the feed no longer lists tracked products.
      setItems((prev) => {
        const fresh = res.items.slice(0, wanted);
        const freshUrls = new Set(fresh.map((i) => i.url));
        const kept = prev.map((it, idx) => ({ it, idx })).filter(({ it }) => trackedUrls.current.has(it.url) && !freshUrls.has(it.url));
        const merged = [...fresh];
        kept.forEach(({ it, idx }) => merged.splice(Math.min(idx, merged.length), 0, it));
        const same = prev.length === merged.length && prev.every((p, i) => p.url === merged[i].url && p.price === merged[i].price && p.rating === merged[i].rating && p.in_stock === merged[i].in_stock);
        return same ? prev : merged;
      });
      setSweep(res.sweep ?? null);
      setUpdatedAt(Date.now());
      try {
        window.localStorage.setItem("ph_arrivals_cache", JSON.stringify({ items: res.items.slice(0, 24), sweep: res.sweep ?? null, categories: res.categories ?? [], interests: likedKey ? likedKey.split(",") : interests ?? null }));
      } catch {
        /* storage full or blocked: the list just loads normally next time */
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not load new arrivals");
    } finally {
      busyRef.current = false;
      setIsLoading(false);
    }
  }, [interests, wanted, likedKey]);

  useEffect(() => {
    if (interests === undefined) return undefined;
    void load();
    // refreshes by itself while the page is looked at, and straight away when it is looked at again
    const tick = () => {
      if (document.visibilityState === "visible") void load();
    };
    const id = setInterval(tick, POLL_MS);
    document.addEventListener("visibilitychange", tick);
    return () => {
      clearInterval(id);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [load, interests]);

  useEffect(() => {
    const t = setInterval(() => {
      setChanged((p) => {
        const cut = Date.now() - 8000;
        const next = Object.fromEntries(Object.entries(p).filter(([, v]) => v > cut));
        return Object.keys(next).length === Object.keys(p).length ? p : next;
      });
    }, 1000);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    trackedUrls.current = new Set(Object.entries(trackState).filter(([, v]) => v.s === "done" || v.s === "working" || v.s === "untracking").map(([url]) => url));
  }, [trackState]);

  /** The button where "track" was pressed: tracks, and once tracked it untracks. Both say so in a toast. */
  const triggerRefresh = useCallback(async () => {
    if (refreshing || busyRef.current) return;
    setRefreshing(true);
    try {
      const res = await refreshNewArrivals(wanted, likedKey ? likedKey.split(",") : []);
      setError(null);
      if (res.categories?.length) setCategories(res.categories);
      setItems(res.items.slice(0, wanted));
      setSweep(res.sweep ?? null);
      setUpdatedAt(Date.now());
      showAppleToast({ message: "Feed refreshed", subtitle: `${res.items.length} products loaded`, type: "success" });
    } catch (e: unknown) {
      showAppleToast({ message: "Refresh failed", subtitle: e instanceof Error ? e.message : "Could not refresh feed", type: "error" });
    } finally {
      setRefreshing(false);
    }
  }, [refreshing, wanted, likedKey]);

  const openDetail = useCallback((item: NewArrival) => {
    setDetail(item);
    verifyNewArrivalPrice(item.url)
      .then((res) => {
        if (!res.verified || typeof res.price !== "number") return;
        setItems((prev) =>
          prev.map((it) =>
            it.url === item.url
              ? { ...it, price: res.price!, original_price: res.original_price ?? it.original_price, currency: res.currency || it.currency, in_stock: res.in_stock ?? it.in_stock, last_seen: res.last_seen ?? it.last_seen }
              : it,
          ),
        );
        setDetail((curr) =>
          curr && curr.url === item.url
            ? { ...curr, price: res.price!, original_price: res.original_price ?? curr.original_price, currency: res.currency || curr.currency, in_stock: res.in_stock ?? curr.in_stock, last_seen: res.last_seen ?? curr.last_seen }
            : curr,
        );
      })
      .catch(() => { /* best-effort background verification */ });
  }, []);

  const toggleTrack = async (item: NewArrival) => {
    const current = trackState[item.url];
    if (current?.s === "working" || current?.s === "untracking") return;
    const name = cleanTitle(item.title);
    if (current?.s === "done" && current.id) {
      setTrackState((p) => ({ ...p, [item.url]: { s: "untracking", id: current.id } }));
      try {
        await deleteProduct(current.id);
        setTrackState((p) => {
          const next = { ...p };
          delete next[item.url];
          return next;
        });
        showAppleToast({ message: "Stopped tracking", subtitle: name, type: "info" });
      } catch {
        setTrackState((p) => ({ ...p, [item.url]: { s: "done", id: current.id } }));
        showAppleToast({ message: "Could not stop tracking", subtitle: name, type: "error" });
      }
      return;
    }
    setTrackState((p) => ({ ...p, [item.url]: { s: "working" } }));
    try {
      const res = await scrapeProductUrl(item.url);
      setTrackState((p) => ({ ...p, [item.url]: { s: "done", id: res.product_id } }));
      showAppleToast({ message: "Product tracked", subtitle: name, type: "success" });
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Could not track this product.";
      setTrackState((p) => ({ ...p, [item.url]: { s: "error", msg } }));
      showAppleToast({ message: "Could not track this product", subtitle: msg.slice(0, 80), type: "error" });
    }
  };

  const saveChoice = async (v: string[]) => {
    try {
      const saved = await saveInterests(v);
      setInterests(saved);
      setChooser(false);
      showAppleToast({ message: "Saved", subtitle: saved.length ? "New arrivals will show more of what you like" : "Showing the best finds of every kind", type: "success" });
    } catch {
      showAppleToast({ message: "Could not save your choice", type: "error" });
    }
  };
  const skipChoice = async () => {
    try {
      setInterests(await saveInterests([]));
    } catch {
      setInterests([]);
    }
    setChooser(false);
  };

  const labelOf = (id: string) => categories.find((c) => c.id === id)?.label ?? id;

  return (
    <div className={`flex flex-col justify-between rounded-[28px] border border-[var(--border)] bg-[var(--surface)] p-5 shadow-sm ${className}`} data-testid="arbitrage-stream-card">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2 pb-3.5 border-b border-white/[0.08]">
          <div className="flex items-center gap-2.5">
            <Sparkles className="h-4 w-4 text-emerald-400" />
            <span className="font-display text-sm font-bold uppercase tracking-[0.14em] text-[var(--foreground)]">New Arrivals</span>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs text-zinc-300">
            {liked.length > 0 ? (
              <span>Only: <span className="font-semibold text-white">{liked.map(labelOf).join(", ")}</span></span>
            ) : (
              <span>Best finds of every kind</span>
            )}
            <button type="button" onClick={() => void triggerRefresh()} disabled={refreshing} className="inline-flex min-h-9 items-center gap-1.5 rounded-full border border-[var(--border)] px-3 font-semibold text-zinc-200 hover:border-[var(--border-hover)] disabled:opacity-60" title="Sweep stores now and refresh feed">
              <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
              <span>{refreshing ? "Refreshing..." : "Refresh"}</span>
            </button>
            <button type="button" onClick={() => setChooser(true)} className="min-h-9 rounded-full border border-[var(--border)] px-3 font-semibold text-zinc-200 hover:border-[var(--border-hover)]">
              {liked.length ? "Change" : "Choose what you like"}
            </button>
          </div>
        </div>

        {isLoading && items.length === 0 ? (
          <div className="py-12 flex flex-col items-center justify-center gap-2 text-zinc-300 text-xs">
            <Loader2 className="w-5 h-5 animate-spin text-emerald-400" />
            <span>Loading...</span>
          </div>
        ) : items.length > 0 ? (
          <ul className="mt-4 grid gap-3 md:grid-cols-2">
            <AnimatePresence initial={false}>
              {items.map((item) => {
                const state = trackState[item.url]?.s;
                const domainKey = item.store_domain.split(".")[0];
                // Every card says what its price means, never a guess: the store's own list-price discount, else the drop PriceHound saw since it first found the product, else "New"
                const discount = item.discount_percent && item.discount_percent >= 1 ? item.discount_percent : null;
                const drop = !discount && item.price_drop_percent && item.price_drop_percent >= 1 ? item.price_drop_percent : null;
                const flash = changed[item.url] !== undefined;
                const shown = shownPrice(item.price, item.currency, displayCurrency, convertPrice);
                const approx = shown.note;
                return (
                  <motion.li
                    key={item.url}
                    layout
                    initial={{ opacity: 0, y: -34 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: 34 }}
                    transition={{ type: "spring", stiffness: 350, damping: 30 }}
                    className={`group flex min-w-0 max-w-full gap-3 rounded-2xl border bg-white/[0.02] p-3 transition-colors duration-700 hover:border-white/20 hover:bg-white/[0.05] ${flash ? "border-emerald-400/70 bg-emerald-400/10" : "border-white/[0.08]"}`}
                  >
                    <button type="button" onClick={() => openDetail(item)} aria-label={`More about ${cleanTitle(item.title)}`} className="relative h-32 w-32 shrink-0 overflow-hidden rounded-xl bg-white p-1.5 sm:h-36 sm:w-36">
                      {item.image_url ? (
                        <FeedImage url={item.image_url} width={360} initial={item.store_domain} />
                      ) : (
                        <span className="text-xs text-[#3f3f46]">No picture</span>
                      )}
                      <span className="absolute left-1.5 top-1.5 rounded-full px-2 py-0.5 text-xs font-bold" style={{ background: "#18181b", color: discount || drop ? "#6ee7b7" : "#e4e4e7" }}>{discount ? `-${discount}%` : drop ? `↓${drop}%` : "New"}</span>
                    </button>

                    <div className="flex min-w-0 flex-1 flex-col">
                      <div className="flex items-center gap-1.5 text-xs text-slate-300">
                        <StoreMark id={domainKey} size={15} />
                        <span className="truncate font-medium">{item.store_domain}</span>
                        <span className="text-slate-500">·</span>
                        <span className="whitespace-nowrap font-mono text-[11px]">{item.published_at ? publishedAgo(item.published_at, now) : "new to our sweep"}</span>
                      </div>
                      <button type="button" onClick={() => openDetail(item)} className="mt-1 text-left text-sm font-semibold leading-snug text-[var(--foreground)] line-clamp-2 hover:text-[var(--accent)]">{cleanTitle(item.title)}</button>
                      <div className="mt-1.5 flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                        <span className="text-base font-extrabold text-emerald-300"><AnimatedPrice value={shown.value} format={(n) => storePrice(n, shown.currency)} /></span>
                        {discount && item.original_price ? <span className="text-xs tabular-nums text-slate-400 line-through" title="The store's own list price">{storePrice(item.original_price, item.currency)}</span> : null}
                        {discount || drop ? <span className="rounded-full bg-emerald-400/15 px-2 py-0.5 text-xs font-bold text-emerald-300" title={discount ? "Below the store's own list price" : "Lower than the first price PriceHound saw"}>{discount ? `-${discount}%` : `↓${drop}%`}</span> : null}
                        {approx && <span className="text-xs tabular-nums text-slate-300" title="Converted at the live exchange rate to your display currency; the store's own price is shown here">{approx}</span>}
                        {item.in_stock === false && <span className="text-xs text-rose-300">out of stock</span>}
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-slate-300">
                        {item.rating ? <Stars rating={item.rating} count={item.review_count} /> : null}
                        {item.category_label ? <span>{item.category_label}</span> : null}
                      </div>
                      {state === "error" && <p className="mt-1 text-xs leading-snug text-rose-300" role="alert">{(trackState[item.url]?.msg ?? "Could not track this product.").slice(0, 200)}</p>}
                      <div className="mt-auto flex items-center gap-2 pt-2">
                        <button type="button" onClick={() => openDetail(item)} className="inline-flex min-h-10 items-center rounded-xl border border-[var(--border)] bg-[var(--pill-bg)] px-3.5 text-xs font-semibold text-[var(--foreground)] hover:border-[var(--border-hover)]" title="See more about this product here" aria-label={`Open details of ${cleanTitle(item.title)}`}>
                          Open
                        </button>
                        {state === "done" && trackState[item.url]?.id ? (
                          <Link href={`/products/${trackState[item.url]?.id}`} className="text-xs font-semibold text-emerald-300 underline">Price history</Link>
                        ) : null}
                      </div>
                    </div>
                  </motion.li>
                );
              })}
            </AnimatePresence>
          </ul>
        ) : (
          <div className="py-8 text-center text-zinc-400 text-xs">{error ? error : sweep && sweep.stores_checked > 0 ? "No good finds right now. The sweep keeps reading stores every minute." : "The sweep is still reading the stores. The best finds appear here within a few minutes of the backend starting."}</div>
        )}
      </div>

      <div className="mt-4 pt-3 border-t border-white/[0.06] flex flex-wrap items-center justify-between gap-2 text-xs text-slate-300">
        <span className="flex items-center gap-1.5 text-emerald-400 font-medium">
          <ShieldCheck className="h-3.5 w-3.5" />
          <span>The store&apos;s own price and currency</span>
        </span>
        <span className="flex items-center gap-1.5 font-mono text-[11px]" aria-live="off">
          <span className="relative flex h-2 w-2"><span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" /><span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" /></span>
          {updatedAt ? `list checked ${publishedAgo(new Date(updatedAt).toISOString(), now).replace(" ago", "")} ago` : "checking..."}
          {sweep?.last_tick ? ` · stores read ${publishedAgo(sweep.last_tick, now)}` : ""}
        </span>
      </div>

      <AnimatePresence>
        {chooser && categories.length > 0 && <InterestsDialog key="interests" categories={categories} initial={liked} onSave={saveChoice} onSkip={() => void skipChoice()} onClose={() => setChooser(false)} />}
        {detail && (
          <ArrivalDialog
            key={detail.url}
            item={detail}
            title={cleanTitle(detail.title)}
            priceText={(() => { const sp = shownPrice(detail.price, detail.currency, displayCurrency, convertPrice); return storePrice(sp.value, sp.currency); })()}
            approxText={shownPrice(detail.price, detail.currency, displayCurrency, convertPrice).note}
            publishedText={detail.published_at ? publishedAgo(detail.published_at, now) : "new to our sweep"}
            state={trackState[detail.url]}
            onTrack={() => void toggleTrack(detail)}
            onClose={() => setDetail(null)}
          />
        )}
      </AnimatePresence>
    </div>
  );
};
