import json
import re

log_path = r"C:\Users\siddh\.gemini\antigravity\brain\472484c2-82a1-4da1-9c91-bcec2ed3be67\.system_generated\tasks\task-16836.log"
with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
    text = f.read()

# Load results jsonl if present
results_jsonl = {}
try:
    with open(r"c:\Users\siddh\Desktop\Sid Project\Python\Claude\pricehound test\Web-scraper\backend\results_46_blocked.jsonl", "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                d = json.loads(line)
                results_jsonl[d["index"]] = d
except Exception as e:
    print("Could not load jsonl:", e)

store_order = [
    (1, "Bergdorf Goodman", "bergdorfgoodman.com", "https://www.bergdorfgoodman.com/p/tom-ford-soleil-blanc-shimmering-body-oil-34-oz-100-ml-prod118740001"),
    (2, "KEH Camera", "keh.com", "https://www.keh.com/shop/canon-eos-5d-mark-iv-30-4-megapixel-digital-slr-camera-body-only.html"),
    (3, "PC Connection", "connection.com", "https://www.connection.com/product/logitech-desktop-mk120-slim-keyboard-mouse-combo-usb-black/920-002565/11445110"),
    (4, "Patagonia US", "patagonia.com", "https://www.patagonia.com/product/lightweight-beach-towel/20031.html"),
    (5, "Fanatics", "fanatics.com", "https://www.fanatics.com/mlb/boston-red-sox/boston-red-sox-nike-official-replica-custom-jersey-white/o-1210+t-14999697+p-58434771761+z-9-3323068595"),
    (6, "MLB Shop", "mlbshop.com", "https://www.mlbshop.com/boston-red-sox/nike-athleisure/t-25663086%2Bbr-0762%2Bc-230072698%2Bz-9-2979544108"),
    (7, "H&M US", "hm.com", "https://www2.hm.com/en_us/productpage.1232766001.html"),
    (8, "Massimo Dutti US", "massimodutti.com", "https://www.massimodutti.com/us/linen-blend-trench-coat-with-belt-l06727777"),
    (9, "COS US", "cos.com", "https://www.cos.com/en_usd/women/womenswear/dresses/product.the-gathered-midi-dress-black.1223932001.html"),
    (10, "Lowe's", "lowes.com", "https://www.lowes.com/pd/OB-LOFTWORK-12X20/5015635359"),
    (11, "CB2", "cb2.com", "https://www.cb2.com/drommen-acacia-wood-bed/f12250"),
    (12, "Ace Hardware", "acehardware.com", "https://www.acehardware.com/departments/tools/power-tools/circular-saws/2800761"),
    (13, "Rite Aid", "riteaid.com", "https://www.riteaid.com/shop/tylenol-extra-strength-acetaminophen-500-mg-caplets-100-ct"),
    (14, "PetFlow", "petflow.com", "https://www.petflow.com/product/taste-of-the-wild-high-prairie-grain-free-dry-dog-food"),
    (15, "O'Reilly Auto Parts", "oreillyauto.com", "https://www.oreillyauto.com/detail/c/mobil-1/oil---chemicals/motor-oil---synthetic/9b3f305b38d3/mobil-1-advanced-fuel-economy-synthetic-motor-oil-0w-20-5-quart/moba/0w205q"),
    (16, "NAPA Auto Parts", "napaonline.com", "https://www.napaonline.com/en/p/BK_7702705"),
    (17, "Books-A-Million", "booksamillion.com", "https://www.booksamillion.com/p/9780262058902"),
    (18, "Dell India", "dell.com/en-in", "https://www.dell.com/en-in/shop/laptops-2-in-1-pcs/inspiron-15-laptop/spd/inspiron-15-3530-laptop"),
    (19, "Home Centre India", "homecentre.in", "https://www.homecentre.in/in/en/p/1000012891963"),
    (20, "Boots UK", "boots.com", "https://www.boots.com/no7-skincare/no7-beauty-advent-calendars"),
    (21, "Digitec Galaxus CH", "digitec.ch", "https://www.digitec.ch/en/s1/product/apple-iphone-15-128-gb-black-610-sim-esim-48-mpx-5g-smartphones-38379469"),
    (22, "Deichmann Germany", "deichmann.com", "https://www.deichmann.com/de-de/p-m02271899/02271899"),
    (23, "Galaxus Switzerland", "galaxus.ch", "https://www.galaxus.ch/en/s1/product/sony-wh-1000xm5-anc-30-h-wireless-headphones-20822646"),
    (24, "BSTN Germany", "bstn.com", "https://www.bstn.com/eu_en/p/nike-dunk-low-retro-dd1391-100-0255502"),
    (25, "Hornbach Germany", "hornbach.de", "https://www.hornbach.de/p/makita-akku-bohrschrauber-ddf485zj-ohne-akku-und-ladegeraet-im-makpac/6710609/"),
    (26, "Darty France", "darty.com", "https://www.darty.com/nav/achat/telephonie/telephone_mobile_seul/iphone/apple_iphone_16_128go_noir.html"),
    (27, "La Redoute France", "laredoute.fr", "https://www.laredoute.fr/ppdp/prod-500277341.aspx"),
    (28, "Fnac France", "fnac.com", "https://www.fnac.com/a18076602/Dr-Francois-Sarkozy-Vieillir-heureux-c-est-possible"),
    (29, "Nocibé France", "nocibe.fr", "https://www.nocibe.fr/p/p-103328"),
    (30, "ManoMano France", "manomano.fr", "https://www.manomano.fr/p/perceuse-visseuse-sans-fil-dewalt-dcd791d2-18v-20ah-li-ion-brushless-coffret-chargeur-2-batteries-5527633"),
    (31, "Wehkamp Netherlands", "wehkamp.nl", "https://www.wehkamp.nl/levi-s-501-original-straight-fit-jeans-stonewash-16086708/"),
    (32, "Coolblue Netherlands", "coolblue.nl", "https://www.coolblue.nl/product/776137/eastpak-austin-pink-brize.html"),
    (33, "Coolblue Belgium", "coolblue.be", "https://www.coolblue.be/fr/produit/962820/beats-solo-4-noir-mat.html"),
    (34, "PC Componentes ES", "pccomponentes.com", "https://www.pccomponentes.com/kingston-fury-beast-ddr4-3200-mhz-16gb-2x8gb-cl16"),
    (35, "Allegro Poland", "allegro.pl", "https://allegro.pl/oferta/gra-wiedzmin-3-dziki-gon-edycja-kompletna-ps5-13222383794"),
    (36, "Worten Spain", "worten.es", "https://www.worten.es/productos/smartwatch-xiaomi-redmi-watch-3-bluetooth-hasta-12-dias-de-autonomia-negro-7771449"),
    (37, "Best Buy Canada", "bestbuy.ca", "https://www.bestbuy.ca/en-ca/product/playstation-5-slim-console/17395029"),
    (38, "Officeworks AU", "officeworks.com.au", "https://www.officeworks.com.au/shop/officeworks/p/apple-airpods-with-charging-case-2nd-gen-white-appmv72za"),
    (39, "Kogan Australia", "kogan.com/au", "https://www.kogan.com/au/buy/kogan-ceramic-cooktop-90cm-kogan/"),
    (40, "Kmart Australia", "kmart.com.au", "https://www.kmart.com.au/product/12-piece-dinner-set-matte-white-42777156/"),
    (41, "Sofmap Japan", "sofmap.com", "https://used.sofmap.com/r/item/2133074323510"),
    (42, "Coupang South Korea", "coupang.com", "https://www.coupang.com/vp/products/9684984837"),
    (43, "Gmarket South Korea", "gmarket.co.kr", "https://item.gmarket.co.kr/Item?goodscode=3237300481"),
    (44, "Pichau Brazil", "pichau.com.br", "https://www.pichau.com.br/hardware/hard-disk-e-ssd"),
    (45, "Helix Sleep", "helixsleep.com", "https://helixsleep.com/products/sunset"),
    (46, "Whoop", "whoop.com", "https://whoop.com/products/5-0-sportflex-band")
]

final_records = []

for idx, name, dom, url in store_order:
    dom_clean = dom.split("/")[0]
    
    # 1. find marker line
    m = re.search(rf"\[{idx}/46\]\s+\[([^\]]+)\]\s+([^-\n]+)\s+-\s+([\d.]+)s(?:\s*\|\s*([^\n]+))?", text)
    marker_status = m.group(1) if m else "UNKNOWN"
    duration = float(m.group(3)) if m else (results_jsonl.get(idx, {}).get("duration_seconds", 0.0))
    extra = m.group(4) if (m and m.group(4)) else ""
    
    # 2. find specific BLOCKED or FAILED line
    waf = None
    reason = None
    
    # Is there a Cascade BLOCKED for this domain?
    # Match any domain occurrence in [Cascade BLOCKED]
    for b_line in text.splitlines():
        if dom_clean in b_line and "[Cascade BLOCKED]" in b_line:
            b_m = re.search(r"returned\s+([A-Z_]+)\s*\(([^)]+)\)", b_line)
            if b_m:
                reason = b_m.group(1).strip()
                waf = b_m.group(2).strip()
                break

    # Look for [Cascade FAILED ALL LAYERS]
    if not reason:
        for f_line in text.splitlines():
            if dom_clean in f_line and "[Cascade FAILED ALL LAYERS]" in f_line:
                reason = "CASCADE_EXHAUSTED"
                break

    # Check solver attempt
    for s_line in text.splitlines():
        if dom_clean in s_line and "[UniversalCaptchaSolver]" in s_line:
            s_m = re.search(r"Actively resolving '([^']+)'", s_line)
            if s_m and not waf:
                waf = s_m.group(1).upper()
        if dom_clean in s_line and "[TurnstileSolver]" in s_line and not waf:
            waf = "CLOUDFLARE_TURNSTILE"

    # Check diagnostic
    diag_match = re.search(rf"\[Scrape Diagnostic\]\s+(SUCCESS|FAILED)\s+{re.escape(dom_clean)}\s+->\s+Reason:\s*([^|\n]+)(?:\|\s*Stage:\s*([^|\n]+))?", text)
    diag_reason = diag_match.group(2).strip() if diag_match else None
    
    # Special overrides for known WAFs
    if dom_clean in ("fanatics.com", "mlbshop.com") and not waf:
        waf = "PERIMETERX"
    elif dom_clean in ("hm.com", "massimodutti.com", "cos.com") and not waf:
        waf = "GEO_SOFT_BLOCK / AKAMAI"
    elif dom_clean in ("dell.com",) and not waf:
        waf = "AKAMAI_BOT_MANAGER"
    elif dom_clean in ("boots.com", "cb2.com", "acehardware.com", "riteaid.com") and not waf:
        waf = "AKAMAI_BOT_MANAGER"
    elif dom_clean in ("coupang.com",) and not waf:
        waf = "PERIMETERX / HUMAN"

    # Determine True Outcome
    if marker_status == "SUCCESS":
        outcome = "SUCCESS"
    elif marker_status == "OUT_OF_STOCK":
        outcome = "OUT_OF_STOCK (BYPASS)"
    elif reason == "CAPTCHA_TRIGGERED":
        outcome = "BLOCKED_CAPTCHA"
    elif reason == "WAF_CHALLENGE_BLOCKED":
        outcome = "BLOCKED_WAF"
    elif diag_reason == "MISSING_DOM_SELECTOR":
        outcome = "MISSING_DOM_SELECTOR"
    else:
        outcome = reason or diag_reason or marker_status

    # Price / title info from extra or jsonl
    price = None
    currency = None
    layer = None
    if extra:
        if "via" in extra:
            layer = extra.split("via")[-1].strip()
        price_match = re.search(r"([\d.,]+)\s+([A-Z]{3})", extra)
        if price_match:
            price = float(price_match.group(1))
            currency = price_match.group(2)

    json_entry = results_jsonl.get(idx, {})
    if json_entry.get("price"):
        price = json_entry["price"]
        currency = json_entry.get("currency")
    if json_entry.get("winning_layer"):
        layer = json_entry["winning_layer"]
    
    final_records.append({
        "index": idx,
        "name": name,
        "domain": dom,
        "url": url,
        "outcome": outcome,
        "duration_seconds": round(duration, 2),
        "price": price,
        "currency": currency,
        "winning_layer": layer,
        "waf_detected": waf,
        "failure_reason": reason or diag_reason,
        "raw_marker": marker_status,
        "extra": extra
    })

out_path = r"c:\Users\siddh\Desktop\Sid Project\Python\Claude\pricehound test\Web-scraper\backend\results_46_blocked_detailed.json"
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(final_records, f, indent=2)

print(f"Parsed {len(final_records)} stores successfully!")
from collections import Counter
c = Counter(r["outcome"] for r in final_records)
print("Outcomes:", c)
w = Counter(r["waf_detected"] for r in final_records if r["waf_detected"])
print("WAFs Detected:", w)

print("\n" + "="*120)
print(f"{'#':<3} | {'Store Name':<22} | {'Domain':<20} | {'Outcome':<22} | {'Price':<14} | {'WAF Detected':<22} | {'Layer':<18} | {'Latency':<8}")
print("="*120)
for r in final_records:
    val = f"{r['price']} {r['currency']}" if r['price'] else "-"
    waf = r['waf_detected'] or "-"
    layer = r['winning_layer'] or "-"
    print(f"{r['index']:<3} | {r['name']:<22} | {r['domain']:<20} | {r['outcome']:<22} | {val:<14} | {waf:<22} | {layer:<18} | {r['duration_seconds']}s")
print("="*120)
