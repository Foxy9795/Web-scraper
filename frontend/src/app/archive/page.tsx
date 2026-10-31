"use client";

import React, { useEffect, useMemo, useState } from "react";
import { API_BASE, getAuthHeaders } from "@/lib/api";
import { IOSPageTransition } from "@/components/IOSPageTransition";

interface StoreRow {
  domain: string;
  name: string | null;
  country: string | null;
  latest_outcome: string | null;
  failure_reason: string | null;
  wall_type: string | null;
  layer_that_worked: string | null;
  reading_count: number | null;
  product_count: number | null;
  has_raw_pages: boolean;
  last_seen: string | null;
}

interface GroupRow {
  key: string;
  title: string;
  store_count: number;
  member_count: number;
  basis: string[];
  tracked_product_id: number | null;
  possible_matches: number;
  last_read_at: string | null;
}

interface PriceRow {
  domain: string;
  price: number | null;
  currency: string | null;
  read_at: string | null;
  url: string | null;
  match_basis: string;
  confidence: number;
}

interface GroupDoc {
  key: string;
  title: string;
  tracked_folder: string | null;
  price_table: PriceRow[];
}

const card = "rounded-xl border p-4 bg-[var(--surface)] border-[var(--border)] text-[var(--foreground)]";
const muted = "text-[var(--foreground-muted)]";

async function getJson<T>(path: string): Promise<T | null> {
  try {
    const res = await fetch(`${API_BASE}${path}`, { headers: getAuthHeaders() });
    return res.ok ? ((await res.json()) as T) : null;
  } catch {
    return null;
  }
}

