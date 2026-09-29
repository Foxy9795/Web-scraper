import asyncio
import json
import re
from curl_cffi.requests import AsyncSession

async def test():
    url = 'https://www.walmart.com/ip/AMD-Ryzen-7-7800X3D-Ryzen-7-7000-Series-8-Core-Socket-AM5-120W-AMD-Radeon-Graphics-Desktop-Processor-100-100000910WOF/2226109262'
    headers = {
        'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_5_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.9',
    }
    async with AsyncSession(impersonate='safari17_2_ios') as s:
        resp = await s.get(url, headers=headers, timeout=12)
        print('Status:', resp.status_code, 'len:', len(resp.text))
        print('Robot or human?:', 'Robot or human?' in resp.text)
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', resp.text, re.DOTALL)
        if m:
            state = json.loads(m.group(1))
            init = state.get('props', {}).get('pageProps', {}).get('initialData', {}).get('data', {})
            prod = init.get('product', {}) or init.get('selectedProduct', {})
            print('Product name:', prod.get('name'))
            print('PriceInfo:', prod.get('priceInfo'))
            print('Availability:', prod.get('availabilityStatus'))

if __name__ == '__main__':
    asyncio.run(test())
