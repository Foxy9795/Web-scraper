"use client";

import React, { useState, useEffect, useRef, useMemo } from "react";
import { useRouter } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import {
  Search,
  Flame,
  Store as StoreIcon,
  ShieldCheck,
  Sliders,
  DollarSign,
  Palette,
  ArrowRight,
  ExternalLink,
  Command,
  X,
  Plus,
  ShoppingBag,
  Sparkles,
  Zap,
  Globe2,
  Layers,
} from "lucide-react";
import { useSettings, ACTIVE_THEMES, ThemeId } from "@/context/SettingsContext";
import { useCurrency, SUPPORTED_CURRENCIES, getCurrencySymbol } from "@/context/CurrencyContext";
import { fetchProducts, ProductItem, fetchStores, StoreItem } from "@/lib/api";

interface CommandPaletteProps {
  isOpen: boolean;
  onClose: () => void;
  onOpenTrackModal?: () => void;
}

export const CommandPalette: React.FC<CommandPaletteProps> = ({
  isOpen,
  onClose,
  onOpenTrackModal,
}) => {
  const router = useRouter();
  const { theme, setTheme, themeConfig, animationStyle, playClickSound } = useSettings();
  const { currency, setCurrency, currencySymbol } = useCurrency();

  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [products, setProducts] = useState<ProductItem[]>([]);
  const [stores, setStores] = useState<StoreItem[]>([]);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);

  // Autofocus input on open
  useEffect(() => {
    if (isOpen) {
      setQuery("");
      setSelectedIndex(0);
      setTimeout(() => inputRef.current?.focus(), 50);
    }
  }, [isOpen]);

  // Load products and top stores for quick searching
  useEffect(() => {
    if (isOpen) {
      fetchProducts(currency)
        .then((res) => setProducts(res.products || []))
        .catch(() => {});
      fetchStores("ALL", "ALL")
        .then((res) => setStores(res.stores || []))
        .catch(() => {});
    }
  }, [isOpen, currency]);

  // Navigation Items
  const navigationItems = useMemo(
    () => [
      {
        id: "nav-catalog",
        title: "Catalog Overview",
        subtitle: "Live multi-store product catalog and tracking",
        category: "Navigation",
        icon: ShoppingBag,
        action: () => router.push("/"),
      },
      {
        id: "nav-bundles",
        title: "Project Bundles & Collections",
        subtitle: "Organize custom builds, multi-store basket optimizer, and budget health",
        category: "Navigation",
        icon: Layers,
        action: () => router.push("/groups"),
      },
      {
        id: "nav-deals",
        title: "Deals & Price Drops",
        subtitle: "Active price drops and lowest-in-90-days deals",
        category: "Navigation",
        icon: Flame,
        action: () => router.push("/deals"),
      },
      {
        id: "nav-stores",
        title: "850+ Store Directory",
        subtitle: "Browse verified US, Indian, and Global retailers",
        category: "Navigation",
        icon: StoreIcon,
        action: () => router.push("/stores"),
      },
      {
        id: "nav-audit",
        title: "Self-Audit Diagnostics",
        subtitle: "8-point SQL verification and data provenance health",
        category: "Navigation",
        icon: ShieldCheck,
        action: () => router.push("/audit"),
      },
      {
        id: "nav-settings",
        title: "System Settings",
        subtitle: "Themes, physics, tactile audio, and price alert webhooks",
        category: "Navigation",
        icon: Sliders,
        action: () => router.push("/settings"),
      },
      {
        id: "action-track",
        title: "Track Any Product URL",
        subtitle: "Live 5-layer cascade scraper for any store link",
        category: "Quick Actions",
        icon: Plus,
        action: () => {
          if (onOpenTrackModal) onOpenTrackModal();
        },
      },
    ],
    [router, onOpenTrackModal]
  );

  // Filtered Results
  const filteredItems = useMemo(() => {
    const q = query.trim().toLowerCase();

    // 1. Navigation & Actions matching
    const matchedNav = navigationItems.filter(
      (item) =>
        item.title.toLowerCase().includes(q) ||
        item.subtitle.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q)
    );

    // 2. Currencies matching
    const matchedCurrencies = SUPPORTED_CURRENCIES.filter(
      (c) =>
        c.code.toLowerCase().includes(q) ||
        c.name.toLowerCase().includes(q) ||
        c.symbol.includes(q)
    )
      .slice(0, q ? 8 : 4)
      .map((c) => ({
        id: `currency-${c.code}`,
        title: `Switch Currency to ${c.code} (${c.symbol})`,
        subtitle: `${c.name} • Active live FX rate conversion`,
        category: "Currency Switcher",
        icon: DollarSign,
        badge: c.code === currency ? "ACTIVE" : undefined,
        action: () => {
          setCurrency(c.code);
          playClickSound();
        },
      }));

    // 3. Themes matching
    const matchedThemes = ACTIVE_THEMES
      .filter(
        (t) =>
          t.name.toLowerCase().includes(q) ||
          t.tagline.toLowerCase().includes(q) ||
          t.category.toLowerCase().includes(q)
      )
      .slice(0, q ? 8 : 4)
      .map((t) => ({
        id: `theme-${t.id}`,
        title: `Set Theme: ${t.name}`,
        subtitle: t.tagline,
        category: "Theme Engine",
        icon: Palette,
        badge: t.id === theme ? "ACTIVE" : t.category.toUpperCase(),
        action: () => {
          setTheme(t.id as ThemeId);
          playClickSound();
        },
      }));

    // 4. Products matching
    const matchedProducts = products
      .filter(
        (p) =>
          p.title.toLowerCase().includes(q) ||
          p.category.toLowerCase().includes(q) ||
          (p.brand && p.brand.toLowerCase().includes(q))
      )
      .slice(0, 6)
      .map((p) => ({
        id: `product-${p.id}`,
        title: p.title,
        subtitle: `${p.category} • ${p.store_count} stores • Best: ${p.best_price ? `${currencySymbol}${p.best_price.toLocaleString()}` : p.native_price ? `${getCurrencySymbol(p.native_currency || "USD")}${p.native_price.toLocaleString()}` : "N/A"}`,
        category: "Catalog Products",
        icon: ShoppingBag,
        action: () => router.push(`/products/${p.id}`),
      }));

    // 5. Stores matching
    const matchedStores = stores
      .filter(
        (s) =>
          s.name.toLowerCase().includes(q) ||
          s.domain.toLowerCase().includes(q) ||
          s.country.toLowerCase().includes(q)
      )
      .slice(0, 6)
      .map((s) => ({
        id: `store-${s.id}`,
        title: s.name,
        subtitle: `${s.domain} • ${s.country} • Tier: ${s.tier}`,
        category: "Store Directory",
        icon: StoreIcon,
        action: () => router.push(`/stores?q=${encodeURIComponent(s.domain)}`),
      }));

    let results: any[] = [];
    if (!q) {
      results = [...matchedNav, ...matchedCurrencies, ...matchedThemes];
    } else {
      results = [
        ...matchedNav,
        ...matchedProducts,
        ...matchedStores,
        ...matchedCurrencies,
        ...matchedThemes,
      ];
    }

    return results;
  }, [query, navigationItems, products, stores, currency, theme, currencySymbol, setCurrency, setTheme, playClickSound, router]);

  // Keep selected index within bounds
  useEffect(() => {
    setSelectedIndex(0);
  }, [query]);

  // Keyboard navigation listener
  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        setSelectedIndex((prev) => (prev + 1) % Math.max(1, filteredItems.length));
        playClickSound("tick");
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setSelectedIndex((prev) => (prev - 1 + filteredItems.length) % Math.max(1, filteredItems.length));
        playClickSound("tick");
      } else if (e.key === "Enter") {
        e.preventDefault();
        if (filteredItems[selectedIndex]) {
          filteredItems[selectedIndex].action();
          onClose();
        }
      } else if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, filteredItems, selectedIndex, onClose, playClickSound]);

  // Scroll selected item into view smoothly
  useEffect(() => {
    if (listRef.current) {
      const selectedEl = listRef.current.querySelector(`[data-index="${selectedIndex}"]`);
      if (selectedEl) {
        selectedEl.scrollIntoView({ block: "nearest", behavior: "smooth" });
      }
    }
  }, [selectedIndex]);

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
          key="command-palette-root"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.15 }}
          className="fixed inset-0 z-50 flex items-start justify-center pt-16 sm:pt-24 px-4"
        >
          {/* Frosted Backdrop */}
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.18 }}
            onClick={onClose}
            className="fixed inset-0 bg-black/70 backdrop-blur-md"
          />

        {/* Spotlight Command Modal */}
        <motion.div
          role="dialog"
          aria-modal="true"
          aria-label="Quick Command Palette and Search"
          initial={{ opacity: 0, scale: 0.96, y: -12 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.96, y: -12 }}
          transition={{
            type: "spring",
            stiffness: animationStyle === "playful" ? 440 : 380,
            damping: animationStyle === "playful" ? 22 : 28,
          }}
          className="relative w-full max-w-2xl apple-glass rounded-3xl shadow-2xl border border-white/15 overflow-hidden flex flex-col max-h-[80vh] z-10"
        >
          {/* Header Search Input */}
          <div className="flex items-center gap-3 px-5 py-4 border-b border-white/10">
            <Search className="w-5 h-5 text-zinc-400 flex-shrink-0" />
            <input
              ref={inputRef}
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search products, 850+ stores, currencies, themes, routes..."
              className="w-full bg-transparent text-sm sm:text-base text-white placeholder-zinc-500 focus:outline-none font-medium"
            />
            {query && (
              <button
                type="button"
                aria-label="Clear search query"
                onClick={() => setQuery("")}
                className="p-1 rounded-full text-zinc-400 hover:text-white transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            )}
            <div className="hidden sm:flex items-center gap-1 text-[10px] font-mono text-zinc-400 bg-white/5 px-2 py-1 rounded-lg border border-white/10">
              <span>ESC</span>
            </div>
          </div>

          {/* Results List */}
          <div
            ref={listRef}
            className="flex-1 overflow-y-auto p-2 sm:p-3 space-y-1 divide-y divide-white/[0.03]"
          >
            {filteredItems.length === 0 ? (
              <div className="py-12 text-center text-zinc-400">
                <Search className="w-8 h-8 mx-auto mb-2 opacity-40" />
                <p className="text-sm font-medium">No matching commands or products</p>
                <p className="text-xs text-zinc-500 mt-1">
                  Try searching for &quot;Nike&quot;, &quot;USD&quot;, &quot;Emerald&quot;, or &quot;Deals&quot;
                </p>
              </div>
            ) : (
              filteredItems.map((item, idx) => {
                const Icon = item.icon;
                const isSelected = idx === selectedIndex;
                return (
                  <div
                    key={item.id}
                    data-index={idx}
                    onClick={() => {
                      item.action();
                      onClose();
                    }}
                    onMouseEnter={() => setSelectedIndex(idx)}
                    className={`flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-2xl cursor-pointer transition-all ${
                      isSelected
                        ? "bg-white/10 text-white shadow-sm border border-white/10"
                        : "text-zinc-300 hover:bg-white/5 hover:text-white"
                    }`}
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <div
                        className={`w-8 h-8 rounded-xl flex items-center justify-center flex-shrink-0 transition-colors ${
                          isSelected
                            ? `${themeConfig.pillActiveBg}`
                            : "bg-white/5 text-zinc-400"
                        }`}
                      >
                        <Icon className="w-4 h-4 stroke-[2.2]" />
                      </div>
                      <div className="min-w-0 flex flex-col">
                        <div className="flex items-center gap-2">
                          <span className="text-xs sm:text-sm font-semibold truncate">
                            {item.title}
                          </span>
                          {item.badge && (
                            <span
                              className={`text-[9px] font-mono uppercase px-1.5 py-0.5 rounded-full font-bold ${
                                item.badge === "ACTIVE"
                                  ? `${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder}`
                                  : "bg-white/10 text-zinc-300 border border-white/10"
                              }`}
                            >
                              {item.badge}
                            </span>
                          )}
                        </div>
                        <span className="text-[11px] text-zinc-400 truncate">
                          {item.subtitle}
                        </span>
                      </div>
                    </div>

                    <div className="flex items-center gap-2 flex-shrink-0">
                      <span className="text-[10px] font-mono text-zinc-500 uppercase">
                        {item.category}
                      </span>
                      {isSelected && (
                        <ArrowRight className="w-3.5 h-3.5 text-white stroke-[2.5]" />
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {/* Footer Shortcuts */}
          <div className="px-5 py-2.5 bg-black/40 border-t border-white/10 flex items-center justify-between text-[11px] text-zinc-400 font-mono">
            <div className="flex items-center gap-3">
              <span className="flex items-center gap-1">
                <kbd className="bg-white/10 px-1.5 py-0.5 rounded border border-white/10">↑</kbd>
                <kbd className="bg-white/10 px-1.5 py-0.5 rounded border border-white/10">↓</kbd> to navigate
              </span>
              <span className="flex items-center gap-1">
                <kbd className="bg-white/10 px-1.5 py-0.5 rounded border border-white/10">↵</kbd> to select
              </span>
            </div>
            <div className="flex items-center gap-1 text-zinc-400">
              <Command className="w-3.5 h-3.5" />
              <span>Spotlight</span>
            </div>
          </div>
        </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
