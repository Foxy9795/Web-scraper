"use client";

import React, { useState } from "react";
import { Loader2, Layers, ExternalLink } from "lucide-react";
import { fetchProductVariants, VariantsResponse } from "@/lib/api";
import { useCurrency } from "@/context/CurrencyContext";

/**
 * The sizes / colours / storage options the store's own page declares, with price and stock per option where the page states them.
 * Loaded on request (one fetch of the store page), so opening a product stays fast.
 */
export const VariantMatrixCard: React.FC<{ productId: number }> = ({ productId }) => {
  const { currency, currencySymbol } = useCurrency();
  const [data, setData] = useState<VariantsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      setData(await fetchProductVariants(productId, currency));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load variants.");
    } finally {
      setLoading(false);
    }
  }

  const money = (n: number | null | undefined) => (n === null || n === undefined ? "—" : `${currencySymbol}${n.toFixed(2)}`);
  const stockLabel = (v: boolean | null) => (v === null ? <span className="text-zinc-400">Not stated</span> : v ? <span className="text-emerald-400">In stock</span> : <span className="text-rose-400">Out of stock</span>);

  return (
    <section className="mt-12">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div className="flex items-center gap-2.5">
          <Layers className="w-5 h-5 text-accent" />
          <div>
            <h2 className="text-xl font-bold tracking-tight text-white">Variants</h2>
            <p className="text-xs text-zinc-400">Sizes, colours and options, with the price and stock each one shows on the store&apos;s page.</p>
          </div>
        </div>
        {!data && (
          <button
            type="button"
            onClick={load}
            disabled={loading}
            className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-lg text-xs font-bold bg-accent hover:brightness-110 text-[var(--pill-active-text)] disabled:opacity-50 transition"
          >
            {loading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : null}
            {loading ? "Reading the store page…" : "Load variants"}
          </button>
        )}
      </div>

      {error && <p className="text-xs text-rose-400">{error}</p>}

      {data?.extras && (data.extras.volume_tiers.length > 0 || data.extras.min_order_quantity || data.extras.price_hidden_until_cart) && (
        <div className="mb-4 rounded-2xl border border-white/10 bg-white/[0.02] p-5 space-y-3">
          <h3 className="text-sm font-bold text-white">Offer details on the store&apos;s page</h3>
          {data.extras.price_hidden_until_cart && (
            <p className="text-xs text-amber-400">The store hides its price until you add the item to the cart (&ldquo;{data.extras.price_hidden_until_cart}&rdquo;), so the price shown here may not be the real one.</p>
          )}
          {data.extras.min_order_quantity && <p className="text-xs text-zinc-300">Minimum order: {data.extras.min_order_quantity} units.</p>}
          {data.extras.volume_tiers.length > 0 && (
            <div>
              <p className="text-[11px] font-mono uppercase tracking-wider text-zinc-400 mb-2">Volume discounts (price per unit)</p>
              <div className="flex flex-wrap gap-2">
                {data.extras.volume_tiers.map((t) => (
                  <div key={t.min_quantity} className="px-3 py-2 rounded-lg border border-white/10 bg-white/[0.04] text-xs font-mono">
                    <div className="text-zinc-400">{t.max_quantity ? (t.max_quantity === t.min_quantity ? `${t.min_quantity}` : `${t.min_quantity}–${t.max_quantity}`) : `${t.min_quantity}+`} units</div>
                    <div className="text-white text-sm">{money(t.unit_price_converted)}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {data && !data.has_variants && (
        <div className="rounded-2xl p-6 border border-white/10 bg-white/[0.02] text-sm text-zinc-300">
          This page does not declare any variants: it is a single-option product, or the store does not publish its options in the page.
        </div>
      )}

      {data && data.has_variants && data.variants && (
        <div className="rounded-2xl border border-white/10 overflow-hidden">
          <div className="px-5 py-3 border-b border-white/10 text-xs font-mono text-zinc-400 flex flex-wrap gap-x-5 gap-y-1">
            <span>{data.total_variants} variants</span>
            {data.min_price_converted != null && (
              <span>
                {data.min_price_converted === data.max_price_converted ? money(data.min_price_converted) : `${money(data.min_price_converted)} – ${money(data.max_price_converted)}`}
              </span>
            )}
            {data.in_stock_variants != null && <span>{data.in_stock_variants} in stock</span>}
            {data.source === "amazon_twister" && <span>Amazon does not show per-option prices on the page</span>}
            {data.currency_from_listing && <span>Currency taken from the tracked listing</span>}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-[11px] font-mono uppercase tracking-wider text-zinc-400">
                  <th className="px-5 py-2.5">Option</th>
                  <th className="px-3 py-2.5">SKU</th>
                  <th className="px-3 py-2.5 text-right">Price</th>
                  <th className="px-5 py-2.5 text-right">Stock</th>
                </tr>
              </thead>
              <tbody>
                {data.variants.map((v, i) => (
                  <tr key={`${v.variant_id}-${i}`} className="border-t border-white/5">
                    <td className="px-5 py-3 text-white">
                      {Object.keys(v.options).length ? (
                        <span className="flex flex-wrap gap-1.5">
                          {Object.entries(v.options).map(([k, val]) => (
                            <span key={k} className="px-2 py-0.5 rounded-md border border-white/10 bg-white/[0.04] text-xs">
                              <span className="text-zinc-400">{k}:</span> {val}
                            </span>
                          ))}
                        </span>
                      ) : (
                        v.title || "—"
                      )}
                    </td>
                    <td className="px-3 py-3 font-mono text-xs text-zinc-400">{v.sku || "—"}</td>
                    <td className="px-3 py-3 text-right font-mono">
                      <div className="text-white">{money(v.price_converted)}</div>
                      {v.original_price_converted != null && v.price_converted != null && v.original_price_converted > v.price_converted && (
                        <div className="text-xs text-zinc-400 line-through">{money(v.original_price_converted)}</div>
                      )}
                    </td>
                    <td className="px-5 py-3 text-right text-xs font-mono">{stockLabel(v.in_stock)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="px-5 py-3 border-t border-white/10 text-xs">
            <a href={data.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1.5 text-accent hover:underline">
              Open the store page <ExternalLink className="w-3 h-3" />
            </a>
          </div>
        </div>
      )}
    </section>
  );
};
