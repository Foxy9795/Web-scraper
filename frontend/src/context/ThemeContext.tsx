"use client";

import React, { createContext, useContext, useEffect, useState, useCallback } from "react";

export type StitchTheme = "obsidian" | "carbon" | "terra";
export type Theme = StitchTheme | "dark" | "light";

interface ThemeContextType {
  theme: Theme;
  stitchTheme: StitchTheme;
  setTheme: (theme: Theme) => void;
  toggleTheme: () => void;
}

const THEME_CYCLE: StitchTheme[] = ["obsidian", "carbon", "terra"];

const ThemeContext = createContext<ThemeContextType>({
  theme: "obsidian",
  stitchTheme: "obsidian",
  setTheme: () => {},
  toggleTheme: () => {},
});

function normalizeToStitch(t: string | null): StitchTheme {
  if (t === "carbon") return "carbon";
  if (t === "terra") return "terra";
  if (t === "light") return "terra";
  return "obsidian";
}

export const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setThemeState] = useState<Theme>("obsidian");

  const applyThemeToDom = useCallback((t: Theme) => {
    if (typeof document === "undefined") return;
    const stitch = normalizeToStitch(t);
    document.documentElement.setAttribute("data-theme", stitch);
    
    if (stitch === "terra") {
      document.documentElement.classList.remove("dark");
      document.documentElement.classList.add("light");
      document.documentElement.setAttribute("data-theme-mode", "light");
    } else {
      document.documentElement.classList.remove("light");
      document.documentElement.classList.add("dark");
      document.documentElement.setAttribute("data-theme-mode", "dark");
    }
  }, []);

  useEffect(() => {
    try {
      const saved = localStorage.getItem("pricehound_theme");
      const initial = saved ? normalizeToStitch(saved) : "obsidian";
      setThemeState(initial);
      applyThemeToDom(initial);
    } catch {
      applyThemeToDom("obsidian");
    }
  }, [applyThemeToDom]);

  const setTheme = useCallback((next: Theme) => {
    const stitch = normalizeToStitch(next);
    setThemeState(stitch);
    try {
      localStorage.setItem("pricehound_theme", stitch);
    } catch {}
    applyThemeToDom(stitch);
  }, [applyThemeToDom]);

  const toggleTheme = useCallback(() => {
    const currentStitch = normalizeToStitch(theme);
    const currentIndex = THEME_CYCLE.indexOf(currentStitch);
    const nextStitch = THEME_CYCLE[(currentIndex + 1) % THEME_CYCLE.length];
    setTheme(nextStitch);
  }, [theme, setTheme]);

  const stitchTheme = normalizeToStitch(theme);

  return (
    <ThemeContext.Provider value={{ theme, stitchTheme, setTheme, toggleTheme }}>
      {children}
    </ThemeContext.Provider>
  );
};

export const useTheme = () => useContext(ThemeContext);
