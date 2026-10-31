"use client";

import React, { useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AutoHeight } from "@/components/AutoHeight";
import { useLiveRefresh } from "@/lib/liveSync";
import Link from "next/link";
import { Loader2, Scale, ExternalLink, CheckCircle2, AlertTriangle, XCircle, Search, RefreshCw, Zap } from "lucide-react";
import { compareStoreLinks, CompareResponse, fetchProducts, fetchProductDetail, ProductItem, ProductDetail } from "@/lib/api";
import { JobProgress } from "@/components/JobProgress";
import { useScrapeJob } from "@/hooks/useScrapeJob";
import { useSettings } from "@/context/SettingsContext";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";
import { ProductVsProductCompare } from "@/components/ProductVsProduct";

function PasteLinksCompare() {
  const { currency, currencySymbol } = useCurrency();
  const [text, setText] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CompareResponse | null>(null);

  const links = Array.from(new Set(text.split(/\s+/).map((l) => l.trim()).filter(Boolean)));
  // Amounts are in the display currency unless a currency code says otherwise (a page whose currency has no exchange rate is shown in its own).
  const money = (n: number | null | undefined, code?: string | null) =>
    n === null || n === undefined ? "—" : `${code && code !== currency ? getCurrencySymbol(code) : currencySymbol}${n.toFixed(2)}`;

  async function run(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      setResult(await compareStoreLinks(links, currency));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not compare these links.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <p className="text-sm text-zinc-400 max-w-2xl mb-6">
        Paste the links of what should be the same product at two to six stores. A link you already track uses its stored reading; any other page is read from the store when you press Compare (this contacts those stores). The matcher checks that they really are
        the same product, and the cheapest is shown. Nothing is saved.
      </p>

      <form onSubmit={run} className="rounded-2xl border border-white/10 bg-white/[0.02] p-5">
        <label htmlFor="links" className="block text-xs font-mono uppercase tracking-wider text-zinc-400 mb-2">
          One link per line
        </label>
        <textarea
          id="links"
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={5}
          placeholder={"https://www.store-a.com/product/…\nhttps://www.store-b.com/p/…"}
          className="w-full rounded-xl border border-white/10 bg-black/20 p-3 text-sm font-mono text-white placeholder-zinc-500 focus:outline-none focus:border-accent"
        />
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <span className="text-xs text-zinc-400">{links.length} link{links.length === 1 ? "" : "s"} · prices shown in {currency}</span>
          <button
            type="submit"
            disabled={loading || links.length < 2 || links.length > 6}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-bold bg-accent hover:brightness-110 text-[var(--pill-active-text)] disabled:opacity-50 transition"
          >
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
            {loading ? "Reading the pages… this can take up to a minute" : "Compare"}
          </button>
        </div>
        {links.length > 6 && <p className="mt-2 text-xs text-rose-400">At most six links.</p>}
      </form>

      {error && <p className="mt-4 text-sm text-rose-400">{error}</p>}

      {result && (
        <div className="mt-6 space-y-4">
          <div className="rounded-2xl border border-white/10 bg-white/[0.02] p-5 text-sm">
            {result.summary.cheapest_url ? (
              <>
                <p className="text-white">
                  Cheapest: <span className="font-bold">{money(result.summary.cheapest_price, result.summary.display_currency)}</span> — {result.rows.find((r) => r.url === result.summary.cheapest_url)?.store_domain}
                </p>
                <p className="mt-1 text-zinc-400 text-xs">
                  Spread between the stores: {money(result.summary.spread_amount, result.summary.display_currency)} ({result.summary.spread_percent}%).
                  {result.summary.shipping_unstated_for ? ` Shipping is not stated by ${result.summary.shipping_unstated_for} store page(s), so it is not included.` : ""}
                  {result.summary.cheapest_landed_url && result.summary.cheapest_landed_url !== result.summary.cheapest_url ? " Counting shipping, a different store is cheapest." : ""}
                </p>
              </>
            ) : (
              <p className="text-zinc-300">
                {result.summary.read} page(s) read, {result.summary.comparable} comparable. At least two readable pages of the same product are needed to name a cheapest.
              </p>
            )}
          </div>

          <div className="rounded-2xl border border-white/10 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-[11px] font-mono uppercase tracking-wider text-zinc-400">
                  <th className="px-5 py-2.5">Store / product</th>
                  <th className="px-3 py-2.5 text-right">Price</th>
                  <th className="px-3 py-2.5 text-right">Shipping</th>
                  <th className="px-3 py-2.5 text-right">With shipping</th>
                  <th className="px-5 py-2.5">Same product?</th>
                </tr>
              </thead>
              <tbody>
                {result.rows.map((r) => (
                  <tr key={r.url} className={`border-t border-white/5 ${r.url === result.summary.cheapest_url ? "bg-emerald-500/5" : ""}`}>
                    <td className="px-5 py-3">
                      <div className="text-white font-medium">{r.store_domain}</div>
                      <div className="text-xs text-zinc-400 max-w-xs truncate">{r.ok ? r.title : r.error}</div>
                      <a href={r.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs text-accent hover:underline">
                        Open <ExternalLink className="w-3 h-3" />
                      </a>
                      {r.from_stored && <div className="text-[11px] text-zinc-500">Stored on {r.stored_at ? new Date(r.stored_at).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }) : "an earlier check"}, not read now</div>}
                    </td>
                    <td className="px-3 py-3 text-right font-mono text-white">{r.ok ? (r.price_converted != null ? money(r.price_converted) : money(r.price, r.currency)) : "—"}</td>
                    <td className="px-3 py-3 text-right font-mono text-zinc-300">{r.ok ? (r.shipping_stated ? (r.shipping_converted != null ? money(r.shipping_converted) : money(r.shipping, r.currency)) : <span className="text-zinc-400">not stated</span>) : "—"}</td>
                    <td className="px-3 py-3 text-right font-mono text-zinc-300">{r.ok ? (r.landed_converted != null ? money(r.landed_converted) : r.landed != null ? money(r.landed, r.currency) : "—") : "—"}</td>
                    <td className="px-5 py-3 text-xs">
                      {!r.ok ? (
                        <span className="inline-flex items-center gap-1 text-zinc-400"><XCircle className="w-3.5 h-3.5" /> Could not read a price</span>
                      ) : r.same_product ? (
                        <span className="inline-flex items-center gap-1 text-emerald-400"><CheckCircle2 className="w-3.5 h-3.5" /> Yes</span>
                      ) : (
                        <span className="inline-flex items-start gap-1 text-amber-400"><AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" /> Different: {r.difference}</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}


const STOCK_LABELS: Record<string, string> = {
  third_party_only: "Not sold by this store",
  coming_soon: "Available soon",
  preorder: "Pre-order",
  backorder: "Back-order",
};

const ago = (iso?: string | null) => {
  if (!iso) return "date unknown";
  const t = Date.parse(iso);
  if (!Number.isFinite(t)) return "date unknown";
  const min = Math.max(0, Math.round((Date.now() - t) / 60000));
  if (min < 2) return "just now";
  if (min < 60) return `${min} min ago`;
  if (min < 1440) return `${Math.round(min / 60)} h ago`;
  return `${Math.round(min / 1440)} days ago`;
};

/** The stores PriceHound already tracks for one product, side by side: what it holds, with the date each price was read. No waiting, no scraping. */
function TrackedCompare() {
  const { currency, currencySymbol } = useCurrency();
  const { themeConfig } = useSettings();
  const [products, setProducts] = useState<ProductItem[] | null>(null);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const [detail, setDetail] = useState<ProductDetail | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchProducts(currency)
      .then((r) => {
        if (cancelled) return;
        // products tracked at more than one store are the useful ones to compare; list them first
        setProducts([...r.products].sort((a, b) => (b.store_count || 0) - (a.store_count || 0)));
      })
      .catch((e) => !cancelled && setLoadError(e instanceof Error ? e.message : "Could not load your products."));
    return () => {
      cancelled = true;
    };
  }, [currency]);

  const reload = React.useCallback(() => {
    if (selected !== null) fetchProductDetail(selected, currency, true).then(setDetail).catch(() => {});
  }, [selected, currency]);

  // follows changes made anywhere else (tracking, removing, sizes, re-reads) without a reload
  useLiveRefresh(() => {
    fetchProducts(currency, undefined, undefined, true)
      .then((r) => setProducts([...r.products].sort((a, b) => (b.store_count || 0) - (a.store_count || 0))))
      .catch(() => {});
    reload();
  });

  useEffect(() => {
    if (selected === null) return;
    let cancelled = false;
    fetchProductDetail(selected, currency)
      .then((d) => !cancelled && setDetail(d))
      .catch(() => !cancelled && setDetail(null));
    return () => {
      cancelled = true;
    };
  }, [selected, currency]);

  const refreshWhileRunning = (event: { type: string }) => {
    if (["store_done", "store_found", "finished"].includes(event.type)) reload();
  };
  const rescrape = useScrapeJob(selected ?? 0, "rescrape", refreshWhileRunning);
  const discover = useScrapeJob(selected ?? 0, "discover", refreshWhileRunning);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = products ?? [];
    return (q ? list.filter((p) => `${p.title} ${p.brand ?? ""}`.toLowerCase().includes(q)) : list).slice(0, 40);
  }, [products, query]);

  const rows = useMemo(() => {
    if (!detail) return [];
    const withPrice = detail.listings.filter((l) => (l.converted_price ?? 0) > 0);
    const best = Math.min(...withPrice.filter((l) => l.in_stock).map((l) => l.converted_price as number), Infinity);
    return [...detail.listings]
      .sort((a, b) => Number(b.in_stock) - Number(a.in_stock) || (a.converted_price ?? Infinity) - (b.converted_price ?? Infinity))
      .map((l) => ({ l, best, gap: l.in_stock && l.converted_price && Number.isFinite(best) ? ((l.converted_price - best) / best) * 100 : null }));
  }, [detail]);

  return (
    <div>
      <p className="text-sm text-zinc-400 max-w-2xl mb-5">
        Pick a product you track to see every store PriceHound holds for it, side by side, with the date each price was read. Nothing is fetched until you ask for a refresh.
      </p>

      <div className="grid grid-cols-1 lg:grid-cols-[18rem_1fr] gap-5">
        <div className="rounded-2xl border border-white/10 bg-white/[0.02] p-3 h-fit">
          <div className="flex items-center gap-2 rounded-xl border border-white/10 bg-black/20 px-3 py-2 mb-2">
            <Search className="w-4 h-4 text-zinc-500" />
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search your products" aria-label="Search your tracked products" className="bg-transparent text-sm text-white placeholder-zinc-500 focus:outline-none w-full" />
          </div>
          {loadError && <p className="text-xs text-rose-400 px-1 py-2">{loadError}</p>}
          {!products && !loadError && <p className="text-xs text-zinc-500 px-1 py-2">Loading your products...</p>}
          <ul className="max-h-[28rem] overflow-y-auto space-y-1">
            {shown.map((p) => (
              <li key={p.id}>
                <button
                  type="button"
                  onClick={() => setSelected(p.id)}
                  className={`w-full text-left rounded-lg px-3 py-2 text-xs transition ${selected === p.id ? "bg-white/10 text-white" : "text-zinc-300 hover:bg-white/5"}`}
                >
                  <span className="block truncate font-medium">{p.title}</span>
                  <span className="text-[11px] text-zinc-500">{p.store_count || 1} store{(p.store_count || 1) === 1 ? "" : "s"}</span>
                </button>
              </li>
            ))}
            {products && shown.length === 0 && <li className="text-xs text-zinc-500 px-3 py-2">No product matches.</li>}
          </ul>
        </div>

        <div>
          {selected === null && <div className="rounded-2xl border border-dashed border-white/10 p-10 text-center text-sm text-zinc-400">Choose a product on the left.</div>}
          {selected !== null && detail && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <h2 className="text-lg font-bold text-white truncate">{detail.title}</h2>
                  <Link href={`/products/${detail.id}`} className="text-xs text-accent hover:underline">Open the full product page</Link>
                </div>
                <div className="flex gap-2">
                  <button type="button" onClick={() => void rescrape.start()} disabled={rescrape.running} className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold border ${themeConfig.accentBorder} ${themeConfig.accentText} disabled:opacity-50`}>
                    <RefreshCw className={`w-3.5 h-3.5 ${rescrape.running ? "animate-spin" : ""}`} /> Refresh these prices
                  </button>
                  <button type="button" onClick={() => void discover.start()} disabled={discover.running} className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold border ${themeConfig.accentBorder} ${themeConfig.accentText} disabled:opacity-50`}>
                    <Zap className="w-3.5 h-3.5" /> Find more stores
                  </button>
                </div>
              </div>

              <JobProgress kind="rescrape" job={rescrape.job} events={rescrape.events} running={rescrape.running} finishedWhileAway={rescrape.finishedWhileAway} error={rescrape.error} accentText={themeConfig.accentText} accentBorder={themeConfig.accentBorder} onCancel={() => void rescrape.cancel()} onDismiss={rescrape.dismiss} />
              <JobProgress kind="discover" job={discover.job} events={discover.events} running={discover.running} finishedWhileAway={discover.finishedWhileAway} error={discover.error} accentText={themeConfig.accentText} accentBorder={themeConfig.accentBorder} onCancel={() => void discover.cancel()} onDismiss={discover.dismiss} />

              {rows.length < 2 && (
                <p className="text-sm text-amber-300">Only {rows.length} store is tracked for this product, so there is nothing to compare yet. &ldquo;Find more stores&rdquo; searches for the same product elsewhere.</p>
              )}

              <div className="rounded-2xl border border-white/10 overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-left text-[11px] font-mono uppercase tracking-wider text-zinc-400">
                      <th className="px-5 py-2.5">Store</th>
                      <th className="px-3 py-2.5 text-right">Price ({currency})</th>
                      <th className="px-3 py-2.5 text-right">Shipping</th>
                      <th className="px-3 py-2.5">Status</th>
                      <th className="px-5 py-2.5">Price read</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map(({ l, gap }) => (
                      <tr key={l.id} className={`border-t border-white/5 ${gap === 0 ? "bg-emerald-500/5" : ""}`}>
                        <td className="px-5 py-3">
                          <div className="text-white font-medium">{l.store_name}</div>
                          <a href={l.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs text-accent hover:underline">Open <ExternalLink className="w-3 h-3" /></a>
                        </td>
                        <td className="px-3 py-3 text-right font-mono">
                          {l.converted_price ? (
                            <>
                              <div className={l.in_stock === false ? "text-zinc-500 line-through" : "text-white"}>{currencySymbol}{l.converted_price.toFixed(2)}</div>
                              {l.native_currency && l.native_currency !== currency && l.native_price ? <div className="text-[11px] text-zinc-500">{l.native_currency} {l.native_price.toFixed(2)}</div> : null}
                              {gap === 0 ? <div className="text-[11px] text-emerald-400">Lowest in stock</div> : gap !== null ? <div className="text-[11px] text-amber-400">+{gap.toFixed(0)}%</div> : null}
                            </>
                          ) : (
                            <span className="text-zinc-500">—</span>
                          )}
                        </td>
                        <td className="px-3 py-3 text-right font-mono text-zinc-300">
                          {l.shipping_cost === null || l.shipping_cost === undefined ? <span className="text-zinc-500 text-xs">not stated</span> : l.shipping_cost === 0 ? "Free" : `${l.native_currency || ""} ${l.shipping_cost.toFixed(2)}`}
                        </td>
                        <td className="px-3 py-3 text-xs">
                          {l.in_stock ? <span className="text-emerald-400">In stock</span> : l.in_stock === false ? <span className="text-amber-400">{STOCK_LABELS[l.availability_detail ?? ""] ?? "Out of stock"}</span> : <span className="text-zinc-400">Stock unknown</span>}
                          {l.in_stock === false && l.availability_detail === "third_party_only" && l.other_offer_price ? <div className="text-zinc-400">Third-party from {l.native_currency || ""} {l.other_offer_price.toLocaleString()}</div> : null}
                        </td>
                        <td className="px-5 py-3 text-xs text-zinc-400">
                          {ago(l.last_scraped_at)}
                          {l.scrape_error ? <div className="text-amber-400">last attempt failed</div> : null}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default function ComparePage() {
  const [tab, setTab] = useState<"products" | "tracked" | "links">("products");
  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
      <div className="flex items-center gap-3 mb-4">
        <Scale className="w-6 h-6 text-accent" />
        <h1 className="text-3xl font-bold tracking-tight text-white">Compare</h1>
      </div>
      <div className="relative inline-flex rounded-full border border-[var(--border)] bg-[var(--pill-bg)] p-1 mb-6" role="tablist">
        {([["products", "Product vs product"], ["tracked", "Stores of one product"], ["links", "Paste store links"]] as const).map(([id, label]) => (
          <button key={id} type="button" role="tab" aria-selected={tab === id} onClick={() => setTab(id)} className={`relative px-4 py-1.5 rounded-full text-xs font-semibold transition-colors ${tab === id ? "text-[var(--pill-active-text)]" : "text-zinc-400 hover:text-white"}`}>
            {tab === id && <motion.span layoutId="compare-tab-pill" transition={{ type: "spring", stiffness: 420, damping: 36 }} className="absolute inset-0 rounded-full bg-[var(--pill-active-bg)]" />}
            <span className="relative">{label}</span>
          </button>
        ))}
      </div>
      <AutoHeight swapKey={tab}>
        <AnimatePresence mode="popLayout" initial={false}>
          <motion.div
            key={tab}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.28, ease: [0.32, 0.72, 0, 1] }}
          >
            {tab === "products" ? <ProductVsProductCompare /> : tab === "tracked" ? <TrackedCompare /> : <PasteLinksCompare />}
          </motion.div>
        </AnimatePresence>
      </AutoHeight>
    </div>
  );
}
