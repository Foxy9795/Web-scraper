"use client";

import React, { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Zap, Copy, Check, ExternalLink, ShieldCheck, MessageSquare, ArrowRight, Sparkles, Building2, Store } from "lucide-react";
import { PriceMatchData, PriceMatchClaim } from "@/lib/api";
import { useSettings } from "@/context/SettingsContext";

interface PriceMatchDossierModalProps {
  data: PriceMatchData;
  currencySymbol: string;
}

export const PriceMatchDossierModal: React.FC<PriceMatchDossierModalProps> = ({
  data,
  currencySymbol,
}) => {
  const { themeConfig, playClickSound } = useSettings();
  // Defensive: an answer without these fields (e.g. a product with one store) must not crash the whole product page
  const allClaims = data?.all_claims ?? [];
  const [selectedClaim, setSelectedClaim] = useState<PriceMatchClaim | null>(
    data?.primary_claim || (allClaims.length > 0 ? allClaims[0] : null)
  );
  const [copied, setCopied] = useState(false);

  const handleCopyScript = (script: string) => {
    playClickSound();
    navigator.clipboard.writeText(script);
    setCopied(true);
    setTimeout(() => setCopied(false), 2500);
  };

  if (!data?.is_eligible || !selectedClaim) {
    return (
      <div className="p-8 text-center rounded-2xl bg-white/[0.02] border border-dashed border-white/10 text-zinc-400 text-xs">
        <ShieldCheck className="w-8 h-8 text-zinc-500 mx-auto mb-2 opacity-50" />
        {data?.message || "No price match discrepancies detected across tracked stores for this item. All stores are currently aligned."}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Top Banner: Top Opportunity */}
      <div className="p-5 rounded-2xl bg-gradient-to-r from-amber-500/10 via-amber-600/5 to-transparent border border-amber-500/30 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div className="flex items-center gap-3.5">
          <div className="p-3 rounded-2xl bg-amber-500/20 text-amber-400 border border-amber-500/40">
            <Zap className="w-6 h-6" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-bold uppercase tracking-wider text-amber-400">1-Click Price Match Guarantee</span>
              <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-300 border border-amber-500/40">
                Official Retail Policy Matched
              </span>
            </div>
            <h4 className="text-base sm:text-lg font-black text-white mt-0.5">
              Claim <span className="text-emerald-400 font-mono">+{currencySymbol}{data.best_savings_amount.toFixed(2)}</span> at {selectedClaim.target_store}
            </h4>
          </div>
        </div>

        <button
          type="button"
          onClick={() => handleCopyScript(selectedClaim.claim_script)}
          className="apple-button w-full sm:w-auto px-4 py-2.5 rounded-xl bg-gradient-to-r from-amber-500 to-amber-600 hover:from-amber-400 hover:to-amber-500 text-black font-extrabold text-xs shadow-lg shadow-amber-500/20 flex items-center justify-center gap-2 transition-all shrink-0"
        >
          {copied ? <Check className="w-4 h-4 text-emerald-950" /> : <Copy className="w-4 h-4" />}
          <span>{copied ? "Copied Chat Script!" : "Copy Support Chat Script"}</span>
        </button>
      </div>

      {/* Duel Comparison View */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {/* Store Higher Price */}
        <div className="p-4 rounded-2xl bg-white/[0.02] border border-white/10 relative">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-bold text-zinc-300 flex items-center gap-1.5">
              <Store className="w-3.5 h-3.5 text-zinc-400" />
              Target Store ({selectedClaim.target_store})
            </span>
            <span className="text-xs font-bold text-rose-400 font-mono">
              {currencySymbol}{selectedClaim.target_price.toFixed(2)}
            </span>
          </div>
          <p className="text-[11px] text-zinc-400">
            Official policy: <strong className="text-white font-medium">{selectedClaim.policy_name}</strong>. Matches live in-stock Amazon, Walmart & Target offers.
          </p>
          <div className="mt-3 flex items-center gap-2 text-[10px]">
            <a
              href={selectedClaim.chat_support_url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-amber-400 hover:underline flex items-center gap-1 font-semibold"
            >
              Open Live Support Chat <ExternalLink className="w-2.5 h-2.5" />
            </a>
          </div>
        </div>

        {/* Competitor Lower Price */}
        <div className="p-4 rounded-2xl bg-emerald-950/20 border border-emerald-500/30 relative">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-bold text-emerald-300 flex items-center gap-1.5">
              <Building2 className="w-3.5 h-3.5 text-emerald-400" />
              Competitor ({selectedClaim.competitor_store})
            </span>
            <span className="text-xs font-bold text-emerald-400 font-mono">
              {currencySymbol}{selectedClaim.competitor_price.toFixed(2)}
            </span>
          </div>
          <p className="text-[11px] text-zinc-300">
            Live proof URL verified in-stock. Eligible for immediate register or live-chat discount.
          </p>
          <div className="mt-3 flex items-center gap-2 text-[10px]">
            <a
              href={selectedClaim.competitor_url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-emerald-400 hover:underline flex items-center gap-1 font-semibold"
            >
              View Competitor Listing <ExternalLink className="w-2.5 h-2.5" />
            </a>
          </div>
        </div>
      </div>

      {/* Live Support Script Box */}
      <div className="p-4 rounded-2xl bg-black/50 border border-white/10">
        <div className="flex items-center justify-between mb-2 pb-2 border-b border-white/5">
          <div className="flex items-center gap-2">
            <MessageSquare className="w-3.5 h-3.5 text-amber-400" />
            <span className="text-xs font-bold text-white uppercase tracking-wider">Pre-Written Support Script</span>
          </div>
          <span className="text-[10px] text-zinc-400 font-mono">Click Copy & Paste into Retailer Chat</span>
        </div>
        <pre className="text-xs text-zinc-300 font-mono whitespace-pre-wrap leading-relaxed select-all bg-white/[0.01] p-3 rounded-xl border border-white/5">
          {selectedClaim.claim_script}
        </pre>
        <p className="mt-3 text-[11px] text-zinc-400 leading-snug">
          Store price-match policies change and have exclusions. Confirm the current terms on the retailer&apos;s own page before claiming.
        </p>
      </div>
    </div>
  );
};
