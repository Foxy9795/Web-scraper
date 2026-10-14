"use client";

import React, { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { getCurrencySymbol } from "@/context/CurrencyContext";
import { Bell, X, Check, Mail, Send, Globe, Percent, Sparkles, Box, Target } from "lucide-react";

interface SetAlertModalProps {
  isOpen: boolean;
  onClose: () => void;
  productId: number;
  productName: string;
  currentPrice?: number;
  currentBestPrice?: number;
  currency?: string;
  /** Called after the alert was saved (the alerts page reloads its list). */
  onSaved?: () => void;
}

type AlertMode = "TARGET_PRICE" | "PERCENT_BELOW_TARGET" | "PERCENTILE_RANGE" | "ALL_TIME_LOW";

const MODES: { id: AlertMode; label: string; icon: typeof Target; desc: string }[] = [
  { id: "TARGET_PRICE", label: "A price I choose", icon: Target, desc: "Tell me when it is at or below my number" },
  { id: "PERCENT_BELOW_TARGET", label: "A % below my number", icon: Percent, desc: "For example 15% under what I would pay" },
  { id: "PERCENTILE_RANGE", label: "Among its lowest prices", icon: Sparkles, desc: "In the cheapest part of its recorded range" },
  { id: "ALL_TIME_LOW", label: "Lowest on record", icon: Sparkles, desc: "A new lowest price PriceHound has recorded" },
];

const CHANNELS = [
  { id: "email", label: "Email", icon: Mail },
  { id: "telegram", label: "Telegram", icon: Send },
  { id: "webhook", label: "Webhook", icon: Globe },
];

/** Mounts fresh each time it opens, so the form never shows the previous product's numbers. */
export const SetAlertModal: React.FC<SetAlertModalProps> = (props) => {
  if (!props.isOpen) return null;
  return <AlertDialog {...props} />;
};

const AlertDialog: React.FC<SetAlertModalProps> = ({ onClose, productId, productName, currentPrice, currentBestPrice, currency = "USD", onSaved }) => {
  const effectivePrice = currentPrice !== undefined ? currentPrice : currentBestPrice || 0;
  const hasPrice = effectivePrice > 0;
  const symbol = getCurrencySymbol(currency);
  const [alertMode, setAlertMode] = useState<AlertMode>("TARGET_PRICE");
  const [targetPrice, setTargetPrice] = useState<string>(hasPrice ? (effectivePrice * 0.9).toFixed(2) : "");
  const [percentBelow, setPercentBelow] = useState("10");
  const [percentileRange, setPercentileRange] = useState("10");
  const [notifyOnRestock, setNotifyOnRestock] = useState(true);
  const [channel, setChannel] = useState("email");
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dialogRef = useRef<HTMLDivElement>(null);

  // Escape closes; the page behind does not scroll; focus moves into the dialog and returns to the button that opened it.
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "Tab" && dialogRef.current) {
        const focusables = dialogRef.current.querySelectorAll<HTMLElement>('button:not([disabled]), input:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])');
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    window.addEventListener("keydown", onKey);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    dialogRef.current?.focus();
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = prevOverflow;
      opener?.focus?.();
    };
  }, [onClose]);

  const needsHistory = alertMode === "PERCENTILE_RANGE" || alertMode === "ALL_TIME_LOW";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const priceNum = parseFloat(targetPrice) || 0;
    if ((alertMode === "TARGET_PRICE" || alertMode === "PERCENT_BELOW_TARGET") && !(priceNum > 0)) {
      setError("Enter a price above zero.");
      return;
    }
    let thresholdVal: number | undefined;
    if (alertMode === "PERCENT_BELOW_TARGET") thresholdVal = parseFloat(percentBelow);
    else if (alertMode === "PERCENTILE_RANGE") thresholdVal = parseFloat(percentileRange);

    setLoading(true);
    setError(null);
    try {
      await api.createAlert(productId, priceNum, channel, currency, alertMode, thresholdVal, notifyOnRestock);
      setSuccess(true);
      onSaved?.();
      setTimeout(onClose, 1600);
    } catch (err) {
      setError(err instanceof Error && err.message ? err.message : "Could not save the alert.");
    } finally {
      setLoading(false);
    }
  };

  const label = "block text-xs font-bold uppercase tracking-wider text-[var(--foreground-muted)] mb-1.5";
  const input = "w-full px-3.5 py-2.5 rounded-xl bg-[var(--surface-elevated)] border border-[var(--border)] text-[var(--foreground)] font-bold text-sm";

  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-0 sm:p-4 bg-black/70 backdrop-blur-sm" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="alert-modal-title"
        tabIndex={-1}
        className="bg-[var(--surface)] text-[var(--foreground)] border border-[var(--border)] rounded-t-3xl sm:rounded-3xl max-w-lg w-full max-h-[92vh] overflow-y-auto p-5 sm:p-6 shadow-2xl space-y-5 outline-none"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-xl bg-[color-mix(in_srgb,var(--accent)_16%,transparent)] text-[var(--accent-text)]">
              <Bell className="w-5 h-5" aria-hidden="true" />
            </div>
            <div>
              <h2 id="alert-modal-title" className="font-extrabold text-lg">Set a price alert</h2>
              <p className="text-xs text-[var(--foreground-muted)]">PriceHound tells you when the price reaches the level you pick.</p>
            </div>
          </div>
          <button type="button" aria-label="Close the price alert form" onClick={onClose} className="p-2 -m-1 rounded-lg text-[var(--foreground-muted)] hover:text-[var(--foreground)]">
            <X className="w-5 h-5" aria-hidden="true" />
          </button>
        </div>

        <div className="p-3 rounded-2xl border border-[var(--border)] bg-[var(--surface-elevated)]">
          <p className="font-bold text-sm line-clamp-2">{productName}</p>
          <p className="text-sm text-[var(--foreground-muted)] mt-1">
            {hasPrice ? (
              <>Lowest price right now: <strong className="text-[var(--foreground)] tabular-nums">{symbol}{effectivePrice.toFixed(2)}</strong></>
            ) : (
              "No price has been read yet. You can still set the price you would pay."
            )}
          </p>
        </div>

        {success ? (
          <div role="status" className="p-4 rounded-2xl border border-[var(--tone-down)] bg-[var(--tone-down-bg)] flex items-center gap-3 text-sm font-bold text-[var(--tone-down)]">
            <Check className="w-5 h-5 shrink-0" aria-hidden="true" /> Alert saved. You can change or remove it on the Alerts page.
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <fieldset>
              <legend className={label}>Tell me when</legend>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {MODES.map((m) => {
                  const Icon = m.icon;
                  const on = alertMode === m.id;
                  return (
                    <button
                      type="button"
                      key={m.id}
                      aria-pressed={on}
                      onClick={() => setAlertMode(m.id)}
                      className={`p-3 rounded-xl border text-left transition ${on ? "border-[var(--accent)] bg-[color-mix(in_srgb,var(--accent)_14%,transparent)]" : "border-[var(--border)] bg-[var(--surface-elevated)] hover:border-[var(--accent)]"}`}
                    >
                      <div className="flex items-center gap-1.5 font-bold text-sm">
                        <Icon className={`w-4 h-4 ${on ? "text-[var(--accent-text)]" : "text-[var(--foreground-muted)]"}`} aria-hidden="true" />
                        <span>{m.label}</span>
                      </div>
                      <p className="text-xs text-[var(--foreground-muted)] mt-1">{m.desc}</p>
                    </button>
                  );
                })}
              </div>
            </fieldset>

            {needsHistory && (
              <p role="note" className="pd-note pd-note--warn">
                This kind of alert needs history. PriceHound only treats a price as one of the lowest, or a record low, once the product has 3 or more readings spread over 7 or more days. Until then it will not fire.
              </p>
            )}

            {(alertMode === "TARGET_PRICE" || alertMode === "PERCENT_BELOW_TARGET") && (
              <div className={alertMode === "PERCENT_BELOW_TARGET" ? "grid grid-cols-2 gap-3" : ""}>
                <div>
                  <label htmlFor="alert-target" className={label}>
                    {alertMode === "TARGET_PRICE" ? `Price I would pay (${currency})` : `My number (${currency})`}
                  </label>
                  <div className="relative">
                    <span className="absolute left-3.5 top-1/2 -translate-y-1/2 text-[var(--foreground-muted)] font-bold" aria-hidden="true">{symbol}</span>
                    <input
                      id="alert-target"
                      type="number"
                      inputMode="decimal"
                      step="0.01"
                      min="0"
                      value={targetPrice}
                      onChange={(e) => setTargetPrice(e.target.value)}
                      placeholder="0.00"
                      className={`${input} ${symbol.length > 1 ? "pl-12" : "pl-8"}`}
                      required
                    />
                  </div>
                  {alertMode === "TARGET_PRICE" && hasPrice && <p className="text-xs text-[var(--foreground-muted)] mt-1">Suggested: 10% under today&apos;s lowest price. Change it to what you would really pay.</p>}
                </div>
                {alertMode === "PERCENT_BELOW_TARGET" && (
                  <div>
                    <label htmlFor="alert-percent" className={label}>Drop needed (%)</label>
                    <input id="alert-percent" type="number" step="1" min="1" max="90" value={percentBelow} onChange={(e) => setPercentBelow(e.target.value)} className={input} required />
                  </div>
                )}
              </div>
            )}

            {alertMode === "PERCENTILE_RANGE" && (
              <div>
                <label htmlFor="alert-range" className={label}>How low counts as low</label>
                <div className="flex items-center gap-3">
                  <input id="alert-range" type="range" min="5" max="30" step="5" value={percentileRange} onChange={(e) => setPercentileRange(e.target.value)} className="flex-1 accent-emerald-500" />
                  <span className="text-sm font-bold tabular-nums px-2.5 py-1 rounded-lg border border-[var(--border)] bg-[var(--surface-elevated)]">Lowest {percentileRange}%</span>
                </div>
                <p className="text-xs text-[var(--foreground-muted)] mt-1">Fires when the price is in the cheapest {percentileRange}% of the readings recorded for this product.</p>
              </div>
            )}

            <label className="p-3 rounded-xl border border-[var(--border)] bg-[var(--surface-elevated)] flex items-center justify-between gap-3 cursor-pointer">
              <span className="flex items-center gap-2 text-sm font-medium">
                <Box className="w-4 h-4 text-[var(--accent-text)]" aria-hidden="true" />
                Also tell me when it is back in stock
              </span>
              <input type="checkbox" checked={notifyOnRestock} onChange={(e) => setNotifyOnRestock(e.target.checked)} className="w-5 h-5 rounded accent-emerald-500" />
            </label>

            <fieldset>
              <legend className={label}>Send it by</legend>
              <div className="grid grid-cols-3 gap-2">
                {CHANNELS.map((ch) => {
                  const Icon = ch.icon;
                  const on = channel === ch.id;
                  return (
                    <button
                      type="button"
                      key={ch.id}
                      aria-pressed={on}
                      onClick={() => setChannel(ch.id)}
                      className={`min-h-11 rounded-xl border text-sm font-bold flex items-center justify-center gap-1.5 transition ${on ? "border-[var(--accent)] bg-[color-mix(in_srgb,var(--accent)_14%,transparent)]" : "border-[var(--border)] bg-[var(--surface-elevated)] hover:border-[var(--accent)]"}`}
                    >
                      <Icon className="w-4 h-4" aria-hidden="true" />
                      {ch.label}
                    </button>
                  );
                })}
              </div>
            </fieldset>

            {error && <div role="alert" className="p-3 rounded-xl border border-[var(--tone-up)] bg-[var(--tone-up-bg)] text-sm font-semibold text-[var(--tone-up)]">{error}</div>}

            <div className="flex gap-3 pt-1">
              <button type="button" onClick={onClose} className="pd-btn-quiet flex-1 min-h-11">Cancel</button>
              <button type="submit" disabled={loading} className="pd-btn flex-1 min-h-11">{loading ? "Saving..." : "Save alert"}</button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
};
