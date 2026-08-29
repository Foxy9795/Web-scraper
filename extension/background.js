// PriceHound Gen 5 - Background Service Worker
chrome.runtime.onInstalled.addListener(() => {
  console.log("[PriceHound Gen 5] Background worker initialized.");
});

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.type === "PRODUCT_PAGE_DETECTED") {
    console.log("[PriceHound] Detected product URL:", message.url);
  }
});
