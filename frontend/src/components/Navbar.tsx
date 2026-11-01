"use client";

import { useBrowserNeeds } from "@/hooks/useBrowserNeeds";
import { BrowserNeedsPanel } from "@/components/BrowserNeedsPanel";
import { Dropdown } from "@/components/Dropdown";
import { useSearch } from "@/context/SearchContext";
import React, { useState, useEffect, useLayoutEffect, useRef } from "react";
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
  useEffect(() => {
    if (!isScrapeOpen) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape" && !isScraping) setIsScrapeOpen(false); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isScrapeOpen]);
  const [scrapeUrl, setScrapeUrl] = useState("");
  const [isScraping, setIsScraping] = useState(false);
  const [scrapeStage, setScrapeStage] = useState<string>("");
  const [scrapeMessage, setScrapeMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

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
        text: err?.message || "Could not retrieve retailer product page. Please verify the URL and try again.",
      });
    } finally {
      setIsScraping(false);
      setScrapeStage("");
    }
  };

  const { running: searchRunning, progress: searchProgress } = useSearch();
  const browserNeeds = useBrowserNeeds();
  const needsTotal = browserNeeds.failed + browserNeeds.unverified;
  // ONE white pill that slides to the active item (measured), so it glides on the very first navigation too: a pill that is mounted per item (layoutId) had
  // nothing to glide from the first time and only appeared there.
  const navRef = useRef<HTMLElement>(null);
  const [pill, setPill] = useState<{ x: number; w: number } | null>(null);
  const [pillReady, setPillReady] = useState(false);
  useLayoutEffect(() => {
    const measure = () => {
      const el = navRef.current?.querySelector<HTMLElement>(`[data-nav-href="${pathname}"]`);
      setPill(el ? { x: el.offsetLeft, w: el.offsetWidth } : null);
    };
    measure();
    const ro = new ResizeObserver(measure);
    if (navRef.current) ro.observe(navRef.current);
    const raf = requestAnimationFrame(() => setPillReady(true));
    return () => {
      ro.disconnect();
      cancelAnimationFrame(raf);
    };
  }, [pathname, searchRunning, searchProgress]);
  const navLinks: { href: string; label: string; icon?: any; badge?: string }[] = [
    { href: "/", label: "Catalog" },
    { href: "/new-arrivals", label: "New arrivals" },
    { href: "/search", label: "Search", badge: searchRunning ? (searchProgress ? `${searchProgress.done}/${searchProgress.total}` : "running") : undefined },
    { href: "/compare", label: "Compare" },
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
            {/* eslint-disable-next-line @next/next/no-img-element -- the app's own small SVG logo */}
            <img src="/icon.svg" alt="" width={32} height={32} className="w-8 h-8 rounded-xl group-hover:scale-105 transition-all" />
            <div className="flex items-baseline gap-2">
              <span className="text-base font-bold tracking-tight text-white group-hover:text-accent transition-colors">
                PriceHound
              </span>
            </div>
          </Link>

          {/* Center Navigation Links */}
          <nav ref={navRef} className="relative hidden md:flex items-center gap-1 p-1 rounded-full bg-white/[0.04] border border-white/[0.08]">
            <motion.span
              aria-hidden="true"
              className="pointer-events-none absolute bottom-1 left-0 top-1 rounded-full bg-white shadow-sm"
              initial={false}
              animate={{ x: pill?.x ?? 0, width: pill?.w ?? 0, opacity: pill ? 1 : 0 }}
              transition={pillReady ? { type: "spring", stiffness: 420, damping: 28, mass: 0.9, opacity: { duration: 0.2 } } : { duration: 0 }}
            />
            {navLinks.map((link) => {
              const isActive = pathname === link.href;
              const IconComp = link.icon;
              return (
                <Link
                  key={link.href}
                  href={link.href}
                  data-nav-href={link.href}
                  onClick={() => playClickSound()}
                  className={`relative px-3 lg:px-4 py-1.5 rounded-full text-xs font-medium whitespace-nowrap transition-colors duration-200 select-none flex items-center gap-1.5 ${
                    isActive
                      ? "text-black font-bold"
                      : "text-zinc-400 hover:text-white hover:bg-white/[0.04]"
                  }`}
                >
                  {IconComp && <IconComp className="relative w-3.5 h-3.5" />}
                  <span className="relative">{link.label}</span>
                  {link.badge && !isActive && (
                    <span className="text-[11px] font-semibold px-1.5 py-0.2 rounded-full bg-accent/10 text-accent border border-accent/20">
                      {link.badge}
                    </span>
                  )}
                </Link>
              );
            })}
          </nav>

          {/* Right Action Island */}
          <div className="flex items-center gap-2.5">
            {needsTotal > 0 && <BrowserNeedsPanel rows={browserNeeds.rows} onChanged={browserNeeds.reload} />}
            {/* Currency Selector Dropdown: every supported currency, with a search box */}
            <Dropdown
              value={currency}
              ariaLabel="Display currency"
              searchable
              align="right"
              listClassName="w-64"
              options={SUPPORTED_CURRENCIES.map((c) => ({ value: c.code, label: `${c.code}  ${c.symbol.trim()}`, hint: c.name }))}
              onChange={(c) => {
                setCurrency(c);
                playClickSound();
              }}
              renderButton={(cur) => (
                <>
                  <span className="whitespace-nowrap">{cur?.value ?? currency}</span>
                  <ChevronDown className="w-3 h-3 text-zinc-400" />
                </>
              )}
              buttonClassName="flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-mono font-semibold text-zinc-300 bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.06] transition-all cursor-pointer whitespace-nowrap"
            />

            {/* Track Product CTA Button */}
            <button
              type="button"
              aria-label="Track a product"
              onClick={() => {
                playClickSound();
                setIsScrapeOpen(true);
              }}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-bold bg-accent hover:brightness-110 text-[var(--pill-active-text)] transition-all cursor-pointer shadow-[0_0_20px_rgb(var(--accent-rgb)/0.2)] hover:shadow-[0_0_25px_rgb(var(--accent-rgb)/0.35)]"
            >
              <Plus className="w-3.5 h-3.5 stroke-[2.5]" />
              <span className="hidden sm:inline whitespace-nowrap">Track Product</span>
            </button>
          </div>
        </div>
      </header>

      {/* Track Product Modal Overlay */}
      <AnimatePresence>
        {isScrapeOpen && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label="Track a new product">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="fixed inset-0 bg-black/75 backdrop-blur-md"
              onClick={() => {
                if (!isScraping) setIsScrapeOpen(false);
              }}
            />
            <motion.div
              initial={{ opacity: 0, scale: 0.96, y: 10 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.96, y: 10 }}
              className="relative w-full max-w-lg rounded-2xl bg-[#121215] border border-white/[0.1] shadow-2xl p-6 z-50"
            >
              <div className="flex items-center justify-between pb-4 border-b border-white/[0.08] mb-4">
                <div className="flex items-center gap-2.5">
                  <div className="w-8 h-8 rounded-lg bg-accent/10 border border-accent/30 flex items-center justify-center text-accent">
                    <Plus className="w-4 h-4 stroke-[2.5]" />
                  </div>
                  <div>
                    <h3 className="text-sm font-bold text-white">Track New Product URL</h3>
                    <p className="text-xs text-zinc-400">Works for the stores on the list; some stores may refuse to be read</p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setIsScrapeOpen(false)}
                  disabled={isScraping}
                  className="p-1 text-zinc-400 hover:text-white rounded-lg transition-colors"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              <form onSubmit={handleScrapeSubmit} className="space-y-4">
                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Product Page URL
                  </label>
                  <input
                    type="url"
                    required
                    placeholder="https://www.walmart.com/ip/... or https://www.newegg.com/p/..."
                    value={scrapeUrl}
                    onChange={(e) => setScrapeUrl(e.target.value)}
                    disabled={isScraping}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-black/50 border border-white/[0.1] text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-accent transition-colors"
                  />
                </div>

                {(isScraping || scrapeMessage?.type === "success") && (
                  <ScrapeProgress stage={scrapeStage} finished={scrapeMessage?.type === "success"} />
                )}

                {scrapeMessage && (
                  <div
                    className={`p-3 rounded-xl border flex items-center gap-2.5 text-xs ${
                      scrapeMessage.type === "success"
                        ? "bg-accent/10 border-accent/30 text-accent"
                        : "bg-rose-500/10 border-rose-500/30 text-rose-300"
                    }`}
                  >
                    {scrapeMessage.type === "success" ? (
                      <CheckCircle2 className="w-4 h-4 shrink-0 text-accent" />
                    ) : (
                      <AlertCircle className="w-4 h-4 shrink-0 text-rose-400" />
                    )}
                    <span>{scrapeMessage.text}</span>
                  </div>
                )}

                <div className="flex items-center justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setIsScrapeOpen(false)}
                    disabled={isScraping}
                    className="px-4 py-2 rounded-xl text-xs font-medium text-zinc-400 hover:text-white transition-colors"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={isScraping || !/^https?:\/\/[^\s/]+\.[^\s/]+/i.test(scrapeUrl.trim())}
                    className="px-4 py-2 rounded-xl text-xs font-bold bg-accent hover:brightness-110 text-[var(--pill-active-text)] transition-all disabled:opacity-50"
                  >
                    {isScraping ? "Tracking..." : "Begin Live Tracking"}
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
