"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, MapPin, RotateCcw, Star, Truck } from "lucide-react";
import { StoreListing, createAddress } from "@/lib/api";
import { ThreeFeeResponse, fetchThreeFee } from "@/lib/delivery";
import { ThemedSelect } from "@/components/ThemedSelect";
import { OpenStoreButton } from "@/components/OpenStoreButton";
import { needsOwnerBrowser } from "@/lib/listingStatus";
import { ThreeFeeTable, WeightLine } from "@/components/ThreeFeeTable";
import { conditionLabel } from "@/lib/condition";
import { fmt2 } from "@/lib/format";
import { useAddresses } from "@/context/AddressContext";
import { POSTAL_HINT, allCountries } from "@/lib/countries";

interface Props {
  productId: number;
  listings: StoreListing[];
}

const COUNTRIES = allCountries();

const marketOf = (l: StoreListing, country?: string | null) => (country && l.market ? l.market[country] : undefined);

const readAt = (iso?: string | null) => {
  if (!iso) return "";
  const t = Date.parse(iso);
  if (!Number.isFinite(t)) return "";
  const age = Date.now() - t;
  const stamp = new Date(t).toLocaleString("en-US", { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" });
  return age > 3 * 86400_000 ? `${stamp} (old: press Re-scrape to read it again)` : stamp;
};

const seen = (iso?: string | null) => {
  if (!iso) return "";
  const t = Date.parse(iso);
  return Number.isFinite(t) ? new Date(t).toLocaleDateString(undefined, { day: "numeric", month: "short" }) : "";
};

/**
 * Per store: what the page said about delivery to the location set in YOUR browser, the return window and reviews the store states; and what it would cost to get the
 * product to a saved address, direct or through the shipping options you entered. Everything is a figure a store stated (for your country where it could be read that way) or one you typed; nothing is estimated.
 */
export function DeliveryShippingCard({ productId, listings }: Props) {
  const { addresses, active, setActiveId, loaded, reload } = useAddresses();
  const [adding, setAdding] = useState(false);
  const [pin, setPin] = useState("");
  const [country, setCountry] = useState("IN");
  const [addError, setAddError] = useState<string | null>(null);
  const showForm = adding || (loaded && addresses.length === 0);

  const addHere = async (e: React.FormEvent) => {
    e.preventDefault();
    setAddError(null);
    try {
      const saved = await createAddress({ label: addresses.length === 0 ? "Home" : `${country} ${pin}`, postal_code: pin.trim(), country });
      await reload();
      setActiveId(saved.id);
      setPin("");
      setAdding(false);
    } catch (err) {
      setAddError(err instanceof Error ? err.message : "Could not save");
    }
  };
  const [weightOverride, setWeightOverride] = useState("");
  const [data, setData] = useState<ThreeFeeResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [tick, setTick] = useState(0);
  const listingsSignature = listings.map((l) => `${l.id}:${l.last_scraped_at ?? ""}:${l.native_price ?? ""}:${Object.keys(l.market ?? {}).map((c) => l.market?.[c]?.observed_at ?? "").join(",")}`).join("|");
  useEffect(() => {
    if (!loaded) return;
    let cancelled = false;
    const kg = Number(weightOverride);
    fetchThreeFee(productId, active?.id ?? null, kg > 0 ? kg : null)
      .then((r) => !cancelled && (setData(r), setError(null)))
      .catch((e) => !cancelled && setError(e instanceof Error ? e.message : "Could not work out the options"));
    return () => {
      cancelled = true;
    };
  }, [productId, active?.id, weightOverride, loaded, listingsSignature, tick]);

  // The backend reads each store's own shipping quote for the address in the background; ask again until it has finished.
  useEffect(() => {
    if (!data?.refreshing) return;
    const t = setTimeout(() => setTick((n) => n + 1), 5000);
    return () => clearTimeout(t);
  }, [data]);


  const blocked = listings.filter((l) => l.ships_to_postal === false);

  return (
    <section className="mt-12" aria-labelledby="delivery-heading">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div className="flex items-center gap-2.5">
          <Truck className="w-5 h-5 text-accent" />
          <div>
            <h2 id="delivery-heading" className="text-xl font-bold tracking-tight text-white">Delivery, returns &amp; total cost</h2>
            <p className="text-xs text-zinc-400">What each store itself says about delivery to your address, read automatically, with its date.</p>
          </div>
        </div>
        {addresses.length > 0 && !showForm ? (
          <div className="flex flex-wrap items-center gap-2 text-xs text-zinc-300 min-w-0 max-w-full">
            <MapPin className="w-3.5 h-3.5" />
            <span>Deliver to</span>
            <ThemedSelect label="Deliver to which saved address" hideLabel value={String(active?.id ?? "")} onChange={(v) => setActiveId(Number(v) || null)} wrapperClassName="min-w-0"
              className="text-xs max-w-[60vw] sm:max-w-none min-w-0"
              options={addresses.map((a) => ({ value: String(a.id), label: `${a.label} · ${a.postal_code} (${a.country})` }))} />
            <button type="button" onClick={() => setAdding(true)} className="px-2.5 py-1.5 rounded-lg border border-white/15 hover:bg-white/5">+ Another PIN</button>
          </div>
        ) : null}
      </div>

      {showForm && (
        <form onSubmit={addHere} className="rounded-2xl border border-white/10 bg-white/[0.03] p-4 mb-4 flex flex-wrap items-end gap-3">
          <div>
            <ThemedSelect label="Country" id="dl-country" value={country} onChange={setCountry} className="text-sm" options={COUNTRIES.map((c) => ({ value: c.code, label: c.name }))} />
          </div>
          <div>
            <label htmlFor="dl-pin" className="block text-[11px] font-mono uppercase tracking-wider text-zinc-400 mb-1">{POSTAL_HINT[country]?.label ?? "PIN / ZIP code"}</label>
            <input id="dl-pin" required value={pin} onChange={(e) => setPin(e.target.value)} placeholder={POSTAL_HINT[country]?.example ?? ""} className="w-36 rounded-lg border border-white/10 bg-black/20 px-3 py-2 text-sm text-white" />
          </div>
          <button type="submit" className="px-4 py-2 rounded-lg text-sm font-bold bg-accent text-[var(--pill-active-text)] hover:brightness-110">Use this location</button>
          {addresses.length > 0 && <button type="button" onClick={() => setAdding(false)} className="px-3 py-2 text-sm text-zinc-300 hover:text-white">Cancel</button>}
          {addError && <span className="text-sm text-rose-400 w-full">{addError}</span>}
          <p className="text-[11px] text-zinc-500 w-full">Saved to your account. You can add a full address and name it later under <Link href="/settings" className="text-accent hover:underline">Settings → Addresses &amp; shipping</Link>.</p>
        </form>
      )}

      {blocked.length > 0 && (
        <div className="rounded-2xl border border-amber-500/30 bg-amber-500/5 p-4 mb-4 text-sm">
          <p className="flex items-center gap-2 font-semibold text-amber-300"><AlertTriangle className="w-4 h-4" /> Not possible to ship to your selected address</p>
          <ul className="mt-1 text-xs text-zinc-300 space-y-0.5">
            {blocked.map((l) => (
              <li key={l.id}>{l.store_name} said it cannot deliver to {l.delivery_location_text || "that location"} {l.delivery_observed_at ? `(read ${seen(l.delivery_observed_at)})` : ""}.</li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-zinc-400">
            Pick another saved address above
            {data && data.stores.some((st) => st.routes.some((r) => r.kind === "forwarder")) ? ", or compare the forwarder routes below." : ", or add a forwarder rate card or shipping profile."}
          </p>
        </div>
      )}

      <div className="rounded-2xl border border-white/10 overflow-x-auto mb-4">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-[11px] font-mono uppercase tracking-wider text-zinc-400">
              <th className="px-5 py-2.5">Store</th>
              <th className="px-3 py-2.5">Delivery (as the store shows it)</th>
              <th className="px-3 py-2.5">Delivery time the store states</th>
              <th className="px-3 py-2.5">Returns</th>
              <th className="px-5 py-2.5">Reviews</th>
            </tr>
          </thead>
          <tbody>
            {listings.map((l) => (
              <tr key={l.id} className="border-t border-white/5 align-top">
                <td className="px-5 py-3 text-white font-medium">
                  {l.store_name}
                  {conditionLabel(l) && <span className="ml-2 px-1.5 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/15 text-amber-700 border border-amber-500/40 align-middle">{conditionLabel(l)}</span>}
                  {l.title && <span className="block text-[11px] font-normal text-zinc-400 max-w-[18rem] truncate" title={l.title}>{l.title}</span>}
                </td>
                <td className="px-3 py-3 text-xs text-zinc-300">
                  {marketOf(l, active?.country)?.delivery_text ? (
                    <>
                      <div>{marketOf(l, active?.country)?.delivery_text}{marketOf(l, active?.country)?.delivery_cost != null && !(marketOf(l, active?.country)?.delivery_cost === 0 && /no shipping|not available|unavailable/i.test(marketOf(l, active?.country)?.delivery_text ?? "")) ? ` · delivery charge ${marketOf(l, active?.country)?.currency ?? ""} ${fmt2(marketOf(l, active?.country)?.delivery_cost as number)}` : ""}</div>
                      <div className="text-zinc-500">As the store shows it for {active?.country} · read {readAt(marketOf(l, active?.country)?.observed_at)}</div>
                    </>
                  ) : l.delivery_text || l.ships_to_postal === false ? (
                    <>
                      <div className={l.ships_to_postal === false ? "text-amber-300" : ""}>{l.ships_to_postal === false ? "Cannot be shipped to the location set there" : l.delivery_text}</div>
                      <div className="text-zinc-500">{l.delivery_location_text ? `For ${l.delivery_location_text}` : ""}{l.delivery_observed_at ? ` · read ${seen(l.delivery_observed_at)}` : ""}</div>
                    </>
                  ) : (
                    <span className="text-zinc-500">
                      {marketOf(l, active?.country)?.ships_to_country === false
                        ? <span className="text-amber-300">This store does not ship to {active?.country ?? "that address"}.</span>
                        : data?.refreshing
                        ? <span className="inline-flex items-center gap-1.5"><span className="ph-spin inline-block w-3 h-3" aria-hidden="true" />Reading this store&apos;s shipping for your address…</span>
                        : "No shipping quote or delivery time could be read automatically for this store."}{" "}
                      <OpenStoreButton variant="link" listingId={l.id} url={l.url} storeName={l.store_name ?? "store"} readInBrowser={needsOwnerBrowser(l as never)}>Open store</OpenStoreButton>
                    </span>
                  )}
                </td>
                <td className="px-3 py-3 text-xs text-zinc-300">
                  {l.delivery_min_days !== null && l.delivery_min_days !== undefined ? `${l.delivery_min_days}${l.delivery_max_days && l.delivery_max_days !== l.delivery_min_days ? `–${l.delivery_max_days}` : ""} days` : <span className="text-zinc-500">not stated</span>}
                </td>
                <td className="px-3 py-3 text-xs text-zinc-300">
                  {l.return_policy_text ? <span className="inline-flex items-start gap-1"><RotateCcw className="w-3 h-3 mt-0.5" /> {l.return_policy_text}</span> : <span className="text-zinc-500">not stated</span>}
                </td>
                <td className="px-5 py-3 text-xs text-zinc-300">
                  {l.rating ? <span className="inline-flex items-center gap-1"><Star className="w-3 h-3 text-amber-400" /> {l.rating.toFixed(1)}{l.review_count ? ` (${l.review_count.toLocaleString()})` : ""}</span> : <span className="text-zinc-500">{l.review_count === 0 || l.rating === 0 ? "Store shows no reviews" : "Reviews not read yet"}</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="mb-2">
        <h3 className="text-sm font-bold text-white">
          Three fees to get it to {active ? `${active.label} (${active.postal_code}${data?.destination?.geo?.found ? `, ${[data.destination.geo.place, data.destination.geo.state].filter(Boolean).join(", ")}` : ""})` : "you"}
        </h3>
        <p className="text-[11px] text-zinc-400">
          Direct = the store ships to your PIN. Via a forwarder = the store&apos;s shipping to the forwarder&apos;s warehouse + the forwarder&apos;s own fee + the international leg. Each figure shows where it came from and when;
          a part that could not be read says why and the total is then marked incomplete.
        </p>
      </div>
      {error && <p className="text-xs text-rose-400 mb-2">{error}</p>}
      {data && (
        <>
          <div className="space-y-1 mb-2">
            {data.location.note && (
              <p className="text-xs text-amber-600 flex items-start gap-1.5"><AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" />{data.location.note}</p>
            )}
            <WeightLine data={data} />
            <p className="text-xs text-emerald-600">{data.summary.text}</p>
            {data.rate_cards.some((c) => c.unverified_example) && (
              <p className="text-[11px] text-amber-600">
                Forwarder rows marked EXAMPLE use placeholder rate cards. Edit the files in the data folder (rate_cards/forwarders/*.json: real prices, source_url, captured_at) to turn them into real quotes.
              </p>
            )}
            <details className="text-[11px] text-zinc-400">
              <summary className="cursor-pointer">Optional: override the parcel weight</summary>
              <label className="mt-1 flex items-center gap-2">
                Weight in kg (leave empty to use what the stores state)
                <input type="number" min="0" step="any" value={weightOverride} onChange={(e) => setWeightOverride(e.target.value)} className="w-24 rounded-lg border border-white/10 bg-black/20 px-2 py-1 text-xs text-white" aria-label="Optional parcel weight override in kilograms" />
              </label>
            </details>
          </div>
          <ThreeFeeTable data={data} />
          <p className="text-[11px] text-zinc-500 mt-2">{data.disclaimer} Exchange rates: {data.fx.source}{data.fx.live ? "" : " (offline table in use)"}.</p>
        </>
      )}
    </section>
  );
}
