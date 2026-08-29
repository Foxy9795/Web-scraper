"use client";

import React, { createContext, useContext, useState, useEffect, useRef } from "react";

export type AnimationStyle = "playful" | "silky" | "reduced";
export type CardDensity = "comfortable" | "compact";
export type ImageStagingStyle = "spotlight" | "pedestal" | "minimal" | "none";
export type SoundStyle = "pop" | "mechanical" | "cyber" | "tick" | "bubble";

export type ThemeId =
  | "midnight-dark"
  | "pure-light"
  | "slate-gray"
  | "emerald-green"
  | "sapphire-blue"
  | "cyber-purple"
  | "sunset-amber"
  | "rose-crimson"
  | "nordic-frost"
  | "oled-stealth";

export interface ThemeConfig {
  id: ThemeId;
  name: string;
  category: "dark" | "light" | "oled";
  tagline: string;
  description?: string;
  swatchGradient: string;
  primaryColor: string;
  secondaryColor?: string;
  accentColor?: string;
  primaryGradient: string;
  defaultBackgroundColor: string;
  accentText: string;
  accentBg: string;
  accentBorder: string;
  accentRing?: string;
  buttonPrimary: string;
  glowColor: string;
  cardBorderHover: string;
  pillActiveBg: string;
  imageBackdropGradient: string;
  imageGlowColor: string;
  imageBorderAccent: string;
  imageTagBadge: string;
  defaultAnimationStyle: AnimationStyle;
  springConfig: { stiffness: number; damping: number; mass: number };
}

