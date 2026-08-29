import asyncio
import httpx

async def seed():
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8000") as client:
        # Sample 1: Sony Headphones
        sample1 = {
            "url": "https://www.bestbuy.com/site/sony-wh1000xm5/6505727.p",
            "title": "Sony WH-1000XM5 Wireless Noise-Canceling Headphones",
            "html": '<html><body><h1 class="heading-5">Sony WH-1000XM5 Wireless Noise-Canceling Headphones</h1><div class="priceView-hero-price"><span>$348.00</span></div></body></html>',
            "target_price": 320.0
        }
        r1 = await client.post("/api/extension-ingest", json=sample1)
        print("Sample 1 (Best Buy Sony Headphones):", r1.status_code, r1.json())

        # Sample 2: Apple MacBook Air M2
        sample2 = {
            "url": "https://www.walmart.com/ip/Apple-MacBook-Air-13-inch-M2/12345",
            "title": "Apple MacBook Air 13.6-inch Laptop - M2 Chip",
            "html": '<html><body><h1 id="main-title">Apple MacBook Air 13.6-inch Laptop - M2 Chip</h1><span itemprop="price">$849.00</span><span class="was-price">$999.00</span></body></html>',
            "target_price": 799.0
        }
        r2 = await client.post("/api/extension-ingest", json=sample2)
        print("Sample 2 (Walmart MacBook Air):", r2.status_code, r2.json())

        # Sample 3: Nintendo Switch OLED
        sample3 = {
            "url": "https://www.target.com/p/nintendo-switch-oled/-/A-83887642",
            "title": "Nintendo Switch OLED Model White",
            "html": '<html><body><h1 data-test="product-title">Nintendo Switch OLED Model White</h1><span data-test="product-price">$299.99</span></body></html>',
            "target_price": 280.0
        }
        r3 = await client.post("/api/extension-ingest", json=sample3)
        print("Sample 3 (Target Nintendo Switch):", r3.status_code, r3.json())

if __name__ == "__main__":
    asyncio.run(seed())
