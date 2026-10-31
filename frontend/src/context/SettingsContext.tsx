"use client";

import React, { createContext, useContext, useState, useEffect, useRef, useCallback, useMemo } from "react";

export type AnimationStyle = "playful" | "silky" | "reduced";
export type CardDensity = "comfortable" | "compact";
export type ImageStagingStyle = "scraped-white" | "spotlight" | "pedestal" | "minimal" | "none";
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
  | "oled-stealth"
  | "clay"
  | "harbor"
  | "graphite"
  | "forest-night";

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
    name: "Midnight",
    category: "dark",
    tagline: "Near-black glass with a calm steel-blue accent",
    swatchGradient: "from-[#c0d1ea] via-[#6f8fc4] to-black",
    primaryColor: "#8aa8d6",
    primaryGradient: "from-[#c0d1ea] to-[#6f8fc4]",
    defaultBackgroundColor: "#08080a",
    accentText: "text-[#8aa8d6]",
    accentBg: "bg-[#8aa8d6]/15",
    accentBorder: "border-[#8aa8d6]/30",
    buttonPrimary: "bg-[#8aa8d6] hover:bg-[#a3bbe2] text-[#0b1424] shadow-sky-500/25",
    glowColor: "rgba(138, 168, 214, 0.16)",
    cardBorderHover: "hover:border-[#8aa8d6]/45",
    pillActiveBg: "bg-[#8aa8d6] text-[#0b1424]",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(138, 168, 214, 0.16) 0%, rgba(20, 34, 64, 0.08) 45%, rgba(8, 8, 10, 0.98) 100%)",
    imageGlowColor: "rgba(138, 168, 214, 0.28)",
    imageBorderAccent: "border-[#8aa8d6]/20 group-hover:border-[#8aa8d6]/40",
    imageTagBadge: "bg-violet-500/20 text-violet-300 border-[#8aa8d6]/30",
    defaultAnimationStyle: "playful",
    springConfig: { stiffness: 400, damping: 22, mass: 0.65 },
  },
  "pure-light": {
    id: "pure-light",
    name: "Clean",
    category: "light",
    tagline: "Soft off-white with white cards and a crisp blue accent",
    swatchGradient: "from-blue-600 via-blue-500 to-white",
    primaryColor: "#145cf0",
    primaryGradient: "from-blue-700 to-blue-500",
    defaultBackgroundColor: "#f3f5f8",
    accentText: "text-[#145cf0]",
    accentBg: "bg-[#145cf0]/10",
    accentBorder: "border-[#145cf0]/30",
    buttonPrimary: "bg-[#145cf0] hover:bg-[#0f4fd6] text-white shadow-blue-500/25",
    glowColor: "rgba(20, 92, 240, 0.12)",
    cardBorderHover: "hover:border-[#145cf0]/45",
    pillActiveBg: "bg-[#145cf0] text-white",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(20, 92, 240, 0.07) 0%, rgba(244, 246, 249, 0.9) 60%, rgba(255, 255, 255, 1) 100%)",
    imageGlowColor: "rgba(20, 92, 240, 0.2)",
    imageBorderAccent: "border-[#145cf0]/20 group-hover:border-[#145cf0]/40",
    imageTagBadge: "bg-[#145cf0]/10 text-[#0f4fd6] border-[#145cf0]/30",
    defaultAnimationStyle: "silky",
    springConfig: { stiffness: 330, damping: 27, mass: 0.52 },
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
    defaultBackgroundColor: "#030f0a",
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
    defaultBackgroundColor: "#020919",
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
    defaultBackgroundColor: "#0f0517",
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
    defaultBackgroundColor: "#100a02",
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
    name: "Sage",
    category: "light",
    tagline: "Warm cream with forest green and serif headings",
    swatchGradient: "from-[#3e6c4e] via-[#8fae96] to-[#faf7f1]",
    primaryColor: "#3e6c4e",
    primaryGradient: "from-[#3e6c4e] to-[#6f9a7d]",
    defaultBackgroundColor: "#faf7f1",
    accentText: "text-[#3e6c4e]",
    accentBg: "bg-[#3e6c4e]/12",
    accentBorder: "border-[#3e6c4e]/30",
    buttonPrimary: "bg-[#3e6c4e] hover:bg-[#35603f] text-white shadow-[#3e6c4e]/25",
    glowColor: "rgba(62, 108, 78, 0.12)",
    cardBorderHover: "hover:border-[#3e6c4e]/45",
    pillActiveBg: "bg-[#3e6c4e] text-white",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(62, 108, 78, 0.08) 0%, rgba(236, 230, 220, 0.9) 60%, rgba(250, 247, 241, 1) 100%)",
    imageGlowColor: "rgba(62, 108, 78, 0.2)",
    imageBorderAccent: "border-[#3e6c4e]/20 group-hover:border-[#3e6c4e]/40",
    imageTagBadge: "bg-[#3e6c4e]/12 text-[#35603f] border-[#3e6c4e]/30",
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
  "clay": {
    id: "clay",
    name: "Clay",
    category: "light",
    tagline: "Warm sand paper with a terracotta accent",
    swatchGradient: "from-[#b5573b] via-[#b5573b]/60 to-[#f6efe8]",
    primaryColor: "#b5573b",
    primaryGradient: "from-[#b5573b] to-[#b5573b]/70",
    defaultBackgroundColor: "#f6efe8",
    accentText: "text-[var(--accent)]",
    accentBg: "bg-[var(--pill-bg)]",
    accentBorder: "border-[var(--border-hover)]",
    buttonPrimary: "bg-[var(--accent)] hover:opacity-90 text-[var(--pill-active-text)]",
    glowColor: "rgba(181,87,59, 0.14)",
    cardBorderHover: "hover:border-[var(--border-hover)]",
    pillActiveBg: "bg-[var(--pill-active-bg)] text-[var(--pill-active-text)]",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(181,87,59, 0.08) 0%, #fffaf5 70%, #f6efe8 100%)",
    imageGlowColor: "rgba(181,87,59, 0.22)",
    imageBorderAccent: "border-[var(--border)] group-hover:border-[var(--border-hover)]",
    imageTagBadge: "bg-[var(--pill-bg)] text-[var(--accent)] border-[var(--border-hover)]",
    defaultAnimationStyle: "silky",
    springConfig: { stiffness: 340, damping: 27, mass: 0.54 },
  },
  "harbor": {
    id: "harbor",
    name: "Harbor",
    category: "dark",
    tagline: "Deep navy with a bright sea-teal accent",
    swatchGradient: "from-[#4fc3c1] via-[#4fc3c1]/60 to-[#0a1421]",
    primaryColor: "#4fc3c1",
    primaryGradient: "from-[#4fc3c1] to-[#4fc3c1]/70",
    defaultBackgroundColor: "#0a1421",
    accentText: "text-[var(--accent)]",
    accentBg: "bg-[var(--pill-bg)]",
    accentBorder: "border-[var(--border-hover)]",
    buttonPrimary: "bg-[var(--accent)] hover:opacity-90 text-[var(--pill-active-text)]",
    glowColor: "rgba(36,124,118, 0.14)",
    cardBorderHover: "hover:border-[var(--border-hover)]",
    pillActiveBg: "bg-[var(--pill-active-bg)] text-[var(--pill-active-text)]",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(36,124,118, 0.08) 0%, #101c2c 70%, #0a1421 100%)",
    imageGlowColor: "rgba(36,124,118, 0.22)",
    imageBorderAccent: "border-[var(--border)] group-hover:border-[var(--border-hover)]",
    imageTagBadge: "bg-[var(--pill-bg)] text-[var(--accent)] border-[var(--border-hover)]",
    defaultAnimationStyle: "silky",
    springConfig: { stiffness: 340, damping: 27, mass: 0.54 },
  },
  "graphite": {
    id: "graphite",
    name: "Graphite",
    category: "dark",
    tagline: "Neutral charcoal with a warm copper accent",
    swatchGradient: "from-[#d9915f] via-[#d9915f]/60 to-[#101010]",
    primaryColor: "#d9915f",
    primaryGradient: "from-[#d9915f] to-[#d9915f]/70",
    defaultBackgroundColor: "#101010",
    accentText: "text-[var(--accent)]",
    accentBg: "bg-[var(--pill-bg)]",
    accentBorder: "border-[var(--border-hover)]",
    buttonPrimary: "bg-[var(--accent)] hover:opacity-90 text-[var(--pill-active-text)]",
    glowColor: "rgba(217,145,95, 0.2)",
    cardBorderHover: "hover:border-[var(--border-hover)]",
    pillActiveBg: "bg-[var(--pill-active-bg)] text-[var(--pill-active-text)]",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(217,145,95, 0.08) 0%, #181818 70%, #101010 100%)",
    imageGlowColor: "rgba(217,145,95, 0.22)",
    imageBorderAccent: "border-[var(--border)] group-hover:border-[var(--border-hover)]",
    imageTagBadge: "bg-[var(--pill-bg)] text-[var(--accent)] border-[var(--border-hover)]",
    defaultAnimationStyle: "silky",
    springConfig: { stiffness: 340, damping: 27, mass: 0.54 },
  },
  "forest-night": {
    id: "forest-night",
    name: "Forest Night",
    category: "dark",
    tagline: "Deep green-black with a soft mint accent",
    swatchGradient: "from-[#6fcf97] via-[#6fcf97]/60 to-[#0a120d]",
    primaryColor: "#6fcf97",
    primaryGradient: "from-[#6fcf97] to-[#6fcf97]/70",
    defaultBackgroundColor: "#0a120d",
    accentText: "text-[var(--accent)]",
    accentBg: "bg-[var(--pill-bg)]",
    accentBorder: "border-[var(--border-hover)]",
    buttonPrimary: "bg-[var(--accent)] hover:opacity-90 text-[var(--pill-active-text)]",
    glowColor: "rgba(111,207,151, 0.2)",
    cardBorderHover: "hover:border-[var(--border-hover)]",
    pillActiveBg: "bg-[var(--pill-active-bg)] text-[var(--pill-active-text)]",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(111,207,151, 0.08) 0%, #101a14 70%, #0a120d 100%)",
    imageGlowColor: "rgba(111,207,151, 0.22)",
    imageBorderAccent: "border-[var(--border)] group-hover:border-[var(--border-hover)]",
    imageTagBadge: "bg-[var(--pill-bg)] text-[var(--accent)] border-[var(--border-hover)]",
    defaultAnimationStyle: "silky",
    springConfig: { stiffness: 340, damping: 27, mass: 0.54 },
  },
};

