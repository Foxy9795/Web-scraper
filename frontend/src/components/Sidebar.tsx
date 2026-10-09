"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import {
  Search,
  Plus,
  Flame,
  Layers,
  Store as StoreIcon,
  ShieldCheck,
  Sliders,
  PanelLeftClose,
  PanelLeftOpen,
  X,
  Sparkles,
  ExternalLink,
  ChevronRight,
  Activity,
  Heart,
  User as UserIcon,
  LogOut,
} from "lucide-react";
import { useSettings } from "@/context/SettingsContext";
import { useCurrency } from "@/context/CurrencyContext";
import { useAuth } from "@/context/AuthContext";
import { fetchAuditReport } from "@/lib/api";

interface SidebarProps {
  onOpenTrackModal?: () => void;
  onOpenSearch?: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({ onOpenTrackModal, onOpenSearch }) => {
  const pathname = usePathname();
  const {
    themeConfig,
    animationStyle,
    isSidebarExpanded,
    toggleSidebar,
    isMobileSidebarOpen,
    setIsMobileSidebarOpen,
    playClickSound,
  } = useSettings();
  const { currency } = useCurrency();
  const { isAuthenticated, user, openAuthModal, logout } = useAuth();
  const [isHealthy, setIsHealthy] = useState<boolean | null>(null);

  useEffect(() => {
    fetchAuditReport()
      .then((res) => setIsHealthy(res.is_healthy))
      .catch(() => setIsHealthy(false));
  }, [pathname]);

  const navLinks = [
    { href: "/", label: "Catalog", icon: Search, badge: "Live" },
    { href: "/deals", label: "Live Feed", icon: Flame, badge: "850+" },
    { href: "/stores", label: "Stores", icon: StoreIcon, badge: "850+" },
    { href: "/settings", label: "Settings", icon: Sliders },
  ];

  const handleNavClick = () => {
    playClickSound();
    setIsMobileSidebarOpen(false);
  };

  const springTransition =
    animationStyle === "playful"
      ? {
          type: "spring" as const,
          stiffness: themeConfig.springConfig.stiffness,
          damping: themeConfig.springConfig.damping,
          mass: themeConfig.springConfig.mass,
        }
      : animationStyle === "silky"
      ? { duration: 0.22, ease: [0.16, 1, 0.3, 1] as [number, number, number, number] }
      : { duration: 0.08 };

  const sidebarContent = (
    <div className="h-full flex flex-col justify-between p-3.5 sm:p-4 selection:bg-accent selection:text-black">
      {/* Top Island: Brand & Track Button */}
      <div>
        {/* Brand Header */}
        <div className="flex items-center justify-between mb-6 px-1">
          <Link
            href="/"
            onClick={handleNavClick}
            className="flex items-center gap-3 group overflow-hidden"
          >
            <div
              className="w-10 h-10 rounded-2xl flex items-center justify-center font-black text-black text-base shadow-lg flex-shrink-0 group-hover:scale-105 transition-transform"
              style={{
                background: `linear-gradient(135deg, ${themeConfig.primaryColor}, #ffffff)`,
              }}
            >
              P
            </div>
            {isSidebarExpanded && (
              <motion.div
                initial={{ opacity: 0, x: -10 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: -10 }}
                className="flex flex-col min-w-0"
              >
                <div className="flex items-center gap-1.5">
                  <span className="font-bold text-sm text-white tracking-tight">
                    PriceHound
                  </span>
                  <span className={`text-[9px] uppercase font-mono px-1.5 py-0.5 rounded-full ${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder}`}>
                    Gen 5
                  </span>
                </div>
                <span className="text-[10px] text-zinc-400 font-mono">
                  850+ Retailers
                </span>
              </motion.div>
            )}
          </Link>

          {/* Desktop Collapse Button */}
          <button
            onClick={() => {
              playClickSound();
              toggleSidebar();
            }}
            className="hidden lg:flex p-1.5 rounded-xl text-zinc-400 hover:text-white hover:bg-white/5 transition-colors"
            title={isSidebarExpanded ? "Collapse Sidebar" : "Expand Sidebar"}
          >
            {isSidebarExpanded ? (
              <PanelLeftClose className="w-4 h-4" />
            ) : (
              <PanelLeftOpen className="w-4 h-4" />
            )}
          </button>
        </div>

        {/* Action Button: Track Product */}
        {onOpenTrackModal && (
          <div className="mb-6">

            <button
              type="button"
              onClick={() => {
                playClickSound();
                onOpenTrackModal();
              }}
              className={`w-full apple-button flex items-center justify-center gap-2 rounded-2xl font-bold transition-all shadow-lg ${themeConfig.buttonPrimary} ${
                isSidebarExpanded ? "py-3 px-4 text-xs" : "p-3 text-xs"
              }`}
              title="Track Any Store URL"
            >
              <Plus className="w-4 h-4 stroke-[3]" />
              {isSidebarExpanded && <span>Track Product</span>}
            </button>
          </div>
        )}

        {/* Navigation List */}
        <nav className="space-y-1.5">
          {navLinks.map((link) => {
            const Icon = link.icon;
            const isActive = pathname === link.href;

            return (
              <Link
                key={link.href}
                href={link.href}
                onClick={handleNavClick}
                className={`relative flex items-center gap-3 rounded-2xl font-medium transition-all group overflow-hidden ${
                  isSidebarExpanded ? "px-3.5 py-2.5 text-xs" : "p-3 justify-center text-xs"
                } ${
                  isActive
                    ? "text-white font-bold"
                    : "text-zinc-400 hover:text-zinc-200 hover:bg-white/[0.04]"
                }`}
                title={!isSidebarExpanded ? link.label : undefined}
              >
                {/* Active Sliding Indicator */}
                {isActive && (
                  <motion.div
                    layoutId="active-sidebar-pill"
                    className="absolute inset-0 rounded-2xl apple-glass-pill-active -z-10 shadow-md border"
                    style={{ borderColor: `${themeConfig.primaryColor}40` }}
                    transition={springTransition}
                  />
                )}

                <Icon
                  className={`w-4 h-4 flex-shrink-0 transition-colors ${
                    isActive ? themeConfig.accentText : "text-zinc-400 group-hover:text-white"
                  }`}
                />

                {isSidebarExpanded && (
                  <div className="flex-1 flex items-center justify-between min-w-0">
                    <span className="truncate">{link.label}</span>

                    <div className="flex items-center gap-1.5">
                      {link.badge && (
                        <span className="text-[9px] font-mono uppercase px-1.5 py-0.5 rounded-full bg-white/5 text-zinc-400 border border-white/5">
                          {link.badge}
                        </span>
                      )}
                    </div>
                  </div>
                )}
              </Link>
            );
          })}
        </nav>
      </div>

      {/* Bottom Island: Auth, Theme & System Telemetry */}
      <div className="pt-4 border-t border-white/5 space-y-2">
        {isAuthenticated && user && (
          <div className="apple-glass rounded-2xl p-2.5 border border-white/5 flex items-center justify-between">
            <div className="flex items-center gap-2 min-w-0">
              <div className="w-6 h-6 rounded-full bg-accent/20 border border-accent/40 flex items-center justify-center text-[10px] font-bold text-accent flex-shrink-0">
                {(user?.full_name || user?.email || "A")[0].toUpperCase()}
              </div>
              {isSidebarExpanded && (
                <div className="min-w-0">
                  <div className="text-[11px] font-bold text-white truncate">
                    {user?.full_name || user?.email?.split("@")[0]}
                  </div>
                  <div className="text-[9px] font-mono text-zinc-400 truncate">
                    {user?.email}
                  </div>
                </div>
              )}
            </div>

            <button
              type="button"
              onClick={() => {
                playClickSound();
                logout();
              }}
              className="p-1 rounded-xl text-zinc-400 hover:text-rose-400 hover:bg-white/10 transition"
              title="Sign Out"
            >
              <LogOut className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {isSidebarExpanded ? (
          <div className="apple-glass rounded-2xl p-3 border border-white/5 flex items-center justify-between">
            <div className="flex items-center gap-2.5 min-w-0">
              <div
                className="w-3 h-3 rounded-full flex-shrink-0"
                style={{ background: themeConfig.primaryColor }}
              />
              <div className="min-w-0">
                <div className="text-[11px] font-bold text-white truncate">
                  {themeConfig.name}
                </div>
                <div className="text-[9px] font-mono text-zinc-400 truncate">
                  {currency} • {animationStyle}
                </div>
              </div>
            </div>

            <Link
              href="/settings"
              onClick={handleNavClick}
              className="p-1.5 rounded-xl hover:bg-white/5 text-zinc-400 hover:text-white transition-colors"
              title="Change Theme & Physics"
            >
              <Sliders className="w-3.5 h-3.5" />
            </Link>
          </div>
        ) : (
          <div className="flex justify-center">
            <Link
              href="/settings"
              onClick={handleNavClick}
              className="w-8 h-8 rounded-xl flex items-center justify-center hover:bg-white/5 transition-colors"
              title={`Theme: ${themeConfig.name}`}
            >
              <div
                className="w-3 h-3 rounded-full"
                style={{ background: themeConfig.primaryColor }}
              />
            </Link>
          </div>
        )}
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop Sticky Sidebar */}
      <aside
        className={`hidden lg:block sticky top-0 h-screen apple-glass border-r border-white/5 z-40 transition-all duration-300 ${
          isSidebarExpanded ? "w-64" : "w-20"
        }`}
      >
        {sidebarContent}
      </aside>

      {/* Mobile Slide-Out Drawer */}
      <AnimatePresence>
        {isMobileSidebarOpen && (
          <>
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.2 }}
              onClick={() => setIsMobileSidebarOpen(false)}
              className="fixed inset-0 bg-black/80 backdrop-blur-md z-50 lg:hidden"
            />

            <motion.aside
              initial={{ x: "-100%" }}
              animate={{ x: 0 }}
              exit={{ x: "-100%" }}
              transition={{ type: "spring", stiffness: 380, damping: 28 }}
              className="fixed top-0 left-0 bottom-0 w-72 apple-glass border-r border-white/10 z-50 lg:hidden shadow-2xl flex flex-col"
            >
              <div className="flex items-center justify-between p-4 border-b border-white/5">
                <div className="flex items-center gap-2">
                  <div
                    className="w-8 h-8 rounded-xl flex items-center justify-center font-black text-black text-sm"
                    style={{ background: themeConfig.primaryColor }}
                  >
                    P
                  </div>
                  <span className="text-sm font-bold text-white">PriceHound Gen 5</span>
                </div>

                <button
                  type="button"
                  onClick={() => setIsMobileSidebarOpen(false)}
                  className="p-2 rounded-full text-zinc-400 hover:text-white"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              <div className="flex-1 overflow-y-auto">
                {sidebarContent}
              </div>
            </motion.aside>
          </>
        )}
      </AnimatePresence>
    </>
  );
};
