import React from "react";
import { ShieldCheck, AlertTriangle, Clock, XCircle } from "lucide-react";

interface ProvenanceBadgeProps {
  dataSource: string;
  scrapeLayer?: string;
  /** Set when the latest scrape attempt failed; the listing then still shows its last good price. */
  lastScrapeError?: string | null;
  className?: string;
}

export const ProvenanceBadge: React.FC<ProvenanceBadgeProps> = ({
  dataSource,
  scrapeLayer,
  lastScrapeError,
  className = "",
}) => {
  const source = (dataSource || "").toLowerCase();

  const layer = (scrapeLayer || "").toUpperCase();
  const lastScrapeFailed =
    Boolean(lastScrapeError) ||
    layer.startsWith("FAILED") ||
    layer === "IDENTITY_MISMATCH" ||
    layer === "CONDITION_MISMATCH" ||
    layer === "CIRCUIT_BREAKER_OPEN";

  // The listing still holds its last good price, but the most recent attempt did not produce a reading.
  if (source === "scraped_live" && lastScrapeFailed) {
    return (
      <span
        className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-amber-500/10 text-amber-300 border border-amber-500/20 backdrop-blur-md shadow-sm ${className}`}
        title={`The latest scrape failed${lastScrapeError ? ` (${lastScrapeError})` : ""}, so this is the last price that was successfully read, not a fresh one`}
      >
        <Clock className="w-3.5 h-3.5 text-amber-400 stroke-[2.5]" />
        <span>LAST KNOWN PRICE</span>
        <span className="text-[10px] bg-amber-500/20 px-2 py-0.5 rounded-full text-amber-300 font-mono">
          latest scrape failed
        </span>
      </span>
    );
  }

  if (source === "scraped_live") {
    return (
      <span
        className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-emerald-500/10 text-emerald-300 border border-emerald-500/20 backdrop-blur-md shadow-sm ${className}`}
        title={`Authentic live data scraped via ${scrapeLayer || "Engine"}`}
      >
        <ShieldCheck className="w-3.5 h-3.5 text-emerald-400 stroke-[2.5]" />
        <span>Read from the store page</span>
        {scrapeLayer && (
          <span className="text-[10px] bg-emerald-500/20 px-2 py-0.5 rounded-full text-emerald-300 font-mono">
            {scrapeLayer}
          </span>
        )}
      </span>
    );
  }

  if (source === "flagged_anomaly") {
    return (
      <span
        className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-amber-500/10 text-amber-300 border border-amber-500/20 backdrop-blur-md shadow-sm ${className}`}
        title="Price spike/drop flagged as anomaly pending verification"
      >
        <AlertTriangle className="w-3.5 h-3.5 text-amber-400 stroke-[2.5]" />
        <span>FLAGGED ANOMALY</span>
      </span>
    );
  }

  if (source === "manual_override") {
    return (
      <span
        className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-amber-500/10 text-amber-300 border border-amber-500/20 backdrop-blur-md ${className}`}
        title="Manual user override value"
      >
        <AlertTriangle className="w-3.5 h-3.5 text-amber-400 stroke-[2.5]" />
        <span>MANUAL OVERRIDE</span>
      </span>
    );
  }

  if (source === "stale") {
    return (
      <span
        className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium apple-glass-pill text-zinc-400 ${className}`}
        title="Cached data awaiting next scheduled sweep"
      >
        <Clock className="w-3.5 h-3.5 text-zinc-400" />
        <span>STALE</span>
      </span>
    );
  }

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold apple-glass-pill text-zinc-400 ${className}`}
      title="PriceHound has no record of where this price came from"
    >
      <XCircle className="w-3.5 h-3.5 text-zinc-400 stroke-[2.5]" aria-hidden="true" />
      <span>Source not recorded</span>
    </span>
  );
};
