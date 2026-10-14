/** Pure helpers for the alerts page (no React), so they can be unit-tested with `npm test`. */

export interface PriceAlertItem {
  id: number;
  product_id: number;
  product_title: string;
  target_price: number;
  currency: string;
  alert_type: string;
  threshold_value: number | null;
  notify_on_restock: boolean;
  is_active: boolean;
  last_triggered_at: string | null;
  created_at: string;
}

export type AlertGroup = "waiting" | "fired" | "paused";

/** Paused wins; then "has fired" (it has told you at least once); everything else is still waiting. */
export function groupOf(a: Pick<PriceAlertItem, "is_active" | "last_triggered_at">): AlertGroup {
  if (!a.is_active) return "paused";
  return a.last_triggered_at ? "fired" : "waiting";
}

/** The alert types whose trigger needs 3+ readings over 7+ days of history (the backend applies the same evidence rule). */
export function needsHistory(alertType: string): boolean {
  return alertType === "PERCENTILE_RANGE" || alertType === "ALL_TIME_LOW";
}

/**
 * What the alert is waiting for, in words. `fmt` formats an amount in the alert's own currency. An unknown alert type is named as it is
 * rather than described as something it may not be.
 */
export function describeTrigger(a: Pick<PriceAlertItem, "alert_type" | "target_price" | "threshold_value" | "notify_on_restock">, fmt: (n: number) => string): string {
  const t = (a.alert_type || "").toUpperCase();
  switch (t) {
    case "TARGET_PRICE":
      return a.target_price > 0 ? `Price at or below ${fmt(a.target_price)}` : "Price target not set";
    case "PERCENT_BELOW_TARGET":
      return a.threshold_value && a.target_price > 0 ? `${a.threshold_value}% or more below ${fmt(a.target_price)}` : "A drop below the price you chose";
    case "PERCENTILE_RANGE":
      return a.threshold_value ? `Among its lowest ${a.threshold_value}% of recorded prices` : "Among its lowest recorded prices";
    case "ALL_TIME_LOW":
      return "A new lowest price on record";
    case "RESTOCK":
      return "Back in stock";
    default:
      return `Alert type "${a.alert_type}"`;
  }
}

/** How far the current price is above the target, when both are in the same currency (null when they cannot be compared). */
export function gapToTarget(now: number | null | undefined, target: number | null | undefined): { amount: number; pct: number; reached: boolean } | null {
  if (typeof now !== "number" || typeof target !== "number" || !(now > 0) || !(target > 0)) return null;
  const amount = now - target;
  return { amount: Math.max(amount, 0), pct: Math.max((amount / now) * 100, 0), reached: amount <= 0 };
}
