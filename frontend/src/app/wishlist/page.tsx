"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import { Heart, Trash2, ArrowUpRight, ShoppingBag, ExternalLink, ShieldCheck, Sparkles, AlertCircle } from "lucide-react";
import { API_BASE, getAuthHeaders } from "@/lib/api";
import { useSettings } from "@/context/SettingsContext";
import { useCurrency } from "@/context/CurrencyContext";
import { IOSPageTransition } from "@/components/IOSPageTransition";
import { ProductImage } from "@/components/ProductImage";

interface WishlistItem {
  id: number;
  product_id: number;
  title: string;
  canonical_name: string;
  category: string;
  image_url: string | null;
  best_price: number | null;
  currency: string;
  formatted_best_price: string;
  stores_count: number;
  added_at: string;
}

export default function WishlistPage() {
  const [items, setItems] = useState<WishlistItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [removingId, setRemovingId] = useState<number | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [loadProblem, setLoadProblem] = useState<"signin" | "error" | null>(null);
  const { themeConfig, playClickSound, animationStyle } = useSettings();
  const { currency: userCurrency } = useCurrency();

  const fetchWishlist = async () => {
    setLoading(true);
    setLoadProblem(null);
    try {
      const res = await fetch(`${API_BASE}/wishlist`, {
        headers: getAuthHeaders(),
      });
      if (res.ok) {
        const data = await res.json();
        setItems(Array.isArray(data) ? data : []);
      } else {
        setLoadProblem(res.status === 401 || res.status === 403 ? "signin" : "error");
      }
    } catch (err) {
      console.warn("Failed to load wishlist:", err);
      setLoadProblem("error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchWishlist();
  }, []);

  const handleRemove = async (productId: number) => {
    playClickSound();
    setRemovingId(productId);
    try {
      const res = await fetch(`${API_BASE}/wishlist/${productId}`, {
        method: "DELETE",
        headers: getAuthHeaders(),
      });
      if (res.ok) {
        setItems((prev) => prev.filter((item) => item.product_id !== productId));
        setStatusMsg("Removed from wishlist.");
        setTimeout(() => setStatusMsg(null), 2500);
      }
    } catch (err) {
      console.error("Error removing from wishlist:", err);
    } finally {
      setRemovingId(null);
    }
  };

  return (
    <IOSPageTransition>
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 sm:py-12 selection:bg-rose-500 selection:text-white">
        
        {/* Page Header */}
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 pb-6 border-b border-white/5 mb-8">
          <div>
            <div className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold apple-glass ${themeConfig.accentText} ${themeConfig.accentBorder} mb-3 shadow-sm`}>
              <Heart className="w-3.5 h-3.5 fill-rose-500 text-rose-500" />
              <span>Saved products</span>
            </div>
            <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight flex items-center gap-3">
              My Wishlist
              <span className={`text-sm font-mono font-bold px-2.5 py-0.5 rounded-full ${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder}`}>
                {items.length} {items.length === 1 ? "Product" : "Products"}
              </span>
            </h1>
            <p className="text-xs sm:text-sm text-zinc-400 mt-1 max-w-xl">
              Products you saved. Open one to see its lowest price and its history.
            </p>
          </div>

          {statusMsg && (
            <motion.div
              initial={{ opacity: 0, y: -10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              className="px-3.5 py-1.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs font-medium"
            >
              {statusMsg}
            </motion.div>
          )}
        </div>

        {/* Loading Skeleton */}
        {loading && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
            {[1, 2, 3].map((i) => (
              <div key={i} className="apple-glass-card rounded-3xl p-5 border border-white/5 animate-pulse space-y-4">
                <div className="h-48 rounded-2xl bg-white/5 w-full" />
                <div className="h-4 rounded bg-white/10 w-3/4" />
                <div className="h-4 rounded bg-white/5 w-1/2" />
              </div>
            ))}
          </div>
        )}

        {/* Could not load */}
        {!loading && loadProblem && (
          <div role="alert" className="pd-panel text-center max-w-lg mx-auto my-12 py-10">
            <h2 className="text-xl font-extrabold pd-fg">{loadProblem === "signin" ? "Sign in to see your wishlist" : "Could not load your wishlist"}</h2>
            <p className="text-sm pd-muted mt-2 mb-5">
              {loadProblem === "signin" ? "The wishlist belongs to an account." : "PriceHound could not be reached. Your saved products are not lost."}
            </p>
            <button type="button" className="pd-btn" onClick={() => fetchWishlist()}>Try again</button>
          </div>
        )}

        {/* Empty State */}
        {!loading && !loadProblem && items.length === 0 && (
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            className="apple-glass-card rounded-3xl p-12 text-center border border-white/10 max-w-lg mx-auto space-y-5 my-12"
          >
            <div className="w-16 h-16 rounded-full bg-rose-500/10 border border-rose-500/20 flex items-center justify-center mx-auto shadow-inner">
              <Heart className="w-8 h-8 text-rose-400" />
            </div>
            <div className="space-y-1.5">
              <h2 className="text-xl font-bold text-white">Your wishlist is empty</h2>
              <p className="text-xs text-zinc-400 max-w-sm mx-auto leading-relaxed">
                Save a product from its page and it will be listed here.
              </p>
            </div>
            <Link
              href="/"
              onClick={() => playClickSound()}
              className={`apple-button inline-flex items-center gap-2 px-6 py-2.5 rounded-full text-xs font-bold ${themeConfig.buttonPrimary} shadow-lg transition-all`}
            >
              <ShoppingBag className="w-4 h-4" />
              <span>Browse tracked products</span>
            </Link>
          </motion.div>
        )}

        {/* Product Cards Grid */}
        {!loading && !loadProblem && items.length > 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
            <AnimatePresence>
              {items.map((item) => (
                <motion.div
                  key={item.id}
                  layout
                  initial={{ opacity: 0, scale: 0.95 }}
                  animate={{ opacity: 1, scale: 1 }}
                  exit={{ opacity: 0, scale: 0.9 }}
                  whileHover={animationStyle === "reduced" ? {} : { y: -4 }}
                  className="apple-glass-card rounded-3xl p-5 border border-white/10 hover:border-white/20 transition-all flex flex-col justify-between group relative overflow-hidden shadow-xl"
                >
                  <div>
                    {/* Image Preview Container */}
                    <div className="relative h-48 rounded-2xl bg-black/40 border border-white/5 flex items-center justify-center p-4 mb-4 overflow-hidden">
                      {item.image_url ? (
                        <ProductImage
                          src={item.image_url}
                          alt={item.title}
                          category={item.category}
                          className="max-h-full max-w-full object-contain group-hover:scale-105 transition-transform duration-300"
                        />
                      ) : (
                        <ShoppingBag className="w-12 h-12 text-zinc-600" />
                      )}
                      
                      <div className="absolute top-2.5 right-2.5 flex items-center gap-1.5">
                        <button
                          type="button"
                          title="Remove from wishlist"
                          aria-label={`Remove ${item.title} from the wishlist`}
                          disabled={removingId === item.product_id}
                          onClick={() => handleRemove(item.product_id)}
                          className="w-8 h-8 rounded-full bg-black/60 hover:bg-rose-500/80 text-zinc-400 hover:text-white border border-white/10 flex items-center justify-center transition-colors shadow-md"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>

                      <div className="absolute bottom-2.5 left-2.5">
                        <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded-full bg-black/60 text-zinc-300 border border-white/10 backdrop-blur-md">
                          {item.category || "Electronics"}
                        </span>
                      </div>
                    </div>

                    {/* Product Details */}
                    <Link
                      href={`/products/${item.product_id}`}
                      onClick={() => playClickSound()}
                      className="block group-hover:text-emerald-400 transition-colors"
                    >
                      <h2 className="text-sm font-bold text-white line-clamp-2 leading-snug tracking-tight mb-2">
                        {item.title}
                      </h2>
                    </Link>
                  </div>

                  {/* Pricing Footer */}
                  <div className="pt-4 mt-2 border-t border-white/5 flex items-center justify-between">
                    <div>
                      <div className="text-[10px] text-zinc-500 uppercase tracking-wider font-semibold">
                        Lowest price
                      </div>
                      <div className="text-lg font-black text-white font-mono tracking-tight">
                        {item.formatted_best_price}
                      </div>
                    </div>

                    <Link
                      href={`/products/${item.product_id}`}
                      onClick={() => playClickSound()}
                      className={`apple-button inline-flex items-center gap-1 px-3 py-1.5 rounded-full text-xs font-bold ${themeConfig.buttonPrimary} shadow-md transition-all`}
                    >
                      <span>View product</span>
                      <ArrowUpRight className="w-3.5 h-3.5" />
                    </Link>
                  </div>
                </motion.div>
              ))}
            </AnimatePresence>
          </div>
        )}

      </main>
    </IOSPageTransition>
  );
}
