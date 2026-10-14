# Overnight run summary (2026-10-14 21:03)

* stores measured: 850 of 850
* outcome counts: {'STRUCTURED_OK': 472, 'ID_VERIFIED': 28, 'DOM_ONLY': 58, 'DOM_CORROBORATED': 83, 'NO_PRICE': 81, 'BLOCKED': 58, 'OUT_OF_STOCK': 29, 'NO_PRODUCT_FOUND': 36, 'VERIFIED_FEED': 1, 'UNREACHABLE': 4}
* priced, before the audit: 671
* removed by the offline audit (listing page / wrong currency / unstable): 0
* **clean working stores: 671 of 850 = 78.9%**
  * of which read only on ANOTHER market of the same store (a US store's UAE page; the extractor works, the registry market was not shown): 17
  * strict, own-market only: 654 = 76.9%
* stores the advisors found closed, merged into another site, redirected to another country's shop, or with no online shop (evidence: docs/coverage/store_status_from_advisors.json): 33
* **over the 817 stores that actually sell online: 671 = 82.1%**

Not counted as working: DOM_ONLY prices are included above but are single-source (a price read from visible markup only).
DOM_ONLY stores: 58; verified or corroborated: 613.
