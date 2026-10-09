import type { Config } from "tailwindcss";

/**
 * Restored config for the original UI. Colours that change per theme come from CSS variables set in
 * src/app/globals.css ([data-theme="..."]) and src/context/SettingsContext.tsx.
 */
const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  safelist: [
    {
      pattern: /(bg|text|border|shadow|ring|from|to|via)-(emerald|blue|sky|purple|violet|fuchsia|amber|orange|rose|pink|cyan|slate|zinc|white|black)(-\d+)?(\/\d+)?/,
      variants: ["hover", "group-hover", "focus", "focus-within", "dark"],
    },
  ],
  theme: {
    extend: {
      colors: {
        background: "var(--background)",
        foreground: "var(--foreground)",
        surface: "var(--surface)",
        surfaceElevated: "var(--surface-elevated)",
        surfaceBorder: "var(--border)",
        accent: "rgb(var(--accent-rgb) / <alpha-value>)",
        obsidian: {
          950: "#09090b",
          900: "#121215",
          850: "#15151a",
          800: "#18181b",
          700: "#27272a",
        },
        primary: {
          50: "#ecfdf5",
          100: "#d1fae5",
          200: "#a7f3d0",
          300: "#6ee7b7",
          400: "#34d399",
          500: "#10b981",
          600: "#059669",
          700: "#047857",
          800: "#065f46",
          900: "#064e3b",
          950: "#022c22",
        },
      },
      fontFamily: {
        mono: ['"IBM Plex Mono"', "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
        serif: ['"Newsreader"', "Georgia", "Times New Roman", "serif"],
      },
      keyframes: {
        marquee: { "0%": { transform: "translateX(0%)" }, "100%": { transform: "translateX(-50%)" } },
        fade: { from: { opacity: "0" }, to: { opacity: "1" } },
        pulseSubtle: { "0%, 100%": { opacity: "1" }, "50%": { opacity: "0.6" } },
        borderGlow: {
          "0%, 100%": { borderColor: "rgba(16, 185, 129, 0.3)" },
          "50%": { borderColor: "rgba(99, 102, 241, 0.3)" },
        },
      },
      animation: {
        marquee: "marquee 35s linear infinite",
        fade: "fade 0.3s ease-out both",
        "pulse-subtle": "pulseSubtle 3s cubic-bezier(0.4, 0, 0.6, 1) infinite",
        "border-glow": "borderGlow 4s ease infinite",
      },
    },
  },
  plugins: [],
};

export default config;
