"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  FolderPlus,
  Plus,
  Sparkles,
  Layers,
  ShoppingBag,
  TrendingDown,
  Target,
  ArrowRight,
  Trash2,
  CheckCircle2,
  Clock,
  Search
} from "lucide-react";
import { IOSPageTransition } from "@/components/IOSPageTransition";
import {
  ProductGroupSummary,
  SmartGroupSuggestion,
  fetchGroups,
  fetchGroupSuggestions,
  deleteGroup,
  createGroup
} from "@/lib/api";
import { CreateGroupModal } from "@/components/CreateGroupModal";
import { useCurrency } from "@/context/CurrencyContext";
import { useSettings } from "@/context/SettingsContext";
import { useAuth } from "@/context/AuthContext";

export default function GroupsPage() {
  const { currency, currencySymbol } = useCurrency();
  const { themeConfig, playClickSound } = useSettings();
  const { isAuthenticated, openAuthModal } = useAuth();

  const [groups, setGroups] = useState<ProductGroupSummary[]>([]);
  const [suggestions, setSuggestions] = useState<SmartGroupSuggestion[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [isLoading, setIsLoading] = useState(true);

  // Modal State
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [selectedSuggestion, setSelectedSuggestion] = useState<SmartGroupSuggestion | null>(null);

  const loadData = async (force = false) => {
    setIsLoading(true);
    try {
      const [groupsData, sugData] = await Promise.all([
        fetchGroups(currency, force),
        fetchGroupSuggestions()
      ]);
      setGroups(groupsData.groups || []);
      setSuggestions(sugData.suggestions || []);
    } catch (err) {
      console.error("Failed to load groups data", err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadData(true);
  // eslint-disable-next-line react-hooks/exhaustive-deps -- reload only when the currency or login state changes; loadData is recreated every render.
  }, [currency, isAuthenticated]);

  const handleDeleteGroup = async (e: React.MouseEvent, id: number) => {
    e.preventDefault();
    e.stopPropagation();
    if (!confirm("Are you sure you want to delete this project bundle?")) return;
    playClickSound();
    try {
      await deleteGroup(id);
      loadData(true);
    } catch (err) {
      console.error("Failed to delete group", err);
    }
  };

  const handleAdoptSuggestion = (sug: SmartGroupSuggestion) => {
    playClickSound();
    setSelectedSuggestion(sug);
    setIsCreateModalOpen(true);
  };

  const filteredGroups = groups.filter((g) =>
    g.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
    (g.description && g.description.toLowerCase().includes(searchQuery.toLowerCase()))
  );

  const totalBundleValue = groups.reduce((acc, g) => acc + g.best_split_total, 0);
  const totalBundleSavings = groups.reduce((acc, g) => acc + g.total_savings, 0);
  const underBudgetCount = groups.filter((g) => g.budget_analysis?.status === "UNDER_BUDGET").length;

  return (
    <IOSPageTransition>
      <main className="flex-1 max-w-[1536px] 2xl:max-w-[1720px] w-full mx-auto px-4 sm:px-8 lg:px-12 py-6 sm:py-10 selection:bg-emerald-500 selection:text-black">
        
        {/* Header Section */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-8 pb-6 border-b border-zinc-800/80">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold text-emerald-400 mb-1">
              <Layers className="w-4 h-4" />
              <span>PROJECT BUNDLES & COLLECTIONS</span>
            </div>
            <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
              Product Groups & Bundles
            </h1>
            <p className="text-sm text-zinc-400 mt-1 max-w-2xl">
              Group tracked items together for custom builds, room setups, or gift lists with multi-store basket optimization and budget tracking.
            </p>
          </div>

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => {
                playClickSound();
                setSelectedSuggestion(null);
                setIsCreateModalOpen(true);
              }}
              className={`apple-button inline-flex items-center gap-2 px-5 py-2.5 rounded-full text-xs font-bold ${themeConfig.buttonPrimary} shadow-lg`}
            >
              <Plus className="w-4 h-4 stroke-[3]" />
              <span>New Project Bundle</span>
            </button>
          </div>
        </div>

        {/* Top KPI Metrics Strip */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
          <div className="p-4 rounded-3xl bg-zinc-950/80 border border-zinc-800 shadow-xl">
            <span className="text-[11px] font-bold uppercase tracking-wider text-zinc-400">Active Bundles</span>
            <div className="text-2xl font-black text-white font-mono mt-1">{groups.length}</div>
            <div className="text-[11px] text-zinc-400 mt-0.5">Custom & Smart collections</div>
          </div>

          <div className="p-4 rounded-3xl bg-zinc-950/80 border border-zinc-800 shadow-xl">
            <span className="text-[11px] font-bold uppercase tracking-wider text-zinc-400">Total Grouped Value</span>
            <div className="text-2xl font-black text-white font-mono mt-1">
              {currencySymbol}{totalBundleValue.toFixed(2)}
            </div>
            <div className="text-[11px] text-zinc-400 mt-0.5">Sum of optimal split baskets</div>
          </div>

          <div className="p-4 rounded-3xl bg-zinc-950/80 border border-zinc-800 shadow-xl">
            <span className="text-[11px] font-bold uppercase tracking-wider text-zinc-400">Combined Savings</span>
            <div className="text-2xl font-black text-emerald-400 font-mono mt-1">
              {currencySymbol}{totalBundleSavings.toFixed(2)}
            </div>
            <div className="text-[11px] text-zinc-400 mt-0.5">Discount vs combined MSRP</div>
          </div>

          <div className="p-4 rounded-3xl bg-zinc-950/80 border border-zinc-800 shadow-xl">
            <span className="text-[11px] font-bold uppercase tracking-wider text-zinc-400">Budget Health</span>
            <div className="text-2xl font-black text-white font-mono mt-1">
              {underBudgetCount} / {groups.filter((g) => g.target_budget).length || 0}
            </div>
            <div className="text-[11px] text-zinc-400 mt-0.5">Bundles currently under budget</div>
          </div>
        </div>

        {/* Smart Auto-Group Suggestions Banner */}
        {suggestions.length > 0 && (
          <div className="mb-10 p-6 rounded-3xl bg-gradient-to-r from-emerald-500/10 via-zinc-900/60 to-zinc-950 border border-emerald-500/20 shadow-2xl relative overflow-hidden">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <Sparkles className="w-5 h-5 text-emerald-400" />
                <h3 className="text-base font-bold text-white tracking-tight">Smart Auto-Group Suggestions</h3>
              </div>
              <span className="text-[10px] uppercase font-mono px-2.5 py-1 rounded-full bg-emerald-500/10 text-emerald-300 border border-emerald-500/30">
                AI Similarity Engine
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {suggestions.map((sug) => (
                <div
                  key={sug.id}
                  className="p-4 rounded-2xl bg-black/60 border border-zinc-800/80 hover:border-emerald-500/40 transition-all flex flex-col justify-between"
                >
                  <div>
                    <div className="flex items-center gap-2.5 mb-2">
                      <span className="text-2xl">{sug.icon}</span>
                      <div>
                        <h4 className="text-xs font-bold text-white">{sug.name}</h4>
                        <span className="text-[10px] text-zinc-400">{sug.product_count} items detected</span>
                      </div>
                    </div>
                    <p className="text-xs text-zinc-400 line-clamp-2 mb-3">{sug.description}</p>
                    
                    {/* Thumbnail preview */}
                    <div className="flex items-center gap-1.5 mb-3">
                      {sug.sample_products.map((sp) => (
                        <div
                          key={sp.id}
                          className="w-7 h-7 rounded-lg bg-zinc-900 border border-zinc-800 flex items-center justify-center overflow-hidden"
                          title={sp.title}
                        >
                          {sp.image_url ? (
                            <img src={sp.image_url} alt={sp.title} className="w-full h-full object-contain p-0.5" />
                          ) : (
                            <span className="text-[10px]">📦</span>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={() => handleAdoptSuggestion(sug)}
                    className="apple-button w-full py-2 rounded-xl text-xs font-semibold bg-zinc-900 hover:bg-emerald-500 hover:text-black text-zinc-200 border border-zinc-800 transition-colors flex items-center justify-center gap-1.5"
                  >
                    <span>Adopt as Project Bundle</span>
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Search and Bundles Grid */}
        <div className="flex items-center justify-between gap-4 mb-6">
          <h2 className="text-xl font-bold text-white tracking-tight">Your Project Bundles</h2>
          <div className="relative w-72">
            <Search className="w-4 h-4 text-zinc-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search bundles..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-4 py-2 rounded-full bg-zinc-900 border border-zinc-800 text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500"
            />
          </div>
        </div>

        {filteredGroups.length === 0 ? (
          <div className="p-12 text-center rounded-3xl bg-zinc-950/60 border border-dashed border-zinc-800">
            <div className="w-14 h-14 rounded-2xl bg-zinc-900 flex items-center justify-center mx-auto mb-3 text-2xl">
              📦
            </div>
            <h3 className="text-base font-bold text-white">
              {!isAuthenticated ? "Sign In to Access Your Saved Bundles" : "No Project Bundles Found"}
            </h3>
            <p className="text-xs text-zinc-400 max-w-sm mx-auto mt-1 mb-5">
              {!isAuthenticated
                ? "Sign in to group products into bundles, see the basket price across stores, and keep your bundles between visits."
                : "Create your first project bundle to group products together and track multi-store basket prices."}
            </p>
            <div className="flex items-center justify-center gap-3">
              {!isAuthenticated && (
                <button
                  type="button"
                  onClick={() => {
                    playClickSound();
                    openAuthModal("login");
                  }}
                  className={`apple-button inline-flex items-center gap-2 px-5 py-2.5 rounded-full text-xs font-bold ${themeConfig.buttonPrimary}`}
                >
                  <span>Sign In / Join</span>
                </button>
              )}
              <button
                type="button"
                onClick={() => {
                  playClickSound();
                  if (!isAuthenticated) {
                    openAuthModal("login");
                  } else {
                    setSelectedSuggestion(null);
                    setIsCreateModalOpen(true);
                  }
                }}
                className="apple-button inline-flex items-center gap-2 px-5 py-2.5 rounded-full text-xs font-bold bg-white/10 hover:bg-white/15 text-white border border-white/10"
              >
                <Plus className="w-4 h-4" />
                <span>Create Project Bundle</span>
              </button>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {filteredGroups.map((group) => {
              const budget = group.budget_analysis;
              return (
                <Link
                  key={group.id}
                  href={`/groups/${group.id}`}
                  className="apple-glass-card block rounded-3xl p-5 border border-zinc-800 hover:border-zinc-700 transition-all relative group"
                >
                  {/* Top row: Icon, Name, Delete button */}
                  <div className="flex items-start justify-between gap-3 mb-3">
                    <div className="flex items-center gap-3 min-w-0">
                      <span className="text-3xl p-2 rounded-2xl bg-zinc-900 border border-zinc-800 shrink-0">
                        {group.icon || "📦"}
                      </span>
                      <div className="truncate">
                        <h3 className="text-base font-bold text-white group-hover:text-emerald-400 transition-colors truncate">
                          {group.name}
                        </h3>
                        <span className="text-[11px] text-zinc-400">
                          {group.item_count} {group.item_count === 1 ? "item" : "items"}
                        </span>
                      </div>
                    </div>

                    <button
                      type="button"
                      title="Delete bundle"
                      onClick={(e) => handleDeleteGroup(e, group.id)}
                      className="p-2 rounded-xl text-zinc-500 hover:text-rose-400 hover:bg-rose-500/10 transition-colors opacity-0 group-hover:opacity-100"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>

                  {group.description && (
                    <p className="text-xs text-zinc-400 line-clamp-2 mb-4">{group.description}</p>
                  )}

                  {/* Pricing Overview */}
                  <div className="p-3.5 rounded-2xl bg-zinc-900/60 border border-zinc-800/80 mb-4">
                    <div className="flex items-center justify-between text-xs mb-1">
                      <span className="text-zinc-400 font-medium">Optimal Split Cart:</span>
                      <span className="text-sm font-black font-mono text-white">
                        {currencySymbol}{group.best_split_total.toFixed(2)}
                      </span>
                    </div>

                    {group.total_savings > 0 && (
                      <div className="flex items-center justify-between text-[11px]">
                        <span className="text-zinc-400">Combined Savings:</span>
                        <span className="font-semibold text-emerald-400 font-mono">
                          -{currencySymbol}{group.total_savings.toFixed(2)} ({group.total_savings_percent}%)
                        </span>
                      </div>
                    )}
                  </div>

                  {/* Budget Health Bar if set */}
                  {budget && (
                    <div className="mb-4">
                      <div className="flex items-center justify-between text-[10px] font-semibold mb-1">
                        <span className="text-zinc-400">Budget: {currencySymbol}{budget.target_budget.toFixed(2)}</span>
                        <span className={budget.status === "UNDER_BUDGET" ? "text-emerald-400" : "text-rose-400"}>
                          {budget.status_label}
                        </span>
                      </div>
                      <div className="w-full h-1.5 rounded-full bg-zinc-900 overflow-hidden">
                        <div
                          className={`h-full rounded-full ${
                            budget.status === "UNDER_BUDGET" ? "bg-emerald-500" : "bg-rose-500"
                          }`}
                          style={{ width: `${Math.min(100, budget.utilization_percent)}%` }}
                        />
                      </div>
                    </div>
                  )}

                  {/* Product Thumbnails Preview */}
                  {group.preview_items && group.preview_items.length > 0 && (
                    <div className="flex items-center justify-between pt-3 border-t border-zinc-900">
                      <div className="flex items-center gap-1.5">
                        {group.preview_items.map((it) => (
                          <div
                            key={it.product_id}
                            className="w-7 h-7 rounded-lg bg-zinc-900 border border-zinc-800 flex items-center justify-center overflow-hidden"
                            title={it.title}
                          >
                            {it.image_url ? (
                              <img src={it.image_url} alt={it.title} className="w-full h-full object-contain p-0.5" />
                            ) : (
                              <span className="text-[10px]">📦</span>
                            )}
                          </div>
                        ))}
                      </div>
                      <span className="text-xs font-semibold text-zinc-400 group-hover:text-white flex items-center gap-1">
                        <span>View Bundle</span>
                        <ArrowRight className="w-3.5 h-3.5 group-hover:translate-x-0.5 transition-transform" />
                      </span>
                    </div>
                  )}
                </Link>
              );
            })}
          </div>
        )}

        {/* Create / Edit Group Modal */}
        <CreateGroupModal
          isOpen={isCreateModalOpen}
          onClose={() => setIsCreateModalOpen(false)}
          initialProductIds={selectedSuggestion ? selectedSuggestion.product_ids : []}
          initialName={selectedSuggestion ? selectedSuggestion.name : ""}
          initialIcon={selectedSuggestion ? selectedSuggestion.icon : "📦"}
          initialDescription={selectedSuggestion ? selectedSuggestion.description : ""}
          onSuccess={() => loadData(true)}
        />
      </main>
    </IOSPageTransition>
  );
}
