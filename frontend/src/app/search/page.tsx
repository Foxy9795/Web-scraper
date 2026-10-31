"use client";

import React, { Suspense, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useFocusTrap } from "@/hooks/useFocusTrap";
import { SearchCompare } from "@/components/SearchCompare";
import { SetAlertModal } from "@/components/SetAlertModal";
import { Bell, Download,ExternalLink, Loader2, Package, Plus, Search as SearchIcon, Check, X } from "lucide-react";
import { IOSPageTransition } from "@/components/IOSPageTransition";
import { useCurrency } from "@/context/CurrencyContext";
import { useSearch } from "@/context/SearchContext";
import { downloadWithAuth, getOptimizedImageUrl, scrapeProductUrl } from "@/lib/api";
import { fetchSearchGroups, REGION_LABEL, SearchGroup, SearchItem } from "@/lib/search";
import Stars from "@/components/Stars";

const money = (price?: number | null, currency?: string | null): string => {
  if (price == null || !Number.isFinite(price)) return "price not shown";
  const code = (currency || "").toUpperCase();
  try {
    return new Intl.NumberFormat("en-US", { style: "currency", currency: code || "USD", currencyDisplay: "code", maximumFractionDigits: price >= 1000 ? 0 : 2 }).format(price);
  } catch {
    return `${code} ${price}`.trim();
  }
};

const when = (iso?: string): string => {
  if (!iso) return "";
  const t = Date.parse(iso);
  return Number.isFinite(t) ? new Date(t).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "";
};

type SortKey = "best" | "arrival" | "price_low" | "price_high" | "store";
const PAGE = 60; // cards drawn at a time: hundreds of pictures at once make the page heavy

const stockWord = (it: SearchItem): "in" | "out" | "unknown" => (it.stock === "out_of_stock" || it.in_stock === false ? "out" : it.stock === "in_stock" || it.in_stock === true ? "in" : "unknown");

const STORE_STATUS_LABEL: Record<string, string> = {
  products: "Gave products",
  no_matching_products: "Searched, nothing matched",
  no_search_page: "No search page found",
  blocked: "Blocks automatic readers (not worked around)",
  needs_javascript: "Draws its results with scripts",
  rendered_products: "Gave products once its scripts ran (headless browser)",
  rendered_no_matching: "Opened in a headless browser, nothing matched",
  timeout: "Did not answer in 60 seconds",
  error: "Could not be reached",
};

type TrackedInfo = { productId: number; title: string; price: number | null; currency: string };

