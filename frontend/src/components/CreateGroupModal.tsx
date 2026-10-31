"use client";

import { popProps } from "@/lib/originRect";
import React, { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { X, Sparkles, FolderPlus, AlertCircle, Check } from "lucide-react";
import { ProductItem, createGroup, fetchProducts } from "@/lib/api";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";
import { useSettings } from "@/context/SettingsContext";

interface CreateGroupModalProps {
  isOpen: boolean;
  onClose: () => void;
  initialProductIds?: number[];
  initialName?: string;
  initialIcon?: string;
  initialDescription?: string;
  onSuccess?: () => void;
}

const EMOJI_OPTIONS = ["🎮", "💻", "🏋️", "🎧", "📸", "🏠", "👟", "⚡", "🎁", "📱", "📦", "🚗", "🛒", "🛠️"];
const COLOR_OPTIONS = ["#10b981", "#38bdf8", "#c084fc", "#fbbf24", "#f43f5e", "#e4e4e7"];

export const CreateGroupModal: React.FC<CreateGroupModalProps> = ({
  isOpen,
  onClose,
  initialProductIds = [],
  initialName = "",
  initialIcon = "📦",
  initialDescription = "",
  onSuccess
}) => {
  const { currency, currencySymbol } = useCurrency();
  const { themeConfig, playClickSound } = useSettings();

  const [name, setName] = useState(initialName);
  const [description, setDescription] = useState(initialDescription);
  const [icon, setIcon] = useState(initialIcon);
  const [color, setColor] = useState("#10b981");
  const [targetBudget, setTargetBudget] = useState("");
  const [selectedProductIds, setSelectedProductIds] = useState<number[]>(initialProductIds);

  const [catalogProducts, setCatalogProducts] = useState<ProductItem[]>([]);
  const [isLoadingProducts, setIsLoadingProducts] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadCatalog = async () => {
    setIsLoadingProducts(true);
    try {
      const data = await fetchProducts(currency);
      setCatalogProducts(data.products || []);
    } catch (err) {
      console.error("Failed to load catalog products", err);
    } finally {
      setIsLoadingProducts(false);
    }
  };

  useEffect(() => {
    if (isOpen) {
      setName(initialName);
      setDescription(initialDescription);
      setIcon(initialIcon);
      setSelectedProductIds(initialProductIds);
      setTargetBudget("");
      setError(null);
      loadCatalog();
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps -- reset and reload when the modal opens or its initial values change; loadCatalog is recreated every render.
  }, [isOpen, initialName, initialIcon, initialDescription, initialProductIds]);

  const handleToggleProduct = (pid: number) => {
    playClickSound();
    setSelectedProductIds((prev) =>
      prev.includes(pid) ? prev.filter((id) => id !== pid) : [...prev, pid]
    );
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError("Please enter a bundle name.");
      return;
    }
    setError(null);
    setIsSubmitting(true);
    playClickSound();

    try {
      const budgetVal = parseFloat(targetBudget);
      await createGroup({
        name: name.trim(),
        description: description.trim() || undefined,
        icon,
        color,
        target_budget: !isNaN(budgetVal) && budgetVal > 0 ? budgetVal : undefined,
        product_ids: selectedProductIds
      }, currency);

      if (onSuccess) onSuccess();
      onClose();
    } catch (err: any) {
      setError(err.message || "Failed to create group");
    } finally {
      setIsSubmitting(false);
    }
  };

  useEffect(() => {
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
  useEffect(() => {
    if (isOpen) {
      const orig = document.body.style.overflow;
      document.body.style.overflow = "hidden";
      return () => {
        document.body.style.overflow = orig;
      };
    }
  }, [isOpen]);

  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          key="create-group-modal-root"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0, transition: { duration: 0.22, ease: [0.32, 0.72, 0, 1] } }}
          transition={{ duration: 0.15 }}
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75"
          role="dialog"
          aria-modal="true"
        >
          <motion.div
            initial={popProps().initial}
            animate={popProps().animate}
            exit={popProps().exit}
            transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] }}
            style={{ willChange: "transform, opacity" }}
            className="relative w-full max-w-xl rounded-3xl bg-zinc-950 border border-zinc-800 shadow-2xl p-6 overflow-hidden max-h-[90vh] flex flex-col"
          >
          {/* Header */}
          <div className="flex items-center justify-between pb-4 border-b border-zinc-800/80 mb-5 shrink-0">
            <div className="flex items-center gap-2.5">
              <div className="p-2 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400">
                <FolderPlus className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white tracking-tight">Create Project Bundle</h3>
                <p className="text-xs text-zinc-400">Group related items, set budget targets, and track total cost</p>
              </div>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-full text-zinc-400 hover:text-white hover:bg-zinc-800 transition-colors"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Form */}
          <form onSubmit={handleCreate} className="space-y-4 overflow-y-auto pr-1 flex-1">
            {/* Bundle Name & Emoji */}
            <div>
              <label className="block text-xs font-semibold text-zinc-300 mb-1.5">Bundle Name & Icon</label>
              <div className="flex items-center gap-2.5">
                <select
                  value={icon}
                  onChange={(e) => setIcon(e.target.value)}
                  className="p-2 rounded-2xl bg-zinc-900 border border-zinc-800 text-xl focus:outline-none focus:border-emerald-500"
                >
                  {EMOJI_OPTIONS.map((em) => (
                    <option key={em} value={em}>
                      {em}
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  placeholder="e.g. Gaming Rig 2026, Living Room Upgrade, Gym Setup..."
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="flex-1 px-4 py-2.5 rounded-2xl bg-zinc-900 border border-zinc-800 text-sm text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500 font-medium"
                />
              </div>
            </div>

            {/* Description */}
            <div>
              <label className="block text-xs font-semibold text-zinc-300 mb-1.5">
                Description <span className="text-zinc-500 font-normal">(Optional)</span>
              </label>
              <input
                type="text"
                placeholder="e.g. Dedicated high-airflow custom PC build with 32GB DDR5..."
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="w-full px-4 py-2.5 rounded-2xl bg-zinc-900 border border-zinc-800 text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500"
              />
            </div>

            {/* Target Budget & Accent Color */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-zinc-300 mb-1.5">
                  Target Budget ({currencySymbol}) <span className="text-zinc-500 font-normal">(Optional)</span>
                </label>
                <input
                  type="number"
                  placeholder="e.g. 1500"
                  value={targetBudget}
                  onChange={(e) => setTargetBudget(e.target.value)}
                  className="w-full px-4 py-2.5 rounded-2xl bg-zinc-900 border border-zinc-800 text-sm text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500 font-mono"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-zinc-300 mb-1.5">Accent Color</label>
                <div className="flex items-center gap-2 pt-1">
                  {COLOR_OPTIONS.map((c) => (
                    <button
                      key={c}
                      type="button"
                      onClick={() => setColor(c)}
                      className={`w-7 h-7 rounded-full transition-transform ${
                        color === c ? "ring-2 ring-white ring-offset-2 ring-offset-zinc-950 scale-110" : "opacity-70 hover:opacity-100"
                      }`}
                      style={{ backgroundColor: c }}
                    />
                  ))}
                </div>
              </div>
            </div>

            {/* Product Picker */}
            <div>
              <div className="flex items-center justify-between mb-2">
                <label className="text-xs font-semibold text-zinc-300">
                  Select Products to Include ({selectedProductIds.length} selected)
                </label>
              </div>

              <div className="space-y-2 max-h-48 overflow-y-auto rounded-2xl bg-zinc-900/40 border border-zinc-800/80 p-2">
                {catalogProducts.map((p) => {
                  const isChecked = selectedProductIds.includes(p.id);
                  return (
                    <div
                      key={p.id}
                      onClick={() => handleToggleProduct(p.id)}
                      className={`flex items-center justify-between p-2.5 rounded-xl cursor-pointer transition-colors ${
                        isChecked
                          ? "bg-emerald-500/10 border border-emerald-500/30 text-white"
                          : "hover:bg-zinc-900 border border-transparent text-zinc-300"
                      }`}
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        <div className="w-8 h-8 rounded-lg bg-black border border-zinc-800 flex items-center justify-center shrink-0 overflow-hidden">
                          {p.image_url ? (
                            <img src={p.image_url} alt={p.title} className="w-full h-full object-contain p-0.5" />
                          ) : (
                            <span className="text-xs">📦</span>
                          )}
                        </div>
                        <div className="truncate">
                          <div className="text-xs font-semibold truncate">{p.title}</div>
                          <div className="text-[11px] text-zinc-400">
                            {p.brand ? `${p.brand} • ` : ""}
                            {p.best_price ? `${currencySymbol}${p.best_price.toFixed(2)}` : p.native_price ? `${getCurrencySymbol(p.native_currency || "USD")}${p.native_price.toFixed(2)}` : "Untracked"}
                          </div>
                        </div>
                      </div>
                      <div
                        className={`w-5 h-5 rounded-lg border flex items-center justify-center shrink-0 transition-colors ${
                          isChecked ? "bg-emerald-500 border-emerald-400 text-black" : "border-zinc-700 bg-zinc-900"
                        }`}
                      >
                        {isChecked && <Check className="w-3.5 h-3.5 stroke-[3]" />}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {error && (
              <div className="flex items-center gap-2 p-3 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            {/* Actions */}
            <div className="flex items-center justify-end gap-2.5 pt-3 border-t border-zinc-800/80">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 rounded-xl text-xs font-medium text-zinc-400 hover:text-white hover:bg-zinc-900 transition-colors"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={isSubmitting || !name.trim()}
                className={`apple-button flex items-center gap-1.5 px-6 py-2 rounded-xl text-xs font-bold ${themeConfig.buttonPrimary} shadow-lg disabled:opacity-50`}
              >
                <FolderPlus className="w-3.5 h-3.5" />
                <span>{isSubmitting ? "Creating..." : "Create Project Bundle"}</span>
              </button>
            </div>
          </form>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
