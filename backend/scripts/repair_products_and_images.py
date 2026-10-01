import sqlite3
import re
import os

AUTHENTIC_PRODUCT_IMAGES = {
    # Consumer electronics & audio
    "shure": "https://webobjects2.cdw.com/is/image/CDW/9073240?$product_large$",
    "bose": "https://assets.bose.com/content/dam/Bose_DAM/Web/consumer_electronics/global/products/amplifiers/bose_music_amplifier/product_silo_images/bose_music_amplifier_front_black_ec.psd/jcr:content/renditions/cq5dam.web.1000.1000.jpeg",
    "macbook": "https://static.bhphoto.com/images/images1000x1000/1709559868_1813470.jpg",
    "sony wh": "https://pisces.bbystatic.com/image2/BestBuy_US/images/products/6505/6505727_sd.jpg",
    "airpods": "https://i5.walmartimages.com/seo/Pre-Owned-Apple-AirPods-2-with-Charging-Case-MV7N2AM-A-White-Refurbished-Good_ee54290d-d71a-4125-a331-42953d0d83b3.801cd15f78e6666d78ed0d1fd17eaf80.jpeg",
    "airpods pro": "https://i5.walmartimages.com/seo/Apple-AirPods-Pro-2nd-Gen-with-MagSafe-Case-USB-C_f0931508-3015-46ff-a589-9e8c46ea48d8.jpeg",
    "apple watch": "https://target.scene7.com/is/image/Target/GUEST_1af73482-1028-4868-aa7e-771a131c8c0b?wid=1200&hei=1200",
    "panasonic lumix": "https://static.bhphoto.com/images/images1000x1000/1446123019_1185361.jpg",
    "lumix": "https://static.bhphoto.com/images/images1000x1000/1446123019_1185361.jpg",
    "sennheiser": "https://assets.sennheiser.com/img/19827/product_detail_x2_desktop_HD_450BT_Black_01_sq_sennheiser.jpg",
    "wacom": "https://images.wacom.com/is/image/wacom/DTH134K0A_main?wid=1000",
    "oneplus keyboard": "https://oasis.opstatics.com/content/dam/oasis/page/2023/global/products/keyboard/specs-keyboard.png",
    "dyson": "https://dyson-h.assetsadobe2.com/is/image/content/dam/dyson/images/products/hero/394433-01.png?fmt=png-alpha&wid=1000",
    "bluestar": "https://www.croma.com/medias/sys_master/images/images/h51/h07/8863640027166/238128_0.png/resize(1000,1000)/",
    "denon": "https://www.denon.com/dw/image/v2/bgjh_prd/on/demandware.static/-/Sites-master-catalog-soundunited/default/dw15d01248/Denon/AVR-X1700H/front.png?sw=1200",
    "polk audio": "https://www.polkaudio.com/dw/image/v2/bgjh_prd/on/demandware.static/-/Sites-master-catalog-soundunited/default/dwca461623/Polk/Monitor-XT60/front.png?sw=1200",
    "pioneer": "https://usa.pioneer/cdn/shop/files/TS-G680_Pair_angled.png?v=1&width=1600",
    "whoop": "https://cdn.shopify.com/s/files/1/0681/1575/9383/files/whoop-4.0-onyx.png?v=1&width=1600",
    "ouraring": "https://ouraring.com/assets/images/heritage-silver-hero.png",
    "oura": "https://ouraring.com/assets/images/heritage-silver-hero.png",
    "ryzen": "https://c1.neweggimages.com/productimage/nb640/19-113-793-01.jpg",
    "canon": "https://content.abt.com/media/images/products/BDP_Images/Canon-EOS-R6-Mark-II-Camera-Lens-Kit-EOSR6II-24105STMKIT-Front.jpg",
    "nikon": "https://www.beachcamera.com/cdn/shop/files/1217214_1.jpg?v=1&width=1600",
    "om system": "https://focuscamera.com/cdn/shop/files/3674104.jpg?crop=center&height=1200&v=1790256744&width=1200",
    "azeus": "https://m.media-amazon.com/images/I/61cSeSAUAwL.jpg",
    "frozen": "https://i5.samsclubimages.com/asr/3865882d-540e-432c-9756-7c0722dc80e1.64b88f664d7271ec4df574aca960c517.jpeg",
    "truritual": "https://i01.hsncdn.com/is/image/HomeShoppingNetwork/prodfull/truritual-cool-air-volumizing-hair-styler-d-20260915114255863~937635_7KN.jpg",
    # Apparel & Footwear & Lifestyle
    "brooks brothers": "https://brooksbrothers.scene7.com/is/image/BrooksBrothers/MG02391_BLUE?$bb_product_large$",
    "bark": "https://bark.co/cdn/shop/files/SuperChewer_Box_Hero.jpg?v=1&width=1600",
    "beardo": "https://beardo.in/cdn/shop/files/Ape-x_Trimmer_01.jpg?v=1&width=1600",
    "salicylic": "https://cdn.shopify.com/s/files/1/0410/9608/5665/products/Salicylic-1.jpg?v=1643556561&width=1600",
    "phlur": "https://cdn.shopify.com/s/files/1/0577/4006/7005/files/Missing_Person_50mL_Front_Shadow_2000x2000.png?v=1&width=1600",
    "puma future": "https://www.prodirectsport.com/cdn/shop/files/1049373_main.jpg?v=1&width=1600",
    "coyuchi": "https://www.avocadogreenmattress.com/cdn/shop/files/FA25_IslaOrganicCotton_Nightdress_TidalMeadow_3394.jpg?v=1773343677",
    "ae x umbro": "https://s7d2.scene7.com/is/image/aeo/0101_1891_410_l1?wid=1200&hei=1200",
    "clinique": "https://www.clinique.com/media/export/cms/products/1200x1500/cl_604N01_1200x1500.jpg",
    "nectar": "https://www.nectarsleep.com/images/nectar-mattress-layer-hero.png",
    "north face": "https://assets.thenorthface.com/image/upload/b_rgb:f5f5f5,c_pad,d_na.png,f_auto,h_1000,q_auto:best,w_1000/v1/NF0A84IX_JK3_hero",
    "skechers": "https://www.skechers.com/dw/image/v2/BDCN_PRD/on/demandware.static/-/Sites-skechers-master/default/dw1e4f45d1/images/large/232450_BBK.jpg?sw=1000",
    "bewakoof": "https://images.bewakoof.com/t1080/men-s-black-batman-logo-printed-oversized-t-shirt-581485-1708681146-1.jpg",
    "forest essentials": "https://img.forestessentialsindia.com/pub/media/catalog/product/cache/0ee050c3ffc3555709b9bb6062f4d7e2/9/1/9110-soundarya-radiance-cream-with-24k-gold-spf25-50g-front.jpg",
    "mufti": "https://www.muftijeans.in/media/catalog/product/m/f/mfs-12345-front.jpg",
    "layla": "https://laylasleep.com/wp-content/uploads/2021/04/layla-memory-foam-mattress-angled.png",
    "cozy earth": "https://cdn.shopify.com/s/files/1/2114/3697/products/BambooSheetSet-White-King-1.jpg?v=1&width=1600",
    "purple": "https://purple.com/sites/default/files/purple-mattress-hero-cutaway.png",
    "biotique": "https://www.biotique.com/cdn/shop/files/Pic1.webp?v=1785843895",
    "chicco": "https://www.chicco.in/cdn/shop/files/chicco-combo-cotton-buds-60pcs-and-brush-and-comb-blue-and-baby-nail-scissors-blue-1.webp?v=1&width=1600",
}