const safeHref =(u: string): string => (/^https?:\/\//i.test(u) ? u : "#"); // only http(s) addresses are ever linked

const escapeRe = (w: string): string => w.replace(/[.*+?^${}()|[\]\\]/g, (c) => `\\${c}`);

const inputCls = "rounded-lg border border-white/25 bg-black/20 px-3 py-2.5 text-sm text-white placeholder-zinc-400 focus:outline-none focus:border-white/50";

/** The product picture; a store that gave none (or whose picture will not load) shows a plain tile saying so instead of an empty white square. */
function ResultImage({ url, size, alt = "", eager = false }: { url?: string | null; size: number; alt?: string; eager?: boolean }) {
  const [failed, setFailed] = useState(false);
  if (!url || failed) {
    return (
      <span className="flex h-full w-full flex-col items-center justify-center gap-1 text-zinc-500">
        <Package className="w-8 h-8" aria-hidden="true" />
        <span className="text-[11px]">No picture from the store</span>
      </span>
    );
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={getOptimizedImageUrl(url, false, size)} alt={alt} loading={eager ? "eager" : "lazy"} decoding="async" onError={() => setFailed(true)} className="h-full w-full object-contain transition-transform duration-300 group-hover:scale-[1.04]" />
  );
}

function SearchPageInner() {
  const params = useSearchParams();
  const { currency, convertPrice } = useCurrency();
  const { shown: shownSearch, items, progress, running, liveId, watchLive, error, notice, clearError, start, stop, openSaved } = useSearch();
  const [query, setQuery] = useState(params.get("q") ?? "");
  const [region, setRegion] = useState("ALL");
  const [resultText, setResultText] = useState("");
  const [sort, setSort] = useState<SortKey>("best");
  const [stockOnly, setStockOnly] = useState(false);
  const [store, setStore] = useState("ALL");
  const [minPrice, setMinPrice] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [showAccessories, setShowAccessories] = useState(false);
  const [visible, setVisible] = useState(PAGE);
  const [tracked, setTracked] = useState<Record<string, "working" | "done" | "error">>({});
  const [trackedInfo, setTrackedInfo] = useState<Record<string, TrackedInfo>>({}); // what the product page said once it was read (the search card's price is unchecked)
  const [trackError, setTrackError] = useState<Record<string, string>>({});
  const [alertFor, setAlertFor] = useState<string | null>(null); // address of the tracked item the alert window is open for
  const [picked, setPicked] = useState<string[]>([]); // keys of the results ticked for the side-by-side view (2 to 4)
  const [comparing, setComparing] = useState(false);
  const [groupOn, setGroupOn] = useState(false); // one card per product that several stores sell
  const [groups, setGroups] = useState<{ key: string; list: SearchGroup[] } | null>(null);
  const [groupBusy, setGroupBusy] = useState(false);
  const [groupError, setGroupError] = useState<string | null>(null);
  const [detail, setDetail] = useState<SearchItem | null>(null);
  const detailRef = useRef<HTMLDivElement | null>(null);
  useFocusTrap(detailRef, !!detail);
  const [filtersOpen, setFiltersOpen] = useState(false); // on phones the filters sit behind one button so the products start on the first screen
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const sentinel = useRef<HTMLDivElement | null>(null);

  // /search?open=<search id> shows a saved search without asking any store (the id is in the saved file's name and in the CSV file name).
  const openId = params.get("open");
  useEffect(() => {
    if (openId) {
      setRegion("ALL"); // filters of the search that was on screen may not exist in this one
      setStore("ALL");
      void openSaved(openId);
    }
  }, [openId, openSaved]);

  const savedId = shownSearch?.searchId && !running ? shownSearch.searchId : null;

  const run = (e?: React.FormEvent) => {
    e?.preventDefault();
    if (query.trim().length < 2 || running) return;
    setRegion("ALL");
    setStore("ALL");
    setResultText("");
    setMinPrice("");
    setMaxPrice("");
    setStockOnly(false);
    setShowAccessories(false);
    setVisible(PAGE);
    void start(query);
  };

  const track = async (item: SearchItem) => {
    setTracked((p) => ({ ...p, [item.url]: "working" }));
    setTrackError((p) => {
      const { [item.url]: _gone, ...rest } = p;
      return rest;
    });
    try {
      const r = await scrapeProductUrl(item.url);
      if (typeof r?.product_id === "number") {
        setTrackedInfo((p) => ({ ...p, [item.url]: { productId: r.product_id, title: r.title || item.title, price: typeof r.price === "number" ? r.price : null, currency: r.currency || item.currency || "USD" } }));
      }
      setTracked((p) => ({ ...p, [item.url]: "done" }));
    } catch (err) {
      setTrackError((p) => ({ ...p, [item.url]: err instanceof Error ? err.message : "The store's page could not be read." }));
      setTracked((p) => ({ ...p, [item.url]: "error" }));
    }
  };

  const accessoryCount = useMemo(() => items.filter((i) => i.kind === "accessory").length, [items]);
  const products = useMemo(() => (showAccessories ? items : items.filter((i) => i.kind !== "accessory")), [items, showAccessories]);

  // The same product in several stores is worked out by the server once the search has finished (it reads no store); the answer belongs to one result set.
  const groupKey = !running && products.length > 1 ? `${shownSearch?.searchId ?? ""}:${items.length}:${showAccessories}` : null;
  useEffect(() => {
    if (!groupOn || !groupKey || groups?.key === groupKey) return;
    let live = true;
    setGroupBusy(true);
    setGroupError(null);
    fetchSearchGroups(products)
      .then((list) => live && setGroups({ key: groupKey, list }))
      .catch((e) => live && setGroupError(e instanceof Error ? e.message : "Could not group the results."))
      .finally(() => live && setGroupBusy(false));
    return () => {
      live = false;
    };
  }, [groupOn, groupKey, groups?.key, products]);
  const groupOf = useMemo(() => {
    const m: Record<string, SearchGroup> = {};
    if (groupOn && groups && groups.key === groupKey) for (const g of groups.list) for (const id of g.item_ids) m[id] = g;
    return m;
  }, [groupOn, groups, groupKey]);
  const itemById = useMemo(() => new Map(items.filter((i) => i.item_id).map((i) => [i.item_id as string, i])), [items]);

  const keyOf = (it: SearchItem): string => it.item_id ?? it.url;
  const pickedItems = useMemo(() => picked.map((k) => items.find((i) => (i.item_id ?? i.url) === k)).filter((i): i is SearchItem => !!i), [picked, items]);
  // Are the ticked results one product? Known only once the server has grouped this result set (the "Same product together" box); otherwise unknown.
  const pickedSame = useMemo<boolean | null>(() => {
    if (!groups || groups.key !== groupKey || pickedItems.length < 2) return null;
    const ids = pickedItems.map((i) => i.item_id);
    return groups.list.some((g) => ids.every((id) => id && g.item_ids.includes(id)));
  }, [groups, groupKey, pickedItems]);
  const togglePick = (it: SearchItem) => setPicked((p) => (p.includes(keyOf(it)) ? p.filter((k) => k !== keyOf(it)) : p.length >= 4 ? p : [...p, keyOf(it)]));

  const regionCounts = useMemo(() => {
    const c: Record<string, number> = {};
    for (const it of products) c[it.store_region] = (c[it.store_region] ?? 0) + 1;
    return c;
  }, [products]);
  const storeCounts = useMemo(() => {
    const c = new Map<string, { name: string; n: number }>();
    for (const it of products) c.set(it.store_domain, { name: it.store_name, n: (c.get(it.store_domain)?.n ?? 0) + 1 });
    return [...c.entries()].sort((a, b) => b[1].n - a[1].n);
  }, [products]);

  const shown = useMemo(() => {
    const inDisplay = (it: SearchItem): number | null => (it.price == null || stockWord(it) === "out" ? null : convertPrice(it.price, it.currency || "USD", currency));
    // Whole words, all of them: "pro" finds "Pro" but not "ProMotion" or "(PRODUCT)RED".
    const words = resultText.trim().toLowerCase().split(/\s+/).filter(Boolean).map((w) => new RegExp(`(^|[^a-z0-9])${escapeRe(w)}([^a-z0-9]|$)`));
    const lo = minPrice.trim() === "" ? null : Number(minPrice);
    const hi = maxPrice.trim() === "" ? null : Number(maxPrice);
    let list = products.filter((it) => {
      if (region !== "ALL" && it.store_region !== region) return false;
      if (store !== "ALL" && it.store_domain !== store) return false;
      if (stockOnly && stockWord(it) === "out") return false;
      if (words.length) {
        const hay = `${it.title} ${it.store_name} ${it.store_domain}`.toLowerCase();
        if (!words.every((re) => re.test(hay))) return false;
      }
      if (lo !== null || hi !== null) {
        const p = inDisplay(it);          // an out-of-stock item has no price on screen, so a price range never includes it
        if (p === null) return false;
        if (lo !== null && Number.isFinite(lo) && p < lo) return false;
        if (hi !== null && Number.isFinite(hi) && p > hi) return false;
      }
      return true;
    });
    // One card per product that several stores sell: the cheapest one that can be bought now stands for the others (an out-of-stock copy never does when another is available).
    if (Object.keys(groupOf).length) {
      const better = (a: SearchItem, b: SearchItem) => {
        const x = inDisplay(a);
        const y = inDisplay(b);
        if (x === null) return false;
        return y === null || x < y;
      };
      const best = new Map<string, SearchItem>();
      for (const it of list) {
        const g = it.item_id ? groupOf[it.item_id] : undefined;
        if (!g) continue;
        const cur = best.get(g.group_id);
        if (!cur || better(it, cur)) best.set(g.group_id, it);
      }
      list = list.filter((it) => {
        const g = it.item_id ? groupOf[it.item_id] : undefined;
        return !g || best.get(g.group_id) === it;
      });
      // in the arrival order the products several stores sell come first (otherwise they hide among hundreds of single ones)
      if (sort === "arrival") list = [...list.filter((it) => it.item_id && groupOf[it.item_id]), ...list.filter((it) => !(it.item_id && groupOf[it.item_id]))];
    }
    if (sort === "best") {
      // title match + the store's own order + rating (from the server) and one more signal the server cannot know: how many stores sell the same product
      const score = (it: SearchItem) => (it.relevance ?? 0) + (it.item_id && groupOf[it.item_id] ? 1.5 * Math.log(groupOf[it.item_id].stores) : 0);
      list = [...list].sort((a, b) => score(b) - score(a) || a.rank - b.rank);
    } else if (sort === "store") list = [...list].sort((a, b) => a.store_name.localeCompare(b.store_name) || a.rank - b.rank);
    else if (sort === "price_low" || sort === "price_high") {
      const dir = sort === "price_low" ? 1 : -1;
      list = [...list].sort((a, b) => {
        const x = inDisplay(a);
        const y = inDisplay(b);
        if (x === null && y === null) return a.rank - b.rank;
        if (x === null) return 1;
        if (y === null) return -1;
        return (x - y) * dir;
      });
    }
    return list;
  }, [products, region, store, stockOnly, resultText, minPrice, maxPrice, sort, convertPrice, currency, groupOf]);

  // More cards are drawn as the end of the list scrolls into view.
  useEffect(() => {
    const el = sentinel.current;
    if (!el) return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) setVisible((v) => v + PAGE);
      },
      { rootMargin: "600px" },
    );
    io.observe(el);
    return () => io.disconnect();
  }, [shown.length, visible]);

  useEffect(() => {
    if (!detail) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !document.querySelector('[role="alertdialog"]')) setDetail(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [detail]);

  const storesWithProducts = useMemo(() => new Set(products.map((i) => i.store_domain)).size, [products]);
  const filtersOn = region !== "ALL" || store !== "ALL" || stockOnly || resultText.trim() !== "" || minPrice !== "" || maxPrice !== "";
  const clearFilters = () => {
    setRegion("ALL");
    setStore("ALL");
    setStockOnly(false);
    setResultText("");
    setMinPrice("");
    setMaxPrice("");
    setVisible(PAGE);
  };

  const trackLabel = (it: SearchItem) => (tracked[it.url] === "done" ? "Tracked" : tracked[it.url] === "error" ? "Try again" : "Track");
  const trackIcon = (it: SearchItem) => {
    const t = tracked[it.url];
    return t === "working" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : t === "done" ? <Check className="w-3.5 h-3.5" /> : <Plus className="w-3.5 h-3.5" />;
  };

  const priceBlock = (it: SearchItem, large = false) => {
    if (stockWord(it) === "out") return <span className={`font-bold text-amber-300 ${large ? "text-lg" : "text-base"}`}>Out of stock</span>;
    const converted = it.price != null && it.currency && it.currency.toUpperCase() !== currency.toUpperCase() ? convertPrice(it.price, it.currency, currency) : null;
    return (
      <span className={`font-bold text-white tabular-nums ${large ? "text-2xl" : "text-base"}`}>
        {money(it.price, it.currency)}
        {converted != null && <span className="ml-2 text-xs font-normal text-zinc-300">about {money(converted, currency)}</span>}
      </span>
    );
  };

  const pct = progress && progress.total ? Math.min(100, Math.round((progress.done / progress.total) * 100)) : 0;

  return (
    <IOSPageTransition>
      <main className="flex-1 w-full max-w-[1720px] mx-auto px-4 sm:px-6 lg:px-8 py-8 pb-28 md:pb-8">
        <div className="flex items-center gap-3 mb-2">
          <SearchIcon className="w-6 h-6 text-accent" aria-hidden="true" />
          <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-white">Search the stores</h1>
        </div>
        <p className="text-sm text-zinc-400 max-w-3xl mb-3">Asks every registered store&apos;s own search box. Prices are what the store&apos;s search showed, not checked readings, until you track a product.</p>
        <details className="mb-5 max-w-3xl text-xs text-zinc-400">
          <summary className="cursor-pointer select-none hover:text-white">How searching works</summary>
          <p className="mt-2">To keep your address from being blocked, stores are asked slowly (it takes several minutes), one search runs at a time, a new search can start every 10 minutes, and the same words show the earlier result for 6 hours. You can leave this page while it runs. Prices are in each store&apos;s own currency.</p>
        </details>

        <form onSubmit={run} className="rounded-2xl border border-white/10 bg-white/[0.03] p-3 sm:p-4 flex flex-col sm:flex-row sm:items-center gap-3 mb-5">
          <label htmlFor="store-search" className="sr-only">What to look for</label>
          <div className="flex items-center gap-2 flex-1 min-w-0 px-3 rounded-xl bg-black/20 border border-white/10 focus-within:border-white/30">
            <SearchIcon className="w-4 h-4 text-zinc-400 shrink-0" aria-hidden="true" />
            <input
              id="store-search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="For example: rtx 5060, running shoes, air fryer"
              className="w-full bg-transparent py-3 text-sm text-white placeholder-zinc-500 focus:outline-none"
              maxLength={80}
            />
          </div>
          {running ? (
            <button type="button" onClick={stop} className="px-6 py-3 rounded-xl text-sm font-bold border border-white/20 text-white hover:bg-white/10">Stop</button>
          ) : (
            <button type="submit" disabled={query.trim().length < 2} className="px-6 py-3 rounded-xl text-sm font-bold bg-accent text-[var(--pill-active-text)] hover:brightness-110 disabled:opacity-50">Search</button>
          )}
        </form>

        {(error || downloadError) && (
          <p className="mb-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300 flex items-start justify-between gap-3" role="alert">
            <span>{error ?? downloadError}</span>
            <button type="button" onClick={() => { clearError(); setDownloadError(null); }} aria-label="Dismiss" className="shrink-0 text-rose-200 hover:text-white"><X className="w-4 h-4" /></button>
          </p>
        )}
        {notice && !error && (
          <p className="mb-4 rounded-xl border border-white/10 bg-white/[0.04] px-4 py-3 text-sm text-zinc-200 flex items-start justify-between gap-3" role="status">
            <span>{notice}</span>
            <button type="button" onClick={clearError} aria-label="Dismiss" className="shrink-0 text-zinc-300 hover:text-white"><X className="w-4 h-4" /></button>
          </p>
        )}

        {liveId && shownSearch?.searchId !== liveId && (
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/10 bg-white/[0.03] p-4 text-sm text-white" role="status" aria-live="polite">
            <span className="inline-flex items-center gap-2"><Loader2 className="w-4 h-4 animate-spin" />A search is still running: {progress ? `asked ${progress.done} of ${progress.total} stores` : "starting..."}</span>
            <button type="button" onClick={watchLive} className="rounded-lg border border-white/15 px-3 py-1.5 text-zinc-200 hover:bg-white/5">Show it</button>
          </div>
        )}

        {shownSearch?.status === "running" && (
          <div className="mb-5 rounded-2xl border border-white/10 bg-white/[0.03] p-4" role="status" aria-live="polite">
            <div className="flex items-center justify-between gap-3 text-sm text-white">
              <span className="inline-flex items-center gap-2"><Loader2 className="w-4 h-4 animate-spin" />{progress ? `Asked ${progress.done} of ${progress.total} stores` : "Starting..."}</span>
              <span className="tabular-nums text-zinc-300">{products.length} products from {storesWithProducts} stores</span>
            </div>
            <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full bg-accent transition-[width] duration-700" style={{ width: `${pct}%` }} /></div>
          </div>
        )}

        {shownSearch && (
          <section aria-label="Search results" className="min-w-0">
            <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-zinc-300">
              <span className="text-sm font-semibold text-white">&ldquo;{shownSearch.query}&rdquo;</span>
              {shownSearch.status !== "running" && <span>{filtersOn ? `Showing ${shown.length} of ${products.length} products` : `${products.length} products`} from {storesWithProducts} stores</span>}
              {shownSearch.status === "stopped" && <span className="text-amber-300">Stopped early</span>}
              {shownSearch.status === "failed" && <span className="text-rose-300">The search failed</span>}
              {shownSearch.fromSaved && <span className="text-zinc-400">Searched {when(shownSearch.startedAt)}; no store was asked now</span>}
              {liveId && shownSearch.searchId !== liveId && (
                <button type="button" onClick={watchLive} className="px-3 py-1.5 rounded-lg border border-white/15 text-zinc-200 hover:bg-white/5">Back to the running search</button>
              )}
              {savedId && (
                <button
                  type="button"
                  onClick={() => void downloadWithAuth(`/search/history/${savedId}/export.csv`, `search_${savedId}.csv`).catch((e) => setDownloadError(e instanceof Error ? e.message : "Could not download"))}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-white/15 text-zinc-200 hover:bg-white/5"
                >
                  <Download className="w-3.5 h-3.5" /> Spreadsheet (CSV)
                </button>
              )}
            </div>

            {shownSearch.storeCounts && Object.keys(shownSearch.storeCounts).length > 0 && (
              <details className="mb-4 rounded-2xl border border-white/10 bg-white/[0.02] p-3 text-sm text-zinc-300">
                <summary className="cursor-pointer select-none text-white">How each of the {Object.values(shownSearch.storeCounts).reduce((a, b) => a + b, 0)} stores answered</summary>
                <ul className="mt-3 grid gap-x-6 gap-y-1.5 sm:grid-cols-2 lg:grid-cols-3">
                  {Object.entries(shownSearch.storeCounts).sort((a, b) => b[1] - a[1]).map(([k, n]) => (
                    <li key={k} className="flex items-baseline justify-between gap-3"><span>{STORE_STATUS_LABEL[k] ?? k}</span><span className="tabular-nums font-semibold text-white">{n}</span></li>
                  ))}
                </ul>
                {savedId && (
                  <button type="button" onClick={() => void downloadWithAuth(`/search/history/${savedId}/stores.csv`, `search_${savedId}_stores.csv`).catch((e) => setDownloadError(e instanceof Error ? e.message : "Could not download"))} className="mt-3 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-white/15 text-zinc-200 hover:bg-white/5">
                    <Download className="w-3.5 h-3.5" /> One row per store (CSV)
                  </button>
                )}
              </details>
            )}

            {items.length > 0 && (
              <div className="mb-5 rounded-2xl border border-white/10 bg-white/[0.02] p-3 space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  <button type="button" onClick={() => setFiltersOpen((o) => !o)} aria-expanded={filtersOpen} className="md:hidden min-h-11 px-4 rounded-lg border border-white/25 text-sm text-zinc-200">
                    Filters{filtersOn ? " (on)" : ""}
                  </button>
                  <div className="flex items-center gap-2 flex-1 min-w-[200px] px-3 rounded-lg bg-black/20 border border-white/10 focus-within:border-white/30">
                    <SearchIcon className="w-3.5 h-3.5 text-zinc-400 shrink-0" aria-hidden="true" />
                    <input value={resultText} onChange={(e) => { setResultText(e.target.value); setVisible(PAGE); }} placeholder="Search these results (a word in the name or the store)" aria-label="Search these results" className="w-full bg-transparent py-2 text-xs text-white placeholder-zinc-500 focus:outline-none" />
                  </div>
                  <select value={sort} onChange={(e) => setSort(e.target.value as SortKey)} aria-label="Sort results" className={inputCls}>
                    <option value="best">Best match</option>
                    <option value="arrival">In order of arrival</option>
                    <option value="price_low">Price, low to high ({currency})</option>
                    <option value="price_high">Price, high to low ({currency})</option>
                    <option value="store">Store name</option>
                  </select>
                </div>

                <div className={`${filtersOpen ? "flex" : "hidden"} md:flex flex-wrap items-center gap-2`}>
                  {(["ALL", ...Object.keys(REGION_LABEL).filter((r) => regionCounts[r])] as string[]).map((r) => (
                    <button
                      key={r}
                      type="button"
                      onClick={() => { setRegion(r); setVisible(PAGE); }}
                      aria-pressed={region === r}
                      className={`min-h-9 px-3.5 py-1.5 rounded-full text-sm font-medium border ${region === r ? "bg-white text-black border-white" : "border-white/15 text-zinc-300 hover:bg-white/5"}`}
                    >
                      {r === "ALL" ? `All (${products.length})` : `${REGION_LABEL[r]} (${regionCounts[r]})`}
                    </button>
                  ))}
                </div>

                <div className={`${filtersOpen ? "flex" : "hidden"} md:flex flex-wrap items-center gap-2 text-sm text-zinc-300`}>
                  <select value={store} onChange={(e) => { setStore(e.target.value); setVisible(PAGE); }} aria-label="Store" className={inputCls}>
                    <option value="ALL">All stores ({storeCounts.length})</option>
                    {storeCounts.map(([dom, v]) => <option key={dom} value={dom}>{v.name} ({v.n})</option>)}
                  </select>
                  <span className="inline-flex items-center gap-1.5">
                    <input inputMode="decimal" value={minPrice} onChange={(e) => { setMinPrice(e.target.value.replace(/[^0-9.]/g, "")); setVisible(PAGE); }} placeholder={`Min ${currency}`} aria-label={`Lowest price in ${currency}`} className={`${inputCls} w-24`} />
                    <span aria-hidden="true">to</span>
                    <input inputMode="decimal" value={maxPrice} onChange={(e) => { setMaxPrice(e.target.value.replace(/[^0-9.]/g, "")); setVisible(PAGE); }} placeholder={`Max ${currency}`} aria-label={`Highest price in ${currency}`} className={`${inputCls} w-24`} />
                  </span>
                  <label className="inline-flex min-h-10 items-center gap-2 select-none cursor-pointer"><input type="checkbox" checked={stockOnly} onChange={(e) => setStockOnly(e.target.checked)} className="h-4 w-4 rounded border-zinc-600" />In stock only</label>
                  {!running && products.length > 1 && (
                    <label className="inline-flex min-h-10 items-center gap-2 select-none cursor-pointer" title="Show one card for a product that several stores sell">
                      <input type="checkbox" checked={groupOn} onChange={(e) => setGroupOn(e.target.checked)} className="h-4 w-4 rounded border-zinc-600" />
                      {groupBusy ? "Finding the same product..." : groupOn && Object.keys(groupOf).length ? `Same product together (${groups?.list.length ?? 0} found)` : "Same product together"}
                    </label>
                  )}
                  {groupError && <span className="text-amber-300 text-xs" role="status">{groupError}</span>}
                  {accessoryCount > 0 && (
                    <label className="inline-flex min-h-10 items-center gap-2 select-none cursor-pointer" title="Cases, screen films, cables, guides and similar things sold for the product">
                      <input type="checkbox" checked={showAccessories} onChange={(e) => { setShowAccessories(e.target.checked); setVisible(PAGE); }} className="h-4 w-4 rounded border-zinc-600" />
                      {showAccessories ? `Accessories included (${accessoryCount})` : `Show accessories (${accessoryCount} hidden)`}
                    </label>
                  )}
                  {filtersOn && <button type="button" onClick={clearFilters} className="ml-auto px-3 py-1.5 rounded-lg border border-white/15 text-zinc-200 hover:bg-white/5">Clear filters</button>}
                </div>
              </div>
            )}

            <ul className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-5 gap-3 sm:gap-4">
              {shown.slice(0, visible).map((it) => {
                const t = tracked[it.url];
                const out = stockWord(it) === "out";
                return (
                  <li key={it.item_id ?? it.url} className="ph-rise-in group relative flex flex-col overflow-hidden rounded-2xl border border-white/10 bg-white/[0.03] transition-[transform,border-color] duration-200 hover:-translate-y-0.5 hover:border-white/25">
                    <button type="button" onClick={() => setDetail(it)} aria-label={`Details of ${it.title}`} className="relative block aspect-square w-full overflow-hidden bg-white p-1.5">
                      <ResultImage url={it.image_url} size={480} />
                      {out && <span className="absolute inset-0 flex items-end justify-center bg-white/55 pb-3"><span className="rounded-full px-3 py-1 text-xs font-semibold" style={{ background: "#18181b", color: "#fcd34d" }}>Out of stock</span></span>}
                      {it.kind === "accessory" && <span className="absolute right-2 top-2 rounded-full bg-amber-500 px-2 py-0.5 text-[11px] font-semibold text-black">Accessory</span>}
                    </button>
                    <label className={`absolute left-2 top-2 z-10 inline-flex min-h-9 cursor-pointer select-none items-center gap-1.5 rounded-full px-2.5 text-xs font-semibold shadow ${picked.includes(keyOf(it)) ? "bg-accent text-[var(--pill-active-text)]" : ""}`} style={picked.includes(keyOf(it)) ? undefined : { background: "#18181b", color: "#ffffff" }}>
                      <input type="checkbox" checked={picked.includes(keyOf(it))} disabled={!picked.includes(keyOf(it)) && picked.length >= 4} onChange={() => togglePick(it)} className="h-3.5 w-3.5" aria-label={`Compare ${it.title}`} />
                      Compare
                    </label>
                    <div className="flex flex-1 flex-col gap-1.5 p-3">
                      <p>{priceBlock(it)}</p>
                      <p className="text-xs font-semibold text-zinc-300 truncate">{it.store_name}</p>
                      {it.rating ? <p><Stars rating={it.rating} count={it.review_count} /></p> : null}
                      <button type="button" onClick={() => setDetail(it)} className="text-left text-sm font-medium text-white hover:underline line-clamp-2">{it.title}</button>
                      <p className="text-xs text-zinc-300">{REGION_LABEL[it.store_region] ?? it.store_region}{stockWord(it) === "in" ? " · in stock" : ""}</p>
                      {it.item_id && groupOf[it.item_id] && (
                        <button type="button" onClick={() => setDetail(it)} className="text-left text-xs font-semibold text-accent hover:underline">Also sold by {groupOf[it.item_id].stores - 1} other {groupOf[it.item_id].stores - 1 === 1 ? "store" : "stores"}: see prices</button>
                      )}
                      <div className="mt-auto grid grid-cols-2 gap-2 pt-2">
                        <a href={safeHref(it.url)} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-10 items-center justify-center rounded-lg border border-white/25 px-2 py-2 text-[13px] text-zinc-200 hover:bg-white/5">Open store page</a>
                        {t === "done" && trackedInfo[it.url] ? (
                          <button type="button" onClick={() => setAlertFor(it.url)} className="inline-flex min-h-10 items-center justify-center gap-1 rounded-lg bg-white/10 border border-white/25 px-2 py-2 text-[13px] font-semibold text-zinc-200 hover:bg-white/15" title="Be told when the price falls or it is back in stock">
                            <Bell className="w-3.5 h-3.5" /> Set alert
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() => void track(it)}
                            disabled={t === "working" || t === "done"}
                            className="inline-flex min-h-10 items-center justify-center gap-1 rounded-lg bg-white/10 border border-white/25 px-2 py-2 text-[13px] font-semibold text-zinc-200 hover:bg-white/15 disabled:opacity-60"
                            title="Read this product's page and follow its price"
                          >
                            {trackIcon(it)}
                            {trackLabel(it)}
                          </button>
                        )}
                      </div>
                      {t === "done" && trackedInfo[it.url] && (
                        <p className="text-xs text-zinc-300">
                          Tracked at {money(trackedInfo[it.url].price, trackedInfo[it.url].currency)} · <Link href={`/products/${trackedInfo[it.url].productId}`} className="underline hover:text-white">Price history</Link>
                        </p>
                      )}
                      {t === "error" && trackError[it.url] && <p className="text-xs text-amber-300" role="status">{trackError[it.url]}</p>}
                    </div>
                  </li>
                );
              })}
            </ul>
            {shown.length > visible && <div ref={sentinel} className="h-10" aria-hidden="true" />}
            {shown.length > visible && (
              <div className="mt-4 text-center">
                <button type="button" onClick={() => setVisible((v) => v + PAGE)} className="px-5 py-2.5 rounded-xl border border-white/15 text-sm text-zinc-200 hover:bg-white/5">Show more ({shown.length - visible} left)</button>
              </div>
            )}
            {items.length > 0 && shown.length === 0 && <p className="mt-4 text-sm text-zinc-400">No product matches these filters.</p>}
            {!running && shownSearch.status !== "running" && items.length === 0 && !error && <p className="mt-4 text-sm text-zinc-400">No store returned a product for this search.</p>}
          </section>
        )}

        {!shownSearch && !error && !notice && (
          <div className="rounded-2xl border border-dashed border-white/10 p-10 text-center text-sm text-zinc-400">
            Type what you want and press Search. Nothing is asked until you press it.
          </div>
        )}

        {detail && (
          <div className="ph-fade-in fixed inset-0 z-[100] flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm" onClick={() => setDetail(null)}>
            <div ref={detailRef} tabIndex={-1} role="dialog" aria-modal="true" aria-label={detail.title} onClick={(e) => e.stopPropagation()} className="ph-pop-in relative w-full max-w-3xl max-h-[90vh] overflow-y-auto rounded-3xl border border-white/10 bg-[var(--surface,#111114)] p-5 sm:p-6">
              <button type="button" onClick={() => setDetail(null)} aria-label="Close" className="absolute top-4 right-4 p-2 rounded-full text-zinc-300 hover:bg-white/10"><X className="w-5 h-5" /></button>
              <div className="grid gap-5 sm:grid-cols-[320px_minmax(0,1fr)]">
                <span className="flex aspect-square w-full max-w-[320px] items-center justify-center overflow-hidden rounded-2xl bg-white border border-black/10 p-3">
                  <ResultImage url={detail.image_url} size={640} eager />
                </span>
                <div className="min-w-0">
                  <h2 className="text-lg font-bold text-white pr-10">{detail.title}</h2>
                  <p className="mt-2">{priceBlock(detail, true)}</p>
                  <p className="mt-1 text-xs text-zinc-400">Price as the store&apos;s search showed it, in {detail.currency || "the store's currency"}. It has not been checked against the product page.</p>
                  <dl className="mt-4 grid grid-cols-[110px_minmax(0,1fr)] gap-x-3 gap-y-2 text-sm">
                    <dt className="text-zinc-400">Store</dt><dd className="text-white">{detail.store_name} <span className="text-zinc-400">({detail.store_domain})</span></dd>
                    <dt className="text-zinc-400">Where</dt><dd className="text-white">{REGION_LABEL[detail.store_region] ?? detail.store_region}{detail.store_country ? ` · ${detail.store_country}` : ""}</dd>
                    <dt className="text-zinc-400">Stock</dt><dd className="text-white">{stockWord(detail) === "in" ? "In stock" : stockWord(detail) === "out" ? "Out of stock" : "The store's search did not say"}</dd>
                    {detail.kind === "accessory" && <><dt className="text-zinc-400">Kind</dt><dd className="text-white">Accessory (&ldquo;{detail.kind_reason}&rdquo; in the name)</dd></>}
                    <dt className="text-zinc-400">Found</dt><dd className="text-white">{when(detail.found_at)}, by searching &ldquo;{detail.query}&rdquo;</dd>
                    
                  </dl>
                  {detail.item_id && groupOf[detail.item_id] && (
                    <div className="mt-4 rounded-xl border border-white/10 bg-white/[0.03] p-3">
                      <h3 className="text-sm font-semibold text-white">The same product in {groupOf[detail.item_id].stores} stores</h3>
                      <p className="mt-0.5 text-xs text-zinc-300">Matched by name and model, not checked on each page. Open the store to be sure it is the same version.</p>
                      <button type="button" onClick={() => { const ids = groupOf[detail.item_id as string].item_ids.slice(0, 4); setPicked(ids); setDetail(null); setComparing(true); }} className="mt-2 inline-flex min-h-9 items-center rounded-lg border border-white/25 px-3 text-xs font-semibold text-zinc-200 hover:bg-white/5">Compare these {Math.min(4, groupOf[detail.item_id].item_ids.length)} side by side</button>
                      <ul className="mt-2 space-y-1.5">
                        {groupOf[detail.item_id].item_ids
                          .map((id) => itemById.get(id))
                          .filter((m): m is SearchItem => !!m)
                          .sort((a, b) => {
                            const pa = stockWord(a) === "out" || a.price == null ? null : convertPrice(a.price, a.currency || "USD", currency);
                            const pb = stockWord(b) === "out" || b.price == null ? null : convertPrice(b.price, b.currency || "USD", currency);
                            if (pa === null && pb === null) return 0;
                            if (pa === null) return 1;
                            if (pb === null) return -1;
                            return pa - pb;
                          })
                          .map((m) => (
                            <li key={m.item_id} className="flex items-center justify-between gap-3 text-sm">
                              <span className="min-w-0 break-words text-zinc-200">{m.store_name}</span>
                              <span className="flex shrink-0 items-center gap-3">
                                {priceBlock(m)}
                                <a href={safeHref(m.url)} target="_blank" rel="noopener noreferrer" aria-label={`Open store page of ${m.store_name} (opens in a new tab)`} className="text-xs text-zinc-300 underline hover:text-white">Open store page</a>
                              </span>
                            </li>
                          ))}
                      </ul>
                    </div>
                  )}
                  <div className="mt-5 flex flex-wrap items-center gap-2">
                    <a href={safeHref(detail.url)} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-accent text-[var(--pill-active-text)] text-sm font-bold hover:brightness-110">
                      Open store page <ExternalLink className="w-3.5 h-3.5" />
                    </a>
                    <button
                      type="button"
                      onClick={() => void track(detail)}
                      disabled={tracked[detail.url] === "working" || tracked[detail.url] === "done"}
                      className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl border border-white/15 text-sm text-zinc-200 hover:bg-white/5 disabled:opacity-60"
                    >
                      {trackIcon(detail)}
                      {trackLabel(detail)}
                    </button>
                    {tracked[detail.url] === "done" && trackedInfo[detail.url] && (
                      <>
                        <button type="button" onClick={() => { setAlertFor(detail.url); setDetail(null); }} className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl border border-white/15 text-sm text-zinc-200 hover:bg-white/5">
                          <Bell className="w-3.5 h-3.5" /> Set alert
                        </button>
                        <Link href={`/products/${trackedInfo[detail.url].productId}`} className="text-sm text-zinc-200 underline hover:text-white">Price history</Link>
                      </>
                    )}
                  </div>
                  {tracked[detail.url] === "error" && trackError[detail.url] && <p className="mt-3 text-sm text-amber-300" role="status">{trackError[detail.url]}</p>}
                </div>
              </div>
            </div>
          </div>
        )}
        {picked.length > 0 && !comparing && (
          <div className="ph-rise-in fixed inset-x-0 bottom-20 md:bottom-6 z-[90] mx-auto flex w-fit max-w-[92vw] items-center gap-3 rounded-full border border-white/20 bg-[var(--surface,#111114)] px-4 py-2.5 shadow-2xl" role="status">
            <span className="text-sm text-white">{picked.length} selected{picked.length >= 4 ? " (most you can compare)" : ""}</span>
            <button type="button" disabled={picked.length < 2} onClick={() => setComparing(true)} className="rounded-full bg-accent px-4 py-1.5 text-sm font-bold text-[var(--pill-active-text)] disabled:opacity-50">Compare</button>
            <button type="button" onClick={() => setPicked([])} className="text-sm text-zinc-300 underline hover:text-white">Clear</button>
          </div>
        )}
        {comparing && pickedItems.length >= 2 && <SearchCompare items={pickedItems} currency={currency} convertPrice={convertPrice} sameProduct={pickedSame} onClose={() => setComparing(false)} />}
        {alertFor && trackedInfo[alertFor] && (
          <SetAlertModal
            isOpen
            onClose={() => setAlertFor(null)}
            productId={trackedInfo[alertFor].productId}
            productName={trackedInfo[alertFor].title}
            currentPrice={trackedInfo[alertFor].price ?? undefined}
            currency={trackedInfo[alertFor].currency}
          />
        )}
      </main>
    </IOSPageTransition>
  );
}

export default function SearchPage() {
  return (
    <Suspense fallback={null}>
      <SearchPageInner />
    </Suspense>
  );
}
