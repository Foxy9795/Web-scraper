"use client";

import { MatchingSetting } from "@/components/settings/MatchingSetting";
import { SchedulerSetting } from "@/components/settings/SchedulerSetting";
import { InterestsSetting } from "@/components/settings/InterestsSetting";
import { useState, useEffect } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  Sliders,
  Check,
  DollarSign,
  ShieldCheck,
  RotateCcw,
  CheckCircle2,
  Server,
  Palette,
  Bell,
  Cloud,
  FileSpreadsheet,
  Download,
  Send,
  RefreshCw,
  Key,
  Mail,
  Copy,
  Trash2,
  ExternalLink,
  Store as StoreIcon,
  Flame,
  Users,
  Link2,
  AlertCircle,
  Search,
} from "lucide-react";
import { RuntimeSetting, StoreAllDataSetting } from "@/components/RuntimeSetting";
import {
  useSettings,
  ThemeId,
  ACTIVE_THEMES,
  isColorLight
} from "@/context/SettingsContext";
import { useCurrency, SUPPORTED_CURRENCIES } from "@/context/CurrencyContext";
import { IOSPageTransition } from "@/components/IOSPageTransition";
import { downloadWithAuth,
  API_BASE,
  getAuthHeaders,
  getPersonalApiKeyStatus,
  generatePersonalApiKey,
  revokePersonalApiKey,
  PersonalApiKeyStatus,
  getPendingDigest,
  updateDigestPreferences,
  triggerSendDigestNow,
  DigestPendingResponse,
  invalidateCache
} from "@/lib/api";
import { useStoreCount } from "@/hooks/useStoreCount";

type SettingsSection =
  | "themes"
  | "addresses"
  | "matching"
  | "interests"
  | "digest"
  | "developer"
  | "currency"
  | "integrations"
  | "runtime"
  | "diagnostics";

