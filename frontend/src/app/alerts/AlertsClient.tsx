"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Bell, Loader2, Trash2 } from "lucide-react";
import { API_BASE, ProductItem, fetchProducts, getAuthHeaders } from "@/lib/api";
import { useCurrency } from "@/context/CurrencyContext";
import { useSettings } from "@/context/SettingsContext";
import { useAuth } from "@/context/AuthContext";
import { detailKind, moneyIn, dateTime, DetailKind } from "@/components/detail/format";
import { parseReadingTime } from "@/lib/priceEvidence";
import { AlertGroup, PriceAlertItem, describeTrigger, gapToTarget, groupOf, needsHistory } from "./alertModel";

type LoadState = { kind: "loading" } | { kind: "ready" } | { kind: "signin" } | { kind: "error"; message: string };

interface Enriched {
  alert: PriceAlertItem;
  product: ProductItem | undefined;
  group: AlertGroup;
  trigger: string;
  /** The lowest price right now, as text, with the currency it is really in; null when none has been read. */
  nowText: string | null;
  /** Gap to the target in the alert's currency, only when the current price can be put in that currency. */
  gap: ReturnType<typeof gapToTarget>;
  gapText: string | null;
}

export default function AlertsClient() {
  const { theme } = useSettings();
  const kind = detailKind(theme);
  const { currency, convertPrice, convertOrNative } = useCurrency();
  const { openAuthModal } = useAuth();
  const [alerts, setAlerts] = useState<PriceAlertItem[]>([]);
  const [products, setProducts] = useState<Map<number, ProductItem>>(new Map());
  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [confirming, setConfirming] = useState<number | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  const load = useCallback(async () => {
    setState({ kind: "loading" });
    try {
      const res = await fetch(`${API_BASE}/alerts/`, { headers: getAuthHeaders() });
      if (res.status === 401 || res.status === 403) {
        setState({ kind: "signin" });
        return;
      }
      if (!res.ok) throw new Error(`The server answered ${res.status}`);
      const body = await res.json();
      const list: PriceAlertItem[] = Array.isArray(body) ? body : Array.isArray(body?.alerts) ? body.alerts : [];
      setAlerts(list);
      // Current prices come from the catalog list; the alerts still show if it cannot be read.
      try {
        const cat = await fetchProducts(currency);
        setProducts(new Map(cat.products.map((p) => [p.id, p])));
      } catch {
        setProducts(new Map());
      }
      setState({ kind: "ready" });
    } catch (e) {
      setState({ kind: "error", message: e instanceof TypeError ? "PriceHound could not be reached." : e instanceof Error ? e.message : "Something went wrong." });
    }
  }, [currency]);

  useEffect(() => {
    load();
  }, [load, reloadKey]);

  const remove = async (id: number) => {
    setBusy(id);
    try {
      const res = await fetch(`${API_BASE}/alerts/${id}`, { method: "DELETE", headers: getAuthHeaders() });
      if (!res.ok) throw new Error();
      setAlerts((prev) => prev.filter((a) => a.id !== id));
      setNotice("Alert removed.");
    } catch {
      setNotice("Could not remove that alert. Try again.");
    } finally {
      setBusy(null);
      setConfirming(null);
      setTimeout(() => setNotice(null), 4000);
    }
  };

  const rows: Enriched[] = useMemo(
    () =>
      alerts.map((a) => {
        const p = products.get(a.product_id);
        const fmt = (n: number) => moneyIn(n, a.currency);
        let nowText: string | null = null;
        let gap: Enriched["gap"] = null;
        let gapText: string | null = null;
        if (p) {
          const priceIsNative = p.best_price === null || p.best_price === undefined;
          const shown = priceIsNative
            ? convertOrNative(p.native_price ?? 0, p.native_currency || "USD", currency)
            : convertOrNative(p.best_price, p.display_currency || "USD", currency);
          if (shown.value > 0) {
            nowText = moneyIn(shown.value, shown.currency);
            // Compare in the alert's own currency, and only when a real rate exists.
            const nowInAlertCurrency = convertPrice(shown.value, shown.currency, a.currency);
            if (a.target_price > 0 && (a.alert_type === "TARGET_PRICE" || a.alert_type === "PERCENT_BELOW_TARGET")) {
              gap = gapToTarget(nowInAlertCurrency, a.alert_type === "PERCENT_BELOW_TARGET" && a.threshold_value ? a.target_price * (1 - a.threshold_value / 100) : a.target_price);
              if (gap) gapText = gap.reached ? "The price is at your target now." : `${fmt(gap.amount)} (${gap.pct.toFixed(0)}%) above your target`;
            }
          }
        }
        return { alert: a, product: p, group: groupOf(a), trigger: describeTrigger(a, fmt), nowText, gap, gapText };
      }),
    [alerts, products, currency, convertPrice, convertOrNative],
  );

  return (
    <main id="alerts-main" className="pd">
      <header className="mb-6">
        <h1 className="text-3xl sm:text-4xl font-extrabold tracking-tight text-[var(--foreground)]">Price alerts</h1>
        <p className="text-sm sm:text-base pd-muted mt-2 max-w-2xl">
          Alerts you set from a product page. Each one says what it is waiting for and how far the price is from it. Set a new one with &ldquo;Set a price alert&rdquo; on any product.
        </p>
      </header>

      <div role="status" aria-live="polite" className="min-h-0">
        {notice && <div className="pd-note mb-4 animate-fadeIn">{notice}</div>}
      </div>

      {state.kind === "loading" && (
        <div role="status" aria-busy="true" className="pd-panel flex items-center gap-3 py-10 justify-center">
          <Loader2 className="w-5 h-5 animate-spin text-[var(--accent-text)]" aria-hidden="true" />
          <span className="text-sm font-semibold pd-fg">Loading your alerts...</span>
        </div>
      )}

      {state.kind === "signin" && (
        <div className="pd-panel text-center py-12 max-w-lg mx-auto">
          <Bell className="w-10 h-10 mx-auto mb-3 pd-muted" aria-hidden="true" />
          <h2 className="text-xl font-extrabold pd-fg">Sign in to see your alerts</h2>
          <p className="text-sm pd-muted mt-2 mb-5">Alerts belong to an account, so PriceHound knows who to tell.</p>
          <button type="button" className="pd-btn" onClick={() => openAuthModal("login")}>Sign in</button>
        </div>
      )}

      {state.kind === "error" && (
        <div role="alert" className="pd-panel text-center py-12 max-w-lg mx-auto">
          <h2 className="text-xl font-extrabold pd-fg">Could not load your alerts</h2>
          <p className="text-sm pd-muted mt-2 mb-5">{state.message} Your alerts are safe; this is only the page failing to read them.</p>
          <button type="button" className="pd-btn" onClick={() => setReloadKey((k) => k + 1)}>Try again</button>
        </div>
      )}

      {state.kind === "ready" && rows.length === 0 && (
        <div className="pd-panel text-center py-12 max-w-lg mx-auto">
          <Bell className="w-10 h-10 mx-auto mb-3 pd-muted" aria-hidden="true" />
          <h2 className="text-xl font-extrabold pd-fg">No alerts yet</h2>
          <p className="text-sm pd-muted mt-2 mb-5">Open a product, choose &ldquo;Set a price alert&rdquo;, and pick the price you would pay. It will show up here.</p>
          <Link href="/" className="pd-btn">Browse tracked products</Link>
        </div>
      )}

      {state.kind === "ready" && rows.length > 0 && (
        <AlertsView kind={kind} rows={rows} confirming={confirming} busy={busy} setConfirming={setConfirming} onRemove={remove} />
      )}
    </main>
  );
}

