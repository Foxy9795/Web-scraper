"use client";

import React, { useState } from "react";
import { api } from "../lib/api";
import { useFocusTrap } from "../hooks/useFocusTrap";
import { Bell, X, Check, Mail, Send, Globe, Percent, Sparkles, Box, Target } from "lucide-react";

interface SetAlertModalProps {
  isOpen: boolean;
  onClose: () => void;
  productId: number;
  productName: string;
  currentPrice?: number;
  currentBestPrice?: number;
  currency?: string;
  /** open on this trigger instead of the target price */
  initialMode?: AlertMode;
}

export type AlertMode = "TARGET_PRICE" | "PERCENT_BELOW_TARGET" | "PERCENTILE_RANGE" | "ALL_TIME_LOW" | "PERCENT_DROP";

export const SetAlertModal: React.FC<SetAlertModalProps> = ({
  isOpen,
  onClose,
  productId,
  productName,
  currentPrice,
  currentBestPrice,
  currency = "USD",
  initialMode = "TARGET_PRICE",
}) => {
  const effectivePrice = currentPrice !== undefined ? currentPrice : (currentBestPrice || 0);
  const [alertMode, setAlertMode] = useState<AlertMode>(initialMode);
  const [targetPrice, setTargetPrice] = useState<string>(
    effectivePrice ? (effectivePrice * 0.9).toFixed(2) : ""
  );
  const [percentDrop, setPercentDrop] = useState<string>("5");
  const [percentBelow, setPercentBelow] = useState<string>("10");
  const [percentileRange, setPercentileRange] = useState<string>("10");
  const [notifyOnRestock, setNotifyOnRestock] = useState<boolean>(true);
  const [channel, setChannel] = useState<string>("email");
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const currencySymbol =
    currency === "INR" ? "₹" :
    currency === "EUR" ? "€" :
    currency === "GBP" ? "£" :
    currency === "JPY" ? "¥" :
    currency === "CAD" ? "CA$" :
    currency === "AUD" ? "AU$" : "$";

  React.useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    if (isOpen) {
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  // Body scroll locking when open
  React.useEffect(() => {
    if (isOpen) {
      const orig = document.body.style.overflow;
      document.body.style.overflow = "hidden";
      return () => {
        document.body.style.overflow = orig;
      };
    }
  }, [isOpen]);

  const dialogRef = React.useRef<HTMLDivElement | null>(null);
  useFocusTrap(dialogRef, isOpen);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    // a percent-drop alert has no target price (0 = none); the others keep the old fallback to the current price
    const priceNum = alertMode === "PERCENT_DROP" ? 0 : parseFloat(targetPrice) || (effectivePrice > 0 ? effectivePrice : 0);

    let thresholdVal: number | undefined = undefined;
    if (alertMode === "PERCENT_DROP") {
      thresholdVal = Math.min(90, Math.max(1, parseFloat(percentDrop) || 10));
    } else if (alertMode === "PERCENT_BELOW_TARGET") {
      thresholdVal = parseFloat(percentBelow);
    } else if (alertMode === "PERCENTILE_RANGE") {
      thresholdVal = parseFloat(percentileRange);
    }

    setLoading(true);
    setError(null);

    try {
      await api.createAlert(
        productId,
        priceNum,
        channel,
        currency,
        alertMode,
        thresholdVal,
        notifyOnRestock
      );
      setSuccess(true);
      setTimeout(() => {
        onClose();
        setSuccess(false);
      }, 1500);
    } catch (err: any) {
      setError(err.message || "Failed to set price alert.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      ref={dialogRef}
      tabIndex={-1}
      role="dialog"
      aria-modal="true"
      aria-labelledby="alert-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 animate-in fade-in duration-200"
    >
      <div className="bg-zinc-950 border border-zinc-800 rounded-3xl max-w-lg w-full p-6 shadow-2xl space-y-5">
        {/* Modal Header */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5 text-emerald-400">
            <div className="p-2 rounded-xl bg-emerald-500/10 border border-emerald-500/20">
              <Bell className="w-5 h-5" />
            </div>
            <div>
              <h3 id="alert-modal-title" className="font-extrabold text-white text-base sm:text-lg">Price alert</h3>
              <p className="text-[11px] text-zinc-400">Be told when the price falls or the product is back in stock.</p>
            </div>
          </div>
          <button
            type="button"
            aria-label="Close price alert modal"
            onClick={onClose}
            className="p-1.5 text-zinc-400 hover:text-white rounded-lg hover:bg-zinc-900 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Product Snapshot */}
        <div className="p-3 bg-black/60 rounded-2xl border border-zinc-800/80">
          <p className="font-bold text-zinc-200 text-xs line-clamp-1">{productName}</p>
          <p className="text-xs text-zinc-400 mt-0.5">
            Current Best Price: <strong className="text-emerald-400">{currencySymbol}{effectivePrice.toFixed(2)}</strong>
          </p>
        </div>

        {success ? (
          <div className="p-4 bg-emerald-500/10 border border-emerald-500/20 rounded-2xl flex items-center gap-3 text-emerald-400 text-sm font-bold animate-in zoom-in-95">
            <Check className="w-5 h-5" /> Alert saved. You will be told when it triggers.
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            
            {/* Alert Trigger Mode Selector */}
            <div>
              <label className="block text-xs font-bold uppercase tracking-wider text-zinc-400 mb-2">
                Trigger Strategy
              </label>
              <div className="grid grid-cols-2 gap-2">
                {[
                  { id: "PERCENT_DROP", label: "Any drop", icon: Percent, desc: "When the price falls by X% or more" },
                  { id: "TARGET_PRICE", label: "Target Price", icon: Target, desc: `When price drops below ${currencySymbol}X` },
                  { id: "PERCENT_BELOW_TARGET", label: "% Below Target", icon: Percent, desc: "e.g. 15% below target" },
                  { id: "PERCENTILE_RANGE", label: "Bottom 10% Range", icon: Sparkles, desc: "Lowest 10% of 90-day prices" },
                  { id: "ALL_TIME_LOW", label: "All-Time Low", icon: Sparkles, desc: "Historic record low only" }
                ].map((m) => {
                  const Icon = m.icon;
                  const isSel = alertMode === m.id;
                  return (
                    <button
                      type="button"
                      key={m.id}
                      aria-pressed={isSel}
                      onClick={() => setAlertMode(m.id as AlertMode)}
                      className={`p-2.5 rounded-xl border text-left transition ${
                        isSel
                          ? "bg-emerald-500/15 border-emerald-500 text-white shadow-sm"
                          : "bg-black/60 border-zinc-800 text-zinc-400 hover:border-zinc-700"
                      }`}
                    >
                      <div className="flex items-center gap-1.5 font-bold text-xs">
                        <Icon className={`w-3.5 h-3.5 ${isSel ? "text-emerald-400" : "text-zinc-500"}`} />
                        <span>{m.label}</span>
                      </div>
                      <p className="text-[11px] text-zinc-500 mt-0.5">{m.desc}</p>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Dynamic Inputs based on Strategy */}
            {alertMode === "TARGET_PRICE" && (
              <div>
                <label className="block text-xs font-bold uppercase tracking-wider text-zinc-400 mb-1.5">
                  Target Price ({currency})
                </label>
                <div className="relative">
                  <span className="absolute left-3.5 top-1/2 -translate-y-1/2 text-zinc-500 font-bold">{currencySymbol}</span>
                  <input
                    type="number"
                    step="0.01"
                    value={targetPrice}
                    onChange={(e) => setTargetPrice(e.target.value)}
                    placeholder="0.00"
                    className="w-full pl-8 pr-4 py-2.5 rounded-xl bg-black border border-zinc-800 text-white font-bold focus:outline-none focus:border-emerald-500 text-sm"
                    required
                  />
                </div>
              </div>
            )}

            {alertMode === "PERCENT_DROP" && (
              <div>
                <label htmlFor="drop-pct" className="block text-xs font-bold uppercase tracking-wider text-zinc-400 mb-1.5">
                  Tell me when the price falls by at least (%)
                </label>
                <input
                  id="drop-pct"
                  type="number"
                  step="1"
                  min="1"
                  max="90"
                  value={percentDrop}
                  onChange={(e) => setPercentDrop(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-black border border-zinc-800 text-emerald-400 font-bold text-sm"
                  required
                />
                <p className="text-[11px] text-zinc-500 mt-1">Compared with the price the store showed at the check before. Notices are spaced by the cooldown set in Settings.</p>
              </div>
            )}

            {alertMode === "PERCENT_BELOW_TARGET" && (
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-bold uppercase tracking-wider text-zinc-400 mb-1.5">
                    Target Baseline ({currencySymbol})
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    value={targetPrice}
                    onChange={(e) => setTargetPrice(e.target.value)}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-black border border-zinc-800 text-white font-bold text-sm"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold uppercase tracking-wider text-zinc-400 mb-1.5">
                    Required Drop (%)
                  </label>
                  <input
                    type="number"
                    step="1"
                    min="1"
                    max="90"
                    value={percentBelow}
                    onChange={(e) => setPercentBelow(e.target.value)}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-black border border-zinc-800 text-emerald-400 font-bold text-sm"
                    required
                  />
                </div>
              </div>
            )}

            {alertMode === "PERCENTILE_RANGE" && (
              <div>
                <label className="block text-xs font-bold uppercase tracking-wider text-zinc-400 mb-1.5">
                  Historical Percentile Threshold (% Range)
                </label>
                <div className="flex items-center gap-3">
                  <input
                    type="range"
                    min="5"
                    max="30"
                    step="5"
                    value={percentileRange}
                    onChange={(e) => setPercentileRange(e.target.value)}
                    className="flex-1 accent-emerald-500"
                  />
                  <span className="text-xs font-mono font-bold px-2.5 py-1 bg-black border border-zinc-800 rounded-lg text-emerald-400">
                    Bottom {percentileRange}%
                  </span>
                </div>
                <p className="text-[11px] text-zinc-500 mt-1">
                  Triggers only when the item is priced in the bottom {percentileRange}% of its 90-day recorded spectrum.
                </p>
              </div>
            )}

            {alertMode === "ALL_TIME_LOW" && (
              <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-xs text-emerald-300">
                ⭐ <strong>All-Time Low Trigger</strong>: PriceHound will automatically dispatch an alert the instant any tracked retailer drops the item to a new record-breaking historic low.
              </div>
            )}

            {/* Restock Notification Checkbox */}
            <div className="p-3 bg-black/60 rounded-xl border border-zinc-800 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Box className="w-4 h-4 text-sky-400" />
                <span className="text-xs font-medium text-zinc-300">Notify when item comes back in stock</span>
              </div>
              <input
                type="checkbox"
                checked={notifyOnRestock}
                onChange={(e) => setNotifyOnRestock(e.target.checked)}
                className="w-4 h-4 rounded accent-emerald-500"
              />
            </div>

            {/* Notification Channel */}
            <div>
              <label className="block text-xs font-bold uppercase tracking-wider text-zinc-400 mb-1.5">
                Notification Dispatch Channel
              </label>
              <div className="grid grid-cols-3 gap-2">
                {[
                  { id: "email", label: "Email", icon: Mail },
                  { id: "telegram", label: "Telegram", icon: Send },
                  { id: "webhook", label: "Webhook", icon: Globe }
                ].map((ch) => {
                  const Icon = ch.icon;
                  return (
                    <button
                      type="button"
                      key={ch.id}
                      aria-pressed={channel === ch.id}
                      onClick={() => setChannel(ch.id)}
                      className={`p-2 rounded-xl border text-xs font-bold flex items-center justify-center gap-1.5 transition ${
                        channel === ch.id
                          ? "bg-emerald-500/10 border-emerald-500 text-emerald-400"
                          : "bg-black border-zinc-800 text-zinc-400 hover:border-zinc-700"
                      }`}
                    >
                      <Icon className="w-3.5 h-3.5" />
                      {ch.label}
                    </button>
                  );
                })}
              </div>
            </div>

            {error && (
              <div className="p-3 bg-rose-500/10 border border-rose-500/20 rounded-xl text-rose-400 text-xs font-semibold">
                {error}
              </div>
            )}

            <div className="flex gap-3 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="flex-1 py-2.5 bg-zinc-900 hover:bg-zinc-800 text-zinc-300 font-bold text-xs rounded-xl transition"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={loading}
                className="flex-1 py-2.5 bg-emerald-500 hover:bg-emerald-400 text-black font-black font-bold text-xs rounded-xl transition shadow-lg shadow-emerald-500/10 disabled:opacity-50"
              >
                {loading ? "Saving..." : "Save alert"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
};
