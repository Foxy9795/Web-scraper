"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeftRight, RefreshCw, Search } from "lucide-react";
import { ProductItem, ProductVsProduct, SpecRow, compareProductSpecs, fetchProducts } from "@/lib/api";
import { useCurrency } from "@/context/CurrencyContext";
import { ProductImage } from "@/components/ProductImage";
import { fmt2 } from "@/lib/format";

/** A search box that lists the tracked products matching what is typed; picking one fills the box. */
function Picker({ label, products, value, onPick, exclude }: { label: string; products: ProductItem[]; value: ProductItem | null; onPick: (p: ProductItem) => void; exclude?: number | null }) {
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const close = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);
  const matches = useMemo(() => {
    const words = text.toLowerCase().split(/\s+/).filter(Boolean);
    return products.filter((p) => p.id !== exclude && words.every((w) => p.title.toLowerCase().includes(w))).slice(0, 30);
  }, [products, text, exclude]);
  return (
    <div ref={box} className="relative flex-1 min-w-[15rem]">
      <label className="block text-[11px] font-mono uppercase tracking-wider text-zinc-400 mb-1.5">{label}</label>
      <div className="relative">
        <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-zinc-400" />
        <input
          value={open ? text : value?.title ?? text}
          onFocus={() => {
            setText("");
            setOpen(true);
          }}
          onChange={(e) => {
            setText(e.target.value);
            setOpen(true);
          }}
          placeholder="Type part of a product name..."
          aria-label={label}
          className="w-full rounded-xl border border-white/10 bg-black/20 pl-9 pr-3 py-2.5 text-sm text-white placeholder-zinc-500 focus:outline-none focus:border-accent"
        />
      </div>
      {open && (
        <ul className="absolute z-20 mt-1 w-full max-h-72 overflow-y-auto rounded-xl border border-white/10 shadow-xl py-1" style={{ background: "var(--surface-elevated, #18181b)" }} role="listbox">
          {matches.length === 0 && <li className="px-3 py-2 text-xs text-zinc-400">No tracked product matches.</li>}
          {matches.map((p) => (
            <li key={p.id}>
              <button
                type="button"
                role="option"
                aria-selected={value?.id === p.id}
                onClick={() => {
                  onPick(p);
                  setOpen(false);
                  setText("");
                }}
                className="w-full text-left px-3 py-2 text-sm text-white hover:bg-white/5 truncate"
                title={p.title}
              >
                {p.title}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** What other stores state for the same specification, when it differs from the shown value: small and quiet, never a second headline value. */
function AltValues({ alt }: { alt?: { value: string; source?: string | null }[] }) {
  if (!alt || alt.length === 0) return null;
  return (
    <span className="block text-[11px] text-zinc-500 leading-snug">
      {alt.slice(0, 3).map((x, i) => (
        <span key={`${x.source ?? ""}-${i}`} className="block truncate" title={`${x.value}${x.source ? ` (${x.source})` : ""}`}>
          {x.source ? `${x.source}: ` : "other store: "}
          {x.value}
        </span>
      ))}
    </span>
  );
}

/** Two different tracked products compared on every specification their stores state, with the price of each. */
export function ProductVsProductCompare() {
  const { currency, currencySymbol } = useCurrency();
  const [products, setProducts] = useState<ProductItem[]>([]);
  const [a, setA] = useState<ProductItem | null>(null);
  const [b, setB] = useState<ProductItem | null>(null);
  const [result, setResult] = useState<ProductVsProduct | null>(null);
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [onlyDifferent, setOnlyDifferent] = useState(false);

  useEffect(() => {
    let cancelled = false;
    fetchProducts(currency)
      .then((r) => !cancelled && setProducts(r.products))
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [currency]);

  const run = async (refresh = false) => {
    if (!a || !b) return;
    setLoading(true);
    setRefreshing(refresh);
    setError(null);
    try {
      setResult(await compareProductSpecs(a.id, b.id, currency, refresh));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not compare these products.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  const isSame = (r: SpecRow) => (r.status ? r.status === "same" : r.same === true);
  const rows = (result?.specs ?? []).filter((r) => !onlyDifferent || !isSame(r));
  const storedOn = (iso?: string | null) => {
    const t = iso ? Date.parse(iso) : NaN;
    return Number.isFinite(t) ? new Date(t).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }) : null;
  };
  // Offered only when there is something to fetch: no store page was ever read for a product, or the stored copy is old.
  const canRefresh = Boolean(result && (result.needs_fetch || result.stale));
  const price = (p: ProductVsProduct["a"]) => (p.best_price === null ? "no price" : `${currencySymbol}${fmt2(p.best_price)}`);

  return (
    <div>
      <p className="text-sm text-zinc-400 max-w-2xl mb-6">
        Pick two different products. Every specification either one states, as already stored from the pages of the stores that sell it, is lined up with differences first. Values are compared as numbers with units (0.8 kg equals 800 g). If a figure comes only from the product&apos;s title, that is written under it. A row a product does not state shows a dash.
      </p>
      <div className="rounded-2xl border border-white/10 bg-white/[0.02] p-5 flex flex-wrap items-end gap-4">
        <Picker label="First product" products={products} value={a} onPick={setA} exclude={b?.id} />
        <ArrowLeftRight className="w-5 h-5 text-zinc-500 mb-3 hidden sm:block" aria-hidden="true" />
        <Picker label="Second product" products={products} value={b} onPick={setB} exclude={a?.id} />
        <button
          type="button"
          disabled={!a || !b || loading}
          onClick={() => void run()}
          className="px-5 py-2.5 rounded-xl text-sm font-bold bg-accent text-[var(--pill-active-text)] hover:brightness-110 disabled:opacity-50 inline-flex items-center gap-2"
        >
          {loading && <span className="ph-spin inline-block w-4 h-4" aria-hidden="true" />}
          {loading ? (refreshing ? "Reading the store pages…" : "Comparing…") : "Compare"}
        </button>
      </div>
      {error && <p className="mt-4 text-sm text-rose-400">{error}</p>}

      {result && (
        <div className="mt-6 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {([result.a, result.b] as const).map((p, i) => (
              <div key={p.id} className="rounded-2xl border border-white/10 bg-white/[0.02] p-4 flex gap-4 items-start">
                <div className="w-20 h-20 rounded-xl overflow-hidden bg-white/5 shrink-0">
                  <ProductImage src={p.image_url ?? undefined} alt={p.title} maxWidth={200} containerClassName="w-full h-full flex items-center justify-center p-1 relative" />
                </div>
                <div className="min-w-0">
                  <p className="text-[11px] font-mono uppercase tracking-wider text-zinc-500">{i === 0 ? "First" : "Second"}</p>
                  <p className="text-sm font-semibold text-white leading-snug line-clamp-3" title={p.title}>{p.title}</p>
                  <p className="mt-1 text-lg font-black text-white">
                    {price(p)}
                    <span className="ml-2 text-xs font-normal text-zinc-400">{p.best_store ? `at ${p.best_store}` : ""}</span>
                  </p>
                  {p.unit_costs && p.unit_costs.length > 0 && (
                    <p className="text-xs text-zinc-300" title="Worked out from the figures the title states, at this price">
                      {p.unit_costs.map((u) => `${currencySymbol}${fmt2(u.value)} ${u.label}`).join(" · ")}
                    </p>
                  )}
                  <p className="text-[11px] text-zinc-500">
                    {p.spec_count} specifications
                    {p.spec_sources.length ? ` · read from ${p.spec_sources.join(", ")}` : " · no store page has been read for these yet, so only the title and record are shown"}
                  </p>
                  {storedOn(p.stored_at) && p.spec_sources.length > 0 && <p className="text-[11px] text-zinc-500">Stored on {storedOn(p.stored_at)}</p>}
                </div>
              </div>
            ))}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-zinc-400">
            <span>
              {result.summary.compared} compared · <span className="text-amber-600 font-semibold">{result.summary.different} different</span> · {result.summary.same} the same · {result.summary.only_a} only on
              the first · {result.summary.only_b} only on the second
            </span>
            <span className="flex items-center gap-3">
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input type="checkbox" checked={onlyDifferent} onChange={(e) => setOnlyDifferent(e.target.checked)} /> Only differences
              </label>
              {canRefresh && (
                <button type="button" onClick={() => void run(true)} disabled={loading} className="inline-flex items-center gap-1.5 hover:text-white">
                  <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? "animate-spin" : ""}`} /> Refresh from stores
                </button>
              )}
            </span>
          </div>

          <div className="rounded-2xl border border-white/10 overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-[11px] font-mono uppercase tracking-wider text-zinc-400">
                  <th className="px-5 py-2.5 w-1/4">Specification</th>
                  <th className="px-3 py-2.5 w-[37.5%]">First</th>
                  <th className="px-3 py-2.5 w-[37.5%]">Second</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.name} className={`border-t border-white/5 align-top ${r.same === false ? "bg-amber-500/[0.06]" : ""}`}>
                    <td className="px-5 py-2.5 text-zinc-300">{r.name}</td>
                    <td className="px-3 py-2.5 text-white">
                      {r.a ?? <span className="text-zinc-600">—</span>}
                      {r.a !== null && r.a_source?.startsWith("the ") && <span className="block text-[11px] text-zinc-500">from {r.a_source}</span>}
                      <AltValues alt={r.a_alt} />
                    </td>
                    <td className="px-3 py-2.5 text-white">
                      {r.b ?? <span className="text-zinc-600">—</span>}
                      {r.b !== null && r.b_source?.startsWith("the ") && <span className="block text-[11px] text-zinc-500">from {r.b_source}</span>}
                      <AltValues alt={r.b_alt} />
                    </td>
                  </tr>
                ))}
                {rows.length === 0 && (
                  <tr>
                    <td colSpan={3} className="px-5 py-6 text-center text-zinc-500">
                      {onlyDifferent ? "No differing specification." : "Neither product has a specification to show."}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
