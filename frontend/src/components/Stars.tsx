import { Star } from "lucide-react";

/** A rating as five stars (fractions are filled partly), then the review count when the store stated one. Nothing is drawn without a stated rating. */
export default function Stars({ rating, count, className = "" }: { rating?: number | null; count?: number | null; className?: string }) {
  if (typeof rating !== "number" || !(rating > 0)) return null;
  const r = Math.min(5, rating);
  return (
    <span className={`inline-flex items-center gap-1 ${className}`} role="img" aria-label={`Rated ${r.toFixed(1)} out of 5${count ? ` by ${count.toLocaleString()} people` : ""}`}>
      <span className="inline-flex" aria-hidden="true">
        {[0, 1, 2, 3, 4].map((i) => {
          const fill = Math.max(0, Math.min(1, r - i));
          return (
            <span key={i} className="relative inline-block h-3.5 w-3.5">
              <Star className="absolute inset-0 h-3.5 w-3.5 text-zinc-600" />
              <span className="absolute inset-0 overflow-hidden" style={{ width: `${fill * 100}%` }}>
                <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
              </span>
            </span>
          );
        })}
      </span>
      {count ? <span className="text-[11px] text-zinc-400">({count.toLocaleString()})</span> : null}
    </span>
  );
}
