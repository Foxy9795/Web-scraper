# Overnight run summary (2026-10-18 08:33)

* stores measured: 850 of 850
* outcome counts: {'OUT_OF_STOCK': 34, 'STRUCTURED_OK': 485, 'ID_VERIFIED': 23, 'DOM_ONLY': 66, 'NO_PRICE': 59, 'BLOCKED': 52, 'DOM_CORROBORATED': 87, 'VERIFIED_FEED': 21, 'UNREACHABLE': 3, 'NO_PRODUCT_FOUND': 20}
* priced, before the audit: 716
* removed by the offline audit (listing page / wrong currency / unstable): 0
* **clean working stores: 716 of 850 = 84.2%**
  * of which read only on ANOTHER market of the same store (a US store's UAE page; the extractor works, the registry market was not shown): 12
  * strict, own-market only: 704 = 82.8%
* stores the advisors found closed, merged into another site, redirected to another country's shop, or with no online shop (evidence: docs/coverage/store_status_from_advisors.json): 34
* **over the 816 stores that actually sell online: 716 = 87.7%**

Not counted as working: DOM_ONLY prices are included above but are single-source (a price read from visible markup only).
DOM_ONLY stores: 66; verified or corroborated: 650.