/** The themes offered in the UI (the other ids stay in the type only so saved preferences and older code keep compiling). */
export const ACTIVE_THEME_IDS: ThemeId[] = ["pure-light", "midnight-dark", "nordic-frost", "clay", "harbor", "graphite", "forest-night"];
export const ACTIVE_THEMES: ThemeConfig[] = ACTIVE_THEME_IDS.map((id) => THEME_CONFIGS[id]);

/** Surface colours for the light themes (the dark ones get theirs from globals.css). */
const LIGHT_SURFACES: Record<string, { fg: string; surface: string; elevated: string; muted: string; border: string }> = {
  "pure-light": { fg: "#0f131a", surface: "#ffffff", elevated: "#f4f6f9", muted: "#626b79", border: "rgba(15,19,26,0.10)" },
  "nordic-frost": { fg: "#282c26", surface: "#f5f0e9", elevated: "#ece6dc", muted: "#707064", border: "rgba(60,50,30,0.12)" },
  "clay": { fg: "#2b2420", surface: "#fffaf5", elevated: "#efe6dc", muted: "#77695f", border: "rgba(43,36,32,0.12)" },
};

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
  backgroundPreset: string;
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
  setSoundFeedback?: (enabled: boolean) => void;
  soundStyle: SoundStyle;
  setSoundStyle?: (style: SoundStyle) => void;
  soundVolume: number;
  setSoundVolume?: (volume: number) => void;
  playClickSound: (overrideStyle?: SoundStyle) => void;
}

