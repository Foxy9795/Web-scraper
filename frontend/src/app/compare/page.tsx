"use client";

import React, { useState } from "react";
import { Loader2, Scale, ExternalLink, CheckCircle2, AlertTriangle, XCircle } from "lucide-react";
import { compareStoreLinks, CompareResponse } from "@/lib/api";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";

export default function ComparePage() {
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
    <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
      <div className="flex items-center gap-3 mb-2">
        <Scale className="w-6 h-6 text-accent" />
        <h1 className="text-3xl font-bold tracking-tight text-white">Compare store links</h1>
      </div>
      <p className="text-sm text-zinc-400 max-w-2xl mb-6">
        Paste the links of what should be the same product at two to six stores. Each page is read the same verified way as a tracked product, the matcher checks that they really are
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
                {result.summary.note || `${result.summary.read} page(s) read, ${result.summary.comparable} comparable. At least two readable pages of the same product are needed to name a cheapest.`}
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
                      <div className="text-xs text-zinc-400 max-w-sm">{r.ok ? r.title : r.error}</div>
                      <a href={r.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs text-accent hover:underline">
                        Open <ExternalLink className="w-3 h-3" />
                      </a>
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
                        <span className="inline-flex items-start gap-1 text-amber-400"><AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" /> {r.difference}</span>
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
