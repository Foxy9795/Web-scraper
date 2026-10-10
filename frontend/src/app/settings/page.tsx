"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { motion, AnimatePresence } from "framer-motion";
import {
  Sliders,
  Sparkles,
  Zap,
  Wind,
  Check,
  DollarSign,
  Activity,
  ShieldCheck,
  RotateCcw,
  CheckCircle2,
  Server,
  Palette,
  Eye,
  LayoutGrid,
  Navigation,
  Compass,
  Bell,
  Cloud,
  FileSpreadsheet,
  Download,
  Send,
  RefreshCw,
  Key,
  Mail,
  Receipt,
  Cpu,
  Lock,
  Copy,
  Trash2,
  ExternalLink,
  Bookmark,
  Store as StoreIcon,
  Flame,
  Users,
  AlertCircle,
  Loader2,
  Plus
} from "lucide-react";
import {
  useSettings,
  AnimationStyle,
  ThemeId,
  CardDensity,
  ImageStagingStyle,
  NavigationLayout,
  LayoutArchetype,
  ARCHETYPE_METADATA,
  THEME_CONFIGS,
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
  listUserPurchases,
  recordUserPurchase,
  deleteUserPurchase,
  PurchaseRetrospectiveItem,
  listSpecAlerts,
  createSpecAlert,
  deleteSpecAlert,
  SpecAlertItem,
  listVaultSessions,
  saveVaultSession,
  deleteVaultSession,
  VaultSessionItem
} from "@/lib/api";

type SettingsSection =
  | "archetypes"
  | "themes"
  | "digest"
  | "developer"
  | "purchases"
  | "spec_alerts"
  | "vault"
  | "physics"
  | "layout"
  | "staging"
  | "currency"
  | "integrations"
  | "diagnostics";