const SettingsContext = createContext<SettingsContextType>({
  theme: "midnight-dark",
  setTheme: () => {},
  themeConfig: THEME_CONFIGS["midnight-dark"],
  backgroundColor: "#07090e",
  backgroundPreset: "default",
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
  imageStagingStyle: "scraped-white",
  setImageStagingStyle: () => {},
  soundFeedback: false,
  soundStyle: "pop",
  soundVolume: 0.5,
  playClickSound: () => {},
});

export const SettingsProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setThemeState] = useState<ThemeId>("midnight-dark");
  const [backgroundColor, setBackgroundColorState] = useState<string>("#000000");
  const [backgroundPreset, setBackgroundPresetState] = useState<string>("default");
  const [animationStyle, setAnimationStyleState] = useState<AnimationStyle>("playful");
  const [navLayout, setNavLayoutState] = useState<NavigationLayout>("top");
  const [isSidebarExpanded, setIsSidebarExpandedState] = useState<boolean>(true);
  const [isMobileSidebarOpen, setIsMobileSidebarOpen] = useState<boolean>(false);
  const [cardDensity, setCardDensityState] = useState<CardDensity>("comfortable");
  const [imageStagingStyle, setImageStagingStyleState] = useState<ImageStagingStyle>("scraped-white");
  const [soundFeedback, setSoundFeedbackState] = useState<boolean>(false);
  const [soundStyle, setSoundStyleState] = useState<SoundStyle>("pop");
  const [soundVolume, setSoundVolumeState] = useState<number>(0);

  const applyBackgroundToDom = (color: string, currentTheme?: ThemeId) => {
    if (typeof document === "undefined") return;
    try {
      const activeTheme = currentTheme || (document.documentElement.getAttribute("data-theme") as ThemeId) || "midnight-dark";
      const cfg = THEME_CONFIGS[activeTheme] || THEME_CONFIGS["midnight-dark"];
      const effectiveColor = color || cfg.defaultBackgroundColor || "#000000";
      const isLight = isColorLight(effectiveColor);

      document.documentElement.setAttribute("data-theme", activeTheme);
      document.documentElement.setAttribute("data-theme-mode", isLight ? "light" : "dark");
      if (isLight) {
        document.documentElement.classList.remove("dark");
        document.documentElement.classList.add("light");
      } else {
        document.documentElement.classList.remove("light");
        document.documentElement.classList.add("dark");
      }

      document.documentElement.style.setProperty("--background", effectiveColor);
      document.documentElement.style.backgroundColor = effectiveColor;
      document.body.style.backgroundColor = effectiveColor;

      const isThemeNative = cfg.defaultBackgroundColor && effectiveColor.toLowerCase() === cfg.defaultBackgroundColor.toLowerCase();

      if (isLight) {
        const light = LIGHT_SURFACES[activeTheme] || LIGHT_SURFACES["pure-light"];
        document.documentElement.style.setProperty("--foreground", light.fg);
        document.documentElement.style.setProperty("--surface", light.surface);
        document.documentElement.style.setProperty("--surface-elevated", light.elevated);
        document.documentElement.style.setProperty("--muted", light.muted);
        document.documentElement.style.setProperty("--border", light.border);
      } else {
        if (isThemeNative) {
          // Native dark theme: clear inline overrides so [data-theme="..."] in globals.css provides the tailored colors!
          document.documentElement.style.removeProperty("--surface");
          document.documentElement.style.removeProperty("--surface-elevated");
          document.documentElement.style.removeProperty("--muted");
          document.documentElement.style.removeProperty("--border");
          document.documentElement.style.removeProperty("--foreground");
        } else {
          // Custom dark background color
          document.documentElement.style.setProperty("--foreground", "#f8fafc");
          document.documentElement.style.setProperty("--surface", "#0e121a");
          document.documentElement.style.setProperty("--surface-elevated", "#151a24");
          document.documentElement.style.setProperty("--muted", "#94a3b8");
          document.documentElement.style.setProperty("--border", "rgba(255,255,255,0.08)");
        }
      }
    } catch (e) {
      console.warn("Could not apply background to DOM", e);
    }
  };

  useEffect(() => {
    try {
      const savedTheme = localStorage.getItem("pricehound_theme") as ThemeId;
      const activeThemeId = savedTheme && ACTIVE_THEME_IDS.includes(savedTheme) ? savedTheme : "midnight-dark";
      const cfg = THEME_CONFIGS[activeThemeId];

      setThemeState(activeThemeId);

      // Background strictly driven by theme default
      const themeDefaultBg = cfg.defaultBackgroundColor || "#000000";
      setBackgroundColorState(themeDefaultBg);
      setBackgroundPresetState("default");
      applyBackgroundToDom(themeDefaultBg, activeThemeId);

      // Clean up legacy custom background overrides
      localStorage.removeItem("pricehound_bg_color");
      localStorage.removeItem("pricehound_bg_preset");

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
      // Staging is retired: whatever an older version saved, product photos are the store photo on a white card.
      if (savedStaging) localStorage.setItem("pricehound_image_staging", "scraped-white");
    } catch (e) {
      console.warn("Could not load settings from localStorage", e);
    }
  }, []);

  const setTheme = useCallback((newTheme: ThemeId) => {
    if (!THEME_CONFIGS[newTheme]) return;
    setThemeState(newTheme);
    const cfg = THEME_CONFIGS[newTheme];
    const targetBg = cfg.defaultBackgroundColor || "#000000";

    setBackgroundColorState(targetBg);
    setBackgroundPresetState("default");
    applyBackgroundToDom(targetBg, newTheme);

    try {
      localStorage.setItem("pricehound_theme", newTheme);
      localStorage.removeItem("pricehound_bg_color");
      localStorage.removeItem("pricehound_bg_preset");
      document.documentElement.setAttribute("data-theme", newTheme);
    } catch (e) {
      console.warn("Could not save theme to localStorage", e);
    }
  }, []);

  const setAnimationStyle = useCallback((style: AnimationStyle) => {
    setAnimationStyleState((prev) => {
      if (style === prev) return prev;
      try {
        localStorage.setItem("pricehound_anim_style", style);
      } catch (e) {
        console.warn("Could not save anim style to localStorage", e);
      }
      return style;
    });
  }, []);

  const setIsSidebarExpanded = useCallback((expanded: boolean) => {
    setIsSidebarExpandedState((prev) => {
      if (expanded === prev) return prev;
      try {
        localStorage.setItem("pricehound_sidebar_expanded", String(expanded));
      } catch (e) {
        console.warn("Could not save sidebar state", e);
      }
      return expanded;
    });
  }, []);

  const toggleSidebar = useCallback(() => {
    setIsSidebarExpandedState((prev) => {
      const next = !prev;
      try {
        localStorage.setItem("pricehound_sidebar_expanded", String(next));
      } catch (e) {
        console.warn("Could not save sidebar state", e);
      }
      return next;
    });
  }, []);

  const setCardDensity = useCallback((density: CardDensity) => {
    setCardDensityState((prev) => {
      if (density === prev) return prev;
      try {
        localStorage.setItem("pricehound_card_density", density);
      } catch (e) {
        console.warn("Could not save card density", e);
      }
      return density;
    });
  }, []);

  const setImageStagingStyle = useCallback((style: ImageStagingStyle) => {
    setImageStagingStyleState((prev) => {
      if (style === prev) return prev;
      try {
        localStorage.setItem("pricehound_image_staging", style);
      } catch (e) {
        console.warn("Could not save image staging style", e);
      }
      return style;
    });
  }, []);

  const setSoundFeedback = useCallback((enabled: boolean) => {
    setSoundFeedbackState(enabled);
    try {
      localStorage.setItem("pricehound_sound_feedback", String(enabled));
    } catch (e) {
      console.warn("Could not save sound feedback", e);
    }
  }, []);

  const setSoundStyle = useCallback((style: SoundStyle) => {
    setSoundStyleState((prev) => {
      if (style === prev) return prev;
      try {
        localStorage.setItem("pricehound_sound_style", style);
      } catch (e) {
        console.warn("Could not save sound style", e);
      }
      return style;
    });
  }, []);

  const setSoundVolume = useCallback((volume: number) => {
    const clamped = Math.max(0, Math.min(1, volume));
    setSoundVolumeState(clamped);
    try {
      localStorage.setItem("pricehound_sound_volume", String(clamped));
    } catch (e) {
      console.warn("Could not save sound volume", e);
    }
  }, []);

  // Audio permanently disabled as requested
  const playClickSound = useCallback((_overrideStyle?: SoundStyle) => {}, []);

  const setNavLayout = useCallback((layout: NavigationLayout) => {
    setNavLayoutState((prev) => {
      if (layout === prev) return prev;
      try {
        localStorage.setItem("pricehound_nav_layout", layout);
      } catch (e) {
        console.warn("Could not save nav layout", e);
      }
      return layout;
    });
  }, []);

  const themeConfig = useMemo(() => THEME_CONFIGS[theme] || THEME_CONFIGS["midnight-dark"], [theme]);

  return (
    <SettingsContext.Provider
      value={{
        theme,
        setTheme,
        themeConfig,
        backgroundColor,
        backgroundPreset,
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
        soundStyle,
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
