"""
seed_samples.py — Autonomous High-Fidelity Database Seeder for PriceHound Gen 6.

Seeds the SQLite database directly via SQLAlchemy async session:
  1. Canonical Stores (Amazon US, Best Buy, Newegg, B&H Photo, Walmart, Target).
  2. 7 Multi-Store Products with listings across multiple retailers.
  3. 30-Day Historical Price Points for interactive Chart.js visualization.
  4. Pre-configured Product Groups & Project Bundles:
     - "Ultimate 4K Gaming PC Build" (Split-cart vs Single-store savings)
     - "Studio Audiophile & Video Setup"
  5. Active price drop alerts.
"""

import os
import sys
import asyncio
import random
from datetime import datetime, timedelta, timezone

# Add backend directory to sys.path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "backend"))

from app.core.database import AsyncSessionLocal
from app.main import init_database
from app.models.product import Product
from app.models.store import Store
from app.models.store_product import StoreProduct
from app.models.price_history import PriceHistory
from app.models.product_group import ProductGroup, ProductGroupItem
from app.models.alert import PriceAlert
from app.models.user import User
from app.models.enums import DataSource, StoreTier, StoreStatus
from sqlalchemy import select

CANONICAL_STORES = [
    {"name": "Amazon US", "domain": "amazon.com", "tier": StoreTier.TIER_A, "logo_url": "https://upload.wikimedia.org/wikipedia/commons/a/a9/Amazon_logo.svg"},
    {"name": "Best Buy", "domain": "bestbuy.com", "tier": StoreTier.TIER_A, "logo_url": "https://upload.wikimedia.org/wikipedia/commons/f/f5/Best_Buy_Logo.svg"},
    {"name": "Newegg", "domain": "newegg.com", "tier": StoreTier.TIER_A, "logo_url": "https://upload.wikimedia.org/wikipedia/commons/0/08/Newegg_Logo.svg"},
    {"name": "B&H Photo", "domain": "bhphotovideo.com", "tier": StoreTier.TIER_A, "logo_url": "https://upload.wikimedia.org/wikipedia/commons/e/ec/B%26H_Photo_Video_Logo.svg"},
    {"name": "Walmart", "domain": "walmart.com", "tier": StoreTier.TIER_A, "logo_url": "https://upload.wikimedia.org/wikipedia/commons/c/ca/Walmart_logo.svg"},
    {"name": "Target", "domain": "target.com", "tier": StoreTier.TIER_A, "logo_url": "https://upload.wikimedia.org/wikipedia/commons/9/9a/Target_logo.svg"},
]

