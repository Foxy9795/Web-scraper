"use client";

import React, { useState, useEffect } from "react";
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
  Volume2,
  VolumeX,
  LayoutGrid,
  Sun,
  Moon,
  Tv,
  Navigation,
  Compass,
  Bell,
  Cloud,
  FileSpreadsheet,
  Download,
  Send,
  RefreshCw,
  Clock,
  Play,
  Paintbrush,
  Pipette,
  Layers
} from "lucide-react";
import {
  useSettings,
  AnimationStyle,
  ThemeId,
  CardDensity,
  ImageStagingStyle,
  SoundStyle,
  NavigationLayout,
  THEME_CONFIGS,
  BACKGROUND_PRESETS,
  isColorLight
} from "@/context/SettingsContext";
import { useCurrency, SUPPORTED_CURRENCIES } from "@/context/CurrencyContext";
import { IOSPageTransition } from "@/components/IOSPageTransition";
import { API_BASE, getAuthHeaders } from "@/lib/api";

type SettingsSection = "themes" | "physics" | "layout" | "staging" | "audio" | "currency" | "integrations" | "diagnostics";

export default function SettingsPage() {
  const {
    animationStyle,
    setAnimationStyle,
    theme,
    setTheme,
    themeConfig,
    backgroundColor,
    setBackgroundColor,
    backgroundPreset,
    setBackgroundPreset,
    navLayout,
    setNavLayout,
    cardDensity,
    setCardDensity,
    imageStagingStyle,
    setImageStagingStyle,
    soundFeedback,
    setSoundFeedback,
    soundStyle,
    setSoundStyle,
    soundVolume,
    setSoundVolume,
    playClickSound,
  } = useSettings();

  const isLightMode = isColorLight(backgroundColor);
  const { currency, setCurrency } = useCurrency();
  const [activeSection, setActiveSection] = useState<SettingsSection>("themes");
  const [customHex, setCustomHex] = useState(backgroundColor || "#000000");
  const [testBounces, setTestBounces] = useState(0);
  const [selectedThemeCategory, setSelectedThemeCategory] = useState<"all" | "dark" | "light" | "oled">("all");
  const [cacheResetMessage, setCacheResetMessage] = useState(false);

  useEffect(() => {
    setCustomHex(backgroundColor);
  }, [backgroundColor]);

  // Cloud, Alerts & 6-Hour Scheduler State
  const [webhookUrl, setWebhookUrl] = useState("");
  const [minDropPct, setMinDropPct] = useState(5.0);
  const [desktopNotify, setDesktopNotify] = useState(true);
  const [alertStatusMessage, setAlertStatusMessage] = useState("");

  const [sheetsUrl, setSheetsUrl] = useState("");
  const [sheetsSyncing, setSheetsSyncing] = useState(false);
  const [driveFolderId, setDriveFolderId] = useState("");
  const [driveBackupRunning, setDriveBackupRunning] = useState(false);
  const [syncFeedback, setSyncFeedback] = useState("");

  const [scrapeIntervalHours, setScrapeIntervalHours] = useState(6.0);
  const [schedulerRunning, setSchedulerRunning] = useState(true);
  const [activeJobsCount, setActiveJobsCount] = useState(0);
  const [scrapeTriggerFeedback, setScrapeTriggerFeedback] = useState("");

  // Hydrate settings from backend on mount
  useEffect(() => {
    let isMounted = true;
    const fetchBackendSettings = async () => {
      try {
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
        const sheetsRes = await fetch(`${API_BASE}/integrations/sheets/status`);
        if (sheetsRes.ok) {
          const sheetsData = await sheetsRes.json();
          if (isMounted && sheetsData.spreadsheet_url) setSheetsUrl(sheetsData.spreadsheet_url);
        }

        // 3. Drive status
        const driveRes = await fetch(`${API_BASE}/integrations/drive/status`);
        if (driveRes.ok) {
          const driveData = await driveRes.json();
          if (isMounted && driveData.folder_id) setDriveFolderId(driveData.folder_id);
        }

        // 4. Scheduler status (6 Hours)
        const schedRes = await fetch(`${API_BASE}/integrations/scheduler/status`);
        if (schedRes.ok) {
          const schedData = await schedRes.json();
          if (isMounted) {
            setSchedulerRunning(schedData.running);
            setActiveJobsCount(schedData.active_jobs_count || 0);
            if (schedData.global_interval_hours) setScrapeIntervalHours(schedData.global_interval_hours);
          }
        }
      } catch (err) {
        console.warn("Backend settings hydration skipped (offline/standalone mode)", err);
      }
    };

    fetchBackendSettings();
    return () => {
      isMounted = false;
    };
  }, []);

  const settingsSidebarTabs: { id: SettingsSection; label: string; icon: any; badge?: string }[] = [
    { id: "themes", label: "Visual Themes", icon: Palette, badge: "10" },
    { id: "integrations", label: "Price Alerts & Webhooks", icon: Bell, badge: "LIVE" },
    { id: "physics", label: "Motion & Physics", icon: Activity },
    { id: "layout", label: "Navigation & Layout", icon: Compass },
    { id: "staging", label: "Image Staging", icon: Eye },
    { id: "audio", label: "Tactile Audio", icon: Volume2 },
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

  const stagingOptions: { id: ImageStagingStyle; title: string; subtitle: string }[] = [
    { id: "spotlight", title: "Ambient Spotlight Halo", subtitle: "Theme-tinted radial glow behind transparent cutouts" },
    { id: "pedestal", title: "Studio Gradient Pedestal", subtitle: "Smooth directional lighting gradient base" },
    { id: "minimal", title: "Clean Studio Shadow", subtitle: "Crisp drop shadow without background color tint" },
    { id: "none", title: "Pure Transparent", subtitle: "Raw cutout over transparent background" },
  ];

  const soundStyleOptions: { id: SoundStyle; title: string; subtitle: string; tag: string }[] = [
    {
      id: "pop",
      title: "Apple Fluid Pop (Default)",
      subtitle: "Warm, organic bubble pop synthesis with natural frequency drop",
      tag: "ORGANIC",
    },
    {
      id: "mechanical",
      title: "Mechanical Switch",
      subtitle: "Crisp, tactile mechanical keyclick pulse with sharp high-frequency transient",
      tag: "CLICKY",
    },
    {
      id: "cyber",
      title: "Cyber Synthwave",
      subtitle: "Harmonic futuristic dual-tone electronic chime",
      tag: "SYNTH",
    },
    {
      id: "tick",
      title: "Minimal Wooden Tick",
      subtitle: "Discrete, ultra-light wooden micro-tick for subtle feedback",
      tag: "SUBTLE",
    },
    {
      id: "bubble",
      title: "Resonant Water Bubble",
      subtitle: "Acoustic rising liquid bubble with pleasant resonant envelope",
      tag: "LIQUID",
    },
  ];

  const allThemes = Object.values(THEME_CONFIGS);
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
      <main
        style={{ zoom: 1.1 }}
        className="flex-1 max-w-[1536px] 2xl:max-w-[1720px] w-full mx-auto px-4 sm:px-8 lg:px-12 py-6 sm:py-10 selection:bg-emerald-500 selection:text-black transform-gpu"
      >
        
        {/* Page Title & Active Status */}
        <div className="mb-8 pb-6 border-b border-white/5 flex flex-col sm:flex-row items-start sm:items-end justify-between gap-4">
          <div>
            <div className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold apple-glass ${themeConfig.accentText} ${themeConfig.accentBorder} mb-3 shadow-sm`}>
              <Sliders className="w-3.5 h-3.5" />
              <span>Personalisation & Customisation Studio</span>
            </div>
            <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
              Settings & Themes
            </h1>
            <p className="text-xs sm:text-sm text-zinc-400 mt-1 max-w-2xl leading-relaxed">
              Configure 10 handcrafted visual themes, real-time price drop alerts, Discord/Slack webhooks, and Google Sheets/Drive cloud sync.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs text-zinc-400">Active Theme:</span>
            <span className={`text-xs font-bold font-mono px-3 py-1 rounded-full ${themeConfig.accentBg} ${themeConfig.accentText} ${themeConfig.accentBorder}`}>
              {themeConfig.name}
            </span>
          </div>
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
                    aria-selected={isCurrent}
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
                    aria-selected={isCurrent}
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
                                  ? `bg-zinc-100/90 ${themeConfig.accentBorder} shadow-lg ring-2 ${themeConfig.accentRing}`
                                  : `bg-white/[0.08] ${themeConfig.accentBorder} shadow-xl ring-2 ${themeConfig.accentRing}`)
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
                              {t.description}
                            </p>
                          </div>

                          <div className={`flex items-center gap-1.5 pt-2 border-t ${isLightMode ? "border-zinc-200" : "border-white/5"}`}>
                            <div
                              className="h-4 flex-1 rounded-md shadow-inner"
                              style={{ backgroundColor: t.primaryColor }}
                            />
                            <div
                              className="h-4 flex-1 rounded-md opacity-70"
                              style={{ backgroundColor: t.secondaryColor }}
                            />
                            <div
                              className="h-4 flex-1 rounded-md opacity-40"
                              style={{ backgroundColor: t.accentColor }}
                            />
                          </div>
                        </motion.div>
                      );
                    })}
                  </div>

                  {/* ───────────────────────────────────────────────────────────── */}
                  {/* Background Canvas & Custom Colors Section                      */}
                  {/* ───────────────────────────────────────────────────────────── */}
                  <div className={`pt-8 mt-8 border-t space-y-6 ${isLightMode ? "border-zinc-200" : "border-white/10"}`}>
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <Paintbrush className={`w-5 h-5 ${themeConfig.accentText}`} />
                          <h3 className={`text-base sm:text-lg font-bold tracking-tight ${isLightMode ? "text-zinc-900" : "text-white"}`}>
                            Background Canvas & Color Studio
                          </h3>
                        </div>
                        <p className={`text-xs mt-1 ${isLightMode ? "text-zinc-600" : "text-zinc-400"}`}>
                          Customize the foundational canvas background. Choose OLED pitch black, pure arctic white, architectural dark tones, or dial in any custom hex code.
                        </p>
                      </div>

                      <button
                        type="button"
                        onClick={() => {
                          playClickSound();
                          setBackgroundPreset("default");
                        }}
                        className={`apple-button self-start sm:self-auto px-3.5 py-1.5 rounded-full text-xs font-semibold border transition-all flex items-center gap-1.5 ${
                          isLightMode
                            ? "bg-zinc-100 hover:bg-zinc-200 text-zinc-700 border-zinc-300"
                            : "bg-white/5 hover:bg-white/10 text-zinc-300 border-white/10"
                        }`}
                      >
                        <RotateCcw className={`w-3.5 h-3.5 ${isLightMode ? "text-zinc-600" : "text-zinc-400"}`} />
                        <span>Reset Canvas</span>
                      </button>
                    </div>

                    {/* Presets Grid */}
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
                      {BACKGROUND_PRESETS.map((preset) => {
                        const isActive = (backgroundPreset === preset.id) || (backgroundColor.toLowerCase() === preset.color.toLowerCase());
                        return (
                          <motion.div
                            key={preset.id}
                            data-active={isActive ? "true" : "false"}
                            whileHover={animationStyle === "reduced" ? {} : { scale: 1.02 }}
                            whileTap={animationStyle === "reduced" ? {} : { scale: 0.98 }}
                            onClick={() => {
                              if (isActive) return;
                              playClickSound();
                              setBackgroundPreset(preset.id);
                            }}
                            className={`cursor-pointer rounded-2xl p-4 border transition-all flex items-center justify-between gap-3 ${
                              isActive
                                ? (isLightMode
                                    ? `bg-zinc-100/90 ${themeConfig.accentBorder} shadow-md ring-2 ${themeConfig.accentRing}`
                                    : `bg-white/[0.1] ${themeConfig.accentBorder} shadow-lg ring-2 ${themeConfig.accentRing}`)
                                : (isLightMode
                                    ? "bg-zinc-50/80 border-zinc-200/80 hover:bg-zinc-100 hover:border-zinc-300"
                                    : "bg-white/[0.02] border-white/5 hover:bg-white/[0.05] hover:border-white/15")
                            }`}
                          >
                            <div className="flex items-center gap-3">
                              {/* Swatch Circle */}
                              <div
                                className="w-9 h-9 rounded-full border-2 border-white/20 shadow-md flex-shrink-0 flex items-center justify-center"
                                style={{ backgroundColor: preset.color }}
                              >
                                {isActive && (
                                  <Check className={`w-4 h-4 ${preset.isLight ? "text-zinc-900" : "text-white"}`} />
                                )}
                              </div>

                              <div>
                                <div className={`text-xs font-bold flex items-center gap-2 ${isLightMode ? "text-zinc-900" : "text-white"}`}>
                                  <span>{preset.name}</span>
                                  <span className={`text-[10px] font-mono uppercase opacity-80 ${isLightMode ? "text-zinc-500 font-semibold" : "text-zinc-400"}`}>{preset.color}</span>
                                </div>
                                <div className={`text-[10px] leading-tight mt-0.5 ${isLightMode ? "text-zinc-500" : "text-zinc-400"}`}>
                                  {preset.tagline}
                                </div>
                              </div>
                            </div>

                            {isActive && (
                              <span className={`text-[10px] font-mono font-bold px-2 py-0.5 rounded-full ${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder}`}>
                                Active
                              </span>
                            )}
                          </motion.div>
                        );
                      })}
                    </div>

                    {/* Custom Hex Color Picker Studio */}
                    <div className="apple-glass rounded-2xl p-5 border shadow-lg">
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                        <div className="flex items-center gap-3">
                          <div className={`w-10 h-10 rounded-2xl border flex items-center justify-center flex-shrink-0 ${
                            isLightMode ? "bg-zinc-100 border-zinc-200" : "bg-white/5 border-white/10"
                          }`}>
                            <Pipette className={`w-5 h-5 ${themeConfig.accentText}`} />
                          </div>
                          <div>
                            <div className={`text-sm font-bold ${isLightMode ? "text-zinc-900" : "text-white"}`}>Custom Hex Color Palette</div>
                            <div className={`text-xs ${isLightMode ? "text-zinc-500" : "text-zinc-400"}`}>Choose any custom RGB / Hex canvas background color with live rendering</div>
                          </div>
                        </div>

                        <div className="flex items-center gap-2.5">
                          {/* Native Color Picker Swatch */}
                          <label
                            title="Open native color picker"
                            className="relative cursor-pointer w-10 h-10 rounded-xl border-2 border-white/20 shadow-inner flex items-center justify-center overflow-hidden flex-shrink-0 hover:scale-105 transition-transform"
                            style={{ backgroundColor: customHex }}
                          >
                            <input
                              type="color"
                              value={customHex.startsWith("#") && customHex.length === 7 ? customHex : "#000000"}
                              onChange={(e) => {
                                setCustomHex(e.target.value);
                                setBackgroundColor(e.target.value);
                              }}
                              className="absolute inset-0 opacity-0 cursor-pointer w-full h-full"
                            />
                          </label>

                          {/* Hex Input */}
                          <div className={`flex items-center rounded-xl border px-3 py-2 transition-all ${
                            isLightMode ? "bg-zinc-100 border-zinc-300 focus-within:border-blue-500" : "bg-black/40 border-white/15 focus-within:border-emerald-500"
                          }`}>
                            <span className="text-xs font-mono text-zinc-500 mr-1">HEX</span>
                            <input
                              type="text"
                              value={customHex}
                              maxLength={9}
                              placeholder="#07090E"
                              onChange={(e) => setCustomHex(e.target.value)}
                              className={`bg-transparent text-xs font-mono font-bold focus:outline-none w-20 uppercase ${
                                isLightMode ? "text-zinc-900" : "text-white"
                              }`}
                            />
                          </div>

                          {/* Apply Custom Button */}
                          <button
                            type="button"
                            onClick={() => {
                              playClickSound();
                              if (customHex.startsWith("#")) {
                                setBackgroundColor(customHex);
                              } else {
                                setBackgroundColor("#" + customHex);
                              }
                            }}
                            className={`apple-button px-4 py-2 rounded-xl text-xs font-bold ${themeConfig.buttonPrimary} shadow-md transition-all`}
                          >
                            Apply Color
                          </button>
                        </div>
                      </div>
                    </div>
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
                              const res = await fetch(`${API_BASE}/integrations/sheets/sync`, { method: "POST" });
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
                              const res = await fetch(`${API_BASE}/integrations/drive/backup`, { method: "POST" });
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
                        href={`${API_BASE}/export/products/csv`}
                        download="pricehound_catalog.csv"
                        onClick={() => playClickSound()}
                        className="apple-button px-4 py-2 rounded-full text-xs font-bold bg-white/10 hover:bg-white/20 text-white border border-white/10 transition-all inline-flex items-center gap-1.5"
                      >
                        <Download className="w-3.5 h-3.5" />
                        <span>Export Catalog (CSV)</span>
                      </a>
                      <a
                        href={`${API_BASE}/export/backup/json`}
                        download="pricehound_backup.json"
                        onClick={() => playClickSound()}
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
                  className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-4"
                >
                  <div className="flex items-center gap-2">
                    <Eye className={`w-5 h-5 ${themeConfig.accentText}`} />
                    <h2 className="text-base font-bold text-white tracking-tight">
                      Scraped Product Image Staging
                    </h2>
                  </div>
                  <p className="text-xs text-zinc-400 leading-relaxed">
                    Customize lighting, halos, and pedestal gradient backdrops behind transparent product cutouts.
                  </p>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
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
                          className={`text-left p-4 rounded-2xl border transition-all flex items-center justify-between ${
                            isSelected
                              ? `${themeConfig.accentBg} ${themeConfig.accentBorder} shadow-sm`
                              : "bg-white/[0.02] border-white/5 text-zinc-300 hover:bg-white/[0.05]"
                          }`}
                        >
                          <div>
                            <div className={`text-xs font-bold ${isSelected ? "text-white" : "text-zinc-200"}`}>
                              {s.title}
                            </div>
                            <div className="text-[10px] text-zinc-400 mt-0.5">
                              {s.subtitle}
                            </div>
                          </div>
                          {isSelected && (
                            <Check className={`w-4 h-4 ${themeConfig.accentText} stroke-[3]`} />
                          )}
                        </button>
                      );
                    })}
                  </div>
                </motion.div>
              )}

              {/* 6. AUDIO & SOUND FEEDBACK */}
              {activeSection === "audio" && (
                <motion.div
                  key="audio-panel"
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.15 }}
                  className="apple-glass-card rounded-3xl p-6 sm:p-8 space-y-6"
                >
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-white/5">
                    <div>
                      <div className="flex items-center gap-2">
                        {soundFeedback ? (
                          <Volume2 className={`w-5 h-5 ${themeConfig.accentText}`} />
                        ) : (
                          <VolumeX className="w-5 h-5 text-zinc-400" />
                        )}
                        <h2 className="text-lg font-bold text-white tracking-tight">
                          Tactile Sound Synthesis Engine
                        </h2>
                      </div>
                      <p className="text-xs text-zinc-400 mt-1">
                        Synthesized zero-latency Web Audio micro-feedback on buttons, tabs, and interactive controls.
                      </p>
                    </div>

                    {/* Master Turn On / Turn Off Toggle */}
                    <div className="flex items-center gap-3">
                      <span className="text-xs text-zinc-400 font-medium">
                        {soundFeedback ? "Sound: ON" : "Sound: OFF"}
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          const next = !soundFeedback;
                          setSoundFeedback(next);
                          if (next) playClickSound();
                        }}
                        className={`relative inline-flex h-8 w-14 items-center rounded-full transition-all focus:outline-none p-1 ${
                          soundFeedback
                            ? themeConfig.buttonPrimary
                            : "bg-zinc-800/60 hover:bg-zinc-800"
                        }`}
                      >
                        <span
                          className={`inline-block h-6 w-6 transform rounded-full bg-white transition-transform shadow-md ${
                            soundFeedback ? "translate-x-6" : "translate-x-0"
                          }`}
                        />
                      </button>
                    </div>
                  </div>

                  {/* Volume Control */}
                  <div className="bg-black/30 p-4 rounded-2xl border border-white/5 space-y-2">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold text-white flex items-center gap-1.5">
                        <Volume2 className="w-4 h-4 text-zinc-400" />
                        <span>Audio Volume</span>
                      </span>
                      <span className="font-mono text-zinc-400 font-bold">
                        {Math.round(soundVolume * 100)}%
                      </span>
                    </div>
                    <input
                      type="range"
                      min="0.05"
                      max="1.0"
                      step="0.05"
                      value={soundVolume}
                      onChange={(e) => {
                        const v = parseFloat(e.target.value);
                        setSoundVolume(v);
                        playClickSound();
                      }}
                      className="w-full h-1.5 bg-white/10 rounded-lg appearance-none cursor-pointer accent-emerald-400"
                    />
                  </div>

                  {/* Sound Flavor Options */}
                  <div className="space-y-3">
                    <div className="text-xs font-bold uppercase tracking-wider text-zinc-400">
                      Sound Profiles ({soundStyleOptions.length} Flavors)
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {soundStyleOptions.map((opt) => {
                        const isSelected = soundStyle === opt.id;
                        return (
                          <motion.div
                            key={opt.id}
                            data-active={isSelected ? "true" : "false"}
                            whileHover={animationStyle === "reduced" ? {} : { scale: 1.02 }}
                            whileTap={animationStyle === "reduced" ? {} : { scale: 0.98 }}
                            onClick={() => {
                              if (isSelected) return;
                              setSoundStyle(opt.id);
                            }}
                            className={`cursor-pointer rounded-2xl p-4 border transition-all flex flex-col justify-between ${
                              isSelected
                                ? `bg-white/[0.08] ${themeConfig.accentBorder} shadow-lg ring-1 ${themeConfig.accentRing}`
                                : "bg-white/[0.02] border-white/5 hover:bg-white/[0.05] hover:border-white/15"
                            }`}
                          >
                            <div className="flex items-start justify-between gap-2 mb-2">
                              <div>
                                <div className="text-xs font-bold text-white tracking-tight flex items-center gap-2">
                                  <span>{opt.title}</span>
                                </div>
                                <div className="text-[11px] text-zinc-400 mt-1 leading-relaxed">
                                  {opt.subtitle}
                                </div>
                              </div>
                              <span className={`text-[9px] font-mono font-bold px-2 py-0.5 rounded-full ${isSelected ? `${themeConfig.accentBg} ${themeConfig.accentText} border ${themeConfig.accentBorder}` : "bg-white/5 text-zinc-400"}`}>
                                {opt.tag}
                              </span>
                            </div>

                            <div className="flex items-center justify-between pt-3 border-t border-white/5 mt-2">
                              <span className="text-[10px] text-zinc-500 font-mono">
                                {isSelected ? "Active Sound Profile" : "Click to select"}
                              </span>
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setSoundStyle(opt.id);
                                }}
                                className="apple-button px-3 py-1 rounded-full text-[10px] font-bold bg-white/10 hover:bg-white/20 text-zinc-200 transition-all flex items-center gap-1"
                              >
                                <Play className="w-2.5 h-2.5 fill-current" />
                                <span>Preview</span>
                              </button>
                            </div>
                          </motion.div>
                        );
                      })}
                    </div>
                  </div>
                </motion.div>
              )}

              {/* 7. CURRENCY & FX SECTION */}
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
