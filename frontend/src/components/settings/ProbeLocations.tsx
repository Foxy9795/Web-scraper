"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { MapPin, Plus, Trash2 } from "lucide-react";
import { API_BASE, getAuthHeaders } from "@/lib/api";
import { POSTAL_HINT, allCountries } from "@/lib/countries";

interface Probe {
  id: number;
  label: string;
  country: string;
  postcode: string;
  city?: string | null;
}

const field = "w-full rounded-lg border border-white/10 bg-black/20 px-3 py-2 text-sm text-white placeholder-zinc-500 focus:outline-none focus:border-accent";
const labelCls = "block text-[11px] font-mono uppercase tracking-wider text-zinc-400 mb-1";

/** Fallback delivery locations: a postcode (no street) per country, used only to read whether a store has the item when you have no address for that country. */
export function ProbeLocations() {
  const [probes, setProbes] = useState<Probe[] | null>(null);
  const [form, setForm] = useState({ label: "", country: "US", postcode: "", city: "" });
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const countries = useMemo(() => allCountries(), []);
  const hint = POSTAL_HINT[form.country] ?? { label: "Postcode", example: "" };

  const load = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/probe-locations`, { headers: getAuthHeaders(), cache: "no-store" });
      if (!res.ok) throw new Error("Sign in to manage fallback locations.");
      setProbes((await res.json()).probe_locations ?? []);
    } catch (e) {
      setProbes([]);
      setError(e instanceof Error ? e.message : "Could not load fallback locations.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const add = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/probe-locations`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...getAuthHeaders() },
        body: JSON.stringify({ label: form.label.trim(), country: form.country, postcode: form.postcode.trim(), city: form.city.trim() || null, use_for: "all" }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(typeof body.detail === "string" ? body.detail : Array.isArray(body.detail) ? body.detail.map((d: { msg?: string }) => d.msg).join("; ") : "Could not save this location.");
      }
      setForm({ label: "", country: form.country, postcode: "", city: "" });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save this location.");
    } finally {
      setSaving(false);
    }
  };

  const remove = async (id: number) => {
    setError(null);
    const res = await fetch(`${API_BASE}/probe-locations/${id}`, { method: "DELETE", headers: getAuthHeaders() });
    if (!res.ok) setError("Could not remove this location.");
    await load();
  };

  return (
    <section className="space-y-4 pt-6 border-t border-white/5" aria-labelledby="probe-locations-title">
      <div>
        <h3 id="probe-locations-title" className="text-sm font-bold text-white flex items-center gap-2">
          <MapPin className="w-4 h-4 text-accent" /> Fallback delivery locations
        </h3>
        <p className="text-xs text-zinc-400 mt-1 max-w-2xl leading-relaxed">
          Used only to read whether a store has the item when you have no address for that country. A postcode and city is enough; no street address is asked for or stored.
        </p>
      </div>

      {probes && probes.length > 0 && (
        <ul className="space-y-2">
          {probes.map((p) => (
            <li key={p.id} className="flex items-center justify-between gap-3 rounded-xl border border-white/10 bg-white/[0.02] px-4 py-2.5 text-sm">
              <span className="min-w-0 truncate text-white">
                <span className="font-semibold">{p.label}</span>
                <span className="text-zinc-400"> · {p.country} {p.postcode}{p.city ? `, ${p.city}` : ""}</span>
              </span>
              <button type="button" onClick={() => void remove(p.id)} aria-label={`Remove ${p.label}`} className="text-zinc-400 hover:text-rose-400">
                <Trash2 className="w-4 h-4" />
              </button>
            </li>
          ))}
        </ul>
      )}
      {probes && probes.length === 0 && !error && <p className="text-xs text-zinc-500">No fallback locations yet.</p>}

      <form onSubmit={add} className="grid grid-cols-1 sm:grid-cols-[1fr_9rem_9rem_1fr_auto] gap-3 items-end">
        <div>
          <label className={labelCls} htmlFor="probe-label">Label</label>
          <input id="probe-label" required maxLength={60} value={form.label} onChange={(e) => setForm({ ...form, label: e.target.value })} placeholder="US test location" className={field} />
        </div>
        <div>
          <label className={labelCls} htmlFor="probe-country">Country</label>
          <select id="probe-country" value={form.country} onChange={(e) => setForm({ ...form, country: e.target.value })} className={field}>
            {countries.map((c) => (
              <option key={c.code} value={c.code} className="bg-zinc-900">{c.name}</option>
            ))}
          </select>
        </div>
        <div>
          <label className={labelCls} htmlFor="probe-postcode">{hint.label}</label>
          <input id="probe-postcode" required maxLength={16} value={form.postcode} onChange={(e) => setForm({ ...form, postcode: e.target.value })} placeholder={hint.example} className={field} />
        </div>
        <div>
          <label className={labelCls} htmlFor="probe-city">City (optional)</label>
          <input id="probe-city" maxLength={100} value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} className={field} />
        </div>
        <button type="submit" disabled={saving} className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg text-sm font-bold bg-accent text-[var(--pill-active-text)] hover:brightness-110 disabled:opacity-50">
          <Plus className="w-4 h-4" /> Add
        </button>
      </form>
      {error && <p className="text-xs text-rose-400">{error}</p>}
    </section>
  );
}
