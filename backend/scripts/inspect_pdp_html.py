import asyncio
from curl_cffi.requests import AsyncSession
from bs4 import BeautifulSoup
import re
import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from scripts.audit_all_850_stores import EDGE_WIN_HEADERS

async def test():
    headers = dict(EDGE_WIN_HEADERS)
    headers['referer'] = 'https://www.google.com/'
    url = 'https://www.elgato.com/us/en/p/game-capture-neo'
    async with AsyncSession(impersonate='edge101', verify=False) as s:
        r = await s.get(url, headers=headers, timeout=10, allow_redirects=True)
        print('Elgato status:', r.status_code, 'len:', len(r.text))
        soup = BeautifulSoup(r.text, 'lxml')
        title = soup.find('h1')
        print('Title:', title.get_text().strip() if title else 'No h1')
        # find dollar amounts
        m = re.findall(r'\$\s*([0-9,]+\.[0-9]{2})', r.text)
        print('Dollar matches:', m[:10])
        # find og:image
        og_img = soup.find('meta', property='og:image')
        print('og:image:', og_img.get('content') if og_img else None)
        for img in soup.find_all('img'):
            src = img.get('src') or ''
            if 'product' in src.lower() or 'media' in src.lower() or 'images' in src.lower():
                print('Image:', src)
                break

if __name__ == '__main__':
    asyncio.run(test())
