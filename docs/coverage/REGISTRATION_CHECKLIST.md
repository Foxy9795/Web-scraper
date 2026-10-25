# Free registrations that could add stores (you do these; Claude cannot create accounts)

Rules: use your own accounts; never paste keys or passwords into chat. Put keys only in `backend/.env` (never committed). Prices from any of these are counted under their own label (API / FEED), not mixed into the server-side score.

| # | Service | Stores it could cover | What to register | What you get | Notes |
|---|---|---|---|---|---|
| 1 | MercadoLibre developers (developers.mercadolibre.com) **SKIPPED 2026-10-19: signup asks for credit card details; only 2 stores.** | mercadolibre.com.mx, mercadolivre.com.br | Free app on your ML account | App ID + secret -> OAuth token | Easiest. Price from the item id in the URL. Check the prices resource in their docs. |
| 2 | Shopee Affiliate Open API (shopee affiliate program, per country) | shopee.sg / .ph / .co.th / .co.id / .com.my | Affiliate account per country, then an Open API app | App ID + secret | Prices are min/max ranges; approval per country not guaranteed; not available in India. |
| 3 | DMM Affiliate (affiliate.dmm.com) | dmm.com | Affiliate ID + API ID | API ID + affiliate ID | May be Japan-only. |
| 4 | Allegro developer (developer.allegro.pl) | allegro.pl | Register an app; offers listing needs a verified app (form) | Client ID + secret | Low odds of approval. |
| 5 | Awin (awin.com publisher) | ao.com, overclockers, darty, cyberport, hornbach, pccomponentes, mediamarkt.es, saturn.de, coolblue (membership unverified) | Publisher account with a public website, then apply to each advertiser | Product feed URLs | A localhost tool may be refused; you need a public site. |
| 6 | Impact / Rakuten Advertising / CJ / AvantLink | adorama, backcountry, newegg and other US walled stores (programme/feed unverified) | Publisher account, then apply per advertiser | Product feed access | Feeds lag the live page; terms may require affiliate links. |

After you register, tell me which ones were approved (not the keys). I will then add a reader per service, behind the trust gate, labelled API or FEED (dated, product matched by id or GTIN), and re-measure only those stores.
