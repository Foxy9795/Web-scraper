# Overnight run summary (2026-10-17 06:28)

* stores measured: 850 of 850
* outcome counts: {'OUT_OF_STOCK': 33, 'STRUCTURED_OK': 471, 'ID_VERIFIED': 24, 'DOM_ONLY': 62, 'BLOCKED': 54, 'DOM_CORROBORATED': 83, 'NO_PRICE': 81, 'NO_PRODUCT_FOUND': 37, 'UNREACHABLE': 5}
* priced, before the audit: 673
* removed by the offline audit (listing page / wrong currency / unstable): 0
* **clean working stores: 673 of 850 = 79.2%**
  * of which read only on ANOTHER market of the same store (a US store's UAE page; the extractor works, the registry market was not shown): 15
  * strict, own-market only: 658 = 77.4%
* stores the advisors found closed, merged into another site, redirected to another country's shop, or with no online shop (evidence: docs/coverage/store_status_from_advisors.json): 34
* **over the 816 stores that actually sell online: 673 = 82.5%**

Not counted as working: DOM_ONLY prices are included above but are single-source (a price read from visible markup only).
DOM_ONLY stores: 62; verified or corroborated: 611.
