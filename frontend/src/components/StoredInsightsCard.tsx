"use client";

import React, { useEffect, useState } from "react";
import { Download, Tags } from "lucide-react";
import { StoredInsights, downloadWithAuth, fetchStoredInsights } from "@/lib/api";
import { useCurrency } from "@/context/CurrencyContext";
import { fmt2 } from "@/lib/format";

/**
 * What the stored readings say beyond the price: volume tiers a store's page declared, the price with a coupon the page states, the review trend, the cost per
 * unit, and a price-match dossier download. Everything comes from stored data (no store is contacted); a block that has nothing to say is not drawn.
 */
export const StoredInsightsCard: React.FC<{ productId: number; listingCount: number }> = ({ productId, listingCount }) => {
  const { currency, currencySymbol } = useCurrency();
  const [data, setData] = useState<StoredInsights | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchStoredInsights(productId, currency)
      .then((r) => !cancelled && setData(r))
      .catch(() => !cancelled && setData(null));
    return () => {
      cancelled = true;
    };
  }, [productId, currency]);

  const money = (n: number | null | undefined) => (n === null || n === undefined ? "n/a" : `${currencySymbol}${fmt2(n)}`);
  if (!data) return null;
  const trend = data.review_trend;
  const showTrend = trend.available || trend.reviews_stored > 0;
  const canDossier = listingCount >= 2;
  const hasAny = data.volume_tiers.length > 0 || data.effective_prices.length > 0 || showTrend || data.unit_costs || canDossier;
  if (!hasAny) return null;

  return (
    <section className="mt-6" aria-labelledby="stored-insights-heading">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div className="flex items-center gap-2.5">
          <Tags className="w-5 h-5 text-accent" />
          <div>
            <h2 id="stored-insights-heading" className="text-xl font-bold tracking-tight text-white">Offer details &amp; evidence</h2>
            <p className="text-xs text-zinc-400">From readings already stored. Only what a store&apos;s own page states is shown; nothing is estimated.</p>
          </div>
        </div>
        {canDossier && (
          <button
            type="button"
            onClick={() =>
              downloadWithAuth(`/insights/product/${productId}/price-match?format=markdown&currency=${encodeURIComponent(currency)}`, `price-match-${productId}.md`).catch(
                (err) => window.alert(err instanceof Error ? err.message : String(err)),
              )
            }
            className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-lg text-xs font-bold bg-accent hover:brightness-110 text-[var(--pill-active-text)] transition"
          >
            <Download className="w-3.5 h-3.5" aria-hidden="true" /> Price comparison summary (download)
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {data.effective_prices.length > 0 && (
          <div className="rounded-2xl border border-white/10 bg-white/[0.02] p-5 space-y-3">
            <h3 className="text-sm font-bold text-white">Price with the store&apos;s stated coupon</h3>
            {data.effective_prices.map((e) => (
              <div key={e.url} className="text-sm">
                <p className="text-white">
                  <span className="font-semibold">{e.store}</span>: <span className="text-zinc-300 line-through">{money(e.listed_price_converted)}</span>{" "}
                  <span className="font-black text-emerald-400">{money(e.effective_price_converted)}</span>
                </p>
                <p className="text-xs text-zinc-300">
                  Only if the coupon applies{e.coupon_code ? ` (code ${e.coupon_code})` : ""}. The page says: &ldquo;{e.how_to_apply ?? "a coupon"}&rdquo;
                  {e.valid_until ? ` · valid until ${e.valid_until}` : ""}
                </p>
              </div>
            ))}
          </div>
        )}

        {data.volume_tiers.length > 0 && (
          <div className="rounded-2xl border border-white/10 bg-white/[0.02] p-5 space-y-3">
            <h3 className="text-sm font-bold text-white">Volume pricing (price per unit)</h3>
            {data.volume_tiers.map((v) => (
              <div key={v.url}>
                <p className="text-xs text-zinc-300 mb-1.5">
                  {v.store}
                  {v.min_order_quantity ? ` · minimum order ${v.min_order_quantity}` : ""}
                  {v.price_hidden_until_cart ? " · price shown only in the cart" : ""}
                </p>
                <div className="flex flex-wrap gap-2">
                  {v.tiers.map((t) => (
                    <div key={t.min_quantity} className="px-3 py-2 rounded-lg border border-white/10 bg-white/[0.04] text-xs font-mono">
                      <div className="text-zinc-300">{t.max_quantity ? (t.max_quantity === t.min_quantity ? `${t.min_quantity}` : `${t.min_quantity}–${t.max_quantity}`) : `${t.min_quantity}+`} units</div>
                      <div className="text-white text-sm">{money(t.unit_price_converted)}</div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}

        {showTrend && (
          <div className="rounded-2xl border border-white/10 bg-white/[0.02] p-5 space-y-2">
            <h3 className="text-sm font-bold text-white">Review trend</h3>
            {trend.available ? (
              <>
                <p className="text-sm text-white">
                  Last {trend.recent_days} days: <span className="font-black">{trend.recent_mean?.toFixed(2)}</span> stars ({trend.recent_count} reviews) · earlier:{" "}
                  <span className="font-black">{trend.older_mean?.toFixed(2)}</span> ({trend.older_count})
                </p>
                <p className={`text-sm font-semibold ${trend.verdict === "lower" ? "text-rose-400" : trend.verdict === "higher" ? "text-emerald-400" : "text-zinc-300"}`}>
                  {trend.verdict === "lower" ? "Recent reviews are clearly lower" : trend.verdict === "higher" ? "Recent reviews are clearly higher" : "No clear change"}
                  {trend.delta !== null ? ` (${trend.delta > 0 ? "+" : ""}${trend.delta.toFixed(2)})` : ""}
                </p>
              </>
            ) : (
              <p className="text-sm text-zinc-300">{trend.reason}</p>
            )}
          </div>
        )}

        {data.unit_costs && (
          <div className="rounded-2xl border border-white/10 bg-white/[0.02] p-5 space-y-2">
            <h3 className="text-sm font-bold text-white">Cost per unit (at {data.unit_costs.store}&apos;s price)</h3>
            {data.unit_costs.items.map((u) => (
              <p key={u.kind} className="text-sm text-white">
                <span className="font-black">{money(u.value)}</span> {u.label} <span className="text-xs text-zinc-300">(from &ldquo;{u.read_from}&rdquo; in the title)</span>
              </p>
            ))}
          </div>
        )}
      </div>
    </section>
  );
};
