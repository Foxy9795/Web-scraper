"use client";

import React, { useState } from "react";
import { PlusCircle, X, Sparkles, Loader2 } from "lucide-react";
import { api } from "../lib/api";

interface TrackProductModalProps {
  isOpen: boolean;
  onClose: () => void;
  onProductTracked?: (productId: number) => void;
  onTracked?: (productId?: number) => void;
}

export const TrackProductModal: React.FC<TrackProductModalProps> = ({
  isOpen,
  onClose,
  onProductTracked,
  onTracked,
}) => {
  const [url, setUrl] = useState("");
  const [category, setCategory] = useState("Electronics");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successData, setSuccessData] = useState<any>(null);

  React.useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    if (isOpen) {
      window.addEventListener("keydown", handleKeyDown);
    }
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, onClose]);

  // Body scroll locking when open
  React.useEffect(() => {
    if (isOpen) {
      const orig = document.body.style.overflow;
      document.body.style.overflow = "hidden";
      return () => {
        document.body.style.overflow = orig;
      };
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!url.trim()) return;

    setLoading(true);
    setError(null);
    setSuccessData(null);

    try {
      const res = await api.scrapeProduct(url.trim(), category);
      setSuccessData(res);
      if (onProductTracked) onProductTracked(res.product_id);
      if (onTracked) onTracked(res.product_id);
      setTimeout(() => {
        onClose();
        setUrl("");
        setSuccessData(null);
      }, 1500);
    } catch (err: any) {
      setError(err.message || "Failed to resolve and scrape product.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm" role="dialog" aria-modal="true">
      <div className="relative w-full max-w-lg bg-zinc-950 rounded-2xl border border-zinc-800 p-6 shadow-2xl">
        <button
          type="button"
          aria-label="Close track product modal"
          onClick={onClose}
          className="absolute top-4 right-4 text-zinc-400 hover:text-white transition-colors"
        >
          <X className="w-5 h-5" />
        </button>

        <div className="flex items-center gap-3 mb-4">
          <div className="w-10 h-10 rounded-xl bg-accent/10 border border-accent/20 flex items-center justify-center text-accent">
            <PlusCircle className="w-5 h-5" />
          </div>
          <div>
            <h3 className="font-bold text-white text-base">Track New Product URL</h3>
            <p className="text-xs text-zinc-400">Triggers 5-layer cascade price scraping</p>
          </div>
        </div>

        {successData ? (
          <div className="p-4 rounded-xl bg-accent/10 border border-accent/20 text-accent space-y-2">
            <p className="font-bold text-sm">✅ Tracked Successfully via {successData.resolution_layer}!</p>
            <p className="text-xs text-zinc-300 line-clamp-1">{successData.canonical_name}</p>
            <p className="text-lg font-black text-white">{successData.formatted_price}</p>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-zinc-400 mb-1">
                Store Product URL
              </label>
              <input
                type="url"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://www.amazon.com/dp/... or https://bestbuy.com/..."
                className="w-full bg-black border border-zinc-700 rounded-xl px-4 py-2.5 text-white text-sm focus:outline-none focus:border-accent"
                required
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-zinc-400 mb-1">
                Category
              </label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full bg-black border border-zinc-700 rounded-xl px-4 py-2.5 text-white text-sm focus:outline-none focus:border-accent"
              >
                <option value="Electronics">Electronics</option>
                <option value="Gaming">Gaming</option>
                <option value="Apparel">Apparel</option>
                <option value="Home & Kitchen">Home & Kitchen</option>
                <option value="General">General</option>
              </select>
            </div>

            {error && (
              <p className="text-xs text-rose-400 bg-rose-500/10 p-3 rounded-lg border border-rose-500/20">
                {error}
              </p>
            )}

            <div className="flex justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 rounded-xl bg-zinc-900 hover:bg-zinc-800 text-zinc-300 text-sm font-medium transition-colors"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={loading}
                className="flex items-center gap-2 px-5 py-2 rounded-xl bg-accent hover:brightness-110 text-[var(--pill-active-text)] font-black font-bold text-sm transition-all disabled:opacity-50"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>Resolving Cascade...</span>
                  </>
                ) : (
                  <>
                    <Sparkles className="w-4 h-4" />
                    <span>Scrape & Track</span>
                  </>
                )}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
};
