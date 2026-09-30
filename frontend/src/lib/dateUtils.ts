/**
 * Centralized Date & Timezone Utilities
 * Ensures all UTC timestamps from the backend are accurately converted
 * to the user's browser local timezone across charts, provenance cards,
 * price matrix, and audit telemetry.
 */

export function parseUTCDate(dateVal: string | Date | number | null | undefined): Date {
  if (!dateVal) return new Date();
  if (dateVal instanceof Date) return isNaN(dateVal.getTime()) ? new Date() : dateVal;
  if (typeof dateVal === "number") return new Date(dateVal);

  let s = String(dateVal).trim();
  if (!s) return new Date();

  // Replace SQL space separator with standard ISO 'T'
  s = s.replace(" ", "T");

  // If there is no UTC indicator ('Z') or numeric timezone offset (+05:30, -04:00), append 'Z'
  // so the JavaScript engine parses it as UTC rather than naive local time
  const hasTimezone = s.endsWith("Z") || s.endsWith("z") || /[+-]\d{2}(:\d{2})?$/.test(s);
  if (!hasTimezone) {
    s = s + "Z";
  }

  const d = new Date(s);
  return isNaN(d.getTime()) ? new Date() : d;
}

export function formatLocalDateTime(
  dateVal: string | Date | number | null | undefined,
  options?: Intl.DateTimeFormatOptions
): string {
  const d = parseUTCDate(dateVal);
  const defaultOptions: Intl.DateTimeFormatOptions = {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    ...options,
  };
  return d.toLocaleString("en-US", defaultOptions);
}

export function formatLocalDate(
  dateVal: string | Date | number | null | undefined,
  options?: Intl.DateTimeFormatOptions
): string {
  const d = parseUTCDate(dateVal);
  const defaultOptions: Intl.DateTimeFormatOptions = {
    month: "short",
    day: "numeric",
    year: "numeric",
    ...options,
  };
  return d.toLocaleDateString("en-US", defaultOptions);
}

export function formatLocalTime(
  dateVal: string | Date | number | null | undefined,
  options?: Intl.DateTimeFormatOptions
): string {
  const d = parseUTCDate(dateVal);
  const defaultOptions: Intl.DateTimeFormatOptions = {
    hour: "numeric",
    minute: "2-digit",
    ...options,
  };
  return d.toLocaleTimeString("en-US", defaultOptions);
}

export function formatRelativeTime(dateVal: string | Date | number | null | undefined): string {
  const d = parseUTCDate(dateVal);
  const now = Date.now();
  const diffMs = now - d.getTime();

  if (diffMs < 0) return "Just now";
  const diffSec = Math.floor(diffMs / 1000);
  if (diffSec < 60) return "Just now";
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHours = Math.floor(diffMin / 60);
  if (diffHours < 24) return `${diffHours}h ago`;
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays === 1) return "Yesterday";
  if (diffDays < 30) return `${diffDays}d ago`;

  return formatLocalDate(d);
}
