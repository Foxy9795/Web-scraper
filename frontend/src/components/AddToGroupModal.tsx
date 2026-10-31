"use client";

import { popProps } from "@/lib/originRect";
import React, { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { X, Plus, FolderPlus, Check, Sparkles, AlertCircle, ShoppingBag } from "lucide-react";
import { ProductItem, ProductGroupSummary, fetchGroups, addProductToGroup, createGroup } from "@/lib/api";
import { ProductImage } from "@/components/ProductImage";
import { useCurrency } from "@/context/CurrencyContext";
import { useSettings } from "@/context/SettingsContext";

interface AddToGroupModalProps {
  isOpen: boolean;
  onClose: () => void;
  product: { id: number; title: string; price?: number; image_url?: string } | null;
  onSuccess?: () => void;
}

const EMOJI_OPTIONS = ["🎮", "💻", "🏋️", "🎧", "📸", "🏠", "👟", "⚡", "🎁", "📱", "📦"];

export const AddToGroupModal: React.FC<AddToGroupModalProps> = ({
  isOpen,
  onClose,
  product,
  onSuccess
}) => {
  const { currency, currencySymbol } = useCurrency();
  const { themeConfig, playClickSound } = useSettings();

  const [groups, setGroups] = useState<ProductGroupSummary[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [selectedGroupId, setSelectedGroupId] = useState<number | null>(null);
  const [quantity, setQuantity] = useState(1);
  const [notes, setNotes] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Inline "Create New Group" mode
  const [isCreatingNew, setIsCreatingNew] = useState(false);
  const [newName, setNewName] = useState("");
  const [newIcon, setNewIcon] = useState("📦");
  const [newBudget, setNewBudget] = useState("");

  const loadGroups = async () => {
    setIsLoading(true);
    try {
      const data = await fetchGroups(currency, true);
      setGroups(data.groups || []);
      if (data.groups && data.groups.length > 0) {
        setSelectedGroupId(data.groups[0].id);
      } else {
        setIsCreatingNew(true);
      }
    } catch (err) {
      console.error("Failed to load groups", err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    if (isOpen) {
      loadGroups();
      setQuantity(1);
      setNotes("");
      setError(null);
      setSuccessMsg(null);
      setIsCreatingNew(false);
      setNewName("");
      setNewBudget("");
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps -- reload when the modal opens or the currency changes; loadGroups is recreated every render.
  }, [isOpen, currency]);

  const handleAdd = async () => {
    if (!product) return;
    setError(null);
    setIsSubmitting(true);
    playClickSound();

    try {
      if (isCreatingNew) {
        if (!newName.trim()) {
          setError("Please enter a group name");
          setIsSubmitting(false);
          return;
        }
        const bVal = parseFloat(newBudget);
        const newG = await createGroup({
          name: newName.trim(),
          icon: newIcon,
          target_budget: !isNaN(bVal) && bVal > 0 ? bVal : undefined,
          product_ids: [product.id]
        }, currency);
        setSuccessMsg(`Created bundle "${newG.name}" and added product!`);
      } else {
        if (!selectedGroupId) {
          setError("Please select a group");
          setIsSubmitting(false);
          return;
        }
        await addProductToGroup(selectedGroupId, product.id, quantity, notes.trim() || undefined, currency);
        const targetG = groups.find((g) => g.id === selectedGroupId);
        setSuccessMsg(`Added to "${targetG?.name || "Bundle"}"!`);
      }

      if (onSuccess) onSuccess();
      setTimeout(() => {
        onClose();
      }, 1200);
    } catch (err: any) {
      setError(err.message || "Failed to add to group");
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
      {isOpen && product && (
        <motion.div
          key="add-to-group-modal-root"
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
            className="relative w-full max-w-lg rounded-3xl bg-zinc-950 border border-zinc-800 shadow-2xl p-6 overflow-hidden"
          >
          {/* Header */}
          <div className="flex items-center justify-between pb-4 border-b border-zinc-800/80 mb-5">
            <div className="flex items-center gap-2.5">
              <div className="p-2 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400">
                <FolderPlus className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white tracking-tight">Add to Project Group</h3>
                <p className="text-xs text-zinc-400">Group items together for projects, rigs, or builds</p>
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

          {/* Product Preview Card */}
          <div className="flex items-center gap-3 p-3 rounded-2xl bg-zinc-900/60 border border-zinc-800 mb-5">
            <div className="w-12 h-12 rounded-xl bg-black border border-zinc-800 flex items-center justify-center overflow-hidden shrink-0">
              {product.image_url ? (
                <ProductImage src={product.image_url} alt={product.title} className="w-full h-full object-contain p-1" />
              ) : (
                <ShoppingBag className="w-5 h-5 text-zinc-600" />
              )}
            </div>
            <div className="flex-1 min-w-0">
              <h4 className="text-xs font-semibold text-white truncate">{product.title}</h4>
              {product.price ? (
                <p className="text-xs font-mono font-bold text-emerald-400 mt-0.5">
                  {currencySymbol}{product.price.toFixed(2)}
                </p>
              ) : null}
            </div>
          </div>

          {/* Mode Switcher: Existing Groups vs Create New */}
          <div className="flex rounded-xl bg-zinc-900 p-1 mb-4 border border-zinc-800">
            <button
              type="button"
              onClick={() => {
                playClickSound();
                setIsCreatingNew(false);
              }}
              disabled={groups.length === 0}
              className={`flex-1 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                !isCreatingNew
                  ? "bg-zinc-800 text-white shadow"
                  : "text-zinc-400 hover:text-zinc-200 disabled:opacity-30"
              }`}
            >
              Existing Bundles ({groups.length})
            </button>
            <button
              type="button"
              onClick={() => {
                playClickSound();
                setIsCreatingNew(true);
              }}
              className={`flex-1 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                isCreatingNew ? "bg-zinc-800 text-white shadow" : "text-zinc-400 hover:text-zinc-200"
              }`}
            >
              + Create New Bundle
            </button>
          </div>

          {/* Existing Groups List */}
          {!isCreatingNew ? (
            <div className="space-y-2 max-h-48 overflow-y-auto pr-1 mb-4">
              {groups.map((g) => {
                const isSelected = selectedGroupId === g.id;
                return (
                  <button
                    key={g.id}
                    type="button"
                    onClick={() => {
                      playClickSound();
                      setSelectedGroupId(g.id);
                    }}
                    className={`w-full flex items-center justify-between p-3 rounded-2xl border text-left transition-all ${
                      isSelected
                        ? "bg-emerald-500/10 border-emerald-500/40 text-white"
                        : "bg-zinc-900/40 border-zinc-800 text-zinc-300 hover:border-zinc-700"
                    }`}
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <span className="text-xl">{g.icon || "📦"}</span>
                      <div className="truncate">
                        <div className="text-xs font-bold text-white truncate">{g.name}</div>
                        <div className="text-[11px] text-zinc-400">
                          {g.item_count} {g.item_count === 1 ? "item" : "items"} • Total: {currencySymbol}
                          {g.best_split_total.toFixed(2)}
                        </div>
                      </div>
                    </div>
                    {isSelected && <Check className="w-4 h-4 text-emerald-400 shrink-0" />}
                  </button>
                );
              })}
            </div>
          ) : (
            /* Create New Group Inputs */
            <div className="space-y-3 mb-4">
              <div>
                <label className="block text-[11px] font-medium text-zinc-400 mb-1">Bundle Name</label>
                <div className="flex items-center gap-2">
                  {/* Emoji selector */}
                  <select
                    value={newIcon}
                    onChange={(e) => setNewIcon(e.target.value)}
                    className="p-2.5 rounded-xl bg-zinc-900 border border-zinc-800 text-lg focus:outline-none focus:border-emerald-500"
                  >
                    {EMOJI_OPTIONS.map((em) => (
                      <option key={em} value={em}>
                        {em}
                      </option>
                    ))}
                  </select>
                  <input
                    type="text"
                    placeholder="e.g. Gaming PC Rig 2026, Living Room Audio..."
                    value={newName}
                    onChange={(e) => setNewName(e.target.value)}
                    className="flex-1 px-3.5 py-2 rounded-xl bg-zinc-900 border border-zinc-800 text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500"
                  />
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-medium text-zinc-400 mb-1">
                  Target Budget ({currencySymbol}) <span className="text-zinc-500">(Optional)</span>
                </label>
                <input
                  type="number"
                  placeholder="e.g. 1200"
                  value={newBudget}
                  onChange={(e) => setNewBudget(e.target.value)}
                  className="w-full px-3.5 py-2 rounded-xl bg-zinc-900 border border-zinc-800 text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500 font-mono"
                />
              </div>
            </div>
          )}

          {/* Quantity & Notes */}
          {!isCreatingNew && (
            <div className="grid grid-cols-3 gap-3 mb-4">
              <div>
                <label className="block text-[11px] font-medium text-zinc-400 mb-1">Quantity</label>
                <input
                  type="number"
                  min="1"
                  max="99"
                  value={quantity}
                  onChange={(e) => setQuantity(Math.max(1, parseInt(e.target.value) || 1))}
                  className="w-full px-3 py-1.5 rounded-xl bg-zinc-900 border border-zinc-800 text-xs text-white focus:outline-none focus:border-emerald-500 font-mono"
                />
              </div>
              <div className="col-span-2">
                <label className="block text-[11px] font-medium text-zinc-400 mb-1">
                  Custom Notes <span className="text-zinc-500">(Optional)</span>
                </label>
                <input
                  type="text"
                  placeholder="e.g. Primary RAM, gift for brother..."
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  className="w-full px-3 py-1.5 rounded-xl bg-zinc-900 border border-zinc-800 text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500"
                />
              </div>
            </div>
          )}

          {/* Feedback / Alerts */}
          {error && (
            <div className="flex items-center gap-2 p-3 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs mb-4">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}
          {successMsg && (
            <div className="flex items-center gap-2 p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-xs mb-4">
              <Check className="w-4 h-4 shrink-0" />
              <span>{successMsg}</span>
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
              type="button"
              onClick={handleAdd}
              disabled={isSubmitting || (isCreatingNew && !newName.trim())}
              className={`apple-button flex items-center gap-1.5 px-5 py-2 rounded-xl text-xs font-bold ${themeConfig.buttonPrimary} shadow-lg disabled:opacity-50`}
            >
              <Plus className="w-3.5 h-3.5" />
              <span>{isSubmitting ? "Adding..." : isCreatingNew ? "Create & Add" : "Add to Bundle"}</span>
            </button>
          </div>
        </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
