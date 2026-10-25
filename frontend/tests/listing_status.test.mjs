import test from "node:test";
import assert from "node:assert";
import { failureReason, isStale, needsOwnerBrowser, sortFreshFirst, retailerCount, lastReadLabel } from "../src/lib/listingStatus.ts";
import { markerHref } from "../src/lib/ownerBrowser.ts";

const NOW = Date.parse("2026-10-24T12:00:00Z");
const ago = (h) => new Date(NOW - h * 3600_000).toISOString();
const row = (id, h, extra = {}) => ({ id, native_price: 10 + id, last_scraped_at: ago(h), ...extra });

test("failure reasons use the owner's wording", () => {
  assert.equal(failureReason(row(1, 1, { scrape_error: "HTTP 403 blocked by the store" })).label, "Blocked: needs your browser");
  assert.equal(failureReason(row(1, 1, { scrape_error: "The store did not answer within 90 seconds" })).code, "blocked");
  assert.equal(failureReason(row(1, 1, { ships_to_location: false })).label, "Location not shippable");
  assert.equal(failureReason(row(1, 1, { in_stock: false })).label, "Out of stock");
  assert.equal(failureReason(row(1, 1, { scrape_error: "This item is not sold in this country" })).label, "Not sold in this country");
  assert.equal(failureReason(row(1, 1, { variant_status: "unconfirmed" })).label, "Variant unconfirmed");
  assert.equal(failureReason(row(1, 1)), null);
});

test("stale = older than the refresh interval or well behind the newest read; fresh rows sort first, price order kept", () => {
  assert.equal(isStale(row(1, 30), NOW), true);
  assert.equal(isStale(row(1, 2), NOW), false);
  assert.equal(isStale(row(1, 10), NOW, NOW - 1000), true);
  const sorted = sortFreshFirst([row(1, 30), row(2, 1, { scrape_error: "403" }), row(3, 1), row(4, 2)], NOW).map((l) => l.id);
  assert.deepEqual(sorted, [3, 4, 1, 2]);
});

test("owner-browser read is requested for failed, unverified, unavailable and stale rows only", () => {
  assert.equal(needsOwnerBrowser(row(1, 1), NOW), false);
  assert.equal(needsOwnerBrowser(row(1, 1, { scrape_error: "x" }), NOW), true);
  assert.equal(needsOwnerBrowser(row(1, 1, { price_unverified: true }), NOW), true);
  assert.equal(needsOwnerBrowser(row(1, 1, { in_stock: false }), NOW), true);
  assert.equal(needsOwnerBrowser(row(1, 40), NOW), true);
});

test("marker fragment carries only the listing id; labels", () => {
  assert.equal(markerHref("https://a.example.com/p?x=1", 7), "https://a.example.com/p?x=1#pricehound=7");
  assert.equal(markerHref("javascript:alert(1)", 7), "javascript:alert(1)");
  assert.equal(retailerCount(1, "Live"), "1 Live Retailer");
  assert.equal(retailerCount(3, "Live"), "3 Live Retailers");
  assert.ok(lastReadLabel(null, NOW) === "never read" && lastReadLabel(ago(3), NOW).includes("3 h ago"));
});
