"use client";

import { askConfirm } from "@/components/ConfirmHost";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import { POSTAL_HINT, REGIONS, allCountries } from "@/lib/countries";
import { MapPin, Plus, Star, Trash2, Truck, ExternalLink } from "lucide-react";
import {
  AddressInput,
  SavedAddress,
  ShippingProfile,
  ShippingProfileInput,
  createAddress,
  createShippingProfile,
  deleteAddress,
  deleteShippingProfile,
  fetchShippingProfiles,
  setDefaultAddress,
  updateAddress,
} from "@/lib/api";
import { useAddresses } from "@/context/AddressContext";

const EMPTY_ADDRESS: AddressInput = { label: "", recipient: "", line1: "", line2: "", city: "", state: "", postal_code: "", country: "IN", phone: "" };
const EMPTY_PROFILE: ShippingProfileInput = { name: "", kind: "forwarder", rates_url: "", ship_from_country: "US", ship_to_country: "IN", currency: "USD", fee_flat: null, fee_per_kg: null, fee_percent_of_price: null, notes: "" };

const field = "w-full rounded-lg border border-white/10 bg-black/20 px-3 py-2 text-sm text-white placeholder-zinc-500 focus:outline-none focus:border-accent";
const label = "block text-[11px] font-mono uppercase tracking-wider text-zinc-400 mb-1";

const num = (v: string): number | null => (v.trim() === "" ? null : Number(v));

