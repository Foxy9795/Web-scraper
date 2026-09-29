import asyncio
import re
import xml.etree.ElementTree as ET
from curl_cffi.requests import AsyncSession

async def test_sitemap_fetch(domain):
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    async with AsyncSession(impersonate='chrome124') as s:
        # Check robots.txt for sitemap
        sitemap_url = f"https://www.{domain}/sitemap.xml"
        try:
            r = await s.get(f"https://www.{domain}/robots.txt", headers=headers, timeout=5)
            for line in r.text.splitlines():
                if line.lower().startswith("sitemap:"):
                    sitemap_url = line.split(":", 1)[1].strip()
                    break
        except Exception:
            pass

        try:
            r = await s.get(sitemap_url, headers=headers, timeout=8)
            urls = re.findall(r'<loc>(https?://[^<]+)</loc>', r.text)
            print(f"Domain {domain} sitemap: {sitemap_url} (status={r.status_code}, urls_found={len(urls)})")
            # If it's a sitemap index (ends in .xml), inspect the first child sitemap
            xml_children = [u for u in urls if u.endswith('.xml') or 'product' in u.lower()]
            if xml_children:
                child = xml_children[0]
                print(f"  Fetching child sitemap {child}...")
                r_child = await s.get(child, headers=headers, timeout=8)
                child_urls = re.findall(r'<loc>(https?://[^<]+)</loc>', r_child.text)
                print(f"  Child sitemap returned {len(child_urls)} URLs. Sample: {child_urls[:2]}")
            else:
                print(f"  Sample URLs: {urls[:2]}")
        except Exception as e:
            print(f"Domain {domain} error: {e}")

async def main():
    domains = ["costco.com", "bjs.com", "kohls.com", "jcpenney.com", "adorama.com", "crutchfield.com", "monoprice.com"]
    for d in domains:
        await test_sitemap_fetch(d)

if __name__ == '__main__':
    asyncio.run(main())
