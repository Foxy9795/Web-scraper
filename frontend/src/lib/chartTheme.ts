import type { ThemeId } from "@/context/SettingsContext";

/** Colours Chart.js needs as real strings (it cannot read CSS variables). Kept next to the [data-theme] blocks in globals.css / themes.css. */
export interface ChartTheme {
  accent: string;
  /** Colours for the other stores' lines, in order. Distinguishable from the accent and from each other, and readable on the theme surface. */
  series: string[];
  text: string;
  grid: string;
  tooltipBg: string;
  tooltipText: string;
  tooltipBody: string;
  tooltipBorder: string;
  pointBorder: string;
}

const CHART_THEMES: Partial<Record<ThemeId, ChartTheme>> = {
  "receipt-navy": {
    accent: "#2EC4B6",
    series: ["#F2B84B", "#FF8F6B", "#B9C6E4", "#F7F5EE", "#8AD9D0"],
    text: "#9FB0D0",
    grid: "rgba(255, 255, 255, 0.08)",
    tooltipBg: "#F7F5EE",
    tooltipText: "#1B1B1B",
    tooltipBody: "#1B1B1B",
    tooltipBorder: "rgba(27, 27, 27, 0.25)",
    pointBorder: "#223052",
  },
  "dusk-trail": {
    accent: "#E8845C",
    series: ["#F2B84B", "#E58BA2", "#A99CF0", "#F4F1EC", "#7CD1C0"],
    text: "#C3B8DC",
    grid: "rgba(255, 255, 255, 0.09)",
    tooltipBg: "#F4F1EC",
    tooltipText: "#1B1B3A",
    tooltipBody: "#1B1B3A",
    tooltipBorder: "rgba(27, 27, 58, 0.25)",
    pointBorder: "#262250",
  },
  "indigo-lanes": {
    accent: "#4F5BD5",
    series: ["#0B8F6D", "#C2570C", "#7C4DDB", "#475569", "#B4235A"],
    text: "#5b6478",
    grid: "rgba(15, 23, 42, 0.08)",
    tooltipBg: "#0f172a",
    tooltipText: "#ffffff",
    tooltipBody: "#e2e8f0",
    tooltipBorder: "rgba(15, 23, 42, 0.3)",
    pointBorder: "#ffffff",
  },
};

const FALLBACK_DARK: Omit<ChartTheme, "accent"> = {
  series: ["#38bdf8", "#f59e0b", "#a78bfa", "#f472b6", "#94a3b8"],
  text: "#94a3b8",
  grid: "rgba(255, 255, 255, 0.06)",
  tooltipBg: "rgba(10, 14, 23, 0.96)",
  tooltipText: "#ffffff",
  tooltipBody: "#e2e8f0",
  tooltipBorder: "rgba(255, 255, 255, 0.16)",
  pointBorder: "#111217",
};
const FALLBACK_LIGHT: Omit<ChartTheme, "accent"> = {
  series: ["#0369a1", "#b45309", "#7e22ce", "#be185d", "#475569"],
  text: "#475569",
  grid: "rgba(0, 0, 0, 0.06)",
  tooltipBg: "rgba(255, 255, 255, 0.98)",
  tooltipText: "#09090b",
  tooltipBody: "#0f172a",
  tooltipBorder: "rgba(0, 0, 0, 0.14)",
  pointBorder: "#ffffff",
};

export function chartThemeFor(theme: ThemeId, accent: string, isLight: boolean): ChartTheme {
  return CHART_THEMES[theme] ?? { accent, ...(isLight ? FALLBACK_LIGHT : FALLBACK_DARK) };
}

/** "#RRGGBB" to "rgba(r, g, b, a)" (Chart.js fills need an alpha). Returns the input unchanged when it is not a 6-digit hex colour. */
export function withAlpha(hex: string, alpha: number): string {
  const m = /^#([0-9a-f]{6})$/i.exec(hex.trim());
  if (!m) return hex;
  const n = parseInt(m[1], 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
}