function Body({ r, confirming, busy, setConfirming, onRemove, ink }: { r: Enriched; confirming: number | null; busy: number | null; setConfirming: (id: number | null) => void; onRemove: (id: number) => void; ink?: boolean }) {
  const a = r.alert;
  const fired = parseReadingTime(a.last_triggered_at);
  const title = a.product_title || "Product";
  const barPct = r.gap ? (r.gap.reached ? 100 : Math.max(4, Math.min(100, ((a.target_price) / (a.target_price + r.gap.amount)) * 100))) : null;
  return (
    <div className="min-w-0">
      <div className="flex items-start justify-between gap-3">
        <Link href={`/products/${a.product_id}`} className={`font-bold text-base leading-snug break-words hover:underline ${ink ? "text-[var(--ink)]" : "pd-fg"}`}>
          {title}
        </Link>
        <span className={`pd-chip ${r.group === "paused" ? "pd-chip--flat" : r.group === "fired" ? "pd-chip--down" : "pd-chip--accent"}`}>
          {r.group === "paused" ? "Paused" : r.group === "fired" ? "Has fired" : "Waiting"}
        </span>
      </div>

      <dl className="pd-dl text-sm grid gap-1.5 mt-3">
        <div><dt>Waiting for</dt><dd className="font-bold">{r.trigger}</dd></div>
        {a.notify_on_restock && a.alert_type !== "RESTOCK" && <div><dt>Also</dt><dd className="font-bold">Back in stock</dd></div>}
        <div><dt>Lowest price now</dt><dd className="font-bold tabular-nums">{r.nowText ?? (r.product ? "No price yet" : "Not in the catalog list")}</dd></div>
        <div><dt>Last fired</dt><dd className="font-bold">{fired ? dateTime(fired) : "Has not fired yet"}</dd></div>
      </dl>

      {r.gapText && barPct !== null && (
        <div className="mt-3">
          <div className="h-2 rounded-full bg-[color-mix(in_srgb,currentColor_14%,transparent)] overflow-hidden" role="img" aria-label={r.gapText}>
            <div className="h-full rounded-full" style={{ width: `${barPct}%`, background: ink ? "var(--stamp)" : "var(--accent)" }} />
          </div>
          <p className="text-xs pd-muted mt-1.5">{r.gapText}</p>
        </div>
      )}

      {needsHistory(a.alert_type) && (
        <p className="text-xs pd-muted mt-3">This alert only fires once the product has 3 or more readings over 7 or more days.</p>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-2">
        {confirming === a.id ? (
          <>
            <span className="text-sm font-semibold pd-fg" id={`confirm-${a.id}`}>Remove this alert?</span>
            <button type="button" className="pd-btn pd-btn-danger-solid min-h-9" disabled={busy === a.id} onClick={() => onRemove(a.id)} aria-describedby={`confirm-${a.id}`}>
              {busy === a.id ? "Removing..." : "Yes, remove"}
            </button>
            <button type="button" className="pd-btn-quiet min-h-9" onClick={() => setConfirming(null)}>Keep it</button>
          </>
        ) : (
          <button type="button" className="pd-btn-quiet pd-btn-danger min-h-9" onClick={() => setConfirming(a.id)} aria-label={`Remove the alert for ${title}`}>
            <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
            <span>Remove</span>
          </button>
        )}
      </div>
    </div>
  );
}

function AlertsView({ kind, rows, confirming, busy, setConfirming, onRemove }: { kind: DetailKind; rows: Enriched[]; confirming: number | null; busy: number | null; setConfirming: (id: number | null) => void; onRemove: (id: number) => void }) {
  const common = { confirming, busy, setConfirming, onRemove };

  if (kind === "receipt") {
    return (
      <section aria-label="Your alerts as a receipt" className="pd-slip px-5 sm:px-8 pt-3 pb-6 my-6 max-w-3xl mx-auto">
        <div className="text-center text-xs tracking-[0.3em] font-bold pd-ink-soft">ALERT LIST</div>
        <div className="text-center text-xs pd-ink-soft mt-1">{rows.length} {rows.length === 1 ? "ALERT" : "ALERTS"}</div>
        <hr className="pd-rule" />
        <ul>
          {rows.map((r, i) => (
            <li key={r.alert.id} data-group={r.group}>
              {i > 0 && <hr className="pd-rule" />}
              <Body r={r} {...common} ink />
            </li>
          ))}
        </ul>
      </section>
    );
  }

  if (kind === "trail") {
    return (
      <ol className="pd-stops flex flex-col gap-4" aria-label="Your alerts">
        {rows.map((r) => (
          <li key={r.alert.id} className={`pd-stop ${r.gap?.reached ? "pd-stop--best" : ""}`} data-group={r.group}>
            <span className="pd-stop-dot" aria-hidden="true" />
            <div className="pd-panel !p-4 sm:!p-5"><Body r={r} {...common} /></div>
          </li>
        ))}
      </ol>
    );
  }

  const lanes: { id: AlertGroup; title: string; help: string }[] = [
    { id: "waiting", title: "Waiting", help: "Active, has not fired yet" },
    { id: "fired", title: "Has fired", help: "Told you at least once" },
    { id: "paused", title: "Paused", help: "Switched off" },
  ];
  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">
      {lanes.map((lane) => {
        const items = rows.filter((r) => r.group === lane.id);
        return (
          <section key={lane.id} className="pd-lane" aria-label={lane.title}>
            <div className="flex items-baseline justify-between gap-2">
              <h2 className="text-base font-extrabold pd-fg">{lane.title}</h2>
              <span className="text-sm font-bold tabular-nums pd-fg">{items.length}</span>
            </div>
            <p className="text-xs pd-muted -mt-2">{lane.help}</p>
            {items.length === 0 && <p className="text-sm pd-muted py-4 text-center">Nothing here.</p>}
            {items.map((r) => (
              <div key={r.alert.id} className="pd-lane-card"><Body r={r} {...common} /></div>
            ))}
          </section>
        );
      })}
    </div>
  );
}
