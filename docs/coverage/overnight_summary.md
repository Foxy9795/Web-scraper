# Overnight run summary (2026-10-24 23:59)

* stores measured: 780 of 850
* outcome counts: {'OUT_OF_STOCK': 16, 'STRUCTURED_OK': 326, 'ID_VERIFIED': 216, 'DOM_ONLY': 70, 'BLOCKED': 68, 'NO_PRICE': 20, 'DOM_CORROBORATED': 56, 'NO_PRODUCT_FOUND': 7, 'UNREACHABLE': 1}
* priced, before the audit: 684
* removed by the offline audit (listing page / wrong currency / unstable): 0
* **clean working stores: 684 of 850 = 80.5%**
  * of which read only on ANOTHER market of the same store (a US store's UAE page; the extractor works, the registry market was not shown): 7
  * strict, own-market only: 677 = 79.6%
* stores the advisors found closed, merged into another site, redirected to another country's shop, or with no online shop (evidence: docs/coverage/store_status_from_advisors.json): 36
* **over the 814 stores that actually sell online: 684 = 84.0%**

Not counted as working: DOM_ONLY prices are included above but are single-source (a price read from visible markup only).
DOM_ONLY stores: 70; verified or corroborated: 614.
