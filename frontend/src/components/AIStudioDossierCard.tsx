"use client";

import React, { useState } from "react";
import { Sparkles, ShieldCheck, AlertTriangle, CheckCircle2, TrendingDown, Target, Bot, Loader2 } from "lucide-react";
import { AIDossierData } from "@/lib/api";

interface AIStudioDossierCardProps {
  data?: AIDossierData;
  currencySymbol?: string;
  onAskGemini?: () => Promise<void>;
}

export const AIStudioDossierCard: React.FC<AIStudioDossierCardProps> = ({
  data,
  currencySymbol = "$",
  onAskGemini,
}) => {
  const [asking, setAsking] = useState(false);
  const [askError, setAskError] = useState<string | null>(null);
  if (!data) {
    return (
      <div className="p-8 text-center text-zinc-400 text-xs font-mono border border-dashed border-white/10 rounded-2xl">
        AI Studio deal telemetry is being generated...
      </div>
    );
  }

  const recColor =
    data.recommendation === "BUY NOW"
      ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/40"
      : data.recommendation === "WAIT"
      ? "bg-amber-500/20 text-amber-300 border-amber-500/40"
      : data.recommendation === "DON'T BUY"
      ? "bg-rose-500/20 text-rose-300 border-rose-500/40"
      : "bg-blue-500/20 text-blue-300 border-blue-500/40";

  return (
    <div className="space-y-6">
      {/* Top Banner / Verdict Header */}
      <div className="apple-glass rounded-2xl p-6 border border-white/10 relative overflow-hidden">
        <div className="absolute top-0 right-0 p-4 opacity-10 pointer-events-none">
          <Bot className="w-32 h-32 text-indigo-400" />
        </div>

        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 relative z-10">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <span className="flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-mono font-semibold bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">
                <Sparkles className="w-3 h-3 text-indigo-300" />
                {data.ai_used ? "Google Gemini" : "Built-in analysis (no AI call)"}
              </span>
              <span className="text-[10px] font-mono text-zinc-400 px-2 py-0.5 rounded bg-zinc-800/80 border border-zinc-700/60">
                Model: {data.model_used}
              </span>
            </div>
            <h3 className="text-xl font-bold text-white tracking-tight">{data.ai_used ? "AI purchase recommendation" : "Deal check"}</h3>
            {!data.ai_used && data.ai_available && onAskGemini && (
              <div className="mt-3 flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  disabled={asking || data.ai_calls_left_today === 0}
                  onClick={async () => {
                    setAsking(true);
                    setAskError(null);
                    try {
                      await onAskGemini();
                    } catch (e) {
                      setAskError(e instanceof Error ? e.message : "Could not reach Gemini.");
                    } finally {
                      setAsking(false);
                    }
                  }}
                  className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-lg text-xs font-bold bg-accent hover:brightness-110 text-[var(--pill-active-text)] disabled:opacity-50 transition"
                >
                  {asking ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
                  {asking ? "Asking Gemini…" : "Ask Gemini"}
                </button>
                <span className="text-[11px] font-mono text-zinc-400">
                  {data.ai_calls_left_today === 0 ? "Today's AI calls are used up" : `Sends this product's title and prices to Google · ${data.ai_calls_left_today ?? "?"} calls left today`}
                </span>
              </div>
            )}
            {askError && <p className="mt-2 text-xs text-rose-400">{askError}</p>}
            {data.from_cache && <p className="mt-2 text-[11px] font-mono text-zinc-400">Saved answer from earlier today (no new call).</p>}
          </div>

          <div className="flex items-center gap-3">
            <div className="text-right">
              <span className="text-[10px] uppercase font-mono tracking-wider text-zinc-400 block">{data.ai_used ? "AI confidence" : "Confidence"}</span>
              <span className="text-lg font-bold font-mono text-white">{data.confidence_score}%</span>
            </div>
            <div className={`px-4 py-2 rounded-xl text-sm font-black tracking-wide border shadow-lg ${recColor}`}>
              {data.recommendation}
            </div>
          </div>
        </div>

        {/* Neural Verdict */}
        <div className="mt-5 p-4 rounded-xl bg-black/40 border border-white/5 relative z-10">
          <p className="text-sm text-zinc-200 leading-relaxed font-sans">{data.verdict}</p>
          {data.evidence_note && <p className="mt-2 text-[11px] font-mono text-zinc-400">{data.evidence_note}</p>}
        </div>

        {/* Fake Discount Warning */}
        {data.is_fake_discount && (
          <div className="mt-4 p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 flex items-start gap-3">
            <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
            <div>
              <h4 className="text-xs font-bold text-rose-300">Artificial Markup Detected</h4>
              <p className="text-xs text-rose-200/80 mt-1 leading-relaxed">
                {data.fake_discount_explanation ||
                  "The advertised list price appears to have been inflated above historical levels to simulate a larger discount."}
              </p>
            </div>
          </div>
        )}
      </div>

      {/* Grid of Key Insights and Optimal Target */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Key Takeaways (Span 2 cols) */}
        <div className="md:col-span-2 apple-glass rounded-2xl p-5 border border-white/10">
          <div className="flex items-center gap-2 mb-4">
            <ShieldCheck className="w-4 h-4 text-emerald-400" />
            <h4 className="text-xs font-bold uppercase tracking-wider text-zinc-300">Key points</h4>
          </div>
          <div className="space-y-2.5">
            {data.key_takeaways.map((point, idx) => (
              <div key={idx} className="flex items-start gap-2.5 text-xs text-zinc-300">
                <CheckCircle2 className="w-4 h-4 text-emerald-400/80 shrink-0 mt-0.5" />
                <span className="leading-snug">{point}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Optimal Target Price Card */}
        <div className="apple-glass rounded-2xl p-5 border border-white/10 flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2 mb-3">
              <Target className="w-4 h-4 text-indigo-400" />
              <h4 className="text-xs font-bold uppercase tracking-wider text-zinc-300">Target Buy Price</h4>
            </div>
            {data.optimal_target_price ? (
              <div>
                <div className="text-2xl font-black font-mono text-white mt-1">
                  {currencySymbol}{data.optimal_target_price.toFixed(2)}
                </div>
                <p className="text-[11px] text-zinc-400 mt-2 leading-snug">
                  Suggested by Gemini from the price history recorded for this product.
                </p>
              </div>
            ) : (
              <div>
                <div className="text-sm font-bold text-zinc-300 mt-1">No target price suggested</div>
                <p className="text-[11px] text-zinc-400 mt-2 leading-snug">
                  {data.ai_used ? "Gemini did not suggest a price it could back up with the recorded history." : "A target needs more price history than is recorded so far."}
                </p>
              </div>
            )}
          </div>

          <div className="mt-4 pt-3 border-t border-white/5 flex items-center justify-between text-[11px] font-mono text-zinc-400">
            <span>{data.ai_used ? "Answered by" : "Worked out by"}</span>
            <span className="text-zinc-200">{data.model_used}</span>
          </div>
        </div>
      </div>
    </div>
  );
};