SEED_DATA = [
    {
        "title": "AMD Ryzen 7 7800X3D - 8-Core 16-Thread Desktop Processor",
        "category": "PC Components",
        "brand": "AMD",
        "image_url": "https://images.unsplash.com/photo-1591799264318-7e6ef8ddb7ea?w=600&auto=format&fit=crop",
        "target_price": 350.0,
        "listings": [
            {"store": "Newegg", "price": 369.99, "mrp": 449.00, "url": "https://www.newegg.com/p/N82E16819113793", "in_stock": True},
            {"store": "Amazon US", "price": 379.00, "mrp": 449.00, "url": "https://www.amazon.com/dp/B0BTZB7F88", "in_stock": True},
            {"store": "Best Buy", "price": 384.99, "mrp": 449.00, "url": "https://www.bestbuy.com/site/6537004.p", "in_stock": True},
            {"store": "B&H Photo", "price": 389.00, "mrp": 449.00, "url": "https://www.bhphotovideo.com/c/product/1758504", "in_stock": True},
        ]
    },
    {
        "title": "NVIDIA GeForce RTX 4080 Super 16GB GDDR6X Graphics Card",
        "category": "PC Components",
        "brand": "NVIDIA",
        "image_url": "https://images.unsplash.com/photo-1587202372775-e229f172b9d7?w=600&auto=format&fit=crop",
        "target_price": 950.0,
        "listings": [
            {"store": "Best Buy", "price": 999.99, "mrp": 1199.99, "url": "https://www.bestbuy.com/site/6570228.p", "in_stock": True},
            {"store": "Newegg", "price": 1029.99, "mrp": 1199.99, "url": "https://www.newegg.com/p/N82E16814137870", "in_stock": True},
            {"store": "Amazon US", "price": 1049.00, "mrp": 1199.99, "url": "https://www.amazon.com/dp/B0CS3ZXQPD", "in_stock": True},
        ]
    },
    {
        "title": "CORSAIR Vengeance DDR5 RAM 32GB (2x16GB) 6000MHz CL30",
        "category": "PC Components",
        "brand": "Corsair",
        "image_url": "https://images.unsplash.com/photo-1562976540-1502c2145186?w=600&auto=format&fit=crop",
        "target_price": 100.0,
        "listings": [
            {"store": "Newegg", "price": 112.99, "mrp": 139.99, "url": "https://www.newegg.com/p/N82E16820236828", "in_stock": True},
            {"store": "Amazon US", "price": 114.99, "mrp": 139.99, "url": "https://www.amazon.com/dp/B09JGG2G25", "in_stock": True},
            {"store": "Best Buy", "price": 119.99, "mrp": 139.99, "url": "https://www.bestbuy.com/site/6562314.p", "in_stock": True},
        ]
    },
    {
        "title": "Samsung 990 PRO 2TB PCIe 4.0 NVMe Gen4 Internal SSD",
        "category": "Storage",
        "brand": "Samsung",
        "image_url": "https://images.unsplash.com/photo-1597872200969-2b65d56bd16b?w=600&auto=format&fit=crop",
        "target_price": 140.0,
        "listings": [
            {"store": "Amazon US", "price": 149.99, "mrp": 219.99, "url": "https://www.amazon.com/dp/B0BHJJ9Y77", "in_stock": True},
            {"store": "Newegg", "price": 154.99, "mrp": 219.99, "url": "https://www.newegg.com/p/N82E16820147861", "in_stock": True},
            {"store": "Best Buy", "price": 159.99, "mrp": 219.99, "url": "https://www.bestbuy.com/site/6523679.p", "in_stock": True},
        ]
    },
    {
        "title": "Sony WH-1000XM5 Wireless Noise-Canceling Over-Ear Headphones",
        "category": "Audio",
        "brand": "Sony",
        "image_url": "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?w=600&auto=format&fit=crop",
        "target_price": 320.0,
        "listings": [
            {"store": "Best Buy", "price": 348.00, "mrp": 399.99, "url": "https://www.bestbuy.com/site/6505727.p", "in_stock": True},
            {"store": "Amazon US", "price": 348.00, "mrp": 399.99, "url": "https://www.amazon.com/dp/B09XS7JWHH", "in_stock": True},
            {"store": "B&H Photo", "price": 348.00, "mrp": 399.99, "url": "https://www.bhphotovideo.com/c/product/1703875", "in_stock": True},
            {"store": "Target", "price": 399.99, "mrp": 399.99, "url": "https://www.target.com/p/sony-wh1000xm5", "in_stock": True},
        ]
    },
    {
        "title": "Apple MacBook Air 13.6-inch Laptop - M3 Chip, 16GB RAM, 512GB SSD",
        "category": "Laptops",
        "brand": "Apple",
        "image_url": "https://images.unsplash.com/photo-1517336714731-489689fd1ca8?w=600&auto=format&fit=crop",
        "target_price": 1199.0,
        "listings": [
            {"store": "B&H Photo", "price": 1249.00, "mrp": 1399.00, "url": "https://www.bhphotovideo.com/c/product/1813470-REG", "in_stock": True},
            {"store": "Best Buy", "price": 1249.00, "mrp": 1399.00, "url": "https://www.bestbuy.com/site/6565839.p", "in_stock": True},
            {"store": "Amazon US", "price": 1299.00, "mrp": 1399.00, "url": "https://www.amazon.com/dp/B0CX23V25D", "in_stock": True},
        ]
    },
    {
        "title": "Shure SM7B Cardioid Dynamic Vocal Broadcast Microphone",
        "category": "Audio",
        "brand": "Shure",
        "image_url": "https://images.unsplash.com/photo-1590602847861-f357a9332bbc?w=600&auto=format&fit=crop",
        "target_price": 340.0,
        "listings": [
            {"store": "Amazon US", "price": 379.00, "mrp": 399.00, "url": "https://www.amazon.com/dp/B07GCHR52J", "in_stock": True},
            {"store": "B&H Photo", "price": 379.00, "mrp": 399.00, "url": "https://www.bhphotovideo.com/c/product/225820-REG", "in_stock": True},
            {"store": "Best Buy", "price": 399.00, "mrp": 399.00, "url": "https://www.bestbuy.com/site/6429302.p", "in_stock": True},
        ]
    }
]