export default function ArchivePage() {
  const [tab, setTab] = useState<"stores" | "groups">("stores");
  const [q, setQ] = useState("");
  const [stores, setStores] = useState<StoreRow[]>([]);
  const [groups, setGroups] = useState<GroupRow[]>([]);
  const [totals, setTotals] = useState({ readings: 0, products: 0, possible: 0 });
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState<GroupDoc | null>(null);

  useEffect(() => {
    (async () => {
      const [s, g] = await Promise.all([
        getJson<{ stores: StoreRow[]; reading_total: number; product_total: number }>("/archive/stores?limit=5000"),
        getJson<{ groups: GroupRow[]; possible_matches: number }>("/archive/groups?limit=5000"),
      ]);
      setStores(s?.stores ?? []);
      setGroups(g?.groups ?? []);
      setTotals({ readings: s?.reading_total ?? 0, products: s?.product_total ?? 0, possible: g?.possible_matches ?? 0 });
      setLoading(false);
    })();
  }, []);

  const ql = q.trim().toLowerCase();
  const shownStores = useMemo(
    () => stores.filter((r) => !ql || r.domain.toLowerCase().includes(ql) || (r.name ?? "").toLowerCase().includes(ql)),
    [stores, ql]
  );
  const shownGroups = useMemo(
    () => groups.filter((r) => !ql || r.title.toLowerCase().includes(ql) || r.key.toLowerCase().includes(ql)),
    [groups, ql]
  );

  const openGroup = async (key: string) => {
    setOpen(await getJson<GroupDoc>(`/archive/groups/${encodeURIComponent(key)}`));
  };

  const tabBtn = (id: "stores" | "groups", label: string) => (
    <button
      type="button"
      onClick={() => setTab(id)}
      className={`px-4 py-2 rounded-lg text-sm font-medium border border-[var(--border)] ${
        tab === id ? "bg-[var(--pill-active-bg)] text-[var(--pill-active-text)]" : "bg-[var(--pill-bg)] text-[var(--foreground)]"
      }`}
    >
      {label}
    </button>
  );

  return (
    <IOSPageTransition>
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 text-[var(--foreground)]">
        <h1 className="text-2xl font-semibold mb-1">Data archive</h1>
        <p className={`${muted} text-sm mb-4`}>
          Every reading from every store, kept on this computer. {stores.length} stores, {totals.readings.toLocaleString()} readings,{" "}
          {totals.products.toLocaleString()} store products, {groups.length} cross-store groups, {totals.possible} possible matches kept apart.
        </p>
        <div className="flex flex-wrap gap-2 mb-4 items-center">
          {tabBtn("stores", "Stores")}
          {tabBtn("groups", "Product groups")}
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Filter"
            aria-label="Filter archive"
            className="ml-auto px-3 py-2 rounded-lg text-sm border border-[var(--border)] bg-[var(--surface-elevated)] text-[var(--foreground)]"
          />
        </div>

        {loading && <p className={muted}>Loading the archive...</p>}
        {!loading && tab === "stores" && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className={`text-left ${muted}`}>
                <tr>
                  <th className="py-2 pr-3">Store</th>
                  <th className="pr-3">Latest outcome</th>
                  <th className="pr-3">How it was read</th>
                  <th className="pr-3 text-right">Readings</th>
                  <th className="pr-3 text-right">Products</th>
                  <th>Raw pages</th>
                </tr>
              </thead>
              <tbody>
                {shownStores.map((r) => (
                  <tr key={r.domain} className="border-t border-[var(--border)]">
                    <td className="py-2 pr-3">
                      <span className="font-medium">{r.name ?? r.domain}</span> <span className={muted}>{r.domain}</span>
                    </td>
                    <td className="pr-3">
                      {r.latest_outcome ?? "-"}
                      {r.wall_type ? <span className={muted}> ({r.wall_type})</span> : null}
                    </td>
                    <td className="pr-3">{r.layer_that_worked ?? "-"}</td>
                    <td className="pr-3 text-right">{(r.reading_count ?? 0).toLocaleString()}</td>
                    <td className="pr-3 text-right">{(r.product_count ?? 0).toLocaleString()}</td>
                    <td>{r.has_raw_pages ? "yes" : "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {shownStores.length === 0 && <p className={`${muted} py-6`}>Nothing is saved in this app&apos;s data folder yet. Copies of store pages are kept here as tracked products are read again; the catalog and the store list do not depend on this page.</p>}
          </div>
        )}

        {!loading && tab === "groups" && (
          <div className="grid gap-3 md:grid-cols-2">
            {shownGroups.map((g) => (
              <button key={g.key} type="button" onClick={() => openGroup(g.key)} className={`${card} text-left`}>
                <div className="font-medium">{g.title}</div>
                <div className={`${muted} text-xs mt-1`}>
                  {g.store_count} stores · {g.basis.join(", ")}
                  {g.tracked_product_id != null ? ` · tracked product #${g.tracked_product_id}` : ""}
                  {g.possible_matches ? ` · ${g.possible_matches} possible matches kept apart` : ""}
                </div>
              </button>
            ))}
            {shownGroups.length === 0 && <p className={`${muted} py-6`}>No groups yet.</p>}
          </div>
        )}

        {open && (
          <div className={`${card} mt-6`}>
            <div className="flex items-start justify-between gap-3">
              <h2 className="text-lg font-semibold">{open.title}</h2>
              <button type="button" onClick={() => setOpen(null)} className="text-sm underline">
                Close
              </button>
            </div>
            {open.tracked_folder && <p className={`${muted} text-xs mb-2`}>Tracked product folder: {open.tracked_folder}</p>}
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className={`text-left ${muted}`}>
                  <tr>
                    <th className="py-1 pr-3">Store</th>
                    <th className="pr-3 text-right">Price</th>
                    <th className="pr-3">Currency</th>
                    <th className="pr-3">Read at</th>
                    <th>Match</th>
                  </tr>
                </thead>
                <tbody>
                  {open.price_table.map((p, i) => (
                    <tr key={`${p.domain}-${i}`} className="border-t border-[var(--border)]">
                      <td className="py-1 pr-3">
                        {p.url ? (
                          <a href={p.url} target="_blank" rel="noopener noreferrer" className="underline">
                            {p.domain}
                          </a>
                        ) : (
                          p.domain
                        )}
                      </td>
                      <td className="pr-3 text-right">{p.price ?? "-"}</td>
                      <td className="pr-3">{p.currency ?? "-"}</td>
                      <td className="pr-3">{p.read_at ? p.read_at.slice(0, 16).replace("T", " ") : "-"}</td>
                      <td>
                        {p.match_basis} ({p.confidence})
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </main>
    </IOSPageTransition>
  );
}