export const THEME_CONFIGS: Record<ThemeId, ThemeConfig> = {
  "midnight-dark": {
    id: "midnight-dark",
    name: "Midnight Dark",
    category: "dark",
    tagline: "Obsidian dark glass with radiant mint and emerald highlights",
    swatchGradient: "from-emerald-400 via-teal-500 to-black",
    primaryColor: "#10b981",
    primaryGradient: "from-emerald-400 to-teal-200",
    defaultBackgroundColor: "#000000",
    accentText: "text-emerald-400",
    accentBg: "bg-emerald-500/15",
    accentBorder: "border-emerald-500/30",
    buttonPrimary: "bg-emerald-500 hover:bg-emerald-400 text-black shadow-emerald-500/25",
    glowColor: "rgba(16, 185, 129, 0.16)",
    cardBorderHover: "hover:border-emerald-500/40",
    pillActiveBg: "bg-emerald-500 text-black",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(16, 185, 129, 0.18) 0%, rgba(6, 78, 59, 0.08) 45%, rgba(0, 0, 0, 0.98) 100%)",
    imageGlowColor: "rgba(16, 185, 129, 0.28)",
    imageBorderAccent: "border-emerald-500/20 group-hover:border-emerald-500/40",
    imageTagBadge: "bg-emerald-500/20 text-emerald-300 border-emerald-500/30",
    defaultAnimationStyle: "playful",
    springConfig: { stiffness: 400, damping: 22, mass: 0.65 },
  },
  "pure-light": {
    id: "pure-light",
    name: "Pure Apple Light",
    category: "light",
    tagline: "Snow white studio aesthetic with crisp sapphire blue accents",
    swatchGradient: "from-blue-500 via-sky-400 to-zinc-100",
    primaryColor: "#2563eb",
    primaryGradient: "from-blue-600 to-sky-500",
    defaultBackgroundColor: "#ffffff",
    accentText: "text-blue-600 dark:text-blue-400",
    accentBg: "bg-blue-500/15",
    accentBorder: "border-blue-500/30",
    buttonPrimary: "bg-blue-600 hover:bg-blue-500 text-white shadow-blue-500/25",
    glowColor: "rgba(37, 99, 235, 0.12)",
    cardBorderHover: "hover:border-blue-500/40",
    pillActiveBg: "bg-blue-600 text-white",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(37, 99, 235, 0.08) 0%, rgba(241, 245, 249, 0.9) 60%, rgba(255, 255, 255, 1) 100%)",
    imageGlowColor: "rgba(37, 99, 235, 0.2)",
    imageBorderAccent: "border-blue-500/20 group-hover:border-blue-500/40",
    imageTagBadge: "bg-blue-500/15 text-blue-700 dark:text-blue-300 border-blue-500/30",
    defaultAnimationStyle: "silky",
    springConfig: { stiffness: 350, damping: 26, mass: 0.55 },
  },
  "slate-gray": {
    id: "slate-gray",
    name: "Titanium Slate",
    category: "dark",
    tagline: "Space gray industrial glass with refined silver specular sheen",
    swatchGradient: "from-zinc-400 via-zinc-500 to-zinc-900",
    primaryColor: "#94a3b8",
    primaryGradient: "from-zinc-300 to-zinc-400",
    defaultBackgroundColor: "#000000",
    accentText: "text-zinc-300",
    accentBg: "bg-zinc-500/15",
    accentBorder: "border-zinc-500/30",
    buttonPrimary: "bg-slate-200 hover:bg-white text-black shadow-zinc-500/20",
    glowColor: "rgba(148, 163, 184, 0.14)",
    cardBorderHover: "hover:border-zinc-400/40",
    pillActiveBg: "bg-slate-200 text-black",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(148, 163, 184, 0.18) 0%, rgba(30, 41, 59, 0.1) 50%, rgba(15, 19, 25, 0.98) 100%)",
    imageGlowColor: "rgba(148, 163, 184, 0.24)",
    imageBorderAccent: "border-zinc-500/20 group-hover:border-zinc-400/40",
    imageTagBadge: "bg-zinc-500/20 text-zinc-200 border-zinc-500/30",
    defaultAnimationStyle: "silky",
    springConfig: { stiffness: 360, damping: 26, mass: 0.6 },
  },
  "emerald-green": {
    id: "emerald-green",
    name: "Emerald Forest",
    category: "dark",
    tagline: "Vivid botanical neon green with organic glass luster",
    swatchGradient: "from-emerald-400 via-green-500 to-emerald-950",
    primaryColor: "#10b981",
    primaryGradient: "from-emerald-400 to-teal-300",
    defaultBackgroundColor: "#05130e",
    accentText: "text-emerald-400",
    accentBg: "bg-emerald-500/20",
    accentBorder: "border-emerald-500/40",
    buttonPrimary: "bg-emerald-500 hover:bg-emerald-400 text-black shadow-emerald-500/30",
    glowColor: "rgba(16, 185, 129, 0.22)",
    cardBorderHover: "hover:border-emerald-500/50",
    pillActiveBg: "bg-emerald-500 text-black",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(16, 185, 129, 0.28) 0%, rgba(4, 120, 87, 0.12) 50%, rgba(4, 17, 11, 0.98) 100%)",
    imageGlowColor: "rgba(16, 185, 129, 0.35)",
    imageBorderAccent: "border-emerald-500/30 group-hover:border-emerald-400/60",
    imageTagBadge: "bg-emerald-500/25 text-emerald-200 border-emerald-500/40",
    defaultAnimationStyle: "playful",
    springConfig: { stiffness: 420, damping: 20, mass: 0.6 },
  },
  "sapphire-blue": {
    id: "sapphire-blue",
    name: "Sapphire Ocean",
    category: "dark",
    tagline: "Deep oceanic blue glass with radiant sky-blue specular edges",
    swatchGradient: "from-sky-400 via-blue-500 to-indigo-950",
    primaryColor: "#38bdf8",
    primaryGradient: "from-sky-400 to-blue-400",
    defaultBackgroundColor: "#030c1e",
    accentText: "text-sky-400",
    accentBg: "bg-sky-500/15",
    accentBorder: "border-sky-500/30",
    buttonPrimary: "bg-gradient-to-r from-sky-400 to-blue-500 hover:from-sky-300 hover:to-blue-400 text-black shadow-sky-500/25",
    glowColor: "rgba(56, 189, 248, 0.18)",
    cardBorderHover: "hover:border-sky-500/40",
    pillActiveBg: "bg-sky-400 text-black",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(56, 189, 248, 0.25) 0%, rgba(30, 64, 175, 0.12) 50%, rgba(7, 13, 24, 0.98) 100%)",
    imageGlowColor: "rgba(56, 189, 248, 0.3)",
    imageBorderAccent: "border-sky-500/25 group-hover:border-sky-400/50",
    imageTagBadge: "bg-sky-500/20 text-sky-200 border-sky-500/35",
    defaultAnimationStyle: "silky",
    springConfig: { stiffness: 350, damping: 26, mass: 0.55 },
  },
  "cyber-purple": {
    id: "cyber-purple",
    name: "Cyber Synthwave",
    category: "dark",
    tagline: "High-voltage neon violet and electric magenta synthwave pulse",
    swatchGradient: "from-fuchsia-400 via-purple-500 to-pink-600",
    primaryColor: "#c084fc",
    primaryGradient: "from-fuchsia-400 via-purple-400 to-cyan-300",
    defaultBackgroundColor: "#12091c",
    accentText: "text-purple-400",
    accentBg: "bg-purple-500/15",
    accentBorder: "border-purple-500/30",
    buttonPrimary: "bg-gradient-to-r from-fuchsia-500 to-purple-600 hover:from-fuchsia-400 hover:to-purple-500 text-white shadow-purple-500/30",
    glowColor: "rgba(192, 132, 252, 0.2)",
    cardBorderHover: "hover:border-purple-500/40",
    pillActiveBg: "bg-purple-500 text-white",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(192, 132, 252, 0.28) 0%, rgba(112, 26, 117, 0.14) 50%, rgba(13, 8, 20, 0.98) 100%)",
    imageGlowColor: "rgba(192, 132, 252, 0.38)",
    imageBorderAccent: "border-purple-500/25 group-hover:border-purple-400/50",
    imageTagBadge: "bg-purple-500/20 text-purple-200 border-purple-500/40",
    defaultAnimationStyle: "playful",
    springConfig: { stiffness: 480, damping: 18, mass: 0.55 },
  },
  "sunset-amber": {
    id: "sunset-amber",
    name: "Sunset Amber",
    category: "dark",
    tagline: "Warm dark bronze luxury with radiant gold and solar amber glow",
    swatchGradient: "from-amber-400 via-orange-500 to-amber-950",
    primaryColor: "#fbbf24",
    primaryGradient: "from-amber-400 to-orange-300",
    defaultBackgroundColor: "#140d04",
    accentText: "text-amber-400",
    accentBg: "bg-amber-500/15",
    accentBorder: "border-amber-500/30",
    buttonPrimary: "bg-gradient-to-r from-amber-400 to-orange-400 hover:from-amber-300 hover:to-orange-300 text-black shadow-amber-500/25",
    glowColor: "rgba(251, 191, 36, 0.18)",
    cardBorderHover: "hover:border-amber-500/40",
    pillActiveBg: "bg-amber-400 text-black",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(251, 191, 36, 0.25) 0%, rgba(180, 83, 9, 0.12) 50%, rgba(18, 10, 4, 0.98) 100%)",
    imageGlowColor: "rgba(251, 191, 36, 0.32)",
    imageBorderAccent: "border-amber-500/25 group-hover:border-amber-400/50",
    imageTagBadge: "bg-amber-500/20 text-amber-200 border-amber-500/35",
    defaultAnimationStyle: "playful",
    springConfig: { stiffness: 370, damping: 24, mass: 0.6 },
  },
  "rose-crimson": {
    id: "rose-crimson",
    name: "Rose Crimson",
    category: "dark",
    tagline: "Passionate cherry blossom dark velvet with vivid ruby glow",
    swatchGradient: "from-rose-400 via-pink-500 to-red-950",
    primaryColor: "#f43f5e",
    primaryGradient: "from-rose-400 to-pink-300",
    defaultBackgroundColor: "#17060a",
    accentText: "text-rose-400",
    accentBg: "bg-rose-500/15",
    accentBorder: "border-rose-500/30",
    buttonPrimary: "bg-gradient-to-r from-rose-500 to-pink-500 hover:from-rose-400 hover:to-pink-400 text-white shadow-rose-500/25",
    glowColor: "rgba(244, 63, 94, 0.18)",
    cardBorderHover: "hover:border-rose-500/40",
    pillActiveBg: "bg-rose-500 text-white",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(244, 63, 94, 0.26) 0%, rgba(159, 18, 57, 0.12) 50%, rgba(20, 6, 8, 0.98) 100%)",
    imageGlowColor: "rgba(244, 63, 94, 0.34)",
    imageBorderAccent: "border-rose-500/25 group-hover:border-rose-400/50",
    imageTagBadge: "bg-rose-500/20 text-rose-200 border-rose-500/35",
    defaultAnimationStyle: "playful",
    springConfig: { stiffness: 410, damping: 22, mass: 0.6 },
  },
  "nordic-frost": {
    id: "nordic-frost",
    name: "Nordic Polar",
    category: "light",
    tagline: "Crisp polar glacier minimalism with arctic cyan and ice glass",
    swatchGradient: "from-cyan-400 via-sky-300 to-slate-200",
    primaryColor: "#0284c7",
    primaryGradient: "from-cyan-500 to-blue-500",
    defaultBackgroundColor: "#ffffff",
    accentText: "text-cyan-600 dark:text-cyan-400",
    accentBg: "bg-cyan-500/15",
    accentBorder: "border-cyan-500/30",
    buttonPrimary: "bg-gradient-to-r from-cyan-600 to-blue-600 hover:from-cyan-500 hover:to-blue-500 text-white shadow-cyan-500/25",
    glowColor: "rgba(2, 132, 199, 0.12)",
    cardBorderHover: "hover:border-cyan-500/40",
    pillActiveBg: "bg-cyan-600 text-white",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(2, 132, 199, 0.1) 0%, rgba(224, 242, 254, 0.8) 55%, rgba(240, 244, 248, 1) 100%)",
    imageGlowColor: "rgba(2, 132, 199, 0.2)",
    imageBorderAccent: "border-cyan-500/20 group-hover:border-cyan-500/40",
    imageTagBadge: "bg-cyan-500/15 text-cyan-800 dark:text-cyan-200 border-cyan-500/30",
    defaultAnimationStyle: "silky",
    springConfig: { stiffness: 330, damping: 27, mass: 0.52 },
  },
  "oled-stealth": {
    id: "oled-stealth",
    name: "Titanium OLED",
    category: "oled",
    tagline: "True absolute black OLED canvas with pure titanium white precision",
    swatchGradient: "from-white via-zinc-400 to-black",
    primaryColor: "#f8fafc",
    primaryGradient: "from-white via-slate-200 to-zinc-400",
    defaultBackgroundColor: "#000000",
    accentText: "text-zinc-100",
    accentBg: "bg-white/10",
    accentBorder: "border-white/20",
    buttonPrimary: "bg-white hover:bg-zinc-100 text-black shadow-white/20",
    glowColor: "rgba(255, 255, 255, 0.12)",
    cardBorderHover: "hover:border-white/40",
    pillActiveBg: "bg-white text-black",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(255, 255, 255, 0.14) 0%, rgba(40, 40, 40, 0.08) 50%, rgba(0, 0, 0, 1) 100%)",
    imageGlowColor: "rgba(255, 255, 255, 0.2)",
    imageBorderAccent: "border-white/15 group-hover:border-white/35",
    imageTagBadge: "bg-white/15 text-zinc-100 border-white/25",
    defaultAnimationStyle: "silky",
    springConfig: { stiffness: 450, damping: 30, mass: 0.5 },
  },
};