async def seed():
    print("================================================================")
    print("  🐕 PRICEHOUND GEN 6 — DIRECT DATABASE SEEDER")
    print("================================================================")

    await init_database()

    async with AsyncSessionLocal() as db:
        # 1. Seed Stores
        store_map = {}
        for s in CANONICAL_STORES:
            res = await db.execute(select(Store).where(Store.domain == s["domain"]))
            existing = res.scalar_one_or_none()
            if not existing:
                store_obj = Store(
                    name=s["name"],
                    domain=s["domain"],
                    tier=s["tier"],
                    status=StoreStatus.ACTIVE,
                    logo_url=s["logo_url"]
                )
                db.add(store_obj)
                await db.flush()
                store_map[s["name"]] = store_obj
            else:
                store_map[s["name"]] = existing
        await db.commit()
        print(f"[✓] {len(store_map)} Canonical Stores verified in database.")

        # 1.5 Seed Default User
        res_u = await db.execute(select(User).where(User.email == "admin@pricehound.local"))
        user = res_u.scalar_one_or_none()
        if not user:
            user = User(
                email="admin@pricehound.local",
                hashed_password="insecure_local_dev_hash",
                full_name="Local Administrator",
                is_admin=True,
                preferred_currency="USD"
            )
            db.add(user)
            await db.flush()

        # 2. Seed Products and Listings
        created_products = []
        now = datetime.now(timezone.utc)

        for item in SEED_DATA:
            res = await db.execute(select(Product).where(Product.title == item["title"]))
            prod = res.scalar_one_or_none()

            if not prod:
                prod = Product(
                    title=item["title"],
                    category=item["category"],
                    brand=item["brand"],
                    image_url=item["image_url"]
                )
                db.add(prod)
                await db.flush()
            else:
                prod.category = item["category"]
                prod.brand = item["brand"]
                prod.image_url = item["image_url"]
                await db.flush()

            created_products.append(prod)

            for l in item["listings"]:
                store_obj = store_map.get(l["store"])
                if not store_obj:
                    continue

                res_l = await db.execute(
                    select(StoreProduct).where(
                        StoreProduct.product_id == prod.id,
                        StoreProduct.store_id == store_obj.id
                    )
                )
                sp = res_l.scalar_one_or_none()

                if not sp:
                    sp = StoreProduct(
                        product_id=prod.id,
                        store_id=store_obj.id,
                        url=l["url"],
                        current_price=l["price"],
                        original_price=l["mrp"],
                        currency="USD",
                        in_stock=l["in_stock"],
                        data_source=DataSource.SCRAPED_LIVE,
                        scrape_layer_used="L1_HTTPX",
                        last_scraped_at=now
                    )
                    db.add(sp)
                    await db.flush()

                    # Create 30-day realistic price history points
                    base_price = l["price"]
                    for days_ago in range(30, -1, -3):
                        fluctuation = random.uniform(-0.05, 0.08)
                        hist_price = round(base_price * (1.0 + fluctuation), 2)
                        if days_ago == 0:
                            hist_price = base_price

                        hist_time = now - timedelta(days=days_ago)
                        ph = PriceHistory(
                            store_product_id=sp.id,
                            price=hist_price,
                            currency="USD",
                            data_source=DataSource.SCRAPED_LIVE,
                            recorded_at=hist_time
                        )
                        db.add(ph)

            # Add Alert
            res_a = await db.execute(select(PriceAlert).where(PriceAlert.product_id == prod.id, PriceAlert.user_id == user.id))
            if not res_a.scalar_one_or_none():
                alert = PriceAlert(
                    user_id=user.id,
                    product_id=prod.id,
                    target_price=item["target_price"],
                    alert_type="TARGET_PRICE",
                    is_active=True
                )
                db.add(alert)

            print(f"  [✓] Seeded Product #{prod.id}: '{prod.title[:45]}...'")

        await db.commit()

        # 3. Seed Product Groups / Project Bundles
        res_g1 = await db.execute(select(ProductGroup).where(ProductGroup.name == "Ultimate 4K Gaming PC Build"))
        g1 = res_g1.scalar_one_or_none()
        if not g1:
            g1 = ProductGroup(
                name="Ultimate 4K Gaming PC Build",
                description="High-end AM5 Zen 4 + RTX 4080 Super workstation build with split-cart multi-store optimization.",
                target_budget=1600.00,
                icon="Cpu",
                color="#10b981"
            )
            db.add(g1)
            await db.flush()

        # Link PC components
        pc_prods = (await db.execute(select(Product).where(Product.category.in_(["PC Components", "Storage"])))).scalars().all()
        for p in pc_prods:
            item_exists = (await db.execute(select(ProductGroupItem).where(ProductGroupItem.group_id == g1.id, ProductGroupItem.product_id == p.id))).scalar_one_or_none()
            if not item_exists:
                db.add(ProductGroupItem(group_id=g1.id, product_id=p.id))
        print(f"[✓] Linked {len(pc_prods)} parts into '{g1.name}'")

        res_g2 = await db.execute(select(ProductGroup).where(ProductGroup.name == "Studio Audiophile & Video Setup"))
        g2 = res_g2.scalar_one_or_none()
        if not g2:
            g2 = ProductGroup(
                name="Studio Audiophile & Video Setup",
                description="Premium broadcast audio recording and editing suite.",
                target_budget=1900.00,
                icon="Headphones",
                color="#3b82f6"
            )
            db.add(g2)
            await db.flush()

        # Link Audio & Laptop products
        audio_prods = (await db.execute(select(Product).where(Product.category.in_(["Audio", "Laptops"])))).scalars().all()
        for p in audio_prods:
            item_exists = (await db.execute(select(ProductGroupItem).where(ProductGroupItem.group_id == g2.id, ProductGroupItem.product_id == p.id))).scalar_one_or_none()
            if not item_exists:
                db.add(ProductGroupItem(group_id=g2.id, product_id=p.id))
        print(f"[✓] Linked {len(audio_prods)} parts into '{g2.name}'")

        await db.commit()

    print("\n================================================================")
    print("  🎉 DATABASE SEEDING COMPLETED SUCCESSFULLY!")
    print("  - Frontend Dashboard: http://localhost:3000")
    print("  - Project Bundles:   http://localhost:3000/groups")
    print("  - Store Matrix:      http://localhost:3000/stores")
    print("================================================================\n")

if __name__ == "__main__":
    asyncio.run(seed())
