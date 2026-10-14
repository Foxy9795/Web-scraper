# What the advisors said, where they disagreed, and the route taken

Four advisor runs read the same recorded data (and, from 2026-10-13 evening, probed stores live under strict limits): Opus (high), Opus (extra-high, "xhigh"), Haiku (max effort, two runs: offline triage and live page-finding) and Sonnet (high, live diagnosis).
Their full reports are summarised here; the raw evidence is in `docs/coverage/agent_*` and `docs/coverage/store_status_from_advisors.json`.

## Where all of them agreed

| Point | Evidence | What was done |
|---|---|---|
| 95% is not reachable by server-side scraping from this address | Cloudflare managed challenge, DataDome, Akamai "Access Denied" refuse every free tool; a second Indian Wi-Fi line changed nothing (38 of 41 walled stores still blocked) | stated as the honest ceiling; the walled stores are queued for the owner's own browser (`docs/coverage/walled_store_queue.html`) |
| Most "no price" stores were measurement artefacts, not scraper failures | Haiku offline triage: 13 of 33 were junk pinned pages; Sonnet: 11 of 21 only needed the right locale or a real product URL | pins now come only from priced pages; wrong-market, listing, protection-plan and tracking addresses are rejected; candidates come from a store's largest address shapes |
| Wrong locale pinned | Opus: 22 stores; Sonnet: 7; the audit: 44 "working" US stores were measured on another market's page | the harness measures the registry's own market first; other-market pages are credited separately and labelled |
| The trust gate and extractors let some wrong prices through | Sonnet: Peloton member rate, Magento struck-through price, Microsoft INR labelled USD, Taobao CNY labelled USD, a collection page; Opus: 20-25 listing-page false positives | all fixed with regression tests (`tests/test_extractor_bugs_found_by_advisors.py`); listing families added to the gate |
| Dead, merged, no-shop and members-only stores cannot count as failures of the scraper | Haiku 15, Sonnet 21 (dead 10, no shop 11), Opus ~30 | the final report states the rate over all 850 AND over the stores that actually sell online, with the evidence file |

## Where they differed, and who was right

| Question | Opus | Haiku | Sonnet | Outcome |
|---|---|---|---|---|
| Does offline replay of saved pages recover stores? | Opus (xhigh) measured 0 of 339 | "read the rendered price" | extractor gaps are few (6 stores) | Opus was right: replay gave nothing; the five real gaps were fixed individually |
| Is more discovery the fix for "no product found"? | no: about half are retired, merged or members-only | partly: localized product words, CDATA sitemaps, deeper indexes | pin quality first | all true: 8 stores found; CDATA, localized words and template picking added; the rest are not applicable |
| Extractor / Gemini work vs pin work first | pins first | pins and discovery first | pins first, extractor rules second | pins first; five extractor rules done after |
| Racing browsers | harmful (slower, looks like a bot) | not covered | not covered | confirmed by measurement (39/120 raced vs 46/120 sequential); default is one browser at a time |
| What to do about the 72 walled stores | the owner's browser extension tier (+30-45), optional dedicated-profile CDP attach | queue from product sitemaps for the extension; count separately | extension for Akamai/captcha stores | link page for the owner's Chrome; a real windowed (off-screen) Chrome for the overnight walled phase |
| Count of "currently working" | 601 strict / 639 with DOM_ONLY | n/a | n/a | the audit removed 11 false positives; the baseline used is 635 clean (74.7%), DOM_ONLY reported separately |

## Mistakes the advisors found in my own approach (all addressed)

* a browser that rendered a real page with no price was reported as "blocked" because the plain-HTTP tier had met a wall;
* the harness stopped a store after one walled page, which was often a junk category pin;
* pins were written from failed pages, so mistakes were measured again and again;
* per-page timeouts were shorter than the cascade's own worst case, so slow-but-working pages were scored as failures;
* a store-level timeout threw away the pages already measured;
* the "0 wrong" claim could not be supported, because only Shopify feed stores have ground truth;
* the impit fetch layer passed a wrong keyword and failed silently on every call.

## Route taken, in order

1. Honest measurement (audit, labels, timeouts, partial results, own-market first).
2. Pin and discovery quality (locale, junk, template-based picking, advisor-verified pins, archive candidates).
3. Extractor and gate fixes found on real pages, each with a regression test.
4. First-party product APIs where a store offers one (BWS, Takealot verified live).
5. Careful full run: working stores first, other stores next, walled stores last with a windowed Chrome; ban detection on every chunk.
6. Owner's own-browser queue for what no server tool can read.

## Not done, and why

* Common Crawl / archive prices: stale by definition, never counted as success.
* Third-party reader sites, price-comparison feeds: a third party's statement fails the trust gate; at most corroboration.
* CloakBrowser (proprietary binary), WARP/wgcf and free VPNs (need an account), residential proxies (paid): outside the "free, no account" rule.
* Affiliate / partner feeds: need accounts only the owner can create.
