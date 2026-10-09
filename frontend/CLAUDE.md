# PriceHound frontend

See the project guide: [../CLAUDE.md](../CLAUDE.md).

Quick commands (run from this folder): `npm ci --legacy-peer-deps` · `npm run dev` · `npx tsc --noEmit` (the real type gate: `next build` ignores TS errors) · `npm run build`.

UI: the original multi-page UI (catalog, product, deals, groups, wishlist, stores, audit, settings), re-coloured with three themes: Clean (blue), Midnight (violet), Sage (cream/green, serif headings) - see `ACTIVE_THEMES` in `src/context/SettingsContext.tsx` and the `[data-theme]` blocks in `src/app/globals.css`. Start the API on :8000 first.
Backups: `docs/new-frontend-src.zip` (the lean two-page rewrite) and `docs/legacy-frontend-src.zip` (the original UI before re-colouring).

Run it fast: `npx next build --no-lint` (about 11 min on Node 24, once) then `npx next start -H 127.0.0.1 -p 3000`. `next dev` is slow on first visit to each page and can leave a half-built bundle where buttons do nothing. Do not build while dev is running.
