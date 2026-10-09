"use client";

import React, { useState, useRef, useEffect } from "react";
import { useTheme, StitchTheme } from "../context/ThemeContext";
import { Sparkles, Activity, Leaf, ChevronDown } from "lucide-react";

interface ThemeMeta {
  id: StitchTheme;
  name: string;
  font: string;
  color: string;
  accentBg: string;
  icon: React.ComponentType<{ className?: string }>;
  tagline: string;
}

const THEMES: Record<StitchTheme, ThemeMeta> = {
  obsidian: {
    id: "obsidian",
    name: "Obsidian",
    font: "Geist",
    color: "#a78bfa",
    accentBg: "bg-purple-500/20 text-purple-300 border-purple-500/30",
    icon: Sparkles,
    tagline: "Linear Minimalist • Geist Typography",
  },
  carbon: {
    id: "carbon",
    name: "Carbon",
    font: "IBM Plex",
    color: "#0f62fe",
    accentBg: "bg-blue-600/20 text-blue-300 border-blue-600/30",
    icon: Activity,
    tagline: "Bloomberg Telemetry • IBM Plex Sans/Mono",
  },
  terra: {
    id: "terra",
    name: "Terra",
    font: "Literata",
    color: "#4a7c59",
    accentBg: "bg-emerald-600/20 text-emerald-300 border-emerald-600/30",
    icon: Leaf,
    tagline: "Warm Editorial • Literata & Nunito Sans",
  },
};

export const ThemeToggle: React.FC = () => {
  const { stitchTheme, setTheme, toggleTheme } = useTheme();
  const [isOpen, setIsOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  const active = THEMES[stitchTheme] || THEMES.obsidian;
  const ActiveIcon = active.icon;

  useEffect(() => {
    const handleOutsideClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    };
    if (isOpen) {
      document.addEventListener("mousedown", handleOutsideClick);
    }
    return () => {
      document.removeEventListener("mousedown", handleOutsideClick);
    };
  }, [isOpen]);

  return (
    <div className="relative" ref={containerRef}>
      <button
        type="button"
        onClick={() => toggleTheme()}
        onContextMenu={(e) => {
          e.preventDefault();
          setIsOpen((prev) => !prev);
        }}
        className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] transition-all cursor-pointer group shadow-sm"
        title={`Current: ${active.name} (${active.tagline}). Click to switch Stitch archetype (Right click for menu).`}
        aria-label="Toggle Stitch Theme"
      >
        <span
          className="w-2 h-2 rounded-full transition-colors"
          style={{ backgroundColor: active.color }}
        />
        <ActiveIcon className="w-3.5 h-3.5 transition-transform group-hover:scale-110" />
        <span className="hidden sm:inline font-mono text-[11px] text-zinc-300 group-hover:text-white">
          {active.name}
        </span>
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            setIsOpen((prev) => !prev);
          }}
          className="p-0.5 rounded text-zinc-400 hover:text-white hover:bg-white/[0.06] transition-colors"
          aria-label="Open theme menu"
        >
          <ChevronDown className="w-3 h-3" />
        </button>
      </button>

      {isOpen && (
        <div className="absolute right-0 mt-1.5 w-52 rounded-xl bg-[#121215] border border-white/[0.1] shadow-2xl p-1.5 z-50 overflow-hidden backdrop-blur-xl">
          <div className="px-2 py-1 text-[10px] font-mono uppercase tracking-wider text-zinc-400 border-b border-white/[0.06] mb-1">
            Google Stitch Archetypes
          </div>
          {(Object.keys(THEMES) as StitchTheme[]).map((key) => {
            const item = THEMES[key];
            const ItemIcon = item.icon;
            const isSelected = stitchTheme === key;

            return (
              <button
                key={key}
                type="button"
                onClick={() => {
                  setTheme(key);
                  setIsOpen(false);
                }}
                className={`w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-xs transition-colors text-left ${
                  isSelected
                    ? "bg-white/[0.08] text-white font-bold"
                    : "text-zinc-300 hover:bg-white/[0.04] hover:text-white"
                }`}
              >
                <div
                  className="w-2 h-2 rounded-full shrink-0"
                  style={{ backgroundColor: item.color }}
                />
                <ItemIcon className="w-3.5 h-3.5 shrink-0" />
                <div className="flex flex-col min-w-0">
                  <span className="text-xs">{item.name}</span>
                  <span className="text-[10px] text-zinc-400 truncate">{item.font}</span>
                </div>
                {isSelected && (
                  <span className="ml-auto w-1.5 h-1.5 rounded-full bg-white shrink-0" />
                )}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
};
