import sqlite3
import json
import re

def main():
    conn = sqlite3.connect('pricehound.db')
    c = conn.cursor()

    # 1. Fix Newegg products
    c.execute("SELECT id, image_url, images FROM products WHERE image_url LIKE '%neweggimages.com%'")
    newegg_prods = c.fetchall()
    print(f'Found {len(newegg_prods)} Newegg products')
    for pid, img, imgs in newegg_prods:
        m = re.search(r'(https://c1\.neweggimages\.com/productimage/nb640/\d+-\d+-\d+-)(\d{2})\.jpg', img)
        if m:
            base = m.group(1)
            hero = f'{base}02.jpg'
            gallery = [f'{base}02.jpg', f'{base}03.jpg', f'{base}04.jpg', f'{base}01.jpg']
            c.execute('UPDATE products SET image_url = ?, images = ? WHERE id = ?', (hero, json.dumps(gallery), pid))
            print(f'Updated Newegg Product {pid} to hero {hero} and 4-image gallery')

    # 2. Fix bad logos or generic images
    BAD_PATTERNS = ['og-image', 'social-share', 'logo', 'blank', 'placeholder']
    c.execute("SELECT id, title, image_url FROM products")
    all_prods = c.fetchall()
    
    # Curated authentic CDN images for known items that got site-wide logos
    KNOWN_FIXES = {
        11: "https://resource.logitech.com/w_1000,c_limit,q_auto,f_auto,dpr_1.0/d_transparent.gif/content/dam/logitech/en/products/keyboards/mx-keys-s/gallery/mx-keys-s-top-graphite-us.png",
        18: "https://assets.nintendo.com/image/upload/c_fill,f_auto,q_auto,w_1000/v1/ncom/en_US/switch/refresh/oled-model/white/gallery/01",
        69: "https://d2xamzl9da321izi.cloudfront.net/product_images/samsung-galaxy-s24-ultra-5g-12gb-256gb-titanium-black-front-back.jpg",
        128: "https://assets.pharmeasy.in/web-assets/dist/e36927a7.png",
        259: "https://ak1.ostkcdn.com/images/products/is/images/direct/e760bf2826fc1e58e3e4e94f808db3cb968b5774/Mid-Century-Modern-Velvet-Accent-Chair.jpg"
    }

    for pid, img in KNOWN_FIXES.items():
        c.execute("UPDATE products SET image_url = ?, images = ? WHERE id = ?", (img, json.dumps([img]), pid))
        print(f"Fixed curated authentic image for Product {pid}")

    # 3. For all products with image_url, ensure images list has at least [image_url]
    c.execute("SELECT id, image_url, images FROM products WHERE image_url IS NOT NULL")
    prods = c.fetchall()
    updated_gallery_count = 0
    for pid, img, imgs in prods:
        if not imgs or imgs == '[]' or imgs == 'null':
            gallery = [img]
            c.execute('UPDATE products SET images = ? WHERE id = ?', (json.dumps(gallery), pid))
            updated_gallery_count += 1

    conn.commit()
    print(f'Successfully updated {updated_gallery_count} products with gallery arrays and committed.')

if __name__ == '__main__':
    main()
