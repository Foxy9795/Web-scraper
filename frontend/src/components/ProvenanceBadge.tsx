import React from "react";
import { ShieldCheck, AlertTriangle, Clock, XCircle } from "lucide-react";

interface ProvenanceBadgeProps {
  dataSource: string;
  scrapeLayer?: string;
  className?: string;
}

const layerWords = (layer?: string): string | null => {
  if (!layer) return null;
  const l = layer.toUpperCase();
  if (l.startsWith("L0")) return "store's own data";
  if (l.startsWith("L1") || l.startsWith("L2")) return "page read";
  if (l.startsWith("L4")) return "browser read";
  return null;
};

export const ProvenanceBadge: React.FC<ProvenanceBadgeProps> = ({
  dataSource,
  scrapeLayer,
  className = "",
}) => {
  const source = (dataSource || "").toLowerCase();

  if (source === "scraped_live") {
    return (
      <span
        className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-emerald-500/10 text-emerald-300 border border-emerald-500/20 backdrop-blur-md shadow-sm ${className}`}
        title={`Authentic live data read from the store (${layerWords(scrapeLayer) ?? "page read"})`}
      >
        <ShieldCheck className="w-3.5 h-3.5 text-emerald-400 stroke-[2.5]" />
        <span>LIVE SCRAPED</span>
        {layerWords(scrapeLayer) && (
          <span className="text-[11px] bg-emerald-500/20 px-2 py-0.5 rounded-full text-emerald-300 font-mono">
            {layerWords(scrapeLayer)}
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
      className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-rose-500/10 text-rose-300 border border-rose-500/20 backdrop-blur-md ${className}`}
      title="Live scrape failed across all layers"
    >
      <XCircle className="w-3.5 h-3.5 text-rose-400 stroke-[2.5]" />
      <span>UNAVAILABLE</span>
    </span>
  );
};
