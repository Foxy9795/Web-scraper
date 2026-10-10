import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";

// `next lint` was removed in Next 16; run `npm run lint` (plain ESLint). Informational: CI gates on `tsc --noEmit` and the build.
export default defineConfig([
  ...nextVitals,
  {
    rules: {
      // Product photos go through the backend image proxy (/images/proxy: SSRF-checked, resized, converted to WebP, cached), so next/image
      // would add nothing, and the photos come from arbitrary retailer hosts that next/image cannot list in advance.
      "@next/next/no-img-element": "off",
      // Warning, not error. The 22 flagged effects are the standard patterns this app relies on: fetching when a page or modal opens,
      // restoring a saved preference (token, currency, theme, layout) after mount so server and browser markup match, and resetting small
      // modal state when it opens. Removing them means moving to a data-fetching library or key-based remounts across ~19 files.
      "react-hooks/set-state-in-effect": "warn",
    },
  },
  globalIgnores([".next/**", "node_modules/**", "next-env.d.ts"]),
]);