export default function SettingsPage() {
  const storeCount = useStoreCount();
  const {
    animationStyle,
    theme,
    setTheme,
    themeConfig,
    backgroundColor,
    imageStagingStyle,
    setImageStagingStyle,
    playClickSound,
  } = useSettings();

  const isLightMode = isColorLight(backgroundColor);
  const { currency, setCurrency, ratesAsOf, ratesAreLive } = useCurrency();
  const [currencyQuery, setCurrencyQuery] = useState("");
  const [activeSection, setActiveSection] = useState<SettingsSection>("themes");
  const [selectedThemeCategory, setSelectedThemeCategory] = useState<"all" | "dark" | "light" | "oled">("all");
  const [cacheResetMessage, setCacheResetMessage] = useState(false);

  // Cloud, Alerts & 6-Hour Scheduler State
  const [webhookUrl, setWebhookUrl] = useState("");
  const [minDropPct, setMinDropPct] = useState(5.0);
  const [desktopNotify, setDesktopNotify] = useState(true);
  const [alertStatusMessage, setAlertStatusMessage] = useState("");
  const [notificationChannel, setNotificationChannel] = useState("email");
  const [telegramChatId, setTelegramChatId] = useState("");
  const [userSettingsStatus, setUserSettingsStatus] = useState("");

  const [sheetsSyncing, setSheetsSyncing] = useState(false);
  const [driveBackupRunning, setDriveBackupRunning] = useState(false);
  const [syncFeedback, setSyncFeedback] = useState("");

  // ── 1. Developer API Key State ──
  const [apiKeyStatus, setApiKeyStatus] = useState<PersonalApiKeyStatus | null>(null);
  const [rawGeneratedKey, setRawGeneratedKey] = useState<string | null>(null);
  const [apiKeyLoading, setApiKeyLoading] = useState(false);
  const [apiKeyFeedback, setApiKeyFeedback] = useState("");
  const [copiedKey, setCopiedKey] = useState(false);

  // ── 2. Alert Digest Cadence State ──
  const [digestData, setDigestData] = useState<DigestPendingResponse | null>(null);
  const [digestLoading, setDigestLoading] = useState(false);
  const [digestFeedback, setDigestFeedback] = useState<{ kind: "ok" | "error"; text: string } | null>(null);

  // Hydrate settings from backend on mount
  useEffect(() => {
    let isMounted = true;
    const fetchBackendSettings = async () => {
      try {
        // 0. User settings
        const userRes = await fetch(`${API_BASE}/settings`, {
          headers: getAuthHeaders(),
        });
        if (userRes.ok) {
          const userData = await userRes.json();
          if (isMounted) {
            // The currency chosen in this browser wins; the account's stored preference only fills in when nothing was chosen here.
            let chosenHere: string | null = null;
            try { chosenHere = localStorage.getItem("pricehound_currency"); } catch { /* storage unavailable */ }
            if (userData.preferred_currency && !chosenHere) setCurrency(userData.preferred_currency);
            if (userData.notification_channel) setNotificationChannel(userData.notification_channel);
            if (userData.telegram_chat_id) setTelegramChatId(userData.telegram_chat_id);
            if (userData.webhook_url) setWebhookUrl(userData.webhook_url);
          }
        }

        // 1. Alert settings
        const alertRes = await fetch(`${API_BASE}/alerts/settings/config`, {
          headers: getAuthHeaders(),
        });
        if (alertRes.ok) {
          const alertData = await alertRes.json();
          if (isMounted) {
            if (alertData.min_drop_pct) setMinDropPct(alertData.min_drop_pct);
            if (alertData.desktop_notifications !== undefined) setDesktopNotify(alertData.desktop_notifications);
          }
        }

        // Developer API key and digest
        getPersonalApiKeyStatus().then((s) => isMounted && setApiKeyStatus(s)).catch(() => {});
        getPendingDigest().then((d) => isMounted && setDigestData(d)).catch(() => {});
      } catch (err) {
        console.warn("Backend settings hydration skipped (offline/standalone mode)", err);
      }
    };

    fetchBackendSettings();
    return () => {
      isMounted = false;
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps -- setCurrency comes from context and is recreated every render; this runs once when the saved value changes.
  }, []);

  // ── Handler Methods for New Settings Options ──
  const handleGenerateKey = async () => {
    setApiKeyLoading(true);
    setApiKeyFeedback("");
    try {
      const res = await generatePersonalApiKey();
      setRawGeneratedKey(res.api_key);
      setApiKeyStatus({
        has_key: true,
        masked_key: res.api_key.slice(0, 8) + "..." + res.api_key.slice(-4),
        created_at: res.created_at,
      });
      setApiKeyFeedback("New API key generated! Copy it now before navigating away.");
    } catch (err: any) {
      setApiKeyFeedback(err.message || "Failed to generate API key");
    } finally {
      setApiKeyLoading(false);
    }
  };

  const handleRevokeKey = async () => {
    setApiKeyLoading(true);
    setApiKeyFeedback("");
    try {
      await revokePersonalApiKey();
      setRawGeneratedKey(null);
      setApiKeyStatus({ has_key: false });
      setApiKeyFeedback("Personal API key revoked successfully.");
    } catch (err: any) {
      setApiKeyFeedback(err.message || "Failed to revoke API key");
    } finally {
      setApiKeyLoading(false);
    }
  };

  const handleUpdateDigestFreq = async (freq: "instant" | "daily" | "weekly") => {
    if (digestLoading) return;
    const previous = digestData?.digest_frequency;
    setDigestLoading(true);
    setDigestData((prev) => prev ? { ...prev, digest_frequency: freq } : prev);   // shown at once; put back if the save fails
    try {
      const res = await updateDigestPreferences(freq);
      setDigestFeedback({ kind: "ok", text: res.message || `Cadence set to ${freq}` });
    } catch (err: any) {
      setDigestData((prev) => prev && previous ? { ...prev, digest_frequency: previous } : prev);
      setDigestFeedback({ kind: "error", text: err.message || "Could not save the cadence" });
    } finally {
      setDigestLoading(false);
      window.setTimeout(() => setDigestFeedback(null), 6000);
    }
  };

  const handleDispatchDigestNow = async () => {
    if (digestLoading) return;
    setDigestLoading(true);
    try {
      const res = await triggerSendDigestNow();
      setDigestFeedback({ kind: res.success ? "ok" : "error", text: res.message || (res.dispatched ? "Digest sent." : "Nothing was sent.") });
      const updated = await getPendingDigest();
      setDigestData(updated);
    } catch (err: any) {
      setDigestFeedback({ kind: "error", text: err.message || "Could not send the digest" });
    } finally {
      setDigestLoading(false);
      window.setTimeout(() => setDigestFeedback(null), 8000);
    }
  };

  const settingsSidebarTabs: { id: SettingsSection; label: string; icon: any; badge?: string }[] = [
    { id: "themes", label: "Visual Color Themes", icon: Palette },
    { id: "matching", label: "Product matching", icon: Link2 },
    { id: "interests", label: "What you like", icon: Sliders },
    { id: "digest", label: "Alert Cadence & Digest", icon: Mail },
    { id: "developer", label: "Developer", icon: Key },
    { id: "integrations", label: "Price Alerts & Webhooks", icon: Bell },
    { id: "currency", label: "Currency & FX", icon: DollarSign },
    { id: "runtime", label: "Run in the background", icon: ShieldCheck },
    { id: "diagnostics", label: "Developer: diagnostics & storage", icon: ShieldCheck },
  ];

  const allThemes = ACTIVE_THEMES;
  const filteredThemes = allThemes.filter((t) => {
    if (selectedThemeCategory === "all") return true;
    return t.category === selectedThemeCategory;
  });

  const handleClearCache = () => {
    try {
      // Only cached data: sign-in, theme and the other preferences stay.
      localStorage.removeItem("pricehound_fx_v1");
      try { sessionStorage.removeItem("pricehound_catalog_scroll"); } catch { /* ignore */ }
      invalidateCache();
      setCacheResetMessage(true);
      setTimeout(() => {
        setCacheResetMessage(false);
      }, 2500);
    } catch (e) {
      console.warn("Failed to clear local cache", e);
    }
  };

  const onThemeSelect = (newTheme: ThemeId) => {
    if (newTheme === theme) return;
    playClickSound();
    setTheme(newTheme);
  };

  const onTabSelect = (sec: SettingsSection) => {
    if (sec === activeSection) return;
    playClickSound();
    setActiveSection(sec);
  };

  return (
    <IOSPageTransition>
      <main className="flex-1 max-w-[1536px] 2xl:max-w-[1720px] w-full mx-auto px-4 sm:px-8 lg:px-12 py-6 sm:py-10 selection:bg-emerald-500 selection:text-black">
        
        {/* Page Title & Active Status */}
        <div className="mb-6 pb-6 border-b border-white/5 flex flex-col sm:flex-row items-start sm:items-end justify-between gap-4">
          <div>
            <div className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold apple-glass ${themeConfig.accentText} ${themeConfig.accentBorder} mb-3 shadow-sm`}>
              <Sliders className="w-3.5 h-3.5" />
              <span>Control Center & Settings</span>
            </div>
            <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
              Settings & Preferences
            </h1>
            <p className="text-xs sm:text-sm text-zinc-400 mt-1 max-w-2xl leading-relaxed">
              Themes, saved addresses, product matching, how often prices are re-checked, alerts and digests, API access and exports.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <span className={`text-xs font-bold font-mono px-3 py-1 rounded-full ${themeConfig.accentBg} ${themeConfig.accentText} ${themeConfig.accentBorder}`}>
              {themeConfig.name}
            </span>
          </div>
        </div>

        {/* Quick Navigation Hub */}
        <div className="mb-8 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
          <Link
            href="/new-arrivals"
            onClick={() => playClickSound()}
            className="p-3.5 rounded-2xl apple-glass border border-white/10 hover:border-emerald-500/40 hover:bg-white/[0.06] transition-all group flex flex-col justify-between cursor-pointer"
          >
            <div className="flex items-center justify-between mb-2">
              <div className="w-8 h-8 rounded-xl bg-amber-500/10 border border-amber-500/20 flex items-center justify-center text-amber-400 group-hover:scale-105 transition-transform">
                <Flame className="w-4 h-4" />
              </div>
              <span className="text-[11px] font-mono font-bold px-1.5 py-0.5 rounded-full bg-amber-500/10 text-amber-400 border border-amber-500/20">
                New
              </span>
            </div>
            <div>
              <div className="text-xs font-bold text-[var(--foreground)] group-hover:text-[var(--accent)] transition-colors flex items-center gap-1">
                <span>New arrivals</span>
                <ExternalLink className="w-3 h-3 opacity-50" />
              </div>
              <div className="text-[11px] text-zinc-400 mt-0.5 line-clamp-1">Products stores just published</div>
            </div>
          </Link>

          <Link
            href="/stores"
            onClick={() => playClickSound()}
            className="p-3.5 rounded-2xl apple-glass border border-white/10 hover:border-blue-500/40 hover:bg-white/[0.06] transition-all group flex flex-col justify-between cursor-pointer"
          >
            <div className="flex items-center justify-between mb-2">
              <div className="w-8 h-8 rounded-xl bg-blue-500/10 border border-blue-500/20 flex items-center justify-center text-blue-400 group-hover:scale-105 transition-transform">
                <StoreIcon className="w-4 h-4" />
              </div>
              <span className="text-[11px] font-mono font-bold px-1.5 py-0.5 rounded-full bg-blue-500/10 text-blue-400 border border-blue-500/20">
                {storeCount !== null ? `${storeCount.toLocaleString()} Feeds` : "Feeds"}
              </span>
            </div>
            <div>
              <div className="text-xs font-bold text-white group-hover:text-blue-400 transition-colors flex items-center gap-1">
                <span>Store Directory</span>
                <ExternalLink className="w-3 h-3 opacity-50" />
              </div>
              <div className="text-[11px] text-zinc-400 mt-0.5 line-clamp-1">Retailer health & DOM status</div>
            </div>
          </Link>

          <Link
            href="/groups"
            onClick={() => playClickSound()}
            className="p-3.5 rounded-2xl apple-glass border border-white/10 hover:border-purple-500/40 hover:bg-white/[0.06] transition-all group flex flex-col justify-between cursor-pointer"
          >
            <div className="flex items-center justify-between mb-2">
              <div className="w-8 h-8 rounded-xl bg-purple-500/10 border border-purple-500/20 flex items-center justify-center text-purple-400 group-hover:scale-105 transition-transform">
                <Users className="w-4 h-4" />
              </div>
              <span className="text-[11px] font-mono font-bold px-1.5 py-0.5 rounded-full bg-purple-500/10 text-purple-400 border border-purple-500/20">
                Open
              </span>
            </div>
            <div>
              <div className="text-xs font-bold text-white group-hover:text-purple-400 transition-colors flex items-center gap-1">
                <span>Buying Groups</span>
                <ExternalLink className="w-3 h-3 opacity-50" />
              </div>
              <div className="text-[11px] text-zinc-400 mt-0.5 line-clamp-1">Cart budgets & pooling</div>
            </div>
          </Link>

        </div>

        {/* Dedicated Settings Layout with Frosted Glass Sidebar */}
        <div className="flex flex-col lg:flex-row gap-8 items-start">
          
          {/* Dedicated Settings Sidebar */}
          <aside className="w-full lg:w-64 flex-shrink-0 lg:sticky lg:top-24">
            
            {/* Mobile Category Scrollable Tab Strip */}
            <div className="flex lg:hidden overflow-x-auto gap-2 pb-2 scrollbar-none">
              {settingsSidebarTabs.map((tab) => {
                const Icon = tab.icon;
                const isCurrent = activeSection === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    aria-label={`Open ${tab.label} settings`}
                    data-active={isCurrent ? "true" : "false"}
                    aria-current={isCurrent ? "true" : undefined}
                    onClick={() => onTabSelect(tab.id)}
                    className={`apple-button flex-shrink-0 inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-medium transition-all ${
                      isCurrent
                        ? (isLightMode ? "bg-zinc-950 text-white font-bold shadow-sm" : "apple-glass-pill-active text-white font-bold")
                        : (isLightMode ? "apple-glass text-zinc-700 hover:text-zinc-900 border-zinc-300" : "apple-glass text-zinc-400 hover:text-white")
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" />
                    <span>{tab.label}</span>
                  </button>
                );
              })}
            </div>

            {/* Desktop Frosted Sidebar Dock */}
            <div className={`hidden lg:block apple-glass rounded-3xl p-3 border shadow-2xl space-y-1 ${
              isLightMode ? "border-zinc-200" : "border-white/5"
            }`}>
              <div className={`px-3 py-2 text-[11px] uppercase font-bold tracking-wider ${
                isLightMode ? "text-zinc-500" : "text-zinc-500"
              }`}>
                Settings Navigation
              </div>

              {settingsSidebarTabs.map((tab) => {
                const Icon = tab.icon;
                const isCurrent = activeSection === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    aria-label={`Open ${tab.label} settings`}
                    data-active={isCurrent ? "true" : "false"}
                    aria-current={isCurrent ? "true" : undefined}
                    onClick={() => {
                      if (isCurrent) return;
                      onTabSelect(tab.id);
                    }}
                    className={`w-full relative flex items-center justify-between px-3.5 py-2.5 rounded-2xl text-xs font-medium transition-all group overflow-hidden ${
                      isCurrent
                        ? (isLightMode ? "text-zinc-900 font-bold" : "text-white font-bold")
                        : (isLightMode ? "text-zinc-600 hover:text-zinc-900 hover:bg-zinc-100" : "text-zinc-400 hover:text-zinc-200 hover:bg-white/[0.04]")
                    }`}
                  >
                    {isCurrent && (
                      <motion.div
                        layoutId="active-settings-tab"
                        className="absolute inset-0 rounded-2xl apple-glass-pill-active -z-10 shadow-md border"
                        style={{ borderColor: `${themeConfig.primaryColor}50` }}
                        transition={{ type: "spring", stiffness: 400, damping: 25 }}
                      />
                    )}

                    <div className="flex items-center gap-2.5 min-w-0">
                      <Icon
                        className={`w-4 h-4 flex-shrink-0 transition-colors ${
                          isCurrent ? themeConfig.accentText : (isLightMode ? "text-zinc-500 group-hover:text-zinc-900" : "text-zinc-400 group-hover:text-white")
                        }`}
                      />
                      <span className="truncate">{tab.label}</span>
                    </div>

                    {tab.badge && (
                      <span className={`text-[11px] font-mono font-bold px-1.5 py-0.2 rounded-full ${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder}`}>
                        {tab.badge}
                      </span>
                    )}
                  </button>
                );
              })}

              {/* Sidebar Footer Info Card */}
              <div className="pt-3 mt-3 border-t border-white/5 px-2 space-y-1">
                <div className="text-[11px] text-zinc-500">
                  Currency: <span className="text-cyan-400 font-mono font-bold">{currency}</span>
                </div>
              </div>
            </div>
          </aside>

          {/* Settings Content Panels */}
          <div className="flex-1 w-full min-w-0">
            <AnimatePresence mode="popLayout" initial={false}>
              {/* 1. VISUAL THEMES PANEL */}
              {activeSection === "themes" && (
                <motion.div
                  key="themes"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.15 }}
                  className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-6"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-white/5">
                    <div>
                      <div className="flex items-center gap-2">
                        <Palette className={`w-5 h-5 ${themeConfig.accentText}`} />
                        <h2 className="text-lg font-bold text-white tracking-tight">
                          Theme Studio ({allThemes.length} Themes)
                        </h2>
                      </div>
                      <p className="text-xs text-zinc-400 mt-1">
                        Select handcrafted themes with tailored color palettes, ambient glows, and glass translucency.
                      </p>
                    </div>

                    {/* Theme Filter Pills */}
                    <div className={`flex items-center gap-1 p-1 rounded-full border self-start sm:self-auto ${
                      isLightMode ? "bg-zinc-100/90 border-zinc-200" : "bg-black/40 border-white/10"
                    }`}>
                      {(["all", "dark", "light"] as const).map((cat) => (
                        <button
                          key={cat}
                          type="button"
                          onClick={() => {
                            playClickSound();
                            setSelectedThemeCategory(cat);
                          }}
                          style={selectedThemeCategory === cat ? { color: isLightMode ? "#ffffff" : "#000000", backgroundColor: isLightMode ? "#18181b" : "#ffffff" } : undefined}
                          className={`px-3 py-1 rounded-full text-xs font-semibold capitalize transition-all ${
                            selectedThemeCategory === cat
                              ? (isLightMode ? "bg-zinc-950 text-white shadow-sm" : "bg-white text-black shadow-sm")
                              : (isLightMode ? "text-zinc-600 hover:text-zinc-900" : "text-zinc-400 hover:text-white")
                          }`}
                        >
                          {cat}
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Theme Grid */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                    {filteredThemes.map((t) => {
                      const isSelected = theme === t.id;
                      return (
                        <motion.div
                          key={t.id}
                          data-active={isSelected ? "true" : "false"}
                          whileHover={animationStyle === "reduced" ? {} : { scale: 1.02 }}
                          whileTap={animationStyle === "reduced" ? {} : { scale: 0.98 }}
                          onClick={() => {
                            if (isSelected) return;
                            onThemeSelect(t.id);
                          }}
                          className={`cursor-pointer rounded-2xl p-4 border transition-all relative overflow-hidden flex flex-col justify-between ${
                            isSelected
                              ? (isLightMode
                                  ? `bg-zinc-100/90 ${themeConfig.accentBorder} shadow-lg ring-2 ${themeConfig.accentRing || "ring-blue-500/40"}`
                                  : `bg-white/[0.08] ${themeConfig.accentBorder} shadow-xl ring-2 ${themeConfig.accentRing || "ring-emerald-500/40"}`)
                              : (isLightMode
                                  ? "bg-zinc-50/80 border-zinc-200/80 hover:bg-zinc-100 hover:border-zinc-300"
                                  : "bg-white/[0.02] border-white/5 hover:bg-white/[0.05] hover:border-white/15")
                          }`}
                        >
                          {isSelected && (
                            <div
                              className="absolute top-0 right-0 w-24 h-24 rounded-full blur-xl pointer-events-none"
                              style={{ background: t.glowColor }}
                            />
                          )}

                          <div>
                            <div className="flex items-center justify-between mb-2">
                              <div className="flex items-center gap-2">
                                <span
                                  className="w-3 h-3 rounded-full shadow-sm"
                                  style={{ backgroundColor: t.primaryColor }}
                                />
                                <span className={`text-sm font-bold tracking-tight ${isLightMode ? "text-zinc-900" : "text-white"}`}>{t.name}</span>
                              </div>
                              <div className="flex items-center gap-1.5">
                                <span className={`text-[11px] font-mono uppercase ${isLightMode ? "text-zinc-500 font-semibold" : "text-zinc-400"}`}>{t.category}</span>
                                {isSelected && (
                                  <CheckCircle2 className={`w-4 h-4 ${themeConfig.accentText}`} />
                                )}
                              </div>
                            </div>
                            <p className={`text-xs leading-relaxed mb-4 ${isLightMode ? "text-zinc-600" : "text-zinc-400"}`}>
                              {t.tagline || t.description}
                            </p>
                          </div>

                          <div className={`pt-2 border-t ${isLightMode ? "border-zinc-200" : "border-white/5"}`}>
                            <div
                              className={`h-3 w-full rounded-full shadow-inner bg-gradient-to-r ${t.swatchGradient}`}
                            />
                          </div>
                        </motion.div>
                      );
                    })}
                  </div>
                </motion.div>
              )}

              {/* 2. ALERTS & CLOUD SYNC PANEL */}
              {activeSection === "integrations" && (
                <motion.div
                  key="integrations"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.15 }}
                  className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-6"
                >
                  <div className="pb-4 border-b border-white/5">
                    <div className="flex items-center gap-2">
                      <Bell className={`w-5 h-5 ${themeConfig.accentText}`} />
                      <h2 className="text-lg font-bold text-white tracking-tight">
                        Price Drop Alerts & Cloud Integrations
                      </h2>
                    </div>
                    <p className="text-xs text-zinc-400 mt-1 leading-relaxed">
                      Configure instant price drop notifications, Discord/Slack webhooks, Google Sheets catalog export, and Google Drive cloud backups.
                    </p>
                  </div>

                  {/* User Profile & Global Notification Channel */}
                  <div className="bg-black/40 p-5 rounded-2xl border border-white/10 space-y-4">
                    <div className="flex items-center justify-between">
                      <div className="text-xs font-bold text-white flex items-center gap-2">
                        <Sliders className={`w-4 h-4 ${themeConfig.accentText}`} />
                        <span>User Profile & Notification Channel</span>
                      </div>
                      {userSettingsStatus && (
                        <div className={`text-[11px] font-mono ${themeConfig.accentText}`}>
                          {userSettingsStatus}
                        </div>
                      )}
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      <div>
                        <label className="text-[11px] text-zinc-400 block mb-1 uppercase font-semibold">Notification Channel</label>
                        <select
                          value={notificationChannel}
                          onChange={(e) => setNotificationChannel(e.target.value)}
                          className="w-full px-3 py-2 text-xs rounded-xl bg-white/5 border border-white/10 text-white focus:outline-none focus:border-emerald-500"
                        >
                          <option value="email" className="bg-zinc-900 text-white">Email Notifications</option>
                          <option value="telegram" className="bg-zinc-900 text-white">Telegram Bot Alerts</option>
                          <option value="webhook" className="bg-zinc-900 text-white">Discord / Slack Webhook</option>
                          <option value="push" className="bg-zinc-900 text-white">Desktop Push Only</option>
                        </select>
                      </div>

                      <div>
                        <label className="text-[11px] text-zinc-400 block mb-1 uppercase font-semibold">Telegram Chat ID</label>
                        <input
                          type="text"
                          placeholder="@username or Chat ID"
                          value={telegramChatId}
                          onChange={(e) => setTelegramChatId(e.target.value)}
                          className="w-full px-3 py-2 text-xs rounded-xl bg-white/5 border border-white/10 text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500 font-mono"
                        />
                      </div>
                    </div>

                    <div className="flex items-center justify-end pt-1">
                      <button
                        type="button"
                        onClick={async () => {
                          playClickSound();
                          try {
                            const res = await fetch(`${API_BASE}/settings`, {
                              method: "PATCH",
                              headers: { "Content-Type": "application/json", ...getAuthHeaders() },
                              body: JSON.stringify({
                                preferred_currency: currency,
                                notification_channel: notificationChannel,
                                telegram_chat_id: telegramChatId,
                                webhook_url: webhookUrl,
                              }),
                            });
                            if (res.ok) {
                              setUserSettingsStatus("Preferences saved!");
                            } else {
                              const err = await res.json();
                              setUserSettingsStatus(`Failed: ${err.detail || "Error saving"}`);
                            }
                          } catch (e) {
                            setUserSettingsStatus("Backend offline or error");
                          }
                          setTimeout(() => setUserSettingsStatus(""), 3500);
                        }}
                        className={`apple-button px-4 py-1.5 rounded-full text-xs font-bold ${themeConfig.buttonPrimary} shadow-md`}
                      >
                        Save Preferences
                      </button>
                    </div>
                  </div>

                  <SchedulerSetting />

                  {/* Webhook & Notification Settings */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div className="bg-black/30 p-5 rounded-2xl border border-white/5 space-y-3">
                      <div className="text-xs font-bold text-white flex items-center gap-2">
                        <Send className={`w-4 h-4 ${themeConfig.accentText}`} />
                        <span>Webhook Dispatch (Discord / Slack / Custom)</span>
                      </div>
                      <input
                        type="url"
                        placeholder="https://discord.com/api/webhooks/... or Slack URL"
                        value={webhookUrl}
                        onChange={(e) => setWebhookUrl(e.target.value)}
                        className="w-full px-3.5 py-2 text-xs rounded-xl bg-white/5 border border-white/10 text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500 font-mono"
                      />
                      <div className="flex items-center justify-between pt-1">
                        <div className="text-[11px] text-zinc-400">
                          Min Drop: <input
                            type="number"
                            min="1"
                            max="90"
                            value={minDropPct}
                            onChange={(e) => setMinDropPct(parseFloat(e.target.value) || 5.0)}
                            className="w-12 px-1.5 py-0.5 ml-1 bg-white/5 border border-white/10 rounded text-center text-white font-mono"
                          />%
                        </div>
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={async () => {
                              playClickSound();
                              try {
                                const res = await fetch(`${API_BASE}/alerts/test`, {
                                  method: "POST",
                                  headers: getAuthHeaders(),
                                });
                                const d = await res.json().catch(() => ({}));
                                setAlertStatusMessage(res.ok ? (d.message || (d.webhook_dispatched ? "Test alert delivered." : "Test alert not delivered.")) : (typeof d.detail === "string" ? d.detail : `Test failed (error ${res.status})`));
                              } catch (e) {
                                setAlertStatusMessage("Could not reach the PriceHound backend");
                              }
                              setTimeout(() => setAlertStatusMessage(""), 3500);
                            }}
                            className="apple-button px-3 py-1.5 rounded-full text-xs font-bold bg-white/10 hover:bg-white/20 text-zinc-200 transition-all"
                          >
                            Test Alert
                          </button>
                          <button
                            type="button"
                            onClick={async () => {
                              playClickSound();
                              try {
                                const saveUser = await fetch(`${API_BASE}/settings`, {
                                  method: "PATCH",
                                  headers: { "Content-Type": "application/json", ...getAuthHeaders() },
                                  body: JSON.stringify({ webhook_url: webhookUrl, notification_channel: notificationChannel, telegram_chat_id: telegramChatId }),
                                });
                                if (!saveUser.ok) {
                                  const err = await saveUser.json().catch(() => ({}));
                                  throw new Error(typeof err.detail === "string" ? err.detail : "The webhook address was not accepted");
                                }
                                await fetch(`${API_BASE}/alerts/settings/config`, {
                                  method: "POST",
                                  headers: { "Content-Type": "application/json", ...getAuthHeaders() },
                                  body: JSON.stringify({ min_drop_pct: minDropPct, desktop_notifications: desktopNotify })
                                });
                                setAlertStatusMessage("Saved.");
                              } catch (e: any) {
                                setAlertStatusMessage(`Not saved: ${e?.message || "error"}`);
                              }
                              setTimeout(() => setAlertStatusMessage(""), 3500);
                            }}
                            className={`apple-button px-4 py-1.5 rounded-full text-xs font-bold ${themeConfig.buttonPrimary}`}
                          >
                            Save
                          </button>
                        </div>
                      </div>
                      {alertStatusMessage && (
                        <div className={`text-[11px] font-mono ${themeConfig.accentText} pt-1`}>
                          {alertStatusMessage}
                        </div>
                      )}
                    </div>

                    {/* Google Sheets & Drive Cloud Sync */}
                    <div className="bg-black/30 p-5 rounded-2xl border border-white/5 space-y-3">
                      <div className="text-xs font-bold text-white flex items-center gap-2">
                        <Cloud className={`w-4 h-4 ${themeConfig.accentText}`} />
                        <span>Google Sheets & Drive Sync</span>
                      </div>
                      <p className="text-[11px] text-zinc-400">
                        Synchronize catalog rows to Google Sheets and upload database backups to Google Drive once your Google connection is set up.
                      </p>
                      <div className="flex items-center gap-2 pt-2">
                        <button
                          type="button"
                          disabled={sheetsSyncing}
                          onClick={async () => {
                            playClickSound();
                            setSheetsSyncing(true);
                            setSyncFeedback("Syncing with Google Sheets...");
                            try {
                              const res = await fetch(`${API_BASE}/integrations/sheets/sync`, {
                                method: "POST",
                                headers: getAuthHeaders()
                              });
                              const d = await res.json();
                              setSyncFeedback(res.ok ? `Synced ${d.result?.synced_count || 0} products to Google Sheets!` : (d.detail || "Sheets sync failed"));
                            } catch (e) {
                              setSyncFeedback("Sheets sync failed: check your Google connection");
                            }
                            setSheetsSyncing(false);
                            setTimeout(() => setSyncFeedback(""), 4000);
                          }}
                          className="apple-button px-3.5 py-1.5 rounded-full text-xs font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 hover:bg-emerald-500/30 transition-all flex items-center gap-1.5"
                        >
                          <RefreshCw className={`w-3 h-3 ${sheetsSyncing ? "animate-spin" : ""}`} />
                          <span>Sync Sheets</span>
                        </button>

                        <button
                          type="button"
                          disabled={driveBackupRunning}
                          onClick={async () => {
                            playClickSound();
                            setDriveBackupRunning(true);
                            setSyncFeedback("Backing up database to Google Drive...");
                            try {
                              const res = await fetch(`${API_BASE}/integrations/drive/backup`, {
                                method: "POST",
                                headers: getAuthHeaders()
                              });
                              const d = await res.json();
                              setSyncFeedback(res.ok ? "Backed up pricehound.db to Google Drive!" : (d.detail || "Drive backup failed"));
                            } catch (e) {
                              setSyncFeedback("Drive backup failed: check your Google connection and folder");
                            }
                            setDriveBackupRunning(false);
                            setTimeout(() => setSyncFeedback(""), 4000);
                          }}
                          className="apple-button px-3.5 py-1.5 rounded-full text-xs font-bold bg-blue-500/20 text-blue-300 border border-blue-500/40 hover:bg-blue-500/30 transition-all flex items-center gap-1.5"
                        >
                          <Cloud className="w-3 h-3" />
                          <span>Drive Backup</span>
                        </button>
                      </div>
                      {syncFeedback && (
                        <div className="text-[11px] font-mono text-cyan-300 pt-1">
                          {syncFeedback}
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Data Export Center */}
                  <div className="bg-black/20 p-5 rounded-2xl border border-white/5 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
                    <div>
                      <div className="text-xs font-bold text-white flex items-center gap-2">
                        <FileSpreadsheet className="w-4 h-4 text-emerald-400" />
                        <span>Data Export Center</span>
                      </div>
                      <div className="text-[11px] text-zinc-400 mt-0.5">
                        Download full product catalog spreadsheets with live prices, MRPs, discounts, and store URLs.
                      </div>
                    </div>

                    <div className="flex items-center gap-2">
                      <a
                        href="#"
                        onClick={(e) => { e.preventDefault(); playClickSound(); downloadWithAuth("/export/products/csv", "pricehound_catalog.csv").catch((err) => window.alert(err instanceof Error ? err.message : String(err))); }}
                        className="apple-button px-4 py-2 rounded-full text-xs font-bold bg-white/10 hover:bg-white/20 text-white border border-white/10 transition-all inline-flex items-center gap-1.5"
                      >
                        <Download className="w-3.5 h-3.5" />
                        <span>Export Catalog (CSV)</span>
                      </a>
                      <a
                        href="#"
                        onClick={(e) => { e.preventDefault(); playClickSound(); downloadWithAuth("/export/backup/json", "pricehound_backup.json").catch((err) => window.alert(err instanceof Error ? err.message : String(err))); }}
                        className="apple-button px-4 py-2 rounded-full text-xs font-bold bg-white/10 hover:bg-white/20 text-white border border-white/10 transition-all inline-flex items-center gap-1.5"
                      >
                        <Download className="w-3.5 h-3.5" />
                        <span>JSON Dump</span>
                      </a>
                    </div>
                  </div>
                </motion.div>
              )}

              {/* CURRENCY & FX SECTION */}
              {activeSection === "currency" && (
                <motion.div
                  key="currency-panel"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.15 }}
                  className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-4"
                >
                  <div className="flex items-center gap-2">
                    <DollarSign className={`w-5 h-5 ${themeConfig.accentText}`} />
                    <h2 className="text-base font-bold text-white tracking-tight">
                      Default Display Currency & FX Normalizer
                    </h2>
                  </div>
                  <p className="text-xs text-zinc-400 leading-relaxed">
                    All store prices, charts, historical records, and deal calculations automatically convert and normalize in real time to your preferred display currency.
                  </p>

                  <p className="text-[11px] text-zinc-400">
                    Rates come from open.er-api.com and frankfurter.dev, refreshed every 6 hours{ratesAsOf ? `; last update ${new Date(ratesAsOf).toLocaleString()}` : ""}{ratesAreLive ? "" : " (built-in approximate table until the first live update)"}. A currency without a rate shows the store&apos;s own price instead of a guess.
                  </p>
                  <label className="flex items-center gap-2 rounded-2xl border border-[var(--border)] bg-[var(--pill-bg)] px-4 py-2.5">
                    <Search className="h-4 w-4 text-zinc-400" aria-hidden="true" />
                    <input
                      value={currencyQuery}
                      onChange={(e) => setCurrencyQuery(e.target.value)}
                      placeholder="Search currencies (name, code or symbol)"
                      aria-label="Search currencies"
                      className="w-full bg-transparent text-sm text-[var(--foreground)] outline-none placeholder:text-zinc-400"
                    />
                  </label>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2">
                    {SUPPORTED_CURRENCIES.filter((c) => {
                      const t = currencyQuery.trim().toLowerCase();
                      return !t || c.code.toLowerCase().includes(t) || c.name.toLowerCase().includes(t) || c.symbol.toLowerCase().includes(t);
                    }).map((c) => {
                      const isSelected = currency === c.code;
                      return (
                        <button
                          key={c.code}
                          type="button"
                          data-active={isSelected ? "true" : "false"}
                          onClick={() => {
                            if (isSelected) return;
                            playClickSound();
                            setCurrency(c.code);
                          }}
                          className={`p-4 rounded-2xl border text-left transition-all flex items-center justify-between group ${
                            isSelected
                              ? `${themeConfig.accentBg} ${themeConfig.accentBorder} shadow-lg ring-1 ${themeConfig.accentRing}`
                              : "bg-white/[0.02] border-white/5 hover:bg-white/[0.06] hover:border-white/15"
                          }`}
                        >
                          <div className="flex items-center gap-3">
                            <div
                              className={`w-10 h-10 rounded-xl flex items-center justify-center font-mono text-sm font-black transition-transform group-hover:scale-105 ${
                                isSelected
                                  ? `${themeConfig.pillActiveBg} text-white shadow-md`
                                  : "bg-white/5 text-zinc-300"
                              }`}
                            >
                              {c.symbol}
                            </div>
                            <div>
                              <div className="text-sm font-bold text-[var(--foreground)] flex items-center gap-1.5">
                                <span>{c.code}</span>
                                <span className="text-[11px] font-mono opacity-70">({c.symbol})</span>
                              </div>
                              <div className="text-[11px] text-zinc-400 mt-0.5">
                                {c.name}
                              </div>
                            </div>
                          </div>

                          {isSelected ? (
                            <span className={`text-[11px] font-mono font-bold px-2 py-0.5 rounded-full ${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder} flex items-center gap-1`}>
                              <Check className="w-3 h-3 stroke-[3]" /> Active
                            </span>
                          ) : (
                            <span className="text-[11px] text-zinc-500 font-mono group-hover:text-zinc-300 transition-colors">
                              Select
                            </span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                </motion.div>

              )}

              {/* DEVELOPER API & DIRECT DATA EXPORTS */}
              {activeSection === "developer" && (
                <motion.div
                  key="developer-panel"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.15 }}
                  className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-6"
                >
                  <StoreAllDataSetting />
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-white/5">
                    <div>
                      <div className="flex items-center gap-2">
                        <Key className={`w-5 h-5 ${themeConfig.accentText}`} />
                        <h2 className="text-base font-bold text-white tracking-tight">
                          Personal Developer API & Live Data Feeds
                        </h2>
                      </div>
                      <p className="text-xs text-zinc-400 mt-1 leading-relaxed">
                        Access your tracked catalog, historical pricing points, and price data programmatically in scripts, dashboards, and Jupyter notebooks.
                      </p>
                    </div>

                    <div className="flex items-center gap-2">
                      <span className={`text-[11px] font-mono font-bold px-2 py-0.5 rounded-full ${
                        apiKeyStatus?.has_key ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/20" : "bg-zinc-500/10 text-zinc-400 border border-zinc-500/20"
                      }`}>
                        {apiKeyStatus?.has_key ? "API KEY ACTIVE" : "NO ACTIVE KEY"}
                      </span>
                    </div>
                  </div>

                  {apiKeyFeedback && (
                    <div className="p-3 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 flex items-center gap-2 text-xs text-emerald-300">
                      <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-400" />
                      <span>{apiKeyFeedback}</span>
                    </div>
                  )}

                  {/* API Key Management Box */}
                  <div className="p-4 rounded-2xl bg-white/[0.02] border border-white/5 space-y-4">
                    <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
                      <div>
                        <div className="text-xs font-bold text-white">Cryptographic Personal API Key</div>
                        <div className="text-[11px] text-zinc-400 mt-0.5">
                          {apiKeyStatus?.has_key
                            ? `Active Key: ${apiKeyStatus.masked_key || "ph_live_..."} (Created: ${apiKeyStatus.created_at ? new Date(apiKeyStatus.created_at).toLocaleDateString() : "Active"})`
                            : "Generate a read-only live token to access endpoints without session cookies."}
                        </div>
                      </div>

                      <div className="flex items-center gap-2">
                        {apiKeyStatus?.has_key ? (
                          <button
                            type="button"
                            onClick={handleRevokeKey}
                            disabled={apiKeyLoading}
                            className="px-3.5 py-1.5 rounded-xl text-xs font-bold bg-rose-500/10 hover:bg-rose-500/20 text-rose-300 border border-rose-500/20 transition-all flex items-center gap-1.5 cursor-pointer"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                            <span>Revoke Key</span>
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={handleGenerateKey}
                            disabled={apiKeyLoading}
                            className="px-3.5 py-1.5 rounded-xl text-xs font-bold bg-emerald-500 hover:bg-emerald-400 text-black transition-all flex items-center gap-1.5 cursor-pointer shadow-lg shadow-emerald-500/20"
                          >
                            <Key className="w-3.5 h-3.5" />
                            <span>Generate API Key</span>
                          </button>
                        )}
                      </div>
                    </div>

                    {/* Freshly Generated Key Display */}
                    {rawGeneratedKey && (
                      <div className="p-3.5 rounded-xl bg-black/60 border border-emerald-500/30 space-y-2">
                        <div className="flex items-center justify-between text-[11px] font-mono text-emerald-400">
                          <span>ph_live_********************************</span>
                          <button
                            type="button"
                            onClick={() => {
                              navigator.clipboard.writeText(rawGeneratedKey);
                              setCopiedKey(true);
                              setTimeout(() => setCopiedKey(false), 2000);
                            }}
                            className="flex items-center gap-1 text-xs text-white bg-white/10 hover:bg-white/20 px-2.5 py-1 rounded-lg transition-colors cursor-pointer"
                          >
                            {copiedKey ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                            <span>{copiedKey ? "Copied!" : "Copy Secret Key"}</span>
                          </button>
                        </div>
                        <input
                          readOnly
                          value={rawGeneratedKey}
                          className="w-full bg-transparent text-xs font-mono text-white select-all outline-none"
                        />
                        <div className="text-[11px] text-amber-400/90 font-sans">
                          ⚠️ Copy this secret key immediately. It is never displayed in plaintext again.
                        </div>
                      </div>
                    )}

                    {/* Example cURL Usage */}
                    <div className="p-3.5 rounded-xl bg-black/40 border border-white/5 space-y-1.5 font-mono text-[11px]">
                      <div className="text-[11px] uppercase tracking-wider text-zinc-500 font-sans font-bold">
                        REST API Curl Example
                      </div>
                      <div className="text-zinc-300 break-all select-all">
                        curl -H &quot;X-API-Key: {rawGeneratedKey || apiKeyStatus?.masked_key || "ph_live_YOUR_KEY"}&quot; {API_BASE}/data/history?format=json
                      </div>
                    </div>
                  </div>

                  {/* Direct One-Click Downloads */}
                  <div>
                    <div className="text-xs font-bold text-white mb-2">Direct Bulk Data Exports</div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                      <a
                        href="#"
                        onClick={(e) => { e.preventDefault(); downloadWithAuth("/data/history?format=csv", "pricehound_history.csv").catch((err) => window.alert(err instanceof Error ? err.message : String(err))); }}
                        className="p-3 rounded-2xl bg-white/[0.02] border border-white/5 hover:border-emerald-500/30 hover:bg-white/[0.05] transition-all flex items-center justify-between text-xs text-zinc-300 hover:text-white"
                      >
                        <div className="flex items-center gap-2">
                          <Download className="w-4 h-4 text-emerald-400" />
                          <span>Tracked (CSV)</span>
                        </div>
                        <ExternalLink className="w-3 h-3 opacity-40" />
                      </a>

                      <a
                        href="#"
                        onClick={(e) => { e.preventDefault(); downloadWithAuth("/data/history?format=json", "pricehound_history.json").catch((err) => window.alert(err instanceof Error ? err.message : String(err))); }}
                        className="p-3 rounded-2xl bg-white/[0.02] border border-white/5 hover:border-emerald-500/30 hover:bg-white/[0.05] transition-all flex items-center justify-between text-xs text-zinc-300 hover:text-white"
                      >
                        <div className="flex items-center gap-2">
                          <Download className="w-4 h-4 text-cyan-400" />
                          <span>Tracked (JSON)</span>
                        </div>
                        <ExternalLink className="w-3 h-3 opacity-40" />
                      </a>

                      <a
                        href="#"
                        onClick={(e) => { e.preventDefault(); downloadWithAuth("/export/products/csv", "pricehound_catalog.csv").catch((err) => window.alert(err instanceof Error ? err.message : String(err))); }}
                        className="p-3 rounded-2xl bg-white/[0.02] border border-white/5 hover:border-emerald-500/30 hover:bg-white/[0.05] transition-all flex items-center justify-between text-xs text-zinc-300 hover:text-white"
                      >
                        <div className="flex items-center gap-2">
                          <Download className="w-4 h-4 text-amber-400" />
                          <span>Catalog (CSV)</span>
                        </div>
                        <ExternalLink className="w-3 h-3 opacity-40" />
                      </a>

                      <a
                        href="#"
                        onClick={(e) => { e.preventDefault(); downloadWithAuth("/export/deals/csv", "pricehound_deals.csv").catch((err) => window.alert(err instanceof Error ? err.message : String(err))); }}
                        className="p-3 rounded-2xl bg-white/[0.02] border border-white/5 hover:border-emerald-500/30 hover:bg-white/[0.05] transition-all flex items-center justify-between text-xs text-zinc-300 hover:text-white"
                      >
                        <div className="flex items-center gap-2">
                          <Download className="w-4 h-4 text-purple-400" />
                          <span>All Deals (CSV)</span>
                        </div>
                        <ExternalLink className="w-3 h-3 opacity-40" />
                      </a>
                    </div>
                  </div>
                </motion.div>
              )}

              {/* ALERT CADENCE & CONSOLIDATED DIGEST */}
              {activeSection === "digest" && (
                <motion.div
                  key="digest-panel"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.15 }}
                  className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-6"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-white/5">
                    <div>
                      <div className="flex items-center gap-2">
                        <Mail className={`w-5 h-5 ${themeConfig.accentText}`} />
                        <h2 className="text-base font-bold text-white tracking-tight">
                          Alert Cadence & Digest Batching
                        </h2>
                      </div>
                      <p className="text-xs text-zinc-400 mt-1 leading-relaxed">
                        Control how frequently PriceHound alerts you about price movements. Daily and weekly digests are delivered to the webhook set under Price Alerts & Webhooks.
                      </p>
                    </div>

                    <div className="flex items-center gap-2">
                      <span className="text-xs font-mono font-bold px-2.5 py-1 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                        {digestData?.pending_count ?? 0} Pending Alerts
                      </span>
                    </div>
                  </div>

                  <p className={`rounded-2xl border px-4 py-3 text-xs ${webhookUrl ? "border-emerald-500/25 bg-emerald-500/10 text-emerald-300" : "border-amber-500/30 bg-amber-500/10 text-amber-400"}`}>
                    {webhookUrl
                      ? "Daily and weekly digests are sent to your webhook. Instant alerts go to your chosen channel as soon as a price drops."
                      : "No webhook is set, so a daily or weekly digest has nowhere to go and alerts would only queue up. Add one under Price Alerts & Webhooks, or keep Instant alerts."}
                  </p>

                  <div className="empty:hidden" aria-live="polite">
                    {digestFeedback && (
                      <div className={`p-3 rounded-2xl border flex items-center gap-2 text-xs ${digestFeedback.kind === "ok" ? "bg-emerald-500/10 border-emerald-500/20 text-emerald-300" : "bg-rose-500/10 border-rose-500/30 text-rose-300"}`}>
                        {digestFeedback.kind === "ok" ? <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-400" /> : <AlertCircle className="w-4 h-4 shrink-0 text-rose-400" />}
                        <span>{digestFeedback.text}</span>
                      </div>
                    )}
                  </div>

                  {/* Cadence Selection */}
                  <div className="space-y-3">
                    <div className="text-xs font-bold text-white">Batching Frequency</div>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                      {[
                        {
                          id: "instant",
                          title: "Instant Alerts",
                          desc: "Real-time dispatch the instant a price drops below target.",
                        },
                        {
                          id: "daily",
                          title: "Daily digest",
                          desc: "Alerts are held and sent together once the oldest is a day old.",
                        },
                        {
                          id: "weekly",
                          title: "Weekly digest",
                          desc: "Alerts are held and sent together once the oldest is a week old.",
                        },
                      ].map((freq) => {
                        const isSelected = (digestData?.digest_frequency || "instant") === freq.id;
                        return (
                          <button
                            key={freq.id}
                            type="button"
                            onClick={() => handleUpdateDigestFreq(freq.id as any)}
                            disabled={digestLoading}
                            className={`p-4 rounded-2xl border text-left transition-all flex flex-col justify-between group cursor-pointer ${
                              isSelected
                                ? `${themeConfig.accentBg} ${themeConfig.accentBorder} ring-1 ${themeConfig.accentRing || "ring-emerald-500/30"} shadow-md`
                                : "bg-white/[0.02] border-white/5 hover:bg-white/[0.05]"
                            }`}
                          >
                            <div>
                              <div className="flex items-center justify-between mb-1">
                                <span className="text-xs font-bold text-zinc-200">
                                  {freq.title}
                                </span>
                                {isSelected && <Check className="w-3.5 h-3.5 text-emerald-400" />}
                              </div>
                              <p className="text-[11px] text-zinc-400 leading-relaxed">{freq.desc}</p>
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {/* Pending Queue & Instant Dispatch */}
                  <div className="p-4 rounded-2xl bg-white/[0.02] border border-white/5 space-y-4">
                    <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
                      <div>
                        <div className="text-xs font-bold text-white">Pending Digest Queue</div>
                        <div className="text-[11px] text-zinc-400 mt-0.5">
                          {digestData && digestData.pending_count > 0
                            ? `${digestData.pending_count} alert(s) waiting: ${digestData.summary?.drops_count ?? 0} price drop(s), ${digestData.summary?.restocks_count ?? 0} restock(s).`
                            : "No alerts waiting in your digest queue right now."}
                        </div>
                      </div>

                      <button
                        type="button"
                        onClick={handleDispatchDigestNow}
                        disabled={digestLoading || !digestData?.pending_count}
                        className={`px-4 py-2 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5 ${
                          digestData?.pending_count
                            ? "bg-emerald-500 hover:bg-emerald-400 text-black shadow-lg cursor-pointer"
                            : "bg-white/5 text-zinc-500 cursor-not-allowed"
                        }`}
                      >
                        <Send className="w-3.5 h-3.5" />
                        <span>Dispatch Digest Now</span>
                      </button>
                    </div>

                    {/* Queued Items List */}
                    {digestData?.items && digestData.items.length > 0 && (
                      <div className="space-y-2 pt-2 border-t border-white/5">
                        {digestData.items.map((item) => (
                          <div
                            key={item.id}
                            className="p-3 rounded-xl bg-black/40 border border-white/5 flex items-center justify-between gap-3 text-xs"
                          >
                            <div className="min-w-0">
                              <div className="font-bold text-white truncate">{item.product_title}</div>
                              <div className="text-[11px] text-zinc-400 flex items-center gap-2 mt-0.5">
                                <span>Store: {item.store_name}</span>
                                <span>•</span>
                                <span className="text-emerald-400 font-mono">
                                  {item.currency} {item.new_price}
                                </span>
                                {item.old_price && (
                                  <span className="line-through text-zinc-500 font-mono">
                                    {item.currency} {item.old_price}
                                  </span>
                                )}
                              </div>
                            </div>
                            <span className="text-[11px] font-mono text-zinc-500 shrink-0">
                              {new Date(item.queued_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </motion.div>
              )}

              {activeSection === "matching" && (
                <motion.div key="matching" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.15 }} className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-6">
                  <MatchingSetting />
                </motion.div>
              )}

              {activeSection === "interests" && (
                <motion.div key="interests" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.15 }} className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-6">
                  <InterestsSetting />
                </motion.div>
              )}

              {activeSection === "runtime" && (
                <motion.div key="runtime" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.15 }} className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-6">
                  <RuntimeSetting />
                </motion.div>
              )}

              {/* 8. DIAGNOSTICS & CACHE RESET */}
              {activeSection === "diagnostics" && (
                <motion.div
                  key="diagnostics-panel"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.15 }}
                  className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-4"
                >
                  <div className="flex items-center gap-2">
                    <ShieldCheck className={`w-5 h-5 ${themeConfig.accentText}`} />
                    <h2 className="text-lg font-bold text-white tracking-tight">
                      System Diagnostics & Storage Cache
                    </h2>
                  </div>
                  <p className="text-xs text-zinc-400 leading-relaxed">
                    Preferences such as theme and layout are stored in this browser. Resetting clears them and returns the defaults.
                  </p>

                  <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 pt-2">
                    <div className="flex items-center gap-3">
                      <div className={`w-8 h-8 rounded-full ${themeConfig.accentBg} ${themeConfig.accentText} flex items-center justify-center`}>
                        <Server className="w-4 h-4" />
                      </div>
                      <div>
                        <div className="text-xs font-bold text-white">Client Preference Storage</div>
                        <div className="text-[11px] text-zinc-400">Stored locally in your browser profile</div>
                      </div>
                    </div>

                    <div className="flex items-center gap-3">
                      {cacheResetMessage && (
                        <span className={`text-xs ${themeConfig.accentText} font-mono flex items-center gap-1`}>
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          All settings reset to defaults!
                        </span>
                      )}
                      <button
                        type="button"
                        onClick={handleClearCache}
                        className="apple-button px-4 py-2 rounded-full text-xs font-medium text-zinc-300 hover:text-white bg-white/5 hover:bg-white/10 border border-white/10 transition-colors inline-flex items-center gap-1.5"
                      >
                        <RotateCcw className="w-3 h-3" />
                        <span>Reset All Cache</span>
                      </button>
                    </div>
                  </div>
                </motion.div>
              )}

            </AnimatePresence>
          </div>
        </div>

      </main>
    </IOSPageTransition>
  );
}