/** Saved delivery addresses (as many as you like) and your shipping / forwarder entries. Every number here is typed by you from the service's own published rates. */
export function AddressBook() {
  const { addresses, reload } = useAddresses();
  const [editingId, setEditingId] = useState<number | "new" | null>(null);
  const [form, setForm] = useState<AddressInput>(EMPTY_ADDRESS);
  const [error, setError] = useState<string | null>(null);
  const countries = useMemo(() => allCountries(), []);
  const regions = REGIONS[form.country] ?? null;
  const postal = POSTAL_HINT[form.country] ?? { label: "Postal / ZIP code", example: "" };

  const [profiles, setProfiles] = useState<ShippingProfile[]>([]);
  const [pForm, setPForm] = useState<ShippingProfileInput | null>(null);
  const [pError, setPError] = useState<string | null>(null);

  const loadProfiles = useCallback(async () => {
    try {
      setProfiles(await fetchShippingProfiles());
    } catch {
      setProfiles([]);
    }
  }, []);
  useEffect(() => {
    void loadProfiles(); // eslint-disable-line react-hooks/set-state-in-effect -- loading the saved profiles on mount
  }, [loadProfiles]);

  const startEdit = (a?: SavedAddress) => {
    setError(null);
    if (a) {
      setEditingId(a.id);
      setForm({ label: a.label, recipient: a.recipient ?? "", line1: a.line1 ?? "", line2: a.line2 ?? "", city: a.city ?? "", state: a.state ?? "", postal_code: a.postal_code, country: a.country, phone: a.phone ?? "" });
    } else {
      setEditingId("new");
      setForm(EMPTY_ADDRESS);
    }
  };

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const payload: AddressInput = {
      ...form,
      recipient: form.recipient || null,
      line1: form.line1 || null,
      line2: form.line2 || null,
      city: form.city || null,
      state: form.state || null,
      phone: form.phone || null,
      country: form.country.toUpperCase(),
    };
    try {
      if (editingId === "new") await createAddress(payload);
      else if (typeof editingId === "number") await updateAddress(editingId, payload);
      setEditingId(null);
      await reload();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not save";
      setError(msg === "Failed to fetch" ? "Cannot reach the PriceHound backend. Is it running?" : msg);
    }
  };

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pForm) return;
    setPError(null);
    try {
      await createShippingProfile({ ...pForm, rates_url: pForm.rates_url || null, notes: pForm.notes || null, ship_from_country: pForm.ship_from_country || null, ship_to_country: pForm.ship_to_country || null });
      setPForm(null);
      await loadProfiles();
    } catch (err) {
      setPError(err instanceof Error ? err.message.replace(/^Value error,\s*/i, "") : "Could not save");
    }
  };

  return (
    <div className="space-y-8">
      <section>
        <div className="flex items-center justify-between gap-3 mb-3">
          <div>
            <h3 className="text-base font-bold text-white flex items-center gap-2"><MapPin className="w-4 h-4" /> Where to deliver</h3>
            <p className="text-xs text-zinc-400 mt-1 max-w-2xl">
              PriceHound asks each store about your <strong className="text-zinc-200">main address</strong> first, then your other addresses (nearest first), and last the capital city of the store&apos;s country. A capital-city answer is never counted as the price to you. Your PIN is sent to a public PIN lookup service (to find your city) and to a store only when you press &ldquo;Read delivery from the stores now&rdquo;.
            </p>
          </div>
          <button type="button" onClick={() => startEdit()} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold border border-white/15 text-white hover:bg-white/5 whitespace-nowrap shrink-0">
            <Plus className="w-3.5 h-3.5" /> Add address
          </button>
        </div>
        <p className="text-[11px] font-mono uppercase tracking-wider text-zinc-500 mb-2">
          1. main address{addresses.length > 1 ? " · 2. your other addresses, nearest first" : ""} · last: capital city of the store&apos;s country (automatic)
        </p>

        {addresses.length === 0 && editingId === null && <p className="text-sm text-zinc-400 rounded-xl border border-dashed border-white/10 p-6 text-center">No address saved yet.</p>}

        <ul className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {[...addresses].sort((x, y) => Number(y.is_default) - Number(x.is_default)).map((a) => (
            <li key={a.id} className="rounded-xl border border-white/10 bg-white/[0.02] p-4">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-white flex items-center gap-2">
                    {a.label}
                    {a.is_default && <span className="text-[11px] px-1.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">Main</span>}
                  </p>
                  <p className="text-xs text-zinc-400 mt-1">
                    {[a.recipient, a.line1, a.line2, [a.city, a.state].filter(Boolean).join(", ")].filter(Boolean).join(" · ")}
                  </p>
                  <p className="text-xs text-zinc-300 mt-0.5 font-mono">{a.postal_code} · {a.country}</p>
                </div>
                <div className="flex items-center gap-1">
                  {!a.is_default && (
                    <button type="button" aria-label={`Make ${a.label} the default address`} title="Make this the main address" onClick={async () => { try { await setDefaultAddress(a.id); await reload(); } catch (e) { setError(e instanceof Error ? e.message : "Could not change the main address"); } }} className="p-1.5 rounded-full text-zinc-400 hover:text-amber-300"><Star className="w-3.5 h-3.5" /></button>
                  )}
                  <button type="button" onClick={() => startEdit(a)} className="text-[11px] px-2 py-1 rounded-full text-zinc-300 hover:text-white border border-white/10">Edit</button>
                  <button type="button" aria-label={`Delete ${a.label}`} onClick={async () => {
                    const msg = a.is_default && addresses.length > 1 ? `Delete ${a.label}? It is your main address: the oldest other address becomes the main one.` : `Delete ${a.label}?`;
                    if (!(await askConfirm(msg))) return;
                    try { await deleteAddress(a.id); await reload(); } catch (e) { setError(e instanceof Error ? e.message : "Could not delete the address"); }
                  }} className="p-1.5 rounded-full text-zinc-500 hover:text-rose-400"><Trash2 className="w-3.5 h-3.5" /></button>
                </div>
              </div>
            </li>
          ))}
        </ul>

        {editingId !== null && (
          <form onSubmit={save} className="mt-4 rounded-xl border border-white/10 bg-white/[0.02] p-4 grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div><label className={label} htmlFor="ad-label">Name of this place</label><input id="ad-label" className={field} required value={form.label} onChange={(e) => setForm({ ...form, label: e.target.value })} placeholder="Home" /></div>
            <div><label className={label} htmlFor="ad-recipient">Recipient (optional)</label><input id="ad-recipient" className={field} value={form.recipient ?? ""} onChange={(e) => setForm({ ...form, recipient: e.target.value })} /></div>
            <div className="sm:col-span-2"><label className={label} htmlFor="ad-line1">Address line (optional)</label><input id="ad-line1" className={field} value={form.line1 ?? ""} onChange={(e) => setForm({ ...form, line1: e.target.value })} /></div>
            <div className="sm:col-span-2"><label className={label} htmlFor="ad-line2">Apartment, landmark, area (optional)</label><input id="ad-line2" className={field} value={form.line2 ?? ""} onChange={(e) => setForm({ ...form, line2: e.target.value })} /></div>
            <div>
              <label className={label} htmlFor="ad-country">Country</label>
              <select id="ad-country" className={field} required value={form.country} onChange={(e) => setForm({ ...form, country: e.target.value, state: "" })}>
                {countries.map((c) => <option key={c.code} value={c.code}>{c.name} ({c.code})</option>)}
              </select>
            </div>
            <div>
              <label className={label} htmlFor="ad-state">{form.country === "US" ? "State" : form.country === "IN" ? "State / UT" : "State / province / region"} (optional)</label>
              {regions ? (
                <select id="ad-state" className={field} value={form.state ?? ""} onChange={(e) => setForm({ ...form, state: e.target.value })}>
                  <option value="">Select...</option>
                  {regions.map((r) => <option key={r} value={r}>{r}</option>)}
                </select>
              ) : (
                <input id="ad-state" className={field} value={form.state ?? ""} onChange={(e) => setForm({ ...form, state: e.target.value })} />
              )}
            </div>
            <div><label className={label} htmlFor="ad-city">City / town (optional)</label><input id="ad-city" className={field} value={form.city ?? ""} onChange={(e) => setForm({ ...form, city: e.target.value })} /></div>
            <div><label className={label} htmlFor="ad-postal">{postal.label}</label><input id="ad-postal" className={field} required value={form.postal_code} onChange={(e) => setForm({ ...form, postal_code: e.target.value })} placeholder={postal.example} inputMode="text" autoComplete="postal-code" /></div>
            <div className="sm:col-span-2"><label className={label} htmlFor="ad-phone">Phone for the courier (optional)</label><input id="ad-phone" className={field} type="tel" value={form.phone ?? ""} onChange={(e) => setForm({ ...form, phone: e.target.value })} placeholder="+91 98765 43210" autoComplete="tel" /></div>
            <div className="sm:col-span-2 flex items-center gap-3">
              <button type="submit" className="px-4 py-2 rounded-lg text-sm font-bold bg-accent text-[var(--pill-active-text)] hover:brightness-110">Save address</button>
              <button type="button" onClick={() => setEditingId(null)} className="px-3 py-2 rounded-lg text-sm text-zinc-300 hover:text-white">Cancel</button>
              {error && <span className="text-sm text-rose-400">{error}</span>}
            </div>
          </form>
        )}
      </section>

      <details className="group" open={profiles.length > 0 || pForm !== null}>
        <summary className="cursor-pointer list-none flex items-center justify-between gap-3 mb-1">
          <h3 className="text-base font-bold text-white flex items-center gap-2"><Truck className="w-4 h-4" /> Forwarder (optional)</h3>
          <span className="text-xs text-zinc-400 group-open:hidden">Show</span>
        </summary>
        <div className="flex items-center justify-end gap-3 mb-1">
          <button type="button" onClick={() => setPForm(EMPTY_PROFILE)} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold border border-white/15 text-white hover:bg-white/5">
            <Plus className="w-3.5 h-3.5" /> Add option
          </button>
        </div>
        <p className="text-xs text-zinc-400 mb-3 max-w-2xl">
          Add a forwarder or courier (MyUS, Shipito...) and type its fees from its own rate page. PriceHound adds them to the product price, labelled &ldquo;your entry&rdquo;.
          It never looks up its fees.
        </p>

        <ul className="space-y-2">
          {profiles.map((p) => (
            <li key={p.id} className="rounded-xl border border-white/10 bg-white/[0.02] p-3 flex items-start justify-between gap-3">
              <div className="min-w-0 text-sm">
                <p className="font-semibold text-white">{p.name} <span className="text-[11px] text-zinc-500 font-normal">{p.kind} · {p.ship_from_country || "any"} → {p.ship_to_country || "any"}</span></p>
                <p className="text-xs text-zinc-400 mt-0.5">
                  {[p.fee_flat ? `${p.currency} ${p.fee_flat} per package` : null, p.fee_percent_of_price ? `${p.fee_percent_of_price}% of the price` : null, p.fee_per_kg ? `${p.currency} ${p.fee_per_kg} per kg` : null].filter(Boolean).join(" + ") || "no fees entered"}
                </p>
                {p.rates_url && <a href={p.rates_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs text-accent hover:underline mt-0.5">Published rates <ExternalLink className="w-3 h-3" /></a>}
              </div>
              <button type="button" aria-label={`Delete ${p.name}`} onClick={async () => { if (!(await askConfirm(`Delete ${p.name}?`))) return; try { await deleteShippingProfile(p.id); await loadProfiles(); } catch (e) { setPError(e instanceof Error ? e.message : "Could not delete the option"); } }} className="p-1.5 rounded-full text-zinc-500 hover:text-rose-400"><Trash2 className="w-3.5 h-3.5" /></button>
            </li>
          ))}
          {profiles.length === 0 && !pForm && <li className="text-sm text-zinc-400 rounded-xl border border-dashed border-white/10 p-5 text-center">None added yet.</li>}
        </ul>

        {pForm && (
          <form onSubmit={saveProfile} className="mt-4 rounded-xl border border-white/10 bg-white/[0.02] p-4 grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="sm:col-span-2"><label className={label} htmlFor="sp-name">Name</label><input id="sp-name" className={field} required value={pForm.name} onChange={(e) => setPForm({ ...pForm, name: e.target.value })} placeholder="MyUS" /></div>
            <div>
              <label className={label} htmlFor="sp-kind">Kind</label>
              <select id="sp-kind" className={field} value={pForm.kind} onChange={(e) => setPForm({ ...pForm, kind: e.target.value as ShippingProfileInput["kind"] })}>
                <option value="forwarder">Package forwarder</option>
                <option value="courier">Courier</option>
                <option value="other">Other</option>
              </select>
            </div>
            <div className="sm:col-span-3"><label className={label} htmlFor="sp-url">Link to its rates page (optional)</label><input id="sp-url" className={field} value={pForm.rates_url ?? ""} onChange={(e) => setPForm({ ...pForm, rates_url: e.target.value })} placeholder="https://..." /></div>
            <div>
              <label className={label} htmlFor="sp-from">Picks up from stores in</label>
              <select id="sp-from" className={field} value={pForm.ship_from_country ?? ""} onChange={(e) => setPForm({ ...pForm, ship_from_country: e.target.value })}>
                <option value="">Any country</option>
                {countries.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
              </select>
            </div>
            <div>
              <label className={label} htmlFor="sp-to">Delivers to</label>
              <select id="sp-to" className={field} value={pForm.ship_to_country ?? ""} onChange={(e) => setPForm({ ...pForm, ship_to_country: e.target.value })}>
                <option value="">Any country</option>
                {countries.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
              </select>
            </div>
            <div>
              <label className={label} htmlFor="sp-cur">Fees are in</label>
              <select id="sp-cur" className={field} required value={pForm.currency} onChange={(e) => setPForm({ ...pForm, currency: e.target.value })}>
                {["USD", "INR", "EUR", "GBP", "CAD", "AUD", "AED", "SGD", "JPY", "CNY"].map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
            <div><label className={label} htmlFor="sp-flat">Per package</label><input id="sp-flat" type="number" step="any" min="0" className={field} value={pForm.fee_flat ?? ""} onChange={(e) => setPForm({ ...pForm, fee_flat: num(e.target.value) })} /></div>
            <div><label className={label} htmlFor="sp-pct">% of the price</label><input id="sp-pct" type="number" step="any" min="0" className={field} value={pForm.fee_percent_of_price ?? ""} onChange={(e) => setPForm({ ...pForm, fee_percent_of_price: num(e.target.value) })} /></div>
            <div><label className={label} htmlFor="sp-kg">Per kg</label><input id="sp-kg" type="number" step="any" min="0" className={field} value={pForm.fee_per_kg ?? ""} onChange={(e) => setPForm({ ...pForm, fee_per_kg: num(e.target.value) })} /></div>
            <div className="sm:col-span-3 flex items-center gap-3">
              <button type="submit" className="px-4 py-2 rounded-lg text-sm font-bold bg-accent text-[var(--pill-active-text)] hover:brightness-110">Save option</button>
              <button type="button" onClick={() => setPForm(null)} className="px-3 py-2 rounded-lg text-sm text-zinc-300 hover:text-white">Cancel</button>
              {pError && <span className="text-sm text-rose-400">{pError}</span>}
            </div>
          </form>
        )}
      </details>
    </div>
  );
}
