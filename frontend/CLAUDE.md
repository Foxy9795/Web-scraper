# PriceHound frontend

See the project guide: [../CLAUDE.md](../CLAUDE.md).

Quick commands (run from this folder): `npm ci --legacy-peer-deps` · `npm run dev` · `npx tsc --noEmit` (the real type gate: `next build` ignores TS errors) · `npm run build`.

UI: the original multi-page UI (catalog, product, deals, groups, wishlist, stores, audit, settings), re-coloured with six themes: Clean (blue), Midnight (violet), Sage (cream/green, serif headings), Receipt (navy and teal), Trailhead (dusk violet and apricot) and Lanes (light indigo), the last three from the approved design concepts, each with its own heading face - see `ACTIVE_THEMES` in `src/context/SettingsContext.tsx` and the `[data-theme]` blocks in `src/app/globals.css`. Start the API on :8000 first.
The catalog has four layouts (Grid, Lanes, Receipt, Trail; `src/components/catalog/`), chosen with the switcher next to Sort and remembered in localStorage. They read the same products as the grid (`useCatalogRows` derives price and change exactly as ProductCard does; nothing is invented: no history means "No change", and the Trail ridgeline hero appears only when products have history).
Backups: `docs/new-frontend-src.zip` (the lean two-page rewrite) and `docs/legacy-frontend-src.zip` (the original UI before re-colouring).

Run it fast: `npx next build --no-lint` (about 11 min on Node 24, once) then `npx next start -H 127.0.0.1 -p 3000`. `next dev` is slow on first visit to each page and can leave a half-built bundle where buttons do nothing. Do not build while dev is running.
