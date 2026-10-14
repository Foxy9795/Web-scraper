/**
 * How much price history a product really has, and what may be said about it.
 *
 * The root CLAUDE.md "Evidence rule for verdicts": nothing may call a discount fake or genuine, an "all-time low" or "buy now" from fewer than
 * 3 readings spread over 7+ days (the backend's `deal_metrics` uses the same limits). The UI says "not enough history" instead.
 *
 * Pure functions with no imports, so `node --test` can run them (see frontend/tests).
 */

export const MIN_READINGS = 3;
export const MIN_DAYS = 7;

export interface HistoryEvidence {
  /** Readings with a usable timestamp. */
  readings: number;
  /** Days between the first and the last reading (0 for one reading). */
  days: number;
  /** True only when there are MIN_READINGS+ readings spread over MIN_DAYS+ days. */
  enough: boolean;
  first: Date | null;
  last: Date | null;
}

/**
 * A backend timestamp as a Date, or null when it is missing or unreadable. Backend datetimes are UTC; SQLite sometimes drops the "Z",
 * so a stamp without a zone is read as UTC. (lib/dateUtils.parseUTCDate returns "now" for bad input, which would invent a reading time.)
 */
export function parseReadingTime(value: string | number | Date | null | undefined): Date | null {
  if (value === null || value === undefined || value === "") return null;
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : value;
  if (typeof value === "number") {
    const d = new Date(value);
    return Number.isNaN(d.getTime()) ? null : d;
  }
  let s = String(value).trim().replace(" ", "T");
  if (!s) return null;
  if (!(/[zZ]$/.test(s) || /[+-]\d{2}(:?\d{2})?$/.test(s.slice(10)))) s += "Z";
  const d = new Date(s);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function assessHistory(times: Array<string | number | Date | null | undefined>): HistoryEvidence {
  const stamps = times
    .map((t) => parseReadingTime(t))
    .filter((d): d is Date => d !== null)
    .sort((a, b) => a.getTime() - b.getTime());
  if (stamps.length === 0) return { readings: 0, days: 0, enough: false, first: null, last: null };
  const first = stamps[0];
  const last = stamps[stamps.length - 1];
  const days = (last.getTime() - first.getTime()) / 86_400_000;
  return {
    readings: stamps.length,
    days: Math.round(days * 10) / 10,
    enough: stamps.length >= MIN_READINGS && days >= MIN_DAYS,
    first,
    last,
  };
}

function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** One honest sentence about the history, e.g. "4 readings over 12 days" or "Not enough history yet: 2 readings over 1 day." */
export function describeHistory(e: HistoryEvidence): string {
  if (e.readings === 0) return "No price readings yet.";
  const days = e.days < 1 ? "under a day" : plural(Math.round(e.days), "day", "days");
  const base = `${plural(e.readings, "reading", "readings")} over ${days}`;
  return e.enough ? base : `Not enough history yet: ${base}.`;
}

/** What is still missing for a verdict, or null when there is enough history. */
export function whatIsMissing(e: HistoryEvidence): string | null {
  if (e.enough) return null;
  return `A price is only called good, bad or a low once it has ${MIN_READINGS}+ readings spread over ${MIN_DAYS}+ days.`;
}

/** Percent change from the first to the last reading (negative = cheaper), or null when either is missing or not above zero. */
export function changeBetween(first: number | null | undefined, last: number | null | undefined): number | null {
  if (typeof first !== "number" || typeof last !== "number") return null;
  if (!(first > 0) || !(last > 0)) return null;
  return ((last - first) / first) * 100;
}

/** Percent below the store's own list price, or null when there is no list price above the price. */
export function percentBelowList(price: number | null | undefined, list: number | null | undefined): number | null {
  if (typeof price !== "number" || typeof list !== "number") return null;
  if (!(price > 0) || !(list > price)) return null;
  return Math.round(((list - price) / list) * 100);
}