export interface BackgroundPreset {
  id: string;
  name: string;
  color: string;
  tagline: string;
  isLight?: boolean;
}

export const BACKGROUND_PRESETS: BackgroundPreset[] = [
  {
    id: "pitch-black",
    name: "OLED Pitch Black",
    color: "#000000",
    tagline: "True infinite deep black for OLED & HDR displays",
  },
  {
    id: "default",
    name: "Obsidian Noir",
    color: "#050505",
    tagline: "Ultra-deep stealth obsidian dark canvas",
  },
  {
    id: "pure-white",
    name: "Pure Arctic White",
    color: "#ffffff",
    tagline: "Clean, high-clarity minimalist white canvas",
    isLight: true,
  },
  {
    id: "dark-slate",
    name: "Industrial Titanium",
    color: "#09090b",
    tagline: "Refined zinc titanium metal aesthetic",
  },
  {
    id: "warm-espresso",
    name: "Warm Espresso",
    color: "#120f0d",
    tagline: "Subtle warm roasted espresso & bronze undertone",
  },
];

export function isColorLight(hex: string): boolean {
  if (!hex || !hex.startsWith("#")) return false;
  const clean = hex.replace("#", "");
  if (clean.length !== 6 && clean.length !== 3) return false;
  const fullHex = clean.length === 3
    ? clean.split("").map((c) => c + c).join("")
    : clean;
  const r = parseInt(fullHex.substring(0, 2), 16);
  const g = parseInt(fullHex.substring(2, 4), 16);
  const b = parseInt(fullHex.substring(4, 6), 16);
  const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return luminance > 0.55;
}