export default function SettingsPage() {
  const {
    animationStyle,
    setAnimationStyle,
    theme,
    setTheme,
    themeConfig,
    backgroundColor,
    navLayout,
    setNavLayout,
    cardDensity,
    setCardDensity,
    imageStagingStyle,
    setImageStagingStyle,
    playClickSound,
    layoutArchetype,
    setLayoutArchetype,
  } = useSettings();

  const isLightMode = isColorLight(backgroundColor);
  const { currency, setCurrency } = useCurrency();
  const [activeSection, setActiveSection] = useState<SettingsSection>("themes");
  const [selectedArchetypeCategory, setSelectedArchetypeCategory] = useState<string>("all");
  const [testBounces, setTestBounces] = useState(0);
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

  const [sheetsUrl, setSheetsUrl] = useState("");
  const [sheetsSyncing, setSheetsSyncing] = useState(false);
  const [driveFolderId, setDriveFolderId] = useState("");
  const [driveBackupRunning, setDriveBackupRunning] = useState(false);
  const [syncFeedback, setSyncFeedback] = useState("");

  const [scrapeIntervalHours, setScrapeIntervalHours] = useState(6.0);
  const [schedulerRunning, setSchedulerRunning] = useState(true);
  const [activeJobsCount, setActiveJobsCount] = useState(0);
  const [scrapeTriggerFeedback, setScrapeTriggerFeedback] = useState("");

  // ── 1. Developer API Key State ──
  const [apiKeyStatus, setApiKeyStatus] = useState<PersonalApiKeyStatus | null>(null);
  const [rawGeneratedKey, setRawGeneratedKey] = useState<string | null>(null);
  const [apiKeyLoading, setApiKeyLoading] = useState(false);
  const [apiKeyFeedback, setApiKeyFeedback] = useState("");
  const [copiedKey, setCopiedKey] = useState(false);

  // ── 2. Alert Digest Cadence State ──
  const [digestData, setDigestData] = useState<DigestPendingResponse | null>(null);
  const [digestLoading, setDigestLoading] = useState(false);
  const [digestFeedback, setDigestFeedback] = useState("");

  // ── 3. Post-Purchase Retrospective State ──
  const [purchasesList, setPurchasesList] = useState<PurchaseRetrospectiveItem[]>([]);
  const [purchasesLoading, setPurchasesLoading] = useState(false);
  const [purchaseProductId, setPurchaseProductId] = useState<string>("");
  const [purchasePrice, setPurchasePrice] = useState<string>("");
  const [purchaseStore, setPurchaseStore] = useState<string>("Amazon");
  const [purchaseNotes, setPurchaseNotes] = useState<string>("");
  const [purchaseFeedback, setPurchaseFeedback] = useState("");

  // ── 4. Hardware Spec Radar State ──
  const [specAlertsList, setSpecAlertsList] = useState<SpecAlertItem[]>([]);
  const [specAlertsLoading, setSpecAlertsLoading] = useState(false);
  const [specTitle, setSpecTitle] = useState("");
  const [specTargetPrice, setSpecTargetPrice] = useState("");
  const [specCategory, setSpecCategory] = useState("Laptops");
  const [specRam, setSpecRam] = useState("32GB");
  const [specGpu, setSpecGpu] = useState("RTX 4070");
  const [specFeedback, setSpecFeedback] = useState("");

  // ── 5. Wholesale Vault State ──
  const [vaultSessions, setVaultSessions] = useState<VaultSessionItem[]>([]);
  const [vaultLoading, setVaultLoading] = useState(false);
  const [vaultDomain, setVaultDomain] = useState("costco.com");
  const [vaultCookies, setVaultCookies] = useState("");
  const [vaultNote, setVaultNote] = useState("Membership Session");
  const [vaultFeedback, setVaultFeedback] = useState("");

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
            if (alertData.webhook_url) setWebhookUrl(alertData.webhook_url);
            if (alertData.min_drop_pct) setMinDropPct(alertData.min_drop_pct);
            if (alertData.desktop_notifications !== undefined) setDesktopNotify(alertData.desktop_notifications);
          }
        }

        // 2. Sheets status
        const sheetsRes = await fetch(`${API_BASE}/integrations/sheets/status`, {
          headers: getAuthHeaders(),
        });
        if (sheetsRes.ok) {
          const sheetsData = await sheetsRes.json();
          if (isMounted && sheetsData.spreadsheet_url) setSheetsUrl(sheetsData.spreadsheet_url);
        }

        // 3. Drive status
        const driveRes = await fetch(`${API_BASE}/integrations/drive/status`, {
          headers: getAuthHeaders(),
        });
        if (driveRes.ok) {
          const driveData = await driveRes.json();
          if (isMounted && driveData.folder_id) setDriveFolderId(driveData.folder_id);
        }

        // 4. Scheduler status (6 Hours)
        const schedRes = await fetch(`${API_BASE}/integrations/scheduler/status`, {
          headers: getAuthHeaders(),
        });
        if (schedRes.ok) {
          const schedData = await schedRes.json();
          if (isMounted) {
            setSchedulerRunning(schedData.running);
            setActiveJobsCount(schedData.active_jobs_count || 0);
            if (schedData.global_interval_hours) setScrapeIntervalHours(schedData.global_interval_hours);
          }
        }

        // 5. Hydrate Developer API Key, Digest, Purchases, Spec Alerts, Vault
        getPersonalApiKeyStatus().then((s) => isMounted && setApiKeyStatus(s)).catch(() => {});
        getPendingDigest().then((d) => isMounted && setDigestData(d)).catch(() => {});
        listUserPurchases().then((p) => isMounted && setPurchasesList(p)).catch(() => {});
        listSpecAlerts().then((sa) => isMounted && setSpecAlertsList(sa)).catch(() => {});
        listVaultSessions().then((v) => isMounted && setVaultSessions(v)).catch(() => {});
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
    setDigestLoading(true);
    setDigestFeedback("");
    try {
      const res = await updateDigestPreferences(freq);
      setDigestData((prev) => prev ? { ...prev, digest_frequency: freq } : null);
      setDigestFeedback(res.message || `Cadence set to ${freq}`);
    } catch (err: any) {
      setDigestFeedback(err.message || "Failed to update cadence");
    } finally {
      setDigestLoading(false);
    }
  };

  const handleDispatchDigestNow = async () => {
    setDigestLoading(true);
    setDigestFeedback("");
    try {
      const res = await triggerSendDigestNow();
      setDigestFeedback(res.message || "Digest dispatched successfully!");
      const updated = await getPendingDigest();
      setDigestData(updated);
    } catch (err: any) {
      setDigestFeedback(err.message || "Failed to dispatch digest");
    } finally {
      setDigestLoading(false);
    }
  };

  const handleRecordPurchase = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!purchaseProductId || !purchasePrice) return;
    setPurchasesLoading(true);
    setPurchaseFeedback("");
    try {
      await recordUserPurchase({
        product_id: parseInt(purchaseProductId, 10),
        purchase_price: parseFloat(purchasePrice),
        currency,
        store_name: purchaseStore,
        notes: purchaseNotes,
      });
      setPurchaseFeedback("Purchase logged! Trajectory is now monitored.");
      setPurchaseProductId("");
      setPurchasePrice("");
      setPurchaseNotes("");
      const updated = await listUserPurchases();
      setPurchasesList(updated);
    } catch (err: any) {
      setPurchaseFeedback(err.message || "Failed to record purchase");
    } finally {
      setPurchasesLoading(false);
    }
  };

  const handleDeletePurchase = async (id: number) => {
    try {
      await deleteUserPurchase(id);
      setPurchasesList((prev) => prev.filter((p) => p.id !== id));
    } catch (err: any) {
      setPurchaseFeedback(err.message || "Failed to delete purchase");
    }
  };

  const handleCreateSpecAlert = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!specTitle || !specTargetPrice) return;
    setSpecAlertsLoading(true);
    setSpecFeedback("");
    try {
      await createSpecAlert({
        title: specTitle,
        target_price: parseFloat(specTargetPrice),
        currency,
        category: specCategory,
        spec_criteria: { ram: specRam, gpu: specGpu },
      });
      setSpecFeedback("Hardware spec radar alert created!");
      setSpecTitle("");
      setSpecTargetPrice("");
      const updated = await listSpecAlerts();
      setSpecAlertsList(updated);
    } catch (err: any) {
      setSpecFeedback(err.message || "Failed to create spec alert");
    } finally {
      setSpecAlertsLoading(false);
    }
  };

  const handleDeleteSpecAlert = async (id: number) => {
    try {
      await deleteSpecAlert(id);
      setSpecAlertsList((prev) => prev.filter((a) => a.id !== id));
    } catch (err: any) {
      setSpecFeedback(err.message || "Failed to delete spec alert");
    }
  };

  const handleSaveVaultSession = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!vaultDomain || !vaultCookies) return;
    setVaultLoading(true);
    setVaultFeedback("");
    try {
      let parsedCookies: Record<string, string> = {};
      try {
        parsedCookies = JSON.parse(vaultCookies);
      } catch {
        vaultCookies.split(";").forEach((pair) => {
          const [k, v] = pair.trim().split("=");
          if (k && v) parsedCookies[k] = v;
        });
      }
      await saveVaultSession({
        domain: vaultDomain,
        cookies: parsedCookies,
        note: vaultNote,
      });
      setVaultFeedback("Wholesale credentials secured in vault!");
      setVaultCookies("");
      const updated = await listVaultSessions();
      setVaultSessions(updated);
    } catch (err: any) {
      setVaultFeedback(err.message || "Failed to save vault session");
    } finally {
      setVaultLoading(false);
    }
  };

  const handleDeleteVaultSession = async (domain: string) => {
    try {
      await deleteVaultSession(domain);
      setVaultSessions((prev) => prev.filter((v) => v.domain !== domain));
    } catch (err: any) {
      setVaultFeedback(err.message || "Failed to delete vault session");
    }
  };

  const settingsSidebarTabs: { id: SettingsSection; label: string; icon: any; badge?: string }[] = [
    { id: "themes", label: "Visual Color Themes", icon: Palette, badge: "10" },
    { id: "archetypes", label: "Creative Formats", icon: Sparkles, badge: "11" },
    { id: "digest", label: "Alert Cadence & Digest", icon: Mail, badge: "NEW" },
    { id: "developer", label: "Developer API & Exports", icon: Key, badge: "API" },
    { id: "purchases", label: "Purchase Retrospective", icon: Receipt, badge: "REFUND" },
    { id: "spec_alerts", label: "Hardware Spec Radar", icon: Cpu, badge: "RADAR" },
    { id: "vault", label: "Wholesale Club Vault", icon: Lock },
    { id: "integrations", label: "Price Alerts & Webhooks", icon: Bell, badge: "LIVE" },
    { id: "physics", label: "Motion & Physics", icon: Activity },
    { id: "layout", label: "Navigation & Layout", icon: Compass },
    { id: "staging", label: "Image Staging", icon: Eye },
    { id: "currency", label: "Currency & FX", icon: DollarSign },
    { id: "diagnostics", label: "Diagnostics & Storage", icon: ShieldCheck },
  ];

  const motionOptions: { id: AnimationStyle; title: string; subtitle: string; icon: any }[] = [
    {
      id: "playful",
      title: "Playful Jelly",
      subtitle: "Elastic spring recoil, playful jelly pops, spring overshoot & tactile feedback",
      icon: Sparkles,
    },
    {
      id: "silky",
      title: "Silky ProMotion",
      subtitle: "Apple fluid ease curve [0.16, 1, 0.3, 1], velvety smooth 120Hz gliding transitions",
      icon: Wind,
    },
    {
      id: "reduced",
      title: "Instant / Reduced Motion",
      subtitle: "Minimal, instant opacity crossfades without vertical displacement",
      icon: Zap,
    },
  ];

  const navLayoutOptions: { id: NavigationLayout; title: string; subtitle: string; icon: any }[] = [
    {
      id: "top",
      title: "Top Floating Island Bar (Default)",
      subtitle: "Apple-style centered floating pill dock with full-width content",
      icon: Navigation,
    },
    {
      id: "sidebar",
      title: "Collapsible Left Sidebar Dock",
      subtitle: "Persistent vertical frosted glass bar with expandable dock",
      icon: LayoutGrid,
    },
  ];

  const densityOptions: { id: CardDensity; title: string; subtitle: string }[] = [
    { id: "comfortable", title: "Comfortable (Default)", subtitle: "Spacious studio cards with high-res product staging" },
    { id: "compact", title: "Compact Grid", subtitle: "Dense multi-column matrix optimized for power browsing" },
  ];

  const stagingOptions: { id: ImageStagingStyle; title: string; subtitle: string; badge?: string }[] = [
    {
      id: "scraped-white",
      title: "Studio Clean White (Authentic Scraped)",
      subtitle: "Pure white canvas (#ffffff) that matches natural retailer scraping (Amazon, Walmart, Best Buy) with zero cutout artifacts",
      badge: "AUTHENTIC SCRAPED",
    },
    {
      id: "spotlight",
      title: "Ambient Spotlight Halo",
      subtitle: "Theme-tinted radial glow halo centered behind transparent product cutout",
    },
    {
      id: "pedestal",
      title: "Studio Gradient Pedestal",
      subtitle: "3D directional lighting pedestal with luminous reflective base line",
    },
    {
      id: "minimal",
      title: "Clean Subtle Glass",
      subtitle: "Refined frosted glass card with soft borders and neutral elevation",
    },
    {
      id: "none",
      title: "Pure Transparent Cutout",
      subtitle: "Zero backdrop styling — raw cutout floating directly over card glass",
    },
  ];

  const allThemes = ACTIVE_THEMES;
  const filteredThemes = allThemes.filter((t) => {
    if (selectedThemeCategory === "all") return true;
    return t.category === selectedThemeCategory;
  });

  const handleClearCache = () => {
    try {
      localStorage.clear();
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
              Manage developer API keys, alert batching cadence, purchase price-protection radar, visual themes, webhooks, and cloud integrations.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs text-zinc-400">Active Theme:</span>
            <span className={`text-xs font-bold font-mono px-3 py-1 rounded-full ${themeConfig.accentBg} ${themeConfig.accentText} ${themeConfig.accentBorder}`}>
              {themeConfig.name}
            </span>
          </div>
        </div>

        {/* Quick Navigation Hub */}
        <div className="mb-8 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
          <Link
            href="/deals"
            onClick={() => playClickSound()}
            className="p-3.5 rounded-2xl apple-glass border border-white/10 hover:border-emerald-500/40 hover:bg-white/[0.06] transition-all group flex flex-col justify-between cursor-pointer"
          >
            <div className="flex items-center justify-between mb-2">
              <div className="w-8 h-8 rounded-xl bg-amber-500/10 border border-amber-500/20 flex items-center justify-center text-amber-400 group-hover:scale-105 transition-transform">
                <Flame className="w-4 h-4" />
              </div>
              <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded-full bg-amber-500/10 text-amber-400 border border-amber-500/20">
                Arbitrage
              </span>
            </div>
            <div>
              <div className="text-xs font-bold text-white group-hover:text-amber-400 transition-colors flex items-center gap-1">
                <span>Deals Radar</span>
                <ExternalLink className="w-3 h-3 opacity-50" />
              </div>
              <div className="text-[10px] text-zinc-400 mt-0.5 line-clamp-1">Live price drops & spreads</div>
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
              <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded-full bg-blue-500/10 text-blue-400 border border-blue-500/20">
                850 Feeds
              </span>
            </div>
            <div>
              <div className="text-xs font-bold text-white group-hover:text-blue-400 transition-colors flex items-center gap-1">
                <span>Store Directory</span>
                <ExternalLink className="w-3 h-3 opacity-50" />
              </div>
              <div className="text-[10px] text-zinc-400 mt-0.5 line-clamp-1">Retailer health & DOM status</div>
            </div>
          </Link>

          <Link
            href="/wishlist"
            onClick={() => playClickSound()}
            className="p-3.5 rounded-2xl apple-glass border border-white/10 hover:border-emerald-500/40 hover:bg-white/[0.06] transition-all group flex flex-col justify-between cursor-pointer"
          >
            <div className="flex items-center justify-between mb-2">
              <div className="w-8 h-8 rounded-xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400 group-hover:scale-105 transition-transform">
                <Bookmark className="w-4 h-4" />
              </div>
              <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                Active
              </span>
            </div>
            <div>
              <div className="text-xs font-bold text-white group-hover:text-emerald-400 transition-colors flex items-center gap-1">
                <span>Saved Watchlist</span>
                <ExternalLink className="w-3 h-3 opacity-50" />
              </div>
              <div className="text-[10px] text-zinc-400 mt-0.5 line-clamp-1">Tracked target prices</div>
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
              <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded-full bg-purple-500/10 text-purple-400 border border-purple-500/20">
                Pools
              </span>
            </div>
            <div>
              <div className="text-xs font-bold text-white group-hover:text-purple-400 transition-colors flex items-center gap-1">
                <span>Buying Groups</span>
                <ExternalLink className="w-3 h-3 opacity-50" />
              </div>
              <div className="text-[10px] text-zinc-400 mt-0.5 line-clamp-1">Cart budgets & pooling</div>
            </div>
          </Link>

          <Link
            href="/audit"
            onClick={() => playClickSound()}
            className="col-span-2 sm:col-span-1 p-3.5 rounded-2xl apple-glass border border-white/10 hover:border-rose-500/40 hover:bg-white/[0.06] transition-all group flex flex-col justify-between cursor-pointer"
          >
            <div className="flex items-center justify-between mb-2">
              <div className="w-8 h-8 rounded-xl bg-rose-500/10 border border-rose-500/20 flex items-center justify-center text-rose-400 group-hover:scale-105 transition-transform">
                <ShieldCheck className="w-4 h-4" />
              </div>
              <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded-full bg-rose-500/10 text-rose-400 border border-rose-500/20">
                100%
              </span>
            </div>
            <div>
              <div className="text-xs font-bold text-white group-hover:text-rose-400 transition-colors flex items-center gap-1">
                <span>Forensic Audit</span>
                <ExternalLink className="w-3 h-3 opacity-50" />
              </div>
              <div className="text-[10px] text-zinc-400 mt-0.5 line-clamp-1">Telemetry & health checks</div>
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
              <div className={`px-3 py-2 text-[10px] uppercase font-bold tracking-wider ${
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
                      <span className={`text-[9px] font-mono font-bold px-1.5 py-0.2 rounded-full ${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder}`}>
                        {tab.badge}
                      </span>
                    )}
                  </button>
                );
              })}

              {/* Sidebar Footer Info Card */}
              <div className="pt-3 mt-3 border-t border-white/5 px-2 space-y-1">
                <div className="text-[10px] text-zinc-500">
                  Engine: <span className="text-zinc-300 font-mono">PriceHound Gen 5</span>
                </div>
                <div className="text-[10px] text-zinc-500">
                  Currency: <span className="text-cyan-400 font-mono font-bold">{currency}</span>
                </div>
              </div>
            </div>
          </aside>

          {/* Settings Content Panels */}
          <div className="flex-1 w-full min-w-0">
            <AnimatePresence mode="wait">
              {/* 0. CREATIVE LAYOUT ARCHETYPES PANEL (11 Distinct Formats) */}
              {activeSection === "archetypes" && (
                <motion.div
                  key="archetypes"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.15 }}
                  className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-6"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-white/5">
                    <div>
                      <div className="flex items-center gap-2">
                        <Sparkles className={`w-5 h-5 ${themeConfig.accentText}`} />
                        <h2 className="text-lg font-bold text-white tracking-tight">
                          Creative Layout Formats (11 Distinct Archetypes)
                        </h2>
                      </div>
                      <p className="text-xs text-zinc-400 mt-1">
                        Radically distinct visual architectures, layout formats, typography, and card mechanics.
                      </p>
                    </div>

                    {/* Category Filter */}
                    <div className={`flex items-center gap-1 p-1 rounded-full border self-start sm:self-auto ${
                      isLightMode ? "bg-zinc-100/90 border-zinc-200" : "bg-black/40 border-white/10"
                    }`}>
                      {(["all", "minimal", "data", "retro", "futuristic", "editorial"] as const).map((cat) => (
                        <button
                          key={cat}
                          type="button"
                          onClick={() => {
                            playClickSound();
                            setSelectedArchetypeCategory(cat);
                          }}
                          className={`px-3 py-1 rounded-full text-xs font-semibold capitalize transition-all ${
                            selectedArchetypeCategory === cat
                              ? (isLightMode ? "bg-zinc-950 text-white shadow-sm" : "bg-white text-black shadow-sm")
                              : (isLightMode ? "text-zinc-600 hover:text-zinc-900" : "text-zinc-400 hover:text-white")
                          }`}
                        >
                          {cat}
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Archetype Cards Grid */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                    {(Object.keys(ARCHETYPE_METADATA) as LayoutArchetype[])
                      .filter((archKey) => {
                        if (selectedArchetypeCategory === "all") return true;
                        return ARCHETYPE_METADATA[archKey].category === selectedArchetypeCategory;
                      })
                      .map((archKey) => {
                        const meta = ARCHETYPE_METADATA[archKey];
                        const isSelected = layoutArchetype === archKey;

                        return (
                          <div
                            key={archKey}
                            onClick={() => {
                              playClickSound();
                              setLayoutArchetype(archKey);
                            }}
                            className={`cursor-pointer rounded-2xl p-5 border transition-all relative overflow-hidden flex flex-col justify-between group ${
                              isSelected
                                ? (isLightMode
                                    ? `bg-zinc-100/95 border-emerald-600 shadow-xl ring-2 ring-emerald-500/50`
                                    : `bg-white/[0.08] border-emerald-500/50 shadow-2xl ring-2 ring-emerald-500/40`)
                                : (isLightMode
                                    ? "bg-zinc-50/80 border-zinc-200 hover:bg-zinc-100 hover:border-zinc-300 shadow-sm"
                                    : "bg-white/[0.02] border-white/5 hover:bg-white/[0.06] hover:border-white/20")
                            }`}
                          >
                            <div>
                              {/* Header: Swatch + Category + Badge */}
                              <div className="flex items-center justify-between gap-2 mb-3">
                                <div className="flex items-center gap-2">
                                  <span
                                    className="w-3.5 h-3.5 rounded-full shadow-sm"
                                    style={{ backgroundColor: meta.accentColor }}
                                  />
                                  <span className="text-[10px] font-bold uppercase tracking-wider text-zinc-400">
                                    {meta.category}
                                  </span>
                                </div>
                                <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${
                                  archKey === "nordic-sage"
                                    ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/40"
                                    : "bg-white/10 text-zinc-300 border-white/10"
                                }`}>
                                  {meta.badge}
                                </span>
                              </div>

                              <h3 className="text-base font-bold text-white group-hover:text-emerald-400 transition-colors mb-1">
                                {meta.name}
                              </h3>
                              <p className="text-xs text-zinc-300 font-medium mb-2 leading-relaxed">
                                {meta.tagline}
                              </p>
                              <p className="text-[11px] text-zinc-400 leading-normal mb-4 bg-black/20 p-2.5 rounded-xl border border-white/5">
                                {meta.formatDescription}
                              </p>
                            </div>

                            {/* Footer Action */}
                            <div className="flex items-center justify-between pt-3 border-t border-white/5 mt-auto">
                              <span className="text-[11px] text-zinc-400">
                                Format: <strong className="text-white capitalize">{meta.category}</strong>
                              </span>
                              {isSelected ? (
                                <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-emerald-500 text-black shadow-md">
                                  <Check className="w-3.5 h-3.5 stroke-[3]" />
                                  <span>Active Format</span>
                                </span>
                              ) : (
                                <button
                                  type="button"
                                  className="px-3 py-1 rounded-full text-xs font-semibold bg-white/10 hover:bg-white hover:text-black text-white transition-all"
                                >
                                  Activate
                                </button>
                              )}
                            </div>
                          </div>
                        );
                      })}
                  </div>
                </motion.div>
              )}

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
                      {(["all", "dark", "light", "oled"] as const).map((cat) => (
                        <button
                          key={cat}
                          type="button"
                          onClick={() => {
                            playClickSound();
                            setSelectedThemeCategory(cat);
                          }}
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
                                <span className={`text-[10px] font-mono uppercase ${isLightMode ? "text-zinc-500 font-semibold" : "text-zinc-400"}`}>{t.category}</span>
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
                        <label className="text-[10px] text-zinc-400 block mb-1 uppercase font-semibold">Notification Channel</label>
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
                        <label className="text-[10px] text-zinc-400 block mb-1 uppercase font-semibold">Telegram Chat ID</label>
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
                        <div className="text-[10px] text-zinc-400">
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
                                const d = await res.json();
                                setAlertStatusMessage(d.webhook_dispatched ? "Test alert sent to webhook!" : "Test toast fired on desktop!");
                              } catch (e) {
                                setAlertStatusMessage("Backend offline or error");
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
                                await fetch(`${API_BASE}/alerts/settings/config`, {
                                  method: "POST",
                                  headers: { "Content-Type": "application/json", ...getAuthHeaders() },
                                  body: JSON.stringify({ webhook_url: webhookUrl, min_drop_pct: minDropPct, desktop_notifications: desktopNotify })
                                });
                                setAlertStatusMessage("Alert settings saved!");
                              } catch (e) {
                                setAlertStatusMessage("Failed to save settings");
                              }
                              setTimeout(() => setAlertStatusMessage(""), 3500);
                            }}
                            className={`apple-button px-4 py-1.5 rounded-full text-xs font-bold ${themeConfig.buttonPrimary}`}
                          >
                            Save Webhook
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
                        Synchronize catalog rows to Google Sheets and upload database backups to Google Drive via <code className="text-zinc-300 font-mono">credentials.json</code>.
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
                              setSyncFeedback("Sheets sync error (check credentials.json)");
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
                              setSyncFeedback("Drive backup error (check folder_id & credentials.json)");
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

              {/* 3. MOTION & PHYSICS SECTION */}
              {activeSection === "physics" && (
                <motion.div
                  key="physics-panel"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.15 }}
                  className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-4"
                >
                  <div className="flex items-center gap-2">
                    <Activity className={`w-5 h-5 ${themeConfig.accentText}`} />
                    <h2 className="text-lg font-bold text-white tracking-tight">
                      Route & Micro-Interaction Physics
                    </h2>
                  </div>
                  <p className="text-xs text-zinc-400 leading-relaxed">
                    Choose your preferred transition dynamic. Selections take effect immediately across all navigation tabs and buttons.
                  </p>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-2">
                    {motionOptions.map((opt) => {
                      const Icon = opt.icon;
                      const isSelected = animationStyle === opt.id;
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() => {
                            playClickSound();
                            setAnimationStyle(opt.id);
                          }}
                          className={`p-5 rounded-2xl border text-left transition-all flex flex-col justify-between group ${
                            isSelected
                              ? `${themeConfig.accentBg} ${themeConfig.accentBorder} shadow-lg`
                              : "bg-white/[0.02] border-white/5 hover:bg-white/[0.05] hover:border-white/10"
                          }`}
                        >
                          <div>
                            <div
                              className={`w-9 h-9 rounded-xl flex items-center justify-center mb-3 transition-transform group-hover:scale-110 ${
                                isSelected
                                  ? themeConfig.pillActiveBg
                                  : "bg-white/5 text-zinc-400"
                              }`}
                            >
                              <Icon className="w-5 h-5" />
                            </div>
                            <div className="text-sm font-bold text-white mb-1">
                              {opt.title}
                            </div>
                            <div className="text-[11px] text-zinc-400 leading-relaxed">
                              {opt.subtitle}
                            </div>
                          </div>

                          {isSelected ? (
                            <div className={`mt-4 flex items-center gap-1.5 text-xs font-bold ${themeConfig.accentText}`}>
                              <Check className="w-4 h-4 stroke-[3]" />
                              <span>Active Dynamic</span>
                            </div>
                          ) : (
                            <div className="mt-4 text-[11px] text-zinc-500 group-hover:text-zinc-300">
                              Click to activate
                            </div>
                          )}
                        </button>
                      );
                    })}
                  </div>

                  {/* Interactive Sandbox */}
                  <div className="mt-6 pt-6 border-t border-white/5 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 bg-black/30 p-5 rounded-2xl">
                    <div>
                      <div className="text-xs font-bold text-white">Live Theme & Physics Sandbox</div>
                      <div className="text-[11px] text-zinc-400">
                        Theme: <span className={`font-mono font-bold uppercase ${themeConfig.accentText}`}>{themeConfig.name}</span> • Dynamic: <span className="text-white font-mono uppercase">{animationStyle}</span>
                      </div>
                    </div>

                    <motion.button
                      key={testBounces}
                      type="button"
                      initial={
                        animationStyle === "playful"
                          ? { scale: 0.82, rotate: -6 }
                          : animationStyle === "silky"
                          ? { scale: 0.95 }
                          : { scale: 1 }
                      }
                      animate={{ scale: 1, rotate: 0 }}
                      transition={{
                        type: "spring" as const,
                        stiffness: themeConfig.springConfig.stiffness,
                        damping: themeConfig.springConfig.damping,
                      }}
                      onClick={() => {
                        playClickSound();
                        setTestBounces((prev) => prev + 1);
                      }}
                      className={`apple-button px-6 py-2.5 rounded-full text-xs font-bold ${themeConfig.buttonPrimary} shadow-lg transition-all`}
                    >
                      Test Theme Bounce! 🎈
                    </motion.button>
                  </div>
                </motion.div>
              )}

              {/* 4. NAVIGATION & LAYOUT SECTION */}
              {activeSection === "layout" && (
                <motion.div
                  key="layout-panel"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.15 }}
                  className="grid grid-cols-1 md:grid-cols-2 gap-6"
                >
                  {/* Navigation Layout Mode */}
                  <div className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-4">
                    <div className="flex items-center gap-2">
                      <Navigation className={`w-5 h-5 ${themeConfig.accentText}`} />
                      <h2 className="text-base font-bold text-white tracking-tight">
                        Navigation Bar Layout
                      </h2>
                    </div>
                    <p className="text-xs text-zinc-400 leading-relaxed">
                      Choose between the top floating island navbar and the full-height left sidebar dock.
                    </p>

                    <div className="space-y-2.5 pt-2">
                      {navLayoutOptions.map((nl) => {
                        const Icon = nl.icon;
                        const isSelected = navLayout === nl.id;
                        return (
                          <button
                            key={nl.id}
                            type="button"
                            data-active={isSelected ? "true" : "false"}
                            onClick={() => {
                              if (isSelected) return;
                              playClickSound();
                              setNavLayout(nl.id);
                            }}
                            className={`w-full text-left p-3.5 rounded-2xl border transition-all flex items-center justify-between ${
                              isSelected
                                ? `${themeConfig.accentBg} ${themeConfig.accentBorder} shadow-sm`
                                : "bg-white/[0.02] border-white/5 text-zinc-300 hover:bg-white/[0.05]"
                            }`}
                          >
                            <div className="flex items-center gap-3">
                              <div className={`w-8 h-8 rounded-xl flex items-center justify-center ${isSelected ? themeConfig.pillActiveBg : "bg-white/5 text-zinc-400"}`}>
                                <Icon className="w-4 h-4" />
                              </div>
                              <div>
                                <div className={`text-xs font-bold ${isSelected ? "text-white" : "text-zinc-200"}`}>
                                  {nl.title}
                                </div>
                                <div className="text-[10px] text-zinc-400 mt-0.5">
                                  {nl.subtitle}
                                </div>
                              </div>
                            </div>
                            {isSelected && (
                              <Check className={`w-4 h-4 ${themeConfig.accentText} stroke-[3] flex-shrink-0`} />
                            )}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {/* Card Density */}
                  <div className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-4">
                    <div className="flex items-center gap-2">
                      <LayoutGrid className={`w-5 h-5 ${themeConfig.accentText}`} />
                      <h2 className="text-base font-bold text-white tracking-tight">
                        Product Card Density
                      </h2>
                    </div>
                    <p className="text-xs text-zinc-400 leading-relaxed">
                      Adjust catalog card dimensions and multi-column grid layout.
                    </p>

                    <div className="space-y-2.5 pt-2">
                      {densityOptions.map((d) => {
                        const isSelected = cardDensity === d.id;
                        return (
                          <button
                            key={d.id}
                            type="button"
                            data-active={isSelected ? "true" : "false"}
                            onClick={() => {
                              if (isSelected) return;
                              playClickSound();
                              setCardDensity(d.id);
                            }}
                            className={`w-full text-left p-3.5 rounded-2xl border transition-all flex items-center justify-between ${
                              isSelected
                                ? `${themeConfig.accentBg} ${themeConfig.accentBorder} shadow-sm`
                                : "bg-white/[0.02] border-white/5 text-zinc-300 hover:bg-white/[0.05]"
                            }`}
                          >
                            <div>
                              <div className={`text-xs font-bold ${isSelected ? "text-white" : "text-zinc-200"}`}>
                                {d.title}
                              </div>
                              <div className="text-[10px] text-zinc-400 mt-0.5">
                                {d.subtitle}
                              </div>
                            </div>
                            {isSelected && (
                              <Check className={`w-4 h-4 ${themeConfig.accentText} stroke-[3]`} />
                            )}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                </motion.div>
              )}

              {/* 5. IMAGE STAGING & LIGHTING SECTION */}
              {activeSection === "staging" && (
                <motion.div
                  key="staging-panel"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.15 }}
                  className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-6"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <Eye className={`w-5 h-5 ${themeConfig.accentText}`} />
                      <h2 className="text-base font-bold text-white tracking-tight">
                        Scraped Product Image Staging & Canvas
                      </h2>
                    </div>
                    <p className="text-xs text-zinc-400 mt-1 leading-relaxed">
                      Choose how scraped retailer product photos are presented across the catalog and product detail pages. Select <strong className="text-white">Studio Clean White</strong> to match authentic retailer backgrounds (Amazon, Walmart, Best Buy) with zero cutout artifacts.
                    </p>
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 pt-1">
                    {/* Staging Options List */}
                    <div className="lg:col-span-7 space-y-2.5">
                      {stagingOptions.map((s) => {
                        const isSelected = imageStagingStyle === s.id;
                        return (
                          <button
                            key={s.id}
                            type="button"
                            data-active={isSelected ? "true" : "false"}
                            onClick={() => {
                              if (isSelected) return;
                              playClickSound();
                              setImageStagingStyle(s.id);
                            }}
                            className={`w-full text-left p-4 rounded-2xl border transition-all flex items-center justify-between group ${
                              isSelected
                                ? `${themeConfig.accentBg} ${themeConfig.accentBorder} shadow-sm ring-1 ${themeConfig.accentRing || "ring-emerald-500/40"}`
                                : "bg-white/[0.02] border-white/5 text-zinc-300 hover:bg-white/[0.05]"
                            }`}
                          >
                            <div className="min-w-0 pr-3">
                              <div className="flex items-center gap-2 mb-1">
                                <span className={`text-xs font-bold ${isSelected ? "text-white" : "text-zinc-200 group-hover:text-white"}`}>
                                  {s.title}
                                </span>
                                {s.badge && (
                                  <span className={`text-[9px] font-mono font-black px-2 py-0.5 rounded-full ${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder}`}>
                                    {s.badge}
                                  </span>
                                )}
                              </div>
                              <div className="text-[10px] text-zinc-400 leading-relaxed">
                                {s.subtitle}
                              </div>
                            </div>
                            {isSelected && (
                              <Check className={`w-4 h-4 ${themeConfig.accentText} stroke-[3] flex-shrink-0`} />
                            )}
                          </button>
                        );
                      })}
                    </div>

                    {/* Live Interactive Staging Preview */}
                    <div className="lg:col-span-5 bg-black/40 rounded-2xl p-5 border border-white/10 flex flex-col items-center justify-between">
                      <div className="w-full flex items-center justify-between pb-3 border-b border-white/5 mb-4">
                        <span className="text-[10px] uppercase font-bold tracking-wider text-zinc-400">
                          Live Staging Preview
                        </span>
                        <span className={`text-[10px] font-mono font-bold uppercase px-2 py-0.5 rounded-full ${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder}`}>
                          {imageStagingStyle}
                        </span>
                      </div>

                      {/* The Preview Card */}
                      <div className="w-full max-w-[280px] apple-glass rounded-3xl p-5 border shadow-xl">
                        <div
                          className={`relative w-full h-44 rounded-2xl border overflow-hidden flex items-center justify-center transition-all duration-300 p-4 ${
                            imageStagingStyle === "scraped-white"
                              ? "border-black/10 shadow-[inset_0_0_0_1px_rgba(0,0,0,0.06),0_4px_16px_rgba(0,0,0,0.08)] bg-white"
                              : imageStagingStyle === "none"
                              ? "border-transparent bg-transparent"
                              : `${themeConfig.imageBorderAccent}`
                          }`}
                          style={{
                            background:
                              imageStagingStyle === "scraped-white"
                                ? "#ffffff"
                                : isLightMode
                                ? imageStagingStyle === "spotlight"
                                  ? `radial-gradient(circle at 50% 50%, ${themeConfig.glowColor} 0%, rgba(241, 245, 249, 0.85) 60%, rgba(255, 255, 255, 0.98) 100%)`
                                  : imageStagingStyle === "pedestal"
                                  ? "linear-gradient(180deg, rgba(255, 255, 255, 0.95) 0%, rgba(241, 245, 249, 0.75) 65%, rgba(203, 213, 225, 0.9) 100%)"
                                  : "rgba(0, 0, 0, 0.03)"
                                : imageStagingStyle === "spotlight"
                                ? `radial-gradient(circle at 50% 50%, ${themeConfig.imageGlowColor} 0%, rgba(20, 24, 33, 0.4) 55%, rgba(0, 0, 0, 0.75) 100%)`
                                : imageStagingStyle === "pedestal"
                                ? "linear-gradient(180deg, rgba(255, 255, 255, 0.08) 0%, rgba(20, 24, 33, 0.5) 60%, rgba(0, 0, 0, 0.88) 100%)"
                                : imageStagingStyle === "minimal"
                                ? "rgba(255, 255, 255, 0.03)"
                                : "transparent",
                          }}
                        >
                          {imageStagingStyle === "pedestal" && (
                            <div
                              className={`absolute bottom-2 left-4 right-4 h-1 rounded-full pointer-events-none ${
                                isLightMode
                                  ? "bg-gradient-to-r from-transparent via-slate-400/40 to-transparent blur-[1px]"
                                  : "bg-gradient-to-r from-transparent via-white/30 to-transparent blur-[1px]"
                              }`}
                            />
                          )}

                          {imageStagingStyle === "spotlight" && (
                            <div
                              className="absolute inset-0 pointer-events-none rounded-2xl opacity-75"
                              style={{
                                background: `radial-gradient(circle at 50% 50%, ${themeConfig.imageGlowColor} 0%, transparent 68%)`,
                              }}
                            />
                          )}

                          <img
                            src={
                              imageStagingStyle === "scraped-white"
                                ? `${API_BASE}/images/proxy?transparent=false&v=gen6_v10&url=${encodeURIComponent("https://m.media-amazon.com/images/I/61b6w5eOvjL.jpg")}`
                                : `${API_BASE}/images/proxy?transparent=false&v=gen6_v10&url=${encodeURIComponent("https://m.media-amazon.com/images/I/61b6w5eOvjL.jpg")}`
                            }
                            alt="Preview Product"
                            className={`max-h-full max-w-full object-contain relative z-10 ${
                              imageStagingStyle === "scraped-white" ? "filter-none" : "filter drop-shadow-xl"
                            }`}
                          />

                          <div className="absolute top-2 right-2 z-20">
                            <span className="text-[9px] font-mono px-2 py-0.5 rounded-full bg-black/70 text-zinc-300 border border-white/10">
                              Amazon US
                            </span>
                          </div>
                        </div>

                        <div className="mt-3 text-center">
                          <div className="text-xs font-bold text-white truncate">Amazon Basics Tilt Wall Mount</div>
                          <div className={`text-[10px] mt-0.5 font-mono ${themeConfig.accentText}`}>
                            {imageStagingStyle === "scraped-white"
                              ? "Authentic Scraped White"
                              : imageStagingStyle === "spotlight"
                              ? "Ambient Spotlight Halo"
                              : imageStagingStyle === "pedestal"
                              ? "Directional Studio Lighting"
                              : imageStagingStyle === "minimal"
                              ? "Clean Subtle Glass"
                              : "Pure Transparent Cutout"}
                          </div>
                        </div>
                      </div>

                      <div className="text-[10px] text-zinc-500 text-center mt-4 leading-tight">
                        Applies instantly across catalog cards, product hero details, and quick glance modals.
                      </div>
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

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2">
                    {SUPPORTED_CURRENCIES.map((c) => {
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
                              <div className="text-sm font-bold text-white flex items-center gap-1.5">
                                <span>{c.code}</span>
                                <span className="text-[10px] font-mono opacity-70">({c.symbol})</span>
                              </div>
                              <div className="text-[11px] text-zinc-400 mt-0.5">
                                {c.name}
                              </div>
                            </div>
                          </div>

                          {isSelected ? (
                            <span className={`text-[10px] font-mono font-bold px-2 py-0.5 rounded-full ${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder} flex items-center gap-1`}>
                              <Check className="w-3 h-3 stroke-[3]" /> Active
                            </span>
                          ) : (
                            <span className="text-[10px] text-zinc-500 font-mono group-hover:text-zinc-300 transition-colors">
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
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-white/5">
                    <div>
                      <div className="flex items-center gap-2">
                        <Key className={`w-5 h-5 ${themeConfig.accentText}`} />
                        <h2 className="text-base font-bold text-white tracking-tight">
                          Personal Developer API & Live Data Feeds
                        </h2>
                      </div>
                      <p className="text-xs text-zinc-400 mt-1 leading-relaxed">
                        Access your tracked catalog, historical pricing points, and arbitrage data programmatically in scripts, dashboards, and Jupyter notebooks.
                      </p>
                    </div>

                    <div className="flex items-center gap-2">
                      <span className={`text-[10px] font-mono font-bold px-2 py-0.5 rounded-full ${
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
                        <div className="text-[10px] text-zinc-400 mt-0.5">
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
                        <div className="text-[10px] text-amber-400/90 font-sans">
                          ⚠️ Copy this secret key immediately. It is never displayed in plaintext again.
                        </div>
                      </div>
                    )}

                    {/* Example cURL Usage */}
                    <div className="p-3.5 rounded-xl bg-black/40 border border-white/5 space-y-1.5 font-mono text-[11px]">
                      <div className="text-[10px] uppercase tracking-wider text-zinc-500 font-sans font-bold">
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
                        Control how frequently PriceHound alerts you about price movements. Prevent email inbox fatigue by batching alerts into daily or weekly digests.
                      </p>
                    </div>

                    <div className="flex items-center gap-2">
                      <span className="text-xs font-mono font-bold px-2.5 py-1 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                        {digestData?.pending_count ?? 0} Pending Alerts
                      </span>
                    </div>
                  </div>

                  {digestFeedback && (
                    <div className="p-3 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 flex items-center gap-2 text-xs text-emerald-300">
                      <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-400" />
                      <span>{digestFeedback}</span>
                    </div>
                  )}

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
                          title: "Daily Morning Brief",
                          desc: "Consolidated morning digest summarizing all 24h movements.",
                        },
                        {
                          id: "weekly",
                          title: "Weekly Deal Digest",
                          desc: "Weekly summary of highest percentage price crashes.",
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
                                <span className={`text-xs font-bold ${isSelected ? "text-white" : "text-zinc-200"}`}>
                                  {freq.title}
                                </span>
                                {isSelected && <Check className="w-3.5 h-3.5 text-emerald-400" />}
                              </div>
                              <p className="text-[10px] text-zinc-400 leading-relaxed">{freq.desc}</p>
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
                        <div className="text-[10px] text-zinc-400 mt-0.5">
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
                              <div className="text-[10px] text-zinc-400 flex items-center gap-2 mt-0.5">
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
                            <span className="text-[10px] font-mono text-zinc-500 shrink-0">
                              {new Date(item.queued_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </motion.div>
              )}

              {/* PURCHASE RETROSPECTIVE & PRICE PROTECTION */}
              {activeSection === "purchases" && (
                <motion.div
                  key="purchases-panel"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.15 }}
                  className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-6"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-white/5">
                    <div>
                      <div className="flex items-center gap-2">
                        <Receipt className={`w-5 h-5 ${themeConfig.accentText}`} />
                        <h2 className="text-base font-bold text-white tracking-tight">
                          Post-Purchase Retrospective & Price Protection
                        </h2>
                      </div>
                      <p className="text-xs text-zinc-400 mt-1 leading-relaxed">
                        Log items you have already bought. PriceHound tracks subsequent price trajectories to uncover price-protection refund opportunities from credit cards and retailers.
                      </p>
                    </div>

                    <div className="flex items-center gap-2">
                      <span className="text-xs font-mono font-bold px-2.5 py-1 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                        {purchasesList.length} Logged Purchases
                      </span>
                    </div>
                  </div>

                  {purchaseFeedback && (
                    <div className="p-3 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 flex items-center gap-2 text-xs text-emerald-300">
                      <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-400" />
                      <span>{purchaseFeedback}</span>
                    </div>
                  )}

                  {/* Log Purchase Form */}
                  <form onSubmit={handleRecordPurchase} className="p-4 rounded-2xl bg-white/[0.02] border border-white/5 space-y-3">
                    <div className="text-xs font-bold text-white">Log a Recent Purchase</div>
                    <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                      <div>
                        <label className="block text-[10px] text-zinc-400 mb-1">Product ID</label>
                        <input
                          type="number"
                          required
                          placeholder="e.g. 1"
                          value={purchaseProductId}
                          onChange={(e) => setPurchaseProductId(e.target.value)}
                          className="w-full px-3 py-2 rounded-xl bg-black/50 border border-white/10 text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500"
                        />
                      </div>

                      <div>
                        <label className="block text-[10px] text-zinc-400 mb-1">Paid Price ({currency})</label>
                        <input
                          type="number"
                          step="0.01"
                          required
                          placeholder="e.g. 199.99"
                          value={purchasePrice}
                          onChange={(e) => setPurchasePrice(e.target.value)}
                          className="w-full px-3 py-2 rounded-xl bg-black/50 border border-white/10 text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500"
                        />
                      </div>

                      <div>
                        <label className="block text-[10px] text-zinc-400 mb-1">Store / Retailer</label>
                        <input
                          type="text"
                          placeholder="e.g. Best Buy, Amazon"
                          value={purchaseStore}
                          onChange={(e) => setPurchaseStore(e.target.value)}
                          className="w-full px-3 py-2 rounded-xl bg-black/50 border border-white/10 text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500"
                        />
                      </div>

                      <div className="flex items-end">
                        <button
                          type="submit"
                          disabled={purchasesLoading}
                          className="w-full py-2 px-3 rounded-xl text-xs font-bold bg-emerald-500 hover:bg-emerald-400 text-black transition-all flex items-center justify-center gap-1.5 cursor-pointer shadow-lg"
                        >
                          <Plus className="w-3.5 h-3.5 stroke-[2.5]" />
                          <span>Track Trajectory</span>
                        </button>
                      </div>
                    </div>
                  </form>

                  {/* Purchases Table / List */}
                  <div className="space-y-3">
                    <div className="text-xs font-bold text-white">Tracked Purchases & Price Movements</div>
                    {purchasesList.length === 0 ? (
                      <div className="p-8 rounded-2xl bg-white/[0.02] border border-white/5 text-center text-xs text-zinc-500">
                        No purchases logged yet. Enter a product ID and purchase price above to monitor future price trajectories.
                      </div>
                    ) : (
                      <div className="space-y-2">
                        {purchasesList.map((p) => (
                          <div
                            key={p.id}
                            className="p-4 rounded-2xl bg-white/[0.02] border border-white/5 hover:border-white/10 transition-all flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3"
                          >
                            <div>
                              <div className="text-xs font-bold text-white">{p.product_title}</div>
                              <div className="text-[10px] text-zinc-400 flex items-center gap-2 mt-1">
                                <span>Store: {p.store_name}</span>
                                <span>•</span>
                                <span>Paid: {p.currency} {p.purchase_price}</span>
                                <span>•</span>
                                <span className="font-mono text-cyan-400">Current Market: {p.currency} {p.current_lowest_price}</span>
                              </div>
                              {p.price_protection_eligible && (
                                <div className="mt-2 inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 text-[10px] font-bold">
                                  <span>🛡️ Price Match Refund Potential: {p.currency} {p.price_protection_refund_potential}</span>
                                </div>
                              )}
                            </div>

                            <button
                              type="button"
                              onClick={() => handleDeletePurchase(p.id)}
                              className="p-2 text-zinc-500 hover:text-rose-400 transition-colors cursor-pointer"
                              title="Delete record"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </motion.div>
              )}

              {/* HARDWARE SPEC RADAR ALERTS */}
              {activeSection === "spec_alerts" && (
                <motion.div
                  key="spec-alerts-panel"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.15 }}
                  className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-6"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-white/5">
                    <div>
                      <div className="flex items-center gap-2">
                        <Cpu className={`w-5 h-5 ${themeConfig.accentText}`} />
                        <h2 className="text-base font-bold text-white tracking-tight">
                          Hardware Spec Radar Alerts
                        </h2>
                      </div>
                      <p className="text-xs text-zinc-400 mt-1 leading-relaxed">
                        Track hardware criteria across the catalog (e.g., &quot;Any RTX 4070 laptop under $1,100&quot;). PriceHound scans all 850 stores for matching specifications.
                      </p>
                    </div>

                    <div className="flex items-center gap-2">
                      <span className="text-xs font-mono font-bold px-2.5 py-1 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                        {specAlertsList.length} Active Radars
                      </span>
                    </div>
                  </div>

                  {specFeedback && (
                    <div className="p-3 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 flex items-center gap-2 text-xs text-emerald-300">
                      <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-400" />
                      <span>{specFeedback}</span>
                    </div>
                  )}

                  {/* Create Spec Radar Form */}
                  <form onSubmit={handleCreateSpecAlert} className="p-4 rounded-2xl bg-white/[0.02] border border-white/5 space-y-3">
                    <div className="text-xs font-bold text-white">Create Hardware Radar Monitor</div>
                    <div className="grid grid-cols-1 sm:grid-cols-5 gap-3">
                      <div className="sm:col-span-2">
                        <label className="block text-[10px] text-zinc-400 mb-1">Radar Title</label>
                        <input
                          type="text"
                          required
                          placeholder="e.g. RTX 4070 32GB Creator Laptop"
                          value={specTitle}
                          onChange={(e) => setSpecTitle(e.target.value)}
                          className="w-full px-3 py-2 rounded-xl bg-black/50 border border-white/10 text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500"
                        />
                      </div>

                      <div>
                        <label className="block text-[10px] text-zinc-400 mb-1">Max Price ({currency})</label>
                        <input
                          type="number"
                          step="10"
                          required
                          placeholder="e.g. 1100"
                          value={specTargetPrice}
                          onChange={(e) => setSpecTargetPrice(e.target.value)}
                          className="w-full px-3 py-2 rounded-xl bg-black/50 border border-white/10 text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500"
                        />
                      </div>

                      <div>
                        <label className="block text-[10px] text-zinc-400 mb-1">Target RAM</label>
                        <input
                          type="text"
                          placeholder="e.g. 32GB"
                          value={specRam}
                          onChange={(e) => setSpecRam(e.target.value)}
                          className="w-full px-3 py-2 rounded-xl bg-black/50 border border-white/10 text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500"
                        />
                      </div>

                      <div className="flex items-end">
                        <button
                          type="submit"
                          disabled={specAlertsLoading}
                          className="w-full py-2 px-3 rounded-xl text-xs font-bold bg-emerald-500 hover:bg-emerald-400 text-black transition-all flex items-center justify-center gap-1.5 cursor-pointer shadow-lg"
                        >
                          <Plus className="w-3.5 h-3.5 stroke-[2.5]" />
                          <span>Arm Radar</span>
                        </button>
                      </div>
                    </div>
                  </form>

                  {/* Active Radar Monitors */}
                  <div className="space-y-3">
                    <div className="text-xs font-bold text-white">Active Radar Saved Searches</div>
                    {specAlertsList.length === 0 ? (
                      <div className="p-8 rounded-2xl bg-white/[0.02] border border-white/5 text-center text-xs text-zinc-500">
                        No hardware spec monitors active yet. Create one above to alert on matching specs across all retailers.
                      </div>
                    ) : (
                      <div className="space-y-2">
                        {specAlertsList.map((a) => (
                          <div
                            key={a.id}
                            className="p-4 rounded-2xl bg-white/[0.02] border border-white/5 hover:border-white/10 transition-all flex items-center justify-between gap-3"
                          >
                            <div>
                              <div className="text-xs font-bold text-white">{a.title}</div>
                              <div className="text-[10px] text-zinc-400 flex items-center gap-2 mt-1">
                                <span className="font-mono text-emerald-400">Target: {a.currency} {a.target_price}</span>
                                <span>•</span>
                                <span>Category: {a.category || "General"}</span>
                                {a.spec_criteria && (
                                  <>
                                    <span>•</span>
                                    <span className="font-mono text-cyan-400">{JSON.stringify(a.spec_criteria)}</span>
                                  </>
                                )}
                              </div>
                            </div>

                            <button
                              type="button"
                              onClick={() => handleDeleteSpecAlert(a.id)}
                              className="p-2 text-zinc-500 hover:text-rose-400 transition-colors cursor-pointer"
                              title="Delete radar"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </motion.div>
              )}

              {/* WHOLESALE SESSION & COOKIE VAULT */}
              {activeSection === "vault" && (
                <motion.div
                  key="vault-panel"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.15 }}
                  className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-6"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-white/5">
                    <div>
                      <div className="flex items-center gap-2">
                        <Lock className={`w-5 h-5 ${themeConfig.accentText}`} />
                        <h2 className="text-base font-bold text-white tracking-tight">
                          Wholesale Member Club Session Vault
                        </h2>
                      </div>
                      <p className="text-xs text-zinc-400 mt-1 leading-relaxed">
                        Store authorized session credentials for wholesale clubs requiring memberships (Costco, Sam&apos;s Club, BJ&apos;s). Allows PriceHound&apos;s scrapers to unlock authenticated member-only pricing.
                      </p>
                    </div>

                    <div className="flex items-center gap-2">
                      <span className="text-xs font-mono font-bold px-2.5 py-1 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                        {vaultSessions.length} Vaulted Domains
                      </span>
                    </div>
                  </div>

                  {vaultFeedback && (
                    <div className="p-3 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 flex items-center gap-2 text-xs text-emerald-300">
                      <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-400" />
                      <span>{vaultFeedback}</span>
                    </div>
                  )}

                  {/* Add Session Form */}
                  <form onSubmit={handleSaveVaultSession} className="p-4 rounded-2xl bg-white/[0.02] border border-white/5 space-y-3">
                    <div className="text-xs font-bold text-white">Add / Update Wholesale Session</div>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                      <div>
                        <label className="block text-[10px] text-zinc-400 mb-1">Wholesale Domain</label>
                        <select
                          value={vaultDomain}
                          onChange={(e) => setVaultDomain(e.target.value)}
                          className="w-full px-3 py-2 rounded-xl bg-black/50 border border-white/10 text-xs text-white focus:outline-none focus:border-emerald-500"
                        >
                          <option value="costco.com">Costco (costco.com)</option>
                          <option value="samsclub.com">Sam&apos;s Club (samsclub.com)</option>
                          <option value="bjs.com">BJ&apos;s Wholesale (bjs.com)</option>
                        </select>
                      </div>

                      <div className="sm:col-span-2">
                        <label className="block text-[10px] text-zinc-400 mb-1">Session Cookie String or JSON</label>
                        <input
                          type="text"
                          required
                          placeholder="e.g. token=abc123xyz; session_id=456..."
                          value={vaultCookies}
                          onChange={(e) => setVaultCookies(e.target.value)}
                          className="w-full px-3 py-2 rounded-xl bg-black/50 border border-white/10 text-xs text-white placeholder-zinc-500 focus:outline-none focus:border-emerald-500 font-mono"
                        />
                      </div>
                    </div>

                    <div className="flex items-center justify-end pt-1">
                      <button
                        type="submit"
                        disabled={vaultLoading}
                        className="py-2 px-4 rounded-xl text-xs font-bold bg-emerald-500 hover:bg-emerald-400 text-black transition-all flex items-center gap-1.5 cursor-pointer shadow-lg"
                      >
                        <Lock className="w-3.5 h-3.5" />
                        <span>Secure in Vault</span>
                      </button>
                    </div>
                  </form>

                  {/* Vault Sessions List */}
                  <div className="space-y-3">
                    <div className="text-xs font-bold text-white">Stored Member Credentials</div>
                    {vaultSessions.length === 0 ? (
                      <div className="p-8 rounded-2xl bg-white/[0.02] border border-white/5 text-center text-xs text-zinc-500">
                        No wholesale credentials stored. Add your Costco or Sam&apos;s Club cookies above to scrape member-only pricing.
                      </div>
                    ) : (
                      <div className="space-y-2">
                        {vaultSessions.map((v) => (
                          <div
                            key={v.domain}
                            className="p-4 rounded-2xl bg-white/[0.02] border border-white/5 hover:border-white/10 transition-all flex items-center justify-between gap-3"
                          >
                            <div>
                              <div className="text-xs font-bold text-white">{v.domain}</div>
                              <div className="text-[10px] text-zinc-400 mt-0.5">
                                Last Updated: {new Date(v.updated_at).toLocaleString()} • Note: {v.note || "Active"}
                              </div>
                            </div>

                            <button
                              type="button"
                              onClick={() => handleDeleteVaultSession(v.domain)}
                              className="p-2 text-zinc-500 hover:text-rose-400 transition-colors cursor-pointer"
                              title="Delete vaulted credentials"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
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
                    PriceHound Gen 5 operates with zero-synthetic guardrails, 8-layer anti-bot scraper cascade, and live currency normalization.
                  </p>

                  <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 pt-2">
                    <div className="flex items-center gap-3">
                      <div className={`w-8 h-8 rounded-full ${themeConfig.accentBg} ${themeConfig.accentText} flex items-center justify-center`}>
                        <Server className="w-4 h-4" />
                      </div>
                      <div>
                        <div className="text-xs font-bold text-white">Client Preference Storage</div>
                        <div className="text-[10px] text-zinc-400">Stored locally in your browser profile</div>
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
