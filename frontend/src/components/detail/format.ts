import type { ShownAmount } from "@/context/CurrencyContext";
import { getCurrencySymbol } from "@/context/CurrencyContext";
import type { ThemeId } from "@/context/SettingsContext";

export type DetailKind = "receipt" | "trail" | "lanes";

/** Receipt, Trailhead and Lanes each get their own treatment; the other themes use the clean Lanes structure. */
export function detailKind(theme: ThemeId): DetailKind {
  if (theme === "receipt-navy") return "receipt";
  if (theme === "dusk-trail") return "trail";
  return "lanes";
}

/** "$246.51", "₹3,999.00" or "RUB 5,000.00": always the symbol or code of the currency the number is really in. */
export function money(a: ShownAmount, digits = 2): string {
  return `${getCurrencySymbol(a.currency)}${a.value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;
}

/** An amount in a plain currency code (history readings, alerts). */
export function moneyIn(value: number, currency: string, digits = 2): string {
  return `${getCurrencySymbol(currency)}${value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;
}

export function shortDate(d: Date | null): string {
  return d ? d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }) : "unknown";
}

export function dateTime(d: Date | null): string {
  return d ? d.toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "not recorded";
}

/** Plain-words source of a price (the backend's data_source values). Unknown values are called unknown, not "failed". */
export function sourceLabel(dataSource?: string | null): { text: string; tone: "ok" | "warn" | "flat" } {
  switch ((dataSource || "").toLowerCase()) {
    case "scraped_live":
      return { text: "Read from the store page", tone: "ok" };
    case "manual_override":
      return { text: "Entered by hand", tone: "warn" };
    case "stale":
      return { text: "Older reading, not refreshed yet", tone: "warn" };
    case "flagged_anomaly":
      return { text: "Unusual jump, waiting for a second reading", tone: "warn" };
    default:
      return { text: "Source not recorded", tone: "flat" };
  }
}

export function percentText(pct: number, digits = 1): string {
  return `${Math.abs(pct).toFixed(digits)}%`;
}
