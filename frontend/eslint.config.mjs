import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";

// `next lint` was removed in Next 16; run `npm run lint` (plain ESLint). Informational: CI gates on `tsc --noEmit` and the build.
export default defineConfig([...nextVitals, globalIgnores([".next/**", "node_modules/**", "next-env.d.ts"])]);
