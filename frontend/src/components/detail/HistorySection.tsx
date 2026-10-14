"use client";

import React from "react";
import { RefreshCw } from "lucide-react";
import type { PriceHistoryPoint } from "@/lib/api";
import { PriceChart } from "@/components/PriceChart";
import { describeHistory, whatIsMissing } from "@/lib/priceEvidence";
import type { DetailModel } from "./model";

interface Props {
  history: PriceHistoryPoint[];
  currencySymbol: string;
  model: DetailModel;
  isRescraping: boolean;
  feedback: string | null;
  onRescrape: () => void;
}

export function HistorySection({ history, currencySymbol, model, isRescraping, feedback, onRescrape }: Props) {
  const { evidence } = model;
  const missing = whatIsMissing(evidence);
  return (
    <section aria-label="Price history" className="pd-panel mb-10">
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 mb-4">
        <div>
          <h2 className="text-xl font-extrabold tracking-tight pd-fg">Price history</h2>
          <p className="text-sm pd-muted mt-1">Every point is a price a store showed when it was checked. {history.length > 0 ? describeHistory(evidence) : ""}</p>
        </div>
        <button type="button" className="pd-btn-quiet" disabled={isRescraping} onClick={onRescrape} aria-label="Check the price at every linked store now">
          <RefreshCw className={`w-4 h-4 ${isRescraping ? "animate-spin" : ""}`} aria-hidden="true" />
          <span>{isRescraping ? "Checking..." : "Check price now"}</span>
        </button>
      </div>
      <div role="status" aria-live="polite">
        {feedback && <div className="pd-note mb-4 animate-fadeIn">{feedback}</div>}
      </div>
      {missing && history.length > 0 && (
        <div className="pd-note pd-note--warn mb-4" role="note">
          <span>
            <strong>Not enough history to say whether this is a good price.</strong> {missing}
          </span>
        </div>
      )}
      <PriceChart history={history} currencySymbol={currencySymbol} />
    </section>
  );
}
