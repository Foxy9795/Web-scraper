# Overnight run summary (2026-10-26 04:30)

* stores measured: 850 of 850
* outcome counts: {'ID_VERIFIED': 218, 'STRUCTURED_OK': 367, 'DOM_ONLY': 89, 'OUT_OF_STOCK': 22, 'DOM_CORROBORATED': 71, 'BLOCKED': 46, 'NO_PRICE': 28, 'NO_PRODUCT_FOUND': 8, 'UNREACHABLE': 1}
* priced, before the audit: 767
* removed by the offline audit (listing page / wrong currency / unstable): 0
* **clean working stores: 767 of 850 = 90.2%**
  * of which read only on ANOTHER market of the same store (a US store's UAE page; the extractor works, the registry market was not shown): 7
  * strict, own-market only: 760 = 89.4%
* stores the advisors found closed, merged into another site, redirected to another country's shop, or with no online shop (evidence: docs/coverage/store_status_from_advisors.json): 36
* **over the 814 stores that actually sell online: 767 = 94.2%**

Not counted as working: DOM_ONLY prices are included above but are single-source (a price read from visible markup only).
DOM_ONLY stores: 89; verified or corroborated: 678.