export type NavigationLayout = "top" | "sidebar";

interface SettingsContextType {
  // Theme Engine
  theme: ThemeId;
  setTheme: (theme: ThemeId) => void;
  themeConfig: ThemeConfig;
  // Background Customization
  backgroundColor: string;
  setBackgroundColor: (color: string) => void;
  backgroundPreset: string;
  setBackgroundPreset: (presetId: string, customColor?: string) => void;
  // Motion Physics
  animationStyle: AnimationStyle;
  setAnimationStyle: (style: AnimationStyle) => void;
  // Navigation Layout Preference
  navLayout: NavigationLayout;
  setNavLayout: (layout: NavigationLayout) => void;
  // Sidebar State
  isSidebarExpanded: boolean;
  setIsSidebarExpanded: (expanded: boolean) => void;
  toggleSidebar: () => void;
  isMobileSidebarOpen: boolean;
  setIsMobileSidebarOpen: (open: boolean) => void;
  // Additional Customizations
  cardDensity: CardDensity;
  setCardDensity: (density: CardDensity) => void;
  imageStagingStyle: ImageStagingStyle;
  setImageStagingStyle: (style: ImageStagingStyle) => void;
  // Tactile Sound Engine
  soundFeedback: boolean;
  setSoundFeedback: (enabled: boolean) => void;
  soundStyle: SoundStyle;
  setSoundStyle: (style: SoundStyle) => void;
  soundVolume: number;
  setSoundVolume: (volume: number) => void;
  playClickSound: (overrideStyle?: SoundStyle) => void;
}

