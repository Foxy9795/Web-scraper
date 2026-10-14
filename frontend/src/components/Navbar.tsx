"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import {
  Plus,
  Sliders,
  User as UserIcon,
  LogOut,
  X,
  Loader2,
  CheckCircle2,
  AlertCircle,
  Globe2,
  ChevronDown
} from "lucide-react";
import { scrapeProductStream } from "@/lib/api";
import { ScrapeProgress } from "@/components/ScrapeProgress";
import { useCurrency, SUPPORTED_CURRENCIES } from "@/context/CurrencyContext";
import { useSettings, isColorLight } from "@/context/SettingsContext";
import { useAuth } from "@/context/AuthContext";

interface NavbarProps {
  onOpenSearch?: () => void;
}

export const Navbar: React.FC<NavbarProps> = ({ onOpenSearch }) => {
  const pathname = usePathname();
  const { currency, setCurrency } = useCurrency();
  const { backgroundColor, playClickSound } = useSettings();
  const isLightMode = isColorLight(backgroundColor);
  const { isAuthenticated, user, openAuthModal, logout } = useAuth();

  const [isScrapeOpen, setIsScrapeOpen] = useState(false);
  const [scrapeUrl, setScrapeUrl] = useState("");
  const [isScraping, setIsScraping] = useState(false);
  const [scrapeStage, setScrapeStage] = useState<string>("");
  const [scrapeMessage, setScrapeMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [isCurrencyOpen, setIsCurrencyOpen] = useState(false);

  // Escape closes the "Track a product" form (unless it is busy reading a page)
  useEffect(() => {
    if (!isScrapeOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !isScraping) setIsScrapeOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isScrapeOpen, isScraping]);

  const handleScrapeSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!scrapeUrl.trim()) return;

    setIsScraping(true);
    setScrapeMessage(null);
    setScrapeStage("Starting...");

    try {
      const res = await scrapeProductStream(scrapeUrl.trim(), (label) => setScrapeStage(label));
      const productTitle = res?.title || res?.product?.title || "Product";
      const productPrice = res?.price !== undefined ? `${res.currency || ""} ${res.price}` : "";
      setScrapeMessage({
        type: "success",
        text: `Now tracking "${productTitle.slice(0, 42)}..." ${productPrice ? `at ${productPrice}` : ""}!`,
      });
      setTimeout(() => {
        setIsScrapeOpen(false);
        setScrapeUrl("");
        setScrapeMessage(null);
        window.location.reload();
      }, 1800);
    } catch (err: any) {
      setScrapeMessage({
        type: "error",
        text: err?.message || "Could not read that page. Check the link and try again.",
      });
    } finally {
      setIsScraping(false);
      setScrapeStage("");
    }
  };

  const navLinks: { href: string; label: string; icon?: any; badge?: string }[] = [
    { href: "/", label: "Catalog" },
    { href: "/deals", label: "Live Feed" },
    { href: "/compare", label: "Compare" },
    { href: "/alerts", label: "Alerts" },
    { href: "/settings", label: "Settings", icon: Sliders },
  ];

  return (
    <>
      <header className="sticky top-0 z-50 w-full border-b border-[var(--border)] bg-[color-mix(in_srgb,var(--background)_82%,transparent)] backdrop-blur-xl transition-colors">
        <div className="max-w-7xl 2xl:max-w-[1720px] mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
          
          {/* Brand Logo */}
          <Link
            href="/"
            onClick={() => playClickSound()}
            className="flex items-center gap-3 group select-none"
          >
            <div className="w-8 h-8 rounded-xl bg-accent/15 border border-accent/30 flex items-center justify-center text-[var(--accent-text)] group-hover:scale-105 transition-all shadow-[0_0_20px_rgb(var(--accent-rgb)/0.2)]">
              <span className="font-black text-sm text-[var(--accent-text)]">P</span>
            </div>
            <div className="flex items-baseline gap-2">
              <span className="text-base font-bold tracking-tight text-[var(--foreground)] group-hover:text-[var(--accent-text)] transition-colors">
                PriceHound
              </span>
            </div>
          </Link>

          {/* Center Navigation Links */}
          <nav aria-label="Main" className="hidden md:flex items-center gap-1 p-1 rounded-full bg-[var(--pill-bg)] border border-[var(--border)]">
            {navLinks.map((link) => {
              const isActive = pathname === link.href;
              const IconComp = link.icon;
              return (
                <Link
                  key={link.href}
                  href={link.href}
                  onClick={() => playClickSound()}
                  aria-current={isActive ? "page" : undefined}
                  className={`relative px-4 py-2 rounded-full text-sm font-medium transition-all select-none flex items-center gap-1.5 ${
                    isActive
                      ? "text-[var(--on-accent)] font-bold bg-[var(--accent)] shadow-sm"
                      : "text-[var(--foreground-muted)] hover:text-[var(--foreground)] hover:bg-[var(--pill-bg)]"
                  }`}
                >
                  {IconComp && <IconComp className="w-3.5 h-3.5" />}
                  <span>{link.label}</span>
                  {link.badge && !isActive && (
                    <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-accent/10 text-[var(--accent-text)] border border-accent/20">
                      {link.badge}
                    </span>
                  )}
                </Link>
              );
            })}
          </nav>

          {/* Right Action Island */}
          <div className="flex items-center gap-2.5">
            {/* Currency Selector Dropdown */}
            <div className="relative">
              <button
                type="button"
                aria-label={`Display currency: ${currency}. Change currency`}
                aria-haspopup="true"
                aria-expanded={isCurrencyOpen}
                onClick={() => setIsCurrencyOpen((prev) => !prev)}
                onKeyDown={(e) => {
                  if (e.key === "Escape") setIsCurrencyOpen(false);
                }}
                className="flex items-center gap-1 px-3 min-h-9 rounded-lg text-xs font-mono font-semibold text-[var(--foreground)] bg-[var(--pill-bg)] hover:border-[var(--accent)] border border-[var(--border)] transition-all cursor-pointer"
              >
                <span>{currency}</span>
                <ChevronDown className="w-3 h-3 text-[var(--foreground-muted)]" aria-hidden="true" />
              </button>

              {isCurrencyOpen && (
                <>
                  <div
                    className="fixed inset-0 z-40"
                    onClick={() => setIsCurrencyOpen(false)}
                  />
                  <div
                    onKeyDown={(e) => {
                      if (e.key === "Escape") setIsCurrencyOpen(false);
                    }}
                    className="absolute right-0 mt-1.5 w-36 max-h-72 overflow-y-auto rounded-xl bg-[var(--surface)] border border-[var(--border)] shadow-2xl p-1 z-50"
                  >
                    {SUPPORTED_CURRENCIES.map((cur) => cur.code).map((c) => (
                      <button
                        key={c}
                        type="button"
                        onClick={() => {
                          setCurrency(c);
                          setIsCurrencyOpen(false);
                          playClickSound();
                        }}
                        aria-pressed={currency === c}
                        className={`w-full flex items-center justify-between px-3 py-2 rounded-lg text-xs font-mono transition-colors ${
                          currency === c
                            ? "bg-accent/10 text-[var(--accent-text)] font-bold"
                            : "text-[var(--foreground)] hover:bg-[var(--pill-bg)]"
                        }`}
                      >
                        <span>{c}</span>
                        {currency === c && <span className="w-1.5 h-1.5 rounded-full bg-accent" aria-hidden="true" />}
                      </button>
                    ))}
                  </div>
                </>
              )}
            </div>

            {/* Track Product CTA Button */}
            <button
              type="button"
              aria-label="Track a product"
              onClick={() => {
                playClickSound();
                setIsScrapeOpen(true);
              }}
              className="inline-flex items-center gap-1.5 px-3.5 min-h-9 rounded-lg text-xs font-bold bg-accent hover:brightness-110 text-[var(--pill-active-text)] transition-all cursor-pointer shadow-[0_0_20px_rgb(var(--accent-rgb)/0.2)] hover:shadow-[0_0_25px_rgb(var(--accent-rgb)/0.35)]"
            >
              <Plus className="w-3.5 h-3.5 stroke-[2.5]" aria-hidden="true" />
              <span className="hidden sm:inline">Track product</span>
            </button>
          </div>
        </div>
      </header>

      {/* Track Product Modal Overlay */}
      <AnimatePresence>
        {isScrapeOpen && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="fixed inset-0 bg-black/70 backdrop-blur-md"
              onClick={() => {
                if (!isScraping) setIsScrapeOpen(false);
              }}
            />
            <motion.div
              initial={{ opacity: 0, scale: 0.96, y: 10 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.96, y: 10 }}
              role="dialog" aria-modal="true" aria-labelledby="track-modal-title" className="relative w-full max-w-lg rounded-2xl bg-[var(--surface)] text-[var(--foreground)] border border-[var(--border)] shadow-2xl p-6 z-50"
            >
              <div className="flex items-center justify-between pb-4 border-b border-[var(--border)] mb-4">
                <div className="flex items-center gap-2.5">
                  <div className="w-8 h-8 rounded-lg bg-accent/10 border border-accent/30 flex items-center justify-center text-accent">
                    <Plus className="w-4 h-4 stroke-[2.5]" />
                  </div>
                  <div>
                    <h2 id="track-modal-title" className="text-sm font-bold text-[var(--foreground)]">Track a product</h2>
                    <p className="text-xs text-[var(--foreground-muted)]">Paste the link of the product page you want to follow.</p>
                  </div>
                </div>
                <button
                  type="button"
                  aria-label="Close"
                  onClick={() => setIsScrapeOpen(false)}
                  disabled={isScraping}
                  className="p-2 text-[var(--foreground-muted)] hover:text-[var(--foreground)] rounded-lg transition-colors"
                >
                  <X className="w-4 h-4" aria-hidden="true" />
                </button>
              </div>

              <form onSubmit={handleScrapeSubmit} className="space-y-4">
                <div>
                  <label htmlFor="track-url" className="block text-xs font-medium text-[var(--foreground)] mb-1.5">
                    Product page link
                  </label>
                  <input
                    id="track-url"
                    type="url"
                    required
                    placeholder="https://store.example/product-page"
                    value={scrapeUrl}
                    onChange={(e) => setScrapeUrl(e.target.value)}
                    disabled={isScraping}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-[var(--surface-elevated)] border border-[var(--border)] text-sm text-[var(--foreground)] placeholder:text-[var(--foreground-muted)] transition-colors"
                  />
                </div>

                {(isScraping || scrapeMessage?.type === "success") && (
                  <ScrapeProgress stage={scrapeStage} finished={scrapeMessage?.type === "success"} />
                )}

                {scrapeMessage && (
                  <div
                    role={scrapeMessage.type === "error" ? "alert" : "status"}
                    className={`p-3 rounded-xl border flex items-center gap-2.5 text-xs ${
                      scrapeMessage.type === "success"
                        ? "bg-accent/10 border-accent/30 text-[var(--accent-text)]"
                        : "bg-[var(--tone-up-bg)] border-[var(--tone-up)] text-[var(--tone-up)]"
                    }`}
                  >
                    {scrapeMessage.type === "success" ? (
                      <CheckCircle2 className="w-4 h-4 shrink-0 text-[var(--accent-text)]" />
                    ) : (
                      <AlertCircle className="w-4 h-4 shrink-0" />
                    )}
                    <span>{scrapeMessage.text}</span>
                  </div>
                )}

                <div className="flex items-center justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setIsScrapeOpen(false)}
                    disabled={isScraping}
                    className="px-4 py-2 rounded-xl text-xs font-medium text-[var(--foreground-muted)] hover:text-[var(--foreground)] transition-colors"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={isScraping || !scrapeUrl.trim()}
                    className="px-4 py-2 rounded-xl text-xs font-bold bg-accent hover:brightness-110 text-[var(--pill-active-text)] transition-all disabled:opacity-50"
                  >
                    {isScraping ? "Adding..." : "Start tracking"}
                  </button>
                </div>
              </form>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </>
  );
};