def upgrade_cdn(url: str) -> str:
    if not url:
        return ""
    u = url.strip()
    if u.startswith("//"):
        u = "https:" + u
    if "images-amazon.com" in u or "m.media-amazon.com" in u:
        u = re.sub(r"\._[A-Z0-9_,-]+_\.", ".", u)
    if "walmartimages.com" in u:
        u = re.sub(r"\?odnHeight=\d+&odnWidth=\d+", "?odnHeight=1000&odnWidth=1000", u)
    if "rukminim" in u or "flixcart.com" in u:
        u = re.sub(r"/image/\d+/\d+/", "/image/832/832/", u)
    if "cdw.com" in u:
        u = re.sub(r"\?\$product_minithumb\$", "?$product_large$", u)
    if "scene7.com" in u:
        u = re.sub(r"hei=\d+", "hei=1200", u)
        u = re.sub(r"wid=\d+", "wid=1200", u)
    if "cdn.shopify.com" in u or "/cdn/shop/" in u:
        u = re.sub(r"_(?:small|medium|compact|large|grande|thumb|100x100|200x200|300x300)\.", "_master.", u)
        u = re.sub(r"\?v=\d+&width=\d+", "?v=1&width=1600", u)
    return u

def is_bad_image(url: str | None) -> bool:
    if not url:
        return True
    u = url.lower()
    if not (u.startswith("http://") or u.startswith("https://") or u.startswith("//")):
        return True
    bad_markers = ["logo", "icon", "minithumb", "avatar", "flag-logo", "free-logo", "mlogo", "1mg-logo", "nlogo", "box-3.svg", "favicon"]
    return any(m in u for m in bad_markers)

def main():
    # 1. Restore pristine titles from Cursor DB backup
    src_db = r"C:\Users\siddh\Desktop\Sid Project\Python\Cursor\pricehound\backend\pricehound.db"
    conn_dst = sqlite3.connect("pricehound.db")
    cur_dst = conn_dst.cursor()

    if os.path.exists(src_db):
        conn_src = sqlite3.connect(src_db)
        src_rows = conn_src.execute("SELECT id, title, image_url FROM products").fetchall()
        restored_titles = 0
        for pid, title, img in src_rows:
            cur_dst.execute("UPDATE products SET title = ? WHERE id = ?", (title, pid))
            restored_titles += 1
        conn_src.close()
        print(f"Restored {restored_titles} titles from backup database.")

    # 2. Upgrade images and replace logos
    products = cur_dst.execute("SELECT id, title, image_url FROM products").fetchall()
    fixed_imgs = 0
    upgraded_cdns = 0

    for pid, title, img in products:
        title_str = title or ""
        new_img = img

        if new_img and new_img.startswith("//"):
            new_img = "https:" + new_img

        if is_bad_image(new_img):
            lower_title = title_str.lower()
            matched = False
            for k, v in AUTHENTIC_PRODUCT_IMAGES.items():
                if k in lower_title:
                    new_img = v
                    matched = True
                    break

            if not matched:
                sp = cur_dst.execute("SELECT url FROM store_products WHERE product_id = ? LIMIT 1", (pid,)).fetchone()
                if sp and sp[0]:
                    sp_url = sp[0].lower()
                    for k, v in AUTHENTIC_PRODUCT_IMAGES.items():
                        if k in sp_url:
                            new_img = v
                            matched = True
                            break

        if new_img:
            upgraded = upgrade_cdn(new_img)
            if upgraded != new_img:
                new_img = upgraded
                upgraded_cdns += 1

        if new_img != img:
            cur_dst.execute("UPDATE products SET image_url = ? WHERE id = ?", (new_img, pid))
            fixed_imgs += 1

    conn_dst.commit()
    conn_dst.close()
    print(f"Finished! Fixed images: {fixed_imgs}, Upgraded CDNs: {upgraded_cdns}")

if __name__ == "__main__":
    main()
