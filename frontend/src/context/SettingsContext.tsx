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
  | "obsidian"
  | "carbon"
  | "terra";

export type LayoutArchetype =
  | "nordic-sage"
  | "terminal-matrix"
  | "acid-brutalist"
  | "swiss-editorial"
  | "cosmic-aurora"
  | "teenage-synth"
  | "tokyo-cyberpunk"
  | "vogue-minimal"
  | "kindle-epaper"
  | "retro-macintosh"
  | "liquid-glass";

export interface ArchetypeMeta {
  id: LayoutArchetype;
  name: string;
  category: "minimal" | "data" | "retro" | "futuristic" | "editorial";
  tagline: string;
  formatDescription: string;
  accentColor: string;
  badge: string;
}

export const ARCHETYPE_METADATA: Record<LayoutArchetype, ArchetypeMeta> = {
  "nordic-sage": {
    id: "nordic-sage",
    name: "Nordic Sage Minimalist",
    category: "minimal",
    tagline: "Calming Scandinavian forest green banner with organic sage squares and lowercase typography",
    formatDescription: "Direct user baseline from screenshot: Curved deep forest green banner ($318 saved this month), amber '6 drops today' pill, and sage square cards with lowercase category tags.",
    accentColor: "#1b4332",
    badge: "USER PREFERRED BASELINE",
  },
  "terminal-matrix": {
    id: "terminal-matrix",
    name: "Bloomberg Financial Terminal",
    category: "data",
    tagline: "High-frequency trading matrix with monospaced rows, live 30d SVG sparklines, and CLI command input",
    formatDescription: "Dense monospaced financial ledger with SVG sparkline curves, bid/ask spreads, ticker symbols, and phosphor green terminal telemetry.",
    accentColor: "#10b981",
    badge: "HFT DATA MATRIX",
  },
  "acid-brutalist": {
    id: "acid-brutalist",
    name: "Neo-Brutalist Sticker Pop",
    category: "retro",
    tagline: "High-voltage electric lime, 4px heavy black borders, offset hard drop shadows, and tilted sticker stamps",
    formatDescription: "Uncompromising neo-brutalism with chunky square blocks, hard offset black drop-shadows, jagged discount starbursts, and bold typography.",
    accentColor: "#ccff00",
    badge: "NEO-BRUTALISM",
  },
  "swiss-editorial": {
    id: "swiss-editorial",
    name: "Swiss Broadsheet Gazette",
    category: "editorial",
    tagline: "Ivory newsprint typography with broadsheet columns, dotted leader lines, and red editorial wax seal",
    formatDescription: "Journalistic multi-column broadsheet newspaper layout with front-page featured lead story, classic serifs, and editorial analysis.",
    accentColor: "#b91c1c",
    badge: "BROADSHEET PRESS",
  },
  "cosmic-aurora": {
    id: "cosmic-aurora",
    name: "Cosmic Aurora Holo-Glass",
    category: "futuristic",
    tagline: "Deep midnight nebula with glowing violet-coral gradients and iridescent translucent glass cards",
    formatDescription: "Interstellar space aesthetic with glowing ambient light orbs, holographic shimmer badges, and dynamic radiant cards.",
    accentColor: "#8b5cf6",
    badge: "HOLOGRAPHIC",
  },
  "teenage-synth": {
    id: "teenage-synth",
    name: "Teenage Engineering Synthesizer",
    category: "retro",
    tagline: "Industrial hardware audio rack with tactile rotary knobs, 7-segment digital green LCDs, and DIN-rail hex screws",
    formatDescription: "Hardware modular audio instrument console with pocket-operator gray accents, safety orange knobs, and interactive parameter dials.",
    accentColor: "#ff5500",
    badge: "HARDWARE RACK",
  },
  "tokyo-cyberpunk": {
    id: "tokyo-cyberpunk",
    name: "Neo-Tokyo Cyberpunk HUD",
    category: "futuristic",
    tagline: "Optic cyan & warning magenta with 45° chamfered polygon cards, crosshairs, and Japanese telemetry",
    formatDescription: "Tactical target acquisition interface with angled sci-fi polygon clipping, HUD targeting reticles, and real-time node scan telemetry.",
    accentColor: "#00f0ff",
    badge: "SCI-FI HUD",
  },
  "vogue-minimal": {
    id: "vogue-minimal",
    name: "Haute Couture Vogue Atelier",
    category: "editorial",
    tagline: "Silk ivory luxury catalog with italicized Didot serifs, generous whitespace, and numbered runway exhibits",
    formatDescription: "Ultra-quiet French atelier gallery layout with architectural rules, numbered fashion exhibits (01. / 02.), and understated pricing elegance.",
    accentColor: "#141210",
    badge: "HAUTE COUTURE",
  },
  "kindle-epaper": {
    id: "kindle-epaper",
    name: "Kindle 300-DPI E-Paper",
    category: "minimal",
    tagline: "100% pure monochrome electronic paper with cross-hatch dithering and simulated e-ink refresh flash",
    formatDescription: "Zero glare, zero color, 100% black-and-white e-ink document layout with battery indicator, page counters, and high-contrast typography.",
    accentColor: "#2b2b2b",
    badge: "300 DPI E-INK",
  },
  "retro-macintosh": {
    id: "retro-macintosh",
    name: "System 7 Macintosh 1995",
    category: "retro",
    tagline: "Classic 90s desktop operating system with pinstripe window headers and beveled 3D borders",
    formatDescription: "Nostalgic 1995 desktop OS window manager with pinstripe title bars, square close boxes, Chicago font, and desktop folder categories.",
    accentColor: "#c0c0c0",
    badge: "SYSTEM 7 OS",
  },
  "liquid-glass": {
    id: "liquid-glass",
    name: "VisionOS Liquid Spatial Glass",
    category: "futuristic",
    tagline: "Apple VisionOS spatial frosted acrylic panels floating over dynamic ambient chromatic fluid orbs",
    formatDescription: "Heavy translucent frosted glass panels with specular white edge highlights, silky fluid hover physics, and floating spatial cards.",
    accentColor: "#38bdf8",
    badge: "SPATIAL ACRYLIC",
  },
};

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
    defaultBackgroundColor: "#f8fafc",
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
    name: "Nordic Polar",
    category: "light",
    tagline: "Crisp polar glacier minimalism with arctic cyan and ice glass",
    swatchGradient: "from-cyan-400 via-sky-300 to-slate-200",
    primaryColor: "#0284c7",
    primaryGradient: "from-cyan-500 to-blue-500",
    defaultBackgroundColor: "#f0f9ff",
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
  "obsidian": {
    id: "obsidian",
    name: "Obsidian Dark (Stitch)",
    category: "dark",
    tagline: "Linear / Vercel pitch black with Geist typography and violet accent",
    swatchGradient: "from-violet-400 via-purple-500 to-black",
    primaryColor: "#a78bfa",
    primaryGradient: "from-violet-400 to-purple-300",
    defaultBackgroundColor: "#09090b",
    accentText: "text-purple-400",
    accentBg: "bg-purple-500/15",
    accentBorder: "border-purple-500/30",
    buttonPrimary: "bg-purple-500 hover:bg-purple-400 text-black shadow-purple-500/25",
    glowColor: "rgba(167, 139, 250, 0.2)",
    cardBorderHover: "hover:border-purple-500/40",
    pillActiveBg: "bg-purple-500 text-black",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(167, 139, 250, 0.22) 0%, rgba(40, 20, 60, 0.1) 50%, rgba(9, 9, 11, 0.98) 100%)",
    imageGlowColor: "rgba(167, 139, 250, 0.3)",
    imageBorderAccent: "border-purple-500/25 group-hover:border-purple-400/50",
    imageTagBadge: "bg-purple-500/20 text-purple-200 border-purple-500/35",
    defaultAnimationStyle: "playful",
    springConfig: { stiffness: 400, damping: 22, mass: 0.65 },
  },
  "carbon": {
    id: "carbon",
    name: "Carbon Telemetry (Stitch)",
    category: "dark",
    tagline: "IBM Bloomberg density with cobalt telemetry and active node status",
    swatchGradient: "from-blue-600 via-indigo-600 to-black",
    primaryColor: "#0f62fe",
    primaryGradient: "from-blue-600 to-sky-400",
    defaultBackgroundColor: "#08090c",
    accentText: "text-blue-500",
    accentBg: "bg-blue-600/15",
    accentBorder: "border-blue-600/30",
    buttonPrimary: "bg-[#0f62fe] hover:bg-[#0043ce] text-white shadow-blue-600/25",
    glowColor: "rgba(15, 98, 254, 0.22)",
    cardBorderHover: "hover:border-blue-500/40",
    pillActiveBg: "bg-[#0f62fe] text-white",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(15, 98, 254, 0.22) 0%, rgba(10, 20, 40, 0.1) 50%, rgba(8, 9, 12, 0.98) 100%)",
    imageGlowColor: "rgba(15, 98, 254, 0.3)",
    imageBorderAccent: "border-blue-500/25 group-hover:border-blue-400/50",
    imageTagBadge: "bg-blue-600/20 text-blue-300 border-blue-600/35",
    defaultAnimationStyle: "silky",
    springConfig: { stiffness: 420, damping: 25, mass: 0.55 },
  },
  "terra": {
    id: "terra",
    name: "Terra Editorial (Stitch)",
    category: "light",
    tagline: "Literata & Nunito Sans with forest moss accents and warm paper tone",
    swatchGradient: "from-emerald-700 via-green-600 to-amber-100",
    primaryColor: "#4a7c59",
    primaryGradient: "from-emerald-700 to-green-600",
    defaultBackgroundColor: "#faf6f0",
    accentText: "text-[#4a7c59]",
    accentBg: "bg-[#4a7c59]/15",
    accentBorder: "border-[#4a7c59]/30",
    buttonPrimary: "bg-[#4a7c59] hover:bg-[#3d6649] text-white shadow-emerald-700/25",
    glowColor: "rgba(74, 124, 89, 0.15)",
    cardBorderHover: "hover:border-[#4a7c59]/40",
    pillActiveBg: "bg-[#4a7c59] text-white",
    imageBackdropGradient: "radial-gradient(circle at 50% 60%, rgba(74, 124, 89, 0.12) 0%, rgba(245, 241, 234, 0.8) 55%, rgba(250, 246, 240, 1) 100%)",
    imageGlowColor: "rgba(74, 124, 89, 0.2)",
    imageBorderAccent: "border-[#4a7c59]/20 group-hover:border-[#4a7c59]/40",
    imageTagBadge: "bg-[#4a7c59]/15 text-[#2e4d37] border-[#4a7c59]/30",
    defaultAnimationStyle: "silky",
    springConfig: { stiffness: 350, damping: 26, mass: 0.55 },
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
  setSoundFeedback?: (enabled: boolean) => void;
  soundStyle: SoundStyle;
  setSoundStyle?: (style: SoundStyle) => void;
  soundVolume: number;
  setSoundVolume?: (volume: number) => void;
  playClickSound: (overrideStyle?: SoundStyle) => void;
  // Creative Layout Archetypes (11 Distinct Layouts)
  layoutArchetype: LayoutArchetype;
  setLayoutArchetype: (archetype: LayoutArchetype) => void;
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
  soundStyle: "pop",
  soundVolume: 0.5,
  playClickSound: () => {},
  layoutArchetype: "nordic-sage",
  setLayoutArchetype: () => {},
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
  const [imageStagingStyle, setImageStagingStyleState] = useState<ImageStagingStyle>("spotlight");
  const [soundFeedback, setSoundFeedbackState] = useState<boolean>(false);
  const [soundStyle, setSoundStyleState] = useState<SoundStyle>("pop");
  const [soundVolume, setSoundVolumeState] = useState<number>(0);
  const [layoutArchetype, setLayoutArchetypeState] = useState<LayoutArchetype>("nordic-sage");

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
        document.documentElement.style.setProperty("--foreground", "#090d16");
        document.documentElement.style.setProperty("--surface", "#ffffff");
        document.documentElement.style.setProperty("--surface-elevated", "#f8fafc");
        document.documentElement.style.setProperty("--muted", "#64748b");
        document.documentElement.style.setProperty("--border", "rgba(0,0,0,0.08)");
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
      const savedArchetype = localStorage.getItem("pricehound_layout_archetype") as LayoutArchetype;
      if (savedArchetype && ARCHETYPE_METADATA[savedArchetype]) {
        setLayoutArchetypeState(savedArchetype);
      } else {
        setLayoutArchetypeState("nordic-sage");
      }

      const savedTheme = localStorage.getItem("pricehound_theme") as ThemeId;
      const activeThemeId = savedTheme && THEME_CONFIGS[savedTheme] ? savedTheme : "midnight-dark";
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
      if (savedStaging && ["scraped-white", "spotlight", "pedestal", "minimal", "none"].includes(savedStaging)) {
        setImageStagingStyleState(savedStaging);
      }
    } catch (e) {
      console.warn("Could not load settings from localStorage", e);
    }
  }, []);

  const setBackgroundColor = (_color: string) => {
    // Theme strictly dictates background canvas
  };

  const setBackgroundPreset = useCallback((_presetId: string, _customColor?: string) => {
    // Theme strictly dictates background canvas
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

  const setLayoutArchetype = useCallback((archetype: LayoutArchetype) => {
    if (!ARCHETYPE_METADATA[archetype]) return;
    setLayoutArchetypeState(archetype);
    try {
      localStorage.setItem("pricehound_layout_archetype", archetype);
    } catch (e) {
      console.warn("Could not save layout archetype", e);
    }
  }, []);

  const themeConfig = useMemo(() => THEME_CONFIGS[theme] || THEME_CONFIGS["midnight-dark"], [theme]);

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
        soundStyle,
        soundVolume,
        setSoundVolume,
        playClickSound,
        layoutArchetype,
        setLayoutArchetype,
      }}
    >
      {children}
    </SettingsContext.Provider>
  );
};

export const useSettings = () => useContext(SettingsContext);
