"use client";

import { askConfirm } from "@/components/ConfirmHost";
import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { motion } from "framer-motion";
import {
  ArrowLeft,
  Plus,
  Trash2,
  Share2,
  Copy,
  Check,
  Edit3,
  ExternalLink,
  ShoppingBag,
  Sparkles,
  Layers,
  Store,
  CheckCircle2,
  AlertCircle
} from "lucide-react";
import { IOSPageTransition } from "@/components/IOSPageTransition";
import {
  ProductGroupDetail,
  fetchGroupDetail,
  removeProductFromGroup,
  deleteGroup,
  addProductToGroup,
  updateGroup,
  fetchProducts,
  ProductItem
} from "@/lib/api";
import { BundleOptimizationCard } from "@/components/BundleOptimizationCard";
import { ProductImage } from "@/components/ProductImage";
import { cleanStoreUrl } from "@/lib/urlUtils";
import { useCurrency, getCurrencySymbol } from "@/context/CurrencyContext";
import { useSettings } from "@/context/SettingsContext";

export default function GroupDetailPage() {
  const params = useParams();
  const router = useRouter();
  const groupId = parseInt(params.id as string);

  const { currency, currencySymbol } = useCurrency();
  const { themeConfig, playClickSound } = useSettings();

  const [bundle, setBundle] = useState<ProductGroupDetail | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isCopied, setIsCopied] = useState(false);

  // Quick Add Item Drawer / Modal state
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [catalogProducts, setCatalogProducts] = useState<ProductItem[]>([]);
  const [selectedAddPid, setSelectedAddPid] = useState<number | null>(null);

  // Edit Metadata Modal state
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [editName, setEditName] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [editBudget, setEditBudget] = useState("");
  const [editIcon, setEditIcon] = useState("📦");

  const loadBundle = async (force = false) => {
    if (isNaN(groupId)) return;
    setIsLoading(true);
    try {
      const data = await fetchGroupDetail(groupId, currency, force);
      setBundle(data);
      setEditName(data.name);
      setEditDescription(data.description || "");
      setEditBudget(data.budget_analysis?.target_budget ? data.budget_analysis.target_budget.toString() : "");
      setEditIcon(data.icon || "📦");
    } catch (err) {
      console.error("Failed to load group detail", err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadBundle();
  // eslint-disable-next-line react-hooks/exhaustive-deps -- reload only when the group id or currency changes; loadBundle is recreated every render.
  }, [groupId, currency]);

  const handleRemoveItem = async (pid: number) => {
    if (!bundle) return;
    playClickSound();
    try {
      const updated = await removeProductFromGroup(bundle.group_id, pid, currency);
      setBundle(updated);
    } catch (err) {
      console.error("Failed to remove item", err);
    }
  };

  const handleDeleteGroup = async () => {
    if (!bundle) return;
    if (!(await askConfirm(`Delete the bundle "${bundle.name}"?`))) return;
    playClickSound();
    try {
      await deleteGroup(bundle.group_id);
      router.push("/groups");
    } catch (err) {
      console.error("Failed to delete bundle", err);
    }
  };

  const handleUpdateGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!bundle || !editName.trim()) return;
    playClickSound();
    try {
      const bVal = parseFloat(editBudget);
      const updated = await updateGroup(
        bundle.group_id,
        {
          name: editName.trim(),
          description: editDescription.trim() || undefined,
          icon: editIcon,
          target_budget: !isNaN(bVal) && bVal > 0 ? bVal : undefined
        },
        currency
      );
      setBundle(updated);
      setIsEditOpen(false);
    } catch (err) {
      console.error("Failed to update bundle", err);
    }
  };

  const handleOpenAdd = async () => {
    playClickSound();
    setIsAddOpen(true);
    try {
      const data = await fetchProducts(currency);
      const existingIds = new Set(bundle?.items.map((it) => it.product_id) || []);
      setCatalogProducts(data.products.filter((p) => !existingIds.has(p.id)));
    } catch (err) {
      console.error("Failed to load catalog products", err);
    }
  };

  const handleQuickAdd = async (pid: number) => {
    if (!bundle) return;
    playClickSound();
    try {
      const updated = await addProductToGroup(bundle.group_id, pid, 1, undefined, currency);
      setBundle(updated);
      setIsAddOpen(false);
    } catch (err) {
      console.error("Failed to add product", err);
    }
  };

  const handleCopyMarkdown = () => {
    if (!bundle) return;
    playClickSound();

    let md = `# Project Bundle: ${bundle.icon} ${bundle.name}\n`;
    if (bundle.description) md += `*${bundle.description}*\n\n`;
    md += `**Optimal Split Cart Total**: ${currencySymbol}${bundle.best_split_total.toFixed(2)}\n`;
    md += `**Total Savings**: ${currencySymbol}${bundle.total_savings.toFixed(2)} (${bundle.total_savings_percent}% off MSRP)\n\n`;
    md += `## Items Breakdown\n`;
    bundle.items.forEach((it, idx) => {
      md += `${idx + 1}. **${it.title}** (Qty: ${it.quantity}) - ${currencySymbol}${it.unit_price.toFixed(2)} at ${it.best_store_name}\n`;
      if (it.notes) md += `   *Note: ${it.notes}*\n`;
      if (it.best_url) md += `   *Link: ${it.best_url}*\n`;
    });

    navigator.clipboard.writeText(md);
    setIsCopied(true);
    setTimeout(() => setIsCopied(false), 2000);
  };

  if (isLoading || !bundle) {
    return (
      <div className="flex-1 flex items-center justify-center py-24">
        <div className="flex flex-col items-center gap-3">
          <div className="w-8 h-8 rounded-full border-2 border-emerald-500 border-t-transparent animate-spin" />
          <span className="text-xs text-zinc-400">Loading project bundle...</span>
        </div>
      </div>
    );
  }

  return (
    <IOSPageTransition>
      <main className="flex-1 max-w-[1536px] 2xl:max-w-[1720px] w-full mx-auto px-4 sm:px-8 lg:px-12 py-6 sm:py-10 selection:bg-emerald-500 selection:text-black">
        
        {/* Back Link */}
        <div className="mb-6">
          <Link
            href="/groups"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-zinc-400 hover:text-white transition-colors"
          >
            <ArrowLeft className="w-4 h-4" />
            <span>Back to All Project Bundles</span>
          </Link>
        </div>

        {/* Bundle Header */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 mb-8 pb-6 border-b border-zinc-800/80">
          <div className="flex items-start gap-4">
            <span className="text-4xl p-3 rounded-3xl bg-zinc-950 border border-zinc-800 shrink-0 shadow-xl">
              {bundle.icon || "📦"}
            </span>
            <div>
              <div className="flex items-center gap-2 mb-1">
                <span className="text-[11px] font-mono font-bold uppercase px-2.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">
                  {bundle.item_count} {bundle.item_count === 1 ? "Product" : "Products"}
                </span>
                {bundle.budget_analysis && (
                  <span
                    className={`text-[11px] font-mono font-bold uppercase px-2.5 py-0.5 rounded-full border ${
                      bundle.budget_analysis.status === "UNDER_BUDGET"
                        ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/30"
                        : "bg-rose-500/10 text-rose-400 border-rose-500/30"
                    }`}
                  >
                    {bundle.budget_analysis.status_label}
                  </span>
                )}
              </div>
              <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
                {bundle.name}
              </h1>
              {bundle.description && (
                <p className="text-xs text-zinc-400 mt-1 max-w-2xl">{bundle.description}</p>
              )}
            </div>
          </div>

          {/* Action buttons */}
          <div className="flex items-center flex-wrap gap-2.5">
            <button
              type="button"
              onClick={handleCopyMarkdown}
              className="apple-button inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-zinc-900 hover:bg-zinc-800 text-zinc-200 border border-zinc-800 transition-colors"
            >
              {isCopied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5 text-zinc-400" />}
              <span>{isCopied ? "Copied Markdown!" : "Copy Summary"}</span>
            </button>

            <button
              type="button"
              onClick={() => {
                playClickSound();
                setIsEditOpen(true);
              }}
              className="apple-button inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-zinc-900 hover:bg-zinc-800 text-zinc-200 border border-zinc-800 transition-colors"
            >
              <Edit3 className="w-3.5 h-3.5 text-zinc-400" />
              <span>Edit Bundle</span>
            </button>

            <button
              type="button"
              onClick={handleOpenAdd}
              className={`apple-button inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-bold ${themeConfig.buttonPrimary} shadow-lg`}
            >
              <Plus className="w-4 h-4" />
              <span>Add Items</span>
            </button>

            <button
              type="button"
              title="Delete bundle"
              onClick={handleDeleteGroup}
              className="p-2 rounded-xl text-zinc-500 hover:text-rose-400 hover:bg-rose-500/10 transition-colors border border-transparent hover:border-rose-500/20"
            >
              <Trash2 className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Multi-Store Basket Optimizer & KPI Strips */}
        <div className="mb-10">
          <BundleOptimizationCard bundle={bundle} />
        </div>

        {/* Items List Section */}
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-base font-bold text-white tracking-tight">
              Bundle Items ({bundle.item_count})
            </h3>
            <button
              type="button"
              onClick={handleOpenAdd}
              className="text-xs font-semibold text-emerald-400 hover:text-emerald-300 flex items-center gap-1"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add Product</span>
            </button>
          </div>

          {bundle.items.length === 0 ? (
            <div className="p-8 text-center rounded-3xl bg-zinc-950/60 border border-dashed border-zinc-800">
              <ShoppingBag className="w-8 h-8 text-zinc-600 mx-auto mb-2" />
              <p className="text-xs text-zinc-400">No items currently in this bundle.</p>
              <button
                type="button"
                onClick={handleOpenAdd}
                className="mt-3 px-4 py-1.5 rounded-full text-xs font-bold bg-emerald-500 text-black"
              >
                Browse & Add Products
              </button>
            </div>
          ) : (
            <div className="space-y-3">
              {bundle.items.map((item) => (
                <div
                  key={item.item_id}
                  className="apple-glass-card p-4 rounded-2xl border border-zinc-800/90 hover:border-zinc-700/90 transition-all flex flex-col sm:flex-row sm:items-center justify-between gap-4"
                >
                  <div className="flex items-center gap-3.5 min-w-0">
                    <div className="w-14 h-14 rounded-xl bg-black border border-zinc-800 flex items-center justify-center shrink-0 overflow-hidden">
                      {item.image_url ? (
                        <ProductImage src={item.image_url} alt={item.title} category={item.category} className="w-full h-full object-contain p-1" />
                      ) : (
                        <span className="text-lg">📦</span>
                      )}
                    </div>
                    <div className="min-w-0">
                      <Link
                        href={`/products/${item.product_id}`}
                        className="text-sm font-bold text-white hover:text-emerald-400 transition-colors line-clamp-1 block"
                      >
                        {item.title}
                      </Link>
                      <div className="flex items-center gap-2 text-[11px] text-zinc-400 mt-0.5">
                        {item.brand && <span>{item.brand} •</span>}
                        <span className="text-zinc-500">{item.category || "General"}</span>
                        <span>• Qty: {item.quantity}</span>
                      </div>
                      {item.notes && (
                        <div className="text-[11px] text-zinc-400 italic mt-1">
                          &quot;{item.notes}&quot;
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Pricing & Best Store */}
                  <div className="flex items-center justify-between sm:justify-end gap-5 shrink-0 pt-2 sm:pt-0 border-t sm:border-t-0 border-zinc-900">
                    <div className="text-right">
                      <div className="text-sm font-black font-mono text-emerald-400">
                        {currencySymbol}{item.total_price.toFixed(2)}
                      </div>
                      <div className="text-[11px] text-zinc-400">
                        ({currencySymbol}{item.unit_price.toFixed(2)}/ea at{" "}
                        <span className="text-zinc-300 font-medium">{item.best_store_name}</span>)
                      </div>
                    </div>

                    <div className="flex items-center gap-2">
                      {item.best_url && (
                        <a
                          href={cleanStoreUrl(item.best_url)}
                          target="_blank"
                          rel="noopener noreferrer"
                          referrerPolicy="no-referrer"
                          className="p-2 rounded-xl text-zinc-400 hover:text-white hover:bg-zinc-800 transition-colors"
                          title="Visit product on store"
                        >
                          <ExternalLink className="w-4 h-4" />
                        </a>
                      )}
                      <button
                        type="button"
                        onClick={() => handleRemoveItem(item.product_id)}
                        className="p-2 rounded-xl text-zinc-500 hover:text-rose-400 hover:bg-rose-500/10 transition-colors"
                        title="Remove from bundle"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Quick Add Product Drawer Modal */}
        {isAddOpen && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
            <div className="w-full max-w-lg rounded-3xl bg-zinc-950 border border-zinc-800 p-6 shadow-2xl">
              <h3 className="text-sm font-bold text-white mb-2">Add Product to Bundle</h3>
              <p className="text-xs text-zinc-400 mb-4">Choose from your tracked catalog products</p>

              <div className="space-y-2 max-h-60 overflow-y-auto pr-1 mb-5">
                {catalogProducts.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => handleQuickAdd(p.id)}
                    className="w-full flex items-center justify-between p-2.5 rounded-2xl bg-zinc-900/60 hover:bg-zinc-800 border border-zinc-800 text-left transition-colors"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <div className="w-8 h-8 rounded-lg bg-black border border-zinc-800 flex items-center justify-center overflow-hidden shrink-0">
                        {p.image_url ? (
                          <img src={p.image_url} alt={p.title} className="w-full h-full object-contain" />
                        ) : (
                          <span>📦</span>
                        )}
                      </div>
                      <div className="truncate">
                        <div className="text-xs font-semibold text-white truncate">{p.title}</div>
                        <div className="text-[11px] text-zinc-400">
                          {p.best_price ? `${currencySymbol}${p.best_price.toFixed(2)}` : p.native_price ? `${getCurrencySymbol(p.native_currency || "USD")}${p.native_price.toFixed(2)}` : "Untracked"}
                        </div>
                      </div>
                    </div>
                    <Plus className="w-4 h-4 text-emerald-400 shrink-0" />
                  </button>
                ))}
              </div>

              <div className="flex justify-end">
                <button
                  type="button"
                  onClick={() => setIsAddOpen(false)}
                  className="px-4 py-2 rounded-xl text-xs font-medium text-zinc-400 hover:text-white"
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Edit Bundle Modal */}
        {isEditOpen && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
            <form
              onSubmit={handleUpdateGroup}
              className="w-full max-w-md rounded-3xl bg-zinc-950 border border-zinc-800 p-6 shadow-2xl space-y-4"
            >
              <h3 className="text-sm font-bold text-white">Edit Bundle Settings</h3>
              <div>
                <label className="block text-xs text-zinc-400 mb-1">Bundle Name</label>
                <input
                  type="text"
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  className="w-full px-3.5 py-2 rounded-xl bg-zinc-900 border border-zinc-800 text-xs text-white focus:outline-none focus:border-emerald-500"
                />
              </div>

              <div>
                <label className="block text-xs text-zinc-400 mb-1">Target Budget ({currencySymbol})</label>
                <input
                  type="number"
                  value={editBudget}
                  onChange={(e) => setEditBudget(e.target.value)}
                  className="w-full px-3.5 py-2 rounded-xl bg-zinc-900 border border-zinc-800 text-xs text-white focus:outline-none focus:border-emerald-500 font-mono"
                />
              </div>

              <div>
                <label className="block text-xs text-zinc-400 mb-1">Description</label>
                <input
                  type="text"
                  value={editDescription}
                  onChange={(e) => setEditDescription(e.target.value)}
                  className="w-full px-3.5 py-2 rounded-xl bg-zinc-900 border border-zinc-800 text-xs text-white focus:outline-none focus:border-emerald-500"
                />
              </div>

              <div className="flex justify-end gap-2 pt-2 border-t border-zinc-800">
                <button
                  type="button"
                  onClick={() => setIsEditOpen(false)}
                  className="px-3 py-1.5 rounded-xl text-xs text-zinc-400 hover:text-white"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-1.5 rounded-xl text-xs font-bold bg-emerald-500 text-black"
                >
                  Save Changes
                </button>
              </div>
            </form>
          </div>
        )}
      </main>
    </IOSPageTransition>
  );
}