const SettingsContext = createContext<SettingsContextType>({
  theme: "midnight-dark",
  setTheme: () => {},
  themeConfig: THEME_CONFIGS["midnight-dark"],
  backgroundColor: "#07090e",
  setBackgroundColor: () => {},
  backgroundPreset: "default",
  setBackgroundPreset: () => {},
  animationStyle: "playful",
  setAnimationStyle: () => {},
  navLayout: "top",
  setNavLayout: () => {},
  isSidebarExpanded: true,
  setIsSidebarExpanded: () => {},
  toggleSidebar: () => {},
  isMobileSidebarOpen: false,
  setIsMobileSidebarOpen: () => {},
  cardDensity: "comfortable",
  setCardDensity: () => {},
  imageStagingStyle: "spotlight",
  setImageStagingStyle: () => {},
  soundFeedback: false,
  setSoundFeedback: () => {},
  soundStyle: "pop",
  setSoundStyle: () => {},
  soundVolume: 0.5,
  setSoundVolume: () => {},
  playClickSound: () => {},
});

export const SettingsProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setThemeState] = useState<ThemeId>("midnight-dark");
  const [backgroundColor, setBackgroundColorState] = useState<string>("#000000");
  const [backgroundPreset, setBackgroundPresetState] = useState<string>("pitch-black");
  const [animationStyle, setAnimationStyleState] = useState<AnimationStyle>("playful");
  const [navLayout, setNavLayoutState] = useState<NavigationLayout>("top");
  const [isSidebarExpanded, setIsSidebarExpandedState] = useState<boolean>(true);
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState<boolean>(false);
  const [cardDensity, setCardDensityState] = useState<CardDensity>("comfortable");
  const [imageStagingStyle, setImageStagingStyleState] = useState<ImageStagingStyle>("spotlight");
  const [soundFeedback, setSoundFeedbackState] = useState<boolean>(false);
  const [soundStyle, setSoundStyleState] = useState<SoundStyle>("pop");
  const [soundVolume, setSoundVolumeState] = useState<number>(0.5);

  const soundFeedbackRef = useRef(soundFeedback);
  const soundStyleRef = useRef(soundStyle);
  const soundVolumeRef = useRef(soundVolume);

  useEffect(() => {
    soundFeedbackRef.current = soundFeedback;
    soundStyleRef.current = soundStyle;
    soundVolumeRef.current = soundVolume;
  }, [soundFeedback, soundStyle, soundVolume]);

  const applyBackgroundToDom = (color: string) => {
    if (typeof document === "undefined") return;
    try {
      document.documentElement.style.setProperty("--background", color);
      document.documentElement.style.backgroundColor = color;
      document.body.style.backgroundColor = color;
      const isLight = isColorLight(color);
      if (isLight) {
        document.documentElement.style.setProperty("--foreground", "#090d16");
        document.documentElement.style.setProperty("--surface", "#ffffff");
        document.documentElement.style.setProperty("--surface-elevated", "#f8fafc");
        document.documentElement.style.setProperty("--muted", "#64748b");
        document.documentElement.style.setProperty("--border", "rgba(0,0,0,0.08)");
        document.documentElement.setAttribute("data-theme-mode", "light");
        document.documentElement.classList.remove("dark");
        document.documentElement.classList.add("light");
      } else {
        document.documentElement.style.setProperty("--foreground", "#f8fafc");
        document.documentElement.style.setProperty("--surface", "#0e121a");
        document.documentElement.style.setProperty("--surface-elevated", "#151a24");
        document.documentElement.style.setProperty("--muted", "#94a3b8");
        document.documentElement.style.setProperty("--border", "rgba(255,255,255,0.08)");
        document.documentElement.setAttribute("data-theme-mode", "dark");
        document.documentElement.classList.remove("light");
        document.documentElement.classList.add("dark");
      }
    } catch (e) {
      console.warn("Could not apply background to DOM", e);
    }
  };

  useEffect(() => {
    try {
      const savedTheme = localStorage.getItem("pricehound_theme") as ThemeId;
      const activeThemeId = savedTheme && THEME_CONFIGS[savedTheme] ? savedTheme : "midnight-dark";
      setThemeState(activeThemeId);
      document.documentElement.setAttribute("data-theme", activeThemeId);

      const savedBg = localStorage.getItem("pricehound_bg_color");
      const savedPreset = localStorage.getItem("pricehound_bg_preset");
      const themeDefaultBg = THEME_CONFIGS[activeThemeId].defaultBackgroundColor || "#07090e";
      const effectiveBg = savedBg || themeDefaultBg;

      setBackgroundColorState(effectiveBg);
      if (savedPreset) {
        setBackgroundPresetState(savedPreset);
      } else {
        const matched = BACKGROUND_PRESETS.find((p) => p.color.toLowerCase() === effectiveBg.toLowerCase());
        setBackgroundPresetState(matched ? matched.id : "default");
      }
      applyBackgroundToDom(effectiveBg);

      const savedAnim = localStorage.getItem("pricehound_anim_style") as AnimationStyle;
      if (savedAnim && ["playful", "silky", "reduced"].includes(savedAnim)) {
        setAnimationStyleState(savedAnim);
      }

      const savedLayout = localStorage.getItem("pricehound_nav_layout") as NavigationLayout;
      if (savedLayout && ["top", "sidebar"].includes(savedLayout)) {
        setNavLayoutState(savedLayout);
      }

      const savedSidebar = localStorage.getItem("pricehound_sidebar_expanded");
      if (savedSidebar !== null) {
        setIsSidebarExpandedState(savedSidebar === "true");
      }

      const savedDensity = localStorage.getItem("pricehound_card_density") as CardDensity;
      if (savedDensity && ["comfortable", "compact"].includes(savedDensity)) {
        setCardDensityState(savedDensity);
      }

      const savedStaging = localStorage.getItem("pricehound_image_staging") as ImageStagingStyle;
      if (savedStaging && ["spotlight", "pedestal", "minimal", "none"].includes(savedStaging)) {
        setImageStagingStyleState(savedStaging);
      }

      const savedSound = localStorage.getItem("pricehound_sound_feedback");
      if (savedSound !== null) {
        setSoundFeedbackState(savedSound === "true");
      }

      const savedStyle = localStorage.getItem("pricehound_sound_style") as SoundStyle;
      if (savedStyle && ["pop", "mechanical", "cyber", "tick", "bubble"].includes(savedStyle)) {
        setSoundStyleState(savedStyle);
      }

      const savedVol = localStorage.getItem("pricehound_sound_volume");
      if (savedVol !== null) {
        const v = parseFloat(savedVol);
        if (!isNaN(v) && v >= 0 && v <= 1) setSoundVolumeState(v);
      }
    } catch (e) {
      console.warn("Could not load settings from localStorage", e);
    }
  }, []);

  const setBackgroundColor = (color: string) => {
    if (!color || color === backgroundColor) return;
    setBackgroundColorState(color);
    setBackgroundPresetState("custom");
    applyBackgroundToDom(color);
    try {
      localStorage.setItem("pricehound_bg_color", color);
      localStorage.setItem("pricehound_bg_preset", "custom");
    } catch (e) {
      console.warn("Could not save background color to localStorage", e);
    }
  };

  const setBackgroundPreset = (presetId: string, customColor?: string) => {
    let targetColor = customColor || "#07090e";
    const found = BACKGROUND_PRESETS.find((p) => p.id === presetId);
    if (found) {
      targetColor = found.color;
    }

    setBackgroundPresetState(presetId);
    setBackgroundColorState(targetColor);
    applyBackgroundToDom(targetColor);

    try {
      localStorage.setItem("pricehound_bg_color", targetColor);
      localStorage.setItem("pricehound_bg_preset", presetId);
    } catch (e) {
      console.warn("Could not save background preset to localStorage", e);
    }
  };

  const setTheme = (newTheme: ThemeId) => {
    if (!THEME_CONFIGS[newTheme]) return;
    setThemeState(newTheme);
    const cfg = THEME_CONFIGS[newTheme];
    const targetBg = cfg.defaultBackgroundColor || "#07090e";

    setBackgroundColorState(targetBg);
    const matchedPreset = BACKGROUND_PRESETS.find((p) => p.color.toLowerCase() === targetBg.toLowerCase());
    const presetId = matchedPreset ? matchedPreset.id : "custom";
    setBackgroundPresetState(presetId);
    applyBackgroundToDom(targetBg);

    try {
      localStorage.setItem("pricehound_theme", newTheme);
      localStorage.setItem("pricehound_bg_color", targetBg);
      localStorage.setItem("pricehound_bg_preset", presetId);
      document.documentElement.setAttribute("data-theme", newTheme);
    } catch (e) {
      console.warn("Could not save theme to localStorage", e);
    }
  };

  const setAnimationStyle = (style: AnimationStyle) => {
    if (style === animationStyle) return;
    setAnimationStyleState(style);
    try {
      localStorage.setItem("pricehound_anim_style", style);
    } catch (e) {
      console.warn("Could not save anim style to localStorage", e);
    }
  };

  const setIsSidebarExpanded = (expanded: boolean) => {
    if (expanded === isSidebarExpanded) return;
    setIsSidebarExpandedState(expanded);
    try {
      localStorage.setItem("pricehound_sidebar_expanded", String(expanded));
    } catch (e) {
      console.warn("Could not save sidebar state", e);
    }
  };

  const toggleSidebar = () => {
    setIsSidebarExpanded(!isSidebarExpanded);
  };

  const setCardDensity = (density: CardDensity) => {
    if (density === cardDensity) return;
    setCardDensityState(density);
    try {
      localStorage.setItem("pricehound_card_density", density);
    } catch (e) {
      console.warn("Could not save card density", e);
    }
  };

  const setImageStagingStyle = (style: ImageStagingStyle) => {
    if (style === imageStagingStyle) return;
    setImageStagingStyleState(style);
    try {
      localStorage.setItem("pricehound_image_staging", style);
    } catch (e) {
      console.warn("Could not save image staging style", e);
    }
  };

  const setSoundFeedback = (enabled: boolean) => {
    setSoundFeedbackState(enabled);
    try {
      localStorage.setItem("pricehound_sound_feedback", String(enabled));
    } catch (e) {
      console.warn("Could not save sound feedback", e);
    }
  };

  const setSoundStyle = (style: SoundStyle) => {
    if (style === soundStyle) return;
    setSoundStyleState(style);
    try {
      localStorage.setItem("pricehound_sound_style", style);
    } catch (e) {
      console.warn("Could not save sound style", e);
    }
    playClickSound(style);
  };

  const setSoundVolume = (volume: number) => {
    const clamped = Math.max(0, Math.min(1, volume));
    setSoundVolumeState(clamped);
    try {
      localStorage.setItem("pricehound_sound_volume", String(clamped));
    } catch (e) {
      console.warn("Could not save sound volume", e);
    }
  };

  // Synthesized Multi-Flavor Web Audio Engine with Singleton AudioContext
  const lastSoundPlayRef = useRef<number>(0);
  const playClickSound = (overrideStyle?: SoundStyle) => {
    if (!soundFeedbackRef.current || typeof window === "undefined") return;
    const now = Date.now();
    if (now - lastSoundPlayRef.current < 45) return; // 45ms anti-stutter guard
    lastSoundPlayRef.current = now;
    try {
      const w = window as any;
      if (!w.__pricehound_audio_ctx) {
        const AudioContextClass = window.AudioContext || w.webkitAudioContext;
        if (!AudioContextClass) return;
        w.__pricehound_audio_ctx = new AudioContextClass();
      }
      const ctx = w.__pricehound_audio_ctx;
      if (ctx.state === "suspended") {
        ctx.resume();
      }

      const style = overrideStyle || soundStyleRef.current;
      const vol = soundVolumeRef.current;
      const t = ctx.currentTime;

      const gain = ctx.createGain();
      gain.connect(ctx.destination);

      if (style === "pop") {
        // Apple Fluid Pop (Warm pitch drop 920Hz -> 280Hz)
        const osc = ctx.createOscillator();
        osc.type = "sine";
        osc.frequency.setValueAtTime(920, t);
        osc.frequency.exponentialRampToValueAtTime(280, t + 0.045);
        gain.gain.setValueAtTime(0.06 * vol, t);
        gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.045);
        osc.connect(gain);
        osc.start(t);
        osc.stop(t + 0.045);
      } else if (style === "mechanical") {
        // Mechanical Switch Click (Crisp tactile burst 2400Hz -> 800Hz)
        const osc = ctx.createOscillator();
        osc.type = "triangle";
        osc.frequency.setValueAtTime(2400, t);
        osc.frequency.exponentialRampToValueAtTime(800, t + 0.035);
        gain.gain.setValueAtTime(0.08 * vol, t);
        gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.035);
        osc.connect(gain);
        osc.start(t);
        osc.stop(t + 0.035);
      } else if (style === "cyber") {
        // Futuristic Cyber Synth Chime (Harmonic dual tone 1320Hz + 1760Hz)
        const osc1 = ctx.createOscillator();
        const osc2 = ctx.createOscillator();
        osc1.type = "sine";
        osc2.type = "sine";
        osc1.frequency.setValueAtTime(1320, t);
        osc2.frequency.setValueAtTime(1760, t);
        gain.gain.setValueAtTime(0.04 * vol, t);
        gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.06);
        osc1.connect(gain);
        osc2.connect(gain);
        osc1.start(t);
        osc2.start(t);
        osc1.stop(t + 0.06);
        osc2.stop(t + 0.06);
      } else if (style === "tick") {
        // Minimal Organic Wooden Tick (Short 1200Hz tick)
        const osc = ctx.createOscillator();
        osc.type = "sine";
        osc.frequency.setValueAtTime(1200, t);
        osc.frequency.exponentialRampToValueAtTime(600, t + 0.02);
        gain.gain.setValueAtTime(0.05 * vol, t);
        gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.02);
        osc.connect(gain);
        osc.start(t);
        osc.stop(t + 0.02);
      } else if (style === "bubble") {
        // Resonant Water Drop Bubble (Pitch sweep up 380Hz -> 920Hz)
        const osc = ctx.createOscillator();
        osc.type = "sine";
        osc.frequency.setValueAtTime(380, t);
        osc.frequency.exponentialRampToValueAtTime(920, t + 0.05);
        gain.gain.setValueAtTime(0.05 * vol, t);
        gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.05);
        osc.connect(gain);
        osc.start(t);
        osc.stop(t + 0.05);
      }
    } catch (e) {
      // Audio context policy fallback
    }
  };

  // Universal Click Interceptor with Active-State Sound Suppression
  useEffect(() => {
    if (typeof window === "undefined") return;

    let lastClickTime = 0;
    const handleGlobalClick = (e: MouseEvent) => {
      if (!soundFeedbackRef.current) return;
      const target = e.target as HTMLElement | null;
      if (!target) return;

      // 1. Check if clicking on an item that is ALREADY active/selected
      const isAlreadyActive =
        target.closest('[data-active="true"]') ||
        target.closest('[data-selected="true"]') ||
        target.closest('[aria-selected="true"]') ||
        target.closest('[aria-current="page"]') ||
        target.closest('.apple-glass-pill-active') ||
        target.closest('.active-nav-link');

      if (isAlreadyActive) {
        return; // Suppress sound when already on this item!
      }

      // Check if clicking link to current exact URL
      const link = target.closest("a");
      if (link) {
        const href = link.getAttribute("href");
        if (href && (href === window.location.pathname || href === window.location.pathname + window.location.search)) {
          return; // Suppress sound for same-page link
        }
      }

      const isInteractive =
        target.closest("button") ||
        target.closest("a") ||
        target.closest('[role="button"]') ||
        target.closest("input[type='checkbox']") ||
        target.closest("input[type='radio']") ||
        target.closest(".apple-button") ||
        target.closest(".apple-glass-pill") ||
        target.closest(".cursor-pointer");

      if (isInteractive) {
        const now = Date.now();
        if (now - lastClickTime > 40) { // 40ms anti-bounce
          lastClickTime = now;
          playClickSound();
        }
      }
    };

    window.addEventListener("click", handleGlobalClick, { capture: true, passive: true });
    return () => {
      window.removeEventListener("click", handleGlobalClick, { capture: true });
    };
  }, []);

  const setNavLayout = (layout: NavigationLayout) => {
    if (layout === navLayout) return;
    setNavLayoutState(layout);
    try {
      localStorage.setItem("pricehound_nav_layout", layout);
    } catch (e) {
      console.warn("Could not save nav layout", e);
    }
  };

  const themeConfig = THEME_CONFIGS[theme] || THEME_CONFIGS["midnight-dark"];

  return (
    <SettingsContext.Provider
      value={{
        theme,
        setTheme,
        themeConfig,
        backgroundColor,
        setBackgroundColor,
        backgroundPreset,
        setBackgroundPreset,
        animationStyle,
        setAnimationStyle,
        navLayout,
        setNavLayout,
        isSidebarExpanded,
        setIsSidebarExpanded,
        toggleSidebar,
        isMobileSidebarOpen,
        setIsMobileSidebarOpen,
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
      }}
    >
      {children}
    </SettingsContext.Provider>
  );
};

export const useSettings = () => useContext(SettingsContext);
