import re
import urllib.parse
from enum import Enum
from typing import Dict, List, Optional, Any
from app.models.enums import StoreTier, CountryCode

# Canonical store metadata definition for 800+ global & regional enterprise retailers
CANONICAL_STORES: List[Dict[str, Any]] = [
    {"name": "Amazon US", "domain": "amazon.com", "slug": "amazon-us-amazon-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Walmart", "domain": "walmart.com", "slug": "walmart-walmart-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Target", "domain": "target.com", "slug": "target-target-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Costco US", "domain": "costco.com", "slug": "costco-us-costco-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Sam's Club", "domain": "samsclub.com", "slug": "sam-s-club-samsclub-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "BJ's Wholesale Club", "domain": "bjs.com", "slug": "bj-s-wholesale-club-bjs-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "eBay US", "domain": "ebay.com", "slug": "ebay-us-ebay-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Kohl's", "domain": "kohls.com", "slug": "kohl-s-kohls-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Macy's", "domain": "macys.com", "slug": "macy-s-macys-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Nordstrom", "domain": "nordstrom.com", "slug": "nordstrom-nordstrom-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Nordstrom Rack", "domain": "nordstromrack.com", "slug": "nordstrom-rack-nordstromrack-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Bloomingdale's", "domain": "bloomingdales.com", "slug": "bloomingdale-s-bloomingdales-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Saks Fifth Avenue", "domain": "saksfifthavenue.com", "slug": "saks-fifth-avenue-saksfifthavenue-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Neiman Marcus", "domain": "neimanmarcus.com", "slug": "neiman-marcus-neimanmarcus-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Bergdorf Goodman", "domain": "bergdorfgoodman.com", "slug": "bergdorf-goodman-bergdorfgoodman-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Dillard's", "domain": "dillards.com", "slug": "dillard-s-dillards-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Belk", "domain": "belk.com", "slug": "belk-belk-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "JCPenney", "domain": "jcpenney.com", "slug": "jcpenney-jcpenney-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Bed Bath & Beyond", "domain": "bedbathandbeyond.com", "slug": "bed-bath-beyond-bedbathandbeyond-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Overstock", "domain": "overstock.com", "slug": "overstock-overstock-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "QVC", "domain": "qvc.com", "slug": "qvc-qvc-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "HSN", "domain": "hsn.com", "slug": "hsn-hsn-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Woot", "domain": "woot.com", "slug": "woot-woot-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Big Lots", "domain": "biglots.com", "slug": "big-lots-biglots-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Best Buy", "domain": "bestbuy.com", "slug": "best-buy-bestbuy-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Newegg", "domain": "newegg.com", "slug": "newegg-newegg-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "B&H Photo Video", "domain": "bhphotovideo.com", "slug": "b-h-photo-video-bhphotovideo-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Micro Center", "domain": "microcenter.com", "slug": "micro-center-microcenter-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Apple Store US", "domain": "apple.com", "slug": "apple-store-us-apple-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Dell US", "domain": "dell.com", "slug": "dell-us-dell-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Lenovo US", "domain": "lenovo.com", "slug": "lenovo-us-lenovo-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "HP Store US", "domain": "hp.com", "slug": "hp-store-us-hp-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Samsung US", "domain": "samsung.com", "slug": "samsung-us-samsung-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Sony US", "domain": "sony.com", "slug": "sony-us-sony-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Adorama", "domain": "adorama.com", "slug": "adorama-adorama-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Crutchfield", "domain": "crutchfield.com", "slug": "crutchfield-crutchfield-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Monoprice", "domain": "monoprice.com", "slug": "monoprice-monoprice-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Abt Electronics", "domain": "abt.com", "slug": "abt-electronics-abt-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Electronic Express", "domain": "electronicexpress.com", "slug": "electronic-express-electronicexpress-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Beach Camera", "domain": "beachcamera.com", "slug": "beach-camera-beachcamera-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "BuyDig", "domain": "buydig.com", "slug": "buydig-buydig-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Focus Camera", "domain": "focuscamera.com", "slug": "focus-camera-focuscamera-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "KEH Camera", "domain": "keh.com", "slug": "keh-camera-keh-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "MPB US", "domain": "mpb.com", "slug": "mpb-us-mpb-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "CDW", "domain": "cdw.com", "slug": "cdw-cdw-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "PC Connection", "domain": "connection.com", "slug": "pc-connection-connection-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Insight US", "domain": "insight.com", "slug": "insight-us-insight-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Asus US Store", "domain": "shop.asus.com", "slug": "asus-us-store-shop-asus-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Acer US Store", "domain": "store.acer.com", "slug": "acer-us-store-store-acer-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "MSI US Store", "domain": "us-store.msi.com", "slug": "msi-us-store-us-store-msi-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Razer US Store", "domain": "razer.com", "slug": "razer-us-store-razer-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Corsair US Store", "domain": "corsair.com", "slug": "corsair-us-store-corsair-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Logitech US", "domain": "logitech.com", "slug": "logitech-us-logitech-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Logitech G", "domain": "logitechg.com", "slug": "logitech-g-logitechg-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "SteelSeries US", "domain": "steelseries.com", "slug": "steelseries-us-steelseries-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "HyperX US", "domain": "hyperx.com", "slug": "hyperx-us-hyperx-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "NZXT", "domain": "nzxt.com", "slug": "nzxt-nzxt-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Elgato", "domain": "elgato.com", "slug": "elgato-elgato-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Anker US", "domain": "anker.com", "slug": "anker-us-anker-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Belkin US", "domain": "belkin.com", "slug": "belkin-us-belkin-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Satechi", "domain": "satechi.net", "slug": "satechi-satechi-net", "country": CountryCode.US, "tier": StoreTier.TIER_C},
    {"name": "Bose US", "domain": "bose.com", "slug": "bose-us-bose-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Sonos US", "domain": "sonos.com", "slug": "sonos-us-sonos-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Sennheiser US", "domain": "sennheiser-hearing.com", "slug": "sennheiser-us-sennheiser-hearing-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Audio-Technica US", "domain": "audio-technica.com", "slug": "audio-technica-us-audio-technica-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "JBL US", "domain": "jbl.com", "slug": "jbl-us-jbl-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "GameStop", "domain": "gamestop.com", "slug": "gamestop-gamestop-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "PlayStation Direct US", "domain": "direct.playstation.com", "slug": "playstation-direct-us-direct-playstation-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Xbox Gear Shop", "domain": "gear.xbox.com", "slug": "xbox-gear-shop-gear-xbox-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Nintendo Store US", "domain": "store.nintendo.com", "slug": "nintendo-store-us-store-nintendo-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Steam Store", "domain": "store.steampowered.com", "slug": "steam-store-store-steampowered-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Epic Games Store", "domain": "store.epicgames.com", "slug": "epic-games-store-store-epicgames-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "GOG.com", "domain": "gog.com", "slug": "gog-com-gog-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Blizzard Gear Store", "domain": "gear.blizzard.com", "slug": "blizzard-gear-store-gear-blizzard-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Bethesda Gear Store", "domain": "gear.bethesda.net", "slug": "bethesda-gear-store-gear-bethesda-net", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Ubisoft Store", "domain": "store.ubisoft.com", "slug": "ubisoft-store-store-ubisoft-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Riot Games Merch", "domain": "merch.riotgames.com", "slug": "riot-games-merch-merch-riotgames-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Secretlab US", "domain": "secretlab.co", "slug": "secretlab-us-secretlab-co", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Noblechairs US", "domain": "noblechairs.com", "slug": "noblechairs-us-noblechairs-com", "country": CountryCode.US, "tier": StoreTier.TIER_C},
    {"name": "Fanatical", "domain": "fanatical.com", "slug": "fanatical-fanatical-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Green Man Gaming", "domain": "greenmangaming.com", "slug": "green-man-gaming-greenmangaming-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Humble Bundle", "domain": "humblebundle.com", "slug": "humble-bundle-humblebundle-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Hot Topic", "domain": "hottopic.com", "slug": "hot-topic-hottopic-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "BoxLunch", "domain": "boxlunch.com", "slug": "boxlunch-boxlunch-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "FYE", "domain": "fye.com", "slug": "fye-fye-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Nike US", "domain": "nike.com", "slug": "nike-us-nike-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Adidas US", "domain": "adidas.com", "slug": "adidas-us-adidas-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Puma US", "domain": "puma.com", "slug": "puma-us-puma-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Under Armour US", "domain": "underarmour.com", "slug": "under-armour-us-underarmour-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Lululemon US", "domain": "lululemon.com", "slug": "lululemon-us-lululemon-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Athleta", "domain": "athleta.gap.com", "slug": "athleta-athleta-gap-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Gymshark US", "domain": "gymshark.com", "slug": "gymshark-us-gymshark-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Alo Yoga", "domain": "aloyoga.com", "slug": "alo-yoga-aloyoga-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Vuori", "domain": "vuoriclothing.com", "slug": "vuori-vuoriclothing-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "New Balance US", "domain": "newbalance.com", "slug": "new-balance-us-newbalance-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Asics US", "domain": "asics.com", "slug": "asics-us-asics-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "NOBULL", "domain": "nobullproject.com", "slug": "nobull-nobullproject-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Brooks Running US", "domain": "brooksrunning.com", "slug": "brooks-running-us-brooksrunning-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Hoka US", "domain": "hoka.com", "slug": "hoka-us-hoka-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "On Running US", "domain": "on.com", "slug": "on-running-us-on-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Stance", "domain": "stance.com", "slug": "stance-stance-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Reebok US", "domain": "reebok.com", "slug": "reebok-us-reebok-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Vans US", "domain": "vans.com", "slug": "vans-us-vans-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Converse US", "domain": "converse.com", "slug": "converse-us-converse-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Foot Locker US", "domain": "footlocker.com", "slug": "foot-locker-us-footlocker-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Champs Sports", "domain": "champssports.com", "slug": "champs-sports-champssports-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Kids Foot Locker", "domain": "kidsfootlocker.com", "slug": "kids-foot-locker-kidsfootlocker-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Finish Line", "domain": "finishline.com", "slug": "finish-line-finishline-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "JD Sports US", "domain": "jdsports.com", "slug": "jd-sports-us-jdsports-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "DSW", "domain": "dsw.com", "slug": "dsw-dsw-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Famous Footwear", "domain": "famousfootwear.com", "slug": "famous-footwear-famousfootwear-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Zappos", "domain": "zappos.com", "slug": "zappos-zappos-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "StockX", "domain": "stockx.com", "slug": "stockx-stockx-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "GOAT", "domain": "goat.com", "slug": "goat-goat-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Flight Club", "domain": "flightclub.com", "slug": "flight-club-flightclub-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Stadium Goods", "domain": "stadiumgoods.com", "slug": "stadium-goods-stadiumgoods-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Dick's Sporting Goods", "domain": "dickssportinggoods.com", "slug": "dick-s-sporting-goods-dickssportinggoods-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Academy Sports + Outdoors", "domain": "academy.com", "slug": "academy-sports-outdoors-academy-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Bass Pro Shops", "domain": "basspro.com", "slug": "bass-pro-shops-basspro-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Cabela's", "domain": "cabelas.com", "slug": "cabela-s-cabelas-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "REI Co-op", "domain": "rei.com", "slug": "rei-co-op-rei-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Backcountry", "domain": "backcountry.com", "slug": "backcountry-backcountry-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Moosejaw", "domain": "moosejaw.com", "slug": "moosejaw-moosejaw-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Sierra (Sierra Trading Post)", "domain": "sierra.com", "slug": "sierra-sierra-trading-post-sierra-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Patagonia US", "domain": "patagonia.com", "slug": "patagonia-us-patagonia-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "The North Face US", "domain": "thenorthface.com", "slug": "the-north-face-us-thenorthface-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Columbia Sportswear US", "domain": "columbia.com", "slug": "columbia-sportswear-us-columbia-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Arc'teryx US", "domain": "arcteryx.com", "slug": "arc-teryx-us-arcteryx-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Salomon US", "domain": "salomon.com", "slug": "salomon-us-salomon-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Merrell US", "domain": "merrell.com", "slug": "merrell-us-merrell-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Timberland US", "domain": "timberland.com", "slug": "timberland-us-timberland-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Dr. Martens US", "domain": "drmartens.com", "slug": "dr-martens-us-drmartens-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Birkenstock US", "domain": "birkenstock.com", "slug": "birkenstock-us-birkenstock-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Chubbies", "domain": "chubbiesshorts.com", "slug": "chubbies-chubbiesshorts-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Skechers US", "domain": "skechers.com", "slug": "skechers-us-skechers-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Clarks US", "domain": "clarksusa.com", "slug": "clarks-us-clarksusa-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Cole Haan", "domain": "colehaan.com", "slug": "cole-haan-colehaan-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Steve Madden", "domain": "stevemadden.com", "slug": "steve-madden-stevemadden-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Aldo US", "domain": "aldoshoes.com", "slug": "aldo-us-aldoshoes-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Fanatics", "domain": "fanatics.com", "slug": "fanatics-fanatics-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "NFL Shop", "domain": "nflshop.com", "slug": "nfl-shop-nflshop-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "NBA Store", "domain": "store.nba.com", "slug": "nba-store-store-nba-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "MLB Shop", "domain": "mlbshop.com", "slug": "mlb-shop-mlbshop-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "NHL Shop", "domain": "shop.nhl.com", "slug": "nhl-shop-shop-nhl-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Zara US", "domain": "zara.com", "slug": "zara-us-zara-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "H&M US", "domain": "hm.com", "slug": "h-m-us-hm-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Uniqlo US", "domain": "uniqlo.com", "slug": "uniqlo-us-uniqlo-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Gap US", "domain": "gap.com", "slug": "gap-us-gap-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Old Navy", "domain": "oldnavy.gap.com", "slug": "old-navy-oldnavy-gap-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Banana Republic", "domain": "bananarepublic.gap.com", "slug": "banana-republic-bananarepublic-gap-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Abercrombie & Fitch", "domain": "abercrombie.com", "slug": "abercrombie-fitch-abercrombie-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Hollister Co.", "domain": "hollisterco.com", "slug": "hollister-co-hollisterco-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "American Eagle Outfitters", "domain": "ae.com", "slug": "american-eagle-outfitters-ae-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Aerie", "domain": "ae.com/aerie", "slug": "aerie-ae-com-aerie", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Urban Outfitters", "domain": "urbanoutfitters.com", "slug": "urban-outfitters-urbanoutfitters-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Anthropologie", "domain": "anthropologie.com", "slug": "anthropologie-anthropologie-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Free People", "domain": "freepeople.com", "slug": "free-people-freepeople-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "ASOS US", "domain": "asos.com", "slug": "asos-us-asos-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Revolve", "domain": "revolve.com", "slug": "revolve-revolve-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "FWRD", "domain": "fwrd.com", "slug": "fwrd-fwrd-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "SSENSE US", "domain": "ssense.com", "slug": "ssense-us-ssense-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Farfetch US", "domain": "farfetch.com", "slug": "farfetch-us-farfetch-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Net-a-Porter US", "domain": "net-a-porter.com", "slug": "net-a-porter-us-net-a-porter-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Mr Porter US", "domain": "mrporter.com", "slug": "mr-porter-us-mrporter-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Mytheresa US", "domain": "mytheresa.com", "slug": "mytheresa-us-mytheresa-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Shopbop", "domain": "shopbop.com", "slug": "shopbop-shopbop-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Mango US", "domain": "mango.com", "slug": "mango-us-mango-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "COS US", "domain": "cos.com", "slug": "cos-us-cos-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "& Other Stories", "domain": "stories.com", "slug": "other-stories-stories-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Arket US", "domain": "arket.com", "slug": "arket-us-arket-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Massimo Dutti US", "domain": "massimodutti.com", "slug": "massimo-dutti-us-massimodutti-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Levi's US", "domain": "levi.com", "slug": "levi-s-us-levi-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Wrangler US", "domain": "wrangler.com", "slug": "wrangler-us-wrangler-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Lee Jeans US", "domain": "lee.com", "slug": "lee-jeans-us-lee-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Calvin Klein US", "domain": "calvinklein.us", "slug": "calvin-klein-us-calvinklein-us", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Tommy Hilfiger US", "domain": "usa.tommy.com", "slug": "tommy-hilfiger-us-usa-tommy-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Ralph Lauren US", "domain": "ralphlauren.com", "slug": "ralph-lauren-us-ralphlauren-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Brooks Brothers", "domain": "brooksbrothers.com", "slug": "brooks-brothers-brooksbrothers-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "J.Crew", "domain": "jcrew.com", "slug": "j-crew-jcrew-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "J.Crew Factory", "domain": "factory.jcrew.com", "slug": "j-crew-factory-factory-jcrew-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Madewell", "domain": "madewell.com", "slug": "madewell-madewell-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Express", "domain": "express.com", "slug": "express-express-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Forever 21", "domain": "forever21.com", "slug": "forever-21-forever21-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "PacSun", "domain": "pacsun.com", "slug": "pacsun-pacsun-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Tillys", "domain": "tillys.com", "slug": "tillys-tillys-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Zumiez", "domain": "zumiez.com", "slug": "zumiez-zumiez-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Buckle", "domain": "buckle.com", "slug": "buckle-buckle-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Chico's", "domain": "chicos.com", "slug": "chico-s-chicos-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "White House Black Market", "domain": "whitehouseblackmarket.com", "slug": "white-house-black-market-whitehouseblackmarket-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Torrid", "domain": "torrid.com", "slug": "torrid-torrid-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Lane Bryant", "domain": "lanebryant.com", "slug": "lane-bryant-lanebryant-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Talbots", "domain": "talbots.com", "slug": "talbots-talbots-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "The Home Depot", "domain": "homedepot.com", "slug": "the-home-depot-homedepot-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Lowe's", "domain": "lowes.com", "slug": "lowe-s-lowes-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Wayfair", "domain": "wayfair.com", "slug": "wayfair-wayfair-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "AllModern", "domain": "allmodern.com", "slug": "allmodern-allmodern-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Joss & Main", "domain": "jossandmain.com", "slug": "joss-main-jossandmain-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Birch Lane", "domain": "birchlane.com", "slug": "birch-lane-birchlane-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Perigold", "domain": "perigold.com", "slug": "perigold-perigold-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "IKEA US", "domain": "ikea.com", "slug": "ikea-us-ikea-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Pottery Barn", "domain": "potterybarn.com", "slug": "pottery-barn-potterybarn-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Pottery Barn Kids", "domain": "potterybarnkids.com", "slug": "pottery-barn-kids-potterybarnkids-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "PBteen", "domain": "pbteen.com", "slug": "pbteen-pbteen-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "West Elm", "domain": "westelm.com", "slug": "west-elm-westelm-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Williams Sonoma", "domain": "williams-sonoma.com", "slug": "williams-sonoma-williams-sonoma-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Crate & Barrel", "domain": "crateandbarrel.com", "slug": "crate-barrel-crateandbarrel-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "CB2", "domain": "cb2.com", "slug": "cb2-cb2-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Restoration Hardware (RH)", "domain": "rh.com", "slug": "restoration-hardware-rh-rh-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Ethan Allen", "domain": "ethanallen.com", "slug": "ethan-allen-ethanallen-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Ashley Furniture", "domain": "ashleyfurniture.com", "slug": "ashley-furniture-ashleyfurniture-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Rooms To Go", "domain": "roomstogo.com", "slug": "rooms-to-go-roomstogo-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "La-Z-Boy", "domain": "la-z-boy.com", "slug": "la-z-boy-la-z-boy-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Raymour & Flanigan", "domain": "raymourflanigan.com", "slug": "raymour-flanigan-raymourflanigan-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Pier 1", "domain": "pier1.com", "slug": "pier-1-pier1-com", "country": CountryCode.US, "tier": StoreTier.TIER_C},
    {"name": "World Market", "domain": "worldmarket.com", "slug": "world-market-worldmarket-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Sur La Table", "domain": "surlatable.com", "slug": "sur-la-table-surlatable-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Build.com (Ferguson)", "domain": "build.com", "slug": "build-com-ferguson-build-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Menards", "domain": "menards.com", "slug": "menards-menards-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Ace Hardware", "domain": "acehardware.com", "slug": "ace-hardware-acehardware-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Stanley 1913", "domain": "stanley1913.com", "slug": "stanley-1913-stanley1913-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Harbor Freight Tools", "domain": "harborfreight.com", "slug": "harbor-freight-tools-harborfreight-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Fellow Products", "domain": "fellowproducts.com", "slug": "fellow-products-fellowproducts-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Grainger", "domain": "grainger.com", "slug": "grainger-grainger-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Tractor Supply Co.", "domain": "tractorsupply.com", "slug": "tractor-supply-co-tractorsupply-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Casper Sleep", "domain": "casper.com", "slug": "casper-sleep-casper-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Purple Mattress", "domain": "purple.com", "slug": "purple-mattress-purple-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Nectar Sleep", "domain": "nectarsleep.com", "slug": "nectar-sleep-nectarsleep-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Saatva", "domain": "saatva.com", "slug": "saatva-saatva-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Tuft & Needle", "domain": "tuftandneedle.com", "slug": "tuft-needle-tuftandneedle-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Sephora US", "domain": "sephora.com", "slug": "sephora-us-sephora-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Ulta Beauty", "domain": "ulta.com", "slug": "ulta-beauty-ulta-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "CVS Pharmacy", "domain": "cvs.com", "slug": "cvs-pharmacy-cvs-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Walgreens", "domain": "walgreens.com", "slug": "walgreens-walgreens-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Rite Aid", "domain": "riteaid.com", "slug": "rite-aid-riteaid-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Bath & Body Works", "domain": "bathandbodyworks.com", "slug": "bath-body-works-bathandbodyworks-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "The Body Shop US", "domain": "thebodyshop.com", "slug": "the-body-shop-us-thebodyshop-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "L'Occitane US", "domain": "loccitane.com", "slug": "l-occitane-us-loccitane-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Kiehl's US", "domain": "kiehls.com", "slug": "kiehl-s-us-kiehls-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "MAC Cosmetics US", "domain": "maccosmetics.com", "slug": "mac-cosmetics-us-maccosmetics-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Clinique US", "domain": "clinique.com", "slug": "clinique-us-clinique-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Est\u00e9e Lauder US", "domain": "esteelauder.com", "slug": "est-e-lauder-us-esteelauder-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Lanc\u00f4me US", "domain": "lancome-usa.com", "slug": "lanc-me-us-lancome-usa-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Glossier", "domain": "glossier.com", "slug": "glossier-glossier-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Fenty Beauty", "domain": "fentybeauty.com", "slug": "fenty-beauty-fentybeauty-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Rare Beauty", "domain": "rarebeauty.com", "slug": "rare-beauty-rarebeauty-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "ColourPop", "domain": "colourpop.com", "slug": "colourpop-colourpop-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Morphe", "domain": "morphe.com", "slug": "morphe-morphe-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "e.l.f. Cosmetics", "domain": "elfcosmetics.com", "slug": "e-l-f-cosmetics-elfcosmetics-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Sally Beauty", "domain": "sallybeauty.com", "slug": "sally-beauty-sallybeauty-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Dermstore", "domain": "dermstore.com", "slug": "dermstore-dermstore-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "iHerb US", "domain": "iherb.com", "slug": "iherb-us-iherb-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "GNC", "domain": "gnc.com", "slug": "gnc-gnc-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "The Vitamin Shoppe", "domain": "vitaminshoppe.com", "slug": "the-vitamin-shoppe-vitaminshoppe-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Chewy", "domain": "chewy.com", "slug": "chewy-chewy-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Petco", "domain": "petco.com", "slug": "petco-petco-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "PetSmart", "domain": "petsmart.com", "slug": "petsmart-petsmart-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "PetFlow", "domain": "petflow.com", "slug": "petflow-petflow-com", "country": CountryCode.US, "tier": StoreTier.TIER_C},
    {"name": "BarkBox", "domain": "barkbox.com", "slug": "barkbox-barkbox-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "AutoZone", "domain": "autozone.com", "slug": "autozone-autozone-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Advance Auto Parts", "domain": "advanceautoparts.com", "slug": "advance-auto-parts-advanceautoparts-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "O'Reilly Auto Parts", "domain": "oreillyauto.com", "slug": "o-reilly-auto-parts-oreillyauto-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "NAPA Auto Parts", "domain": "napaonline.com", "slug": "napa-auto-parts-napaonline-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "RockAuto", "domain": "rockauto.com", "slug": "rockauto-rockauto-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Tire Rack", "domain": "tirerack.com", "slug": "tire-rack-tirerack-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Discount Tire", "domain": "discounttire.com", "slug": "discount-tire-discounttire-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "CarParts.com", "domain": "carparts.com", "slug": "carparts-com-carparts-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Barnes & Noble", "domain": "barnesandnoble.com", "slug": "barnes-noble-barnesandnoble-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Books-A-Million", "domain": "booksamillion.com", "slug": "books-a-million-booksamillion-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "ThriftBooks", "domain": "thriftbooks.com", "slug": "thriftbooks-thriftbooks-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "AbeBooks", "domain": "abebooks.com", "slug": "abebooks-abebooks-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Etsy US", "domain": "etsy.com", "slug": "etsy-us-etsy-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Michaels", "domain": "michaels.com", "slug": "michaels-michaels-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Hobby Lobby", "domain": "hobbylobby.com", "slug": "hobby-lobby-hobbylobby-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Staples US", "domain": "staples.com", "slug": "staples-us-staples-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Office Depot / OfficeMax", "domain": "officedepot.com", "slug": "office-depot-officemax-officedepot-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Lego Store US", "domain": "lego.com", "slug": "lego-store-us-lego-com", "country": CountryCode.US, "tier": StoreTier.TIER_A},
    {"name": "Amazon India", "domain": "amazon.in", "slug": "amazon-india-amazon-in", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Flipkart", "domain": "flipkart.com", "slug": "flipkart-flipkart-com", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Myntra", "domain": "myntra.com", "slug": "myntra-myntra-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Ajio", "domain": "ajio.com", "slug": "ajio-ajio-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Ajio Luxe", "domain": "luxe.ajio.com", "slug": "ajio-luxe-luxe-ajio-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Tata CLiQ", "domain": "tatacliq.com", "slug": "tata-cliq-tatacliq-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Tata CLiQ Luxury", "domain": "luxury.tatacliq.com", "slug": "tata-cliq-luxury-luxury-tatacliq-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "JioMart", "domain": "jiomart.com", "slug": "jiomart-jiomart-com", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Meesho", "domain": "meesho.com", "slug": "meesho-meesho-com", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Snapdeal", "domain": "snapdeal.com", "slug": "snapdeal-snapdeal-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "ShopClues", "domain": "shopclues.com", "slug": "shopclues-shopclues-com", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "Shopsy (Flipkart)", "domain": "shopsy.in", "slug": "shopsy-flipkart-shopsy-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Indiamart", "domain": "indiamart.com", "slug": "indiamart-indiamart-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "TradeIndia", "domain": "tradeindia.com", "slug": "tradeindia-tradeindia-com", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "Moglix", "domain": "moglix.com", "slug": "moglix-moglix-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Industry Buying", "domain": "industrybuying.com", "slug": "industry-buying-industrybuying-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Croma", "domain": "croma.com", "slug": "croma-croma-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Reliance Digital", "domain": "reliancedigital.in", "slug": "reliance-digital-reliancedigital-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Vijay Sales", "domain": "vijaysales.com", "slug": "vijay-sales-vijaysales-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Poorvika Mobiles", "domain": "poorvika.com", "slug": "poorvika-mobiles-poorvika-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Pai International", "domain": "paiinternational.in", "slug": "pai-international-paiinternational-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Girias India", "domain": "giriasindia.com", "slug": "girias-india-giriasindia-com", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "boAt Lifestyle", "domain": "boat-lifestyle.com", "slug": "boat-lifestyle-boat-lifestyle-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Noise", "domain": "gonoise.com", "slug": "noise-gonoise-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Fire-Boltt", "domain": "fireboltt.com", "slug": "fire-boltt-fireboltt-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Boult Audio", "domain": "boultaudio.com", "slug": "boult-audio-boultaudio-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Mivi India", "domain": "mivi.in", "slug": "mivi-india-mivi-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Zebronics", "domain": "zebronics.com", "slug": "zebronics-zebronics-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Portronics", "domain": "portronics.com", "slug": "portronics-portronics-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Crossbeats", "domain": "crossbeats.com", "slug": "crossbeats-crossbeats-com", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "Hammer India", "domain": "hammeronline.in", "slug": "hammer-india-hammeronline-in", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "PTron India", "domain": "ptron.in", "slug": "ptron-india-ptron-in", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "Apple Store India", "domain": "apple.com/in", "slug": "apple-store-india-apple-com-in", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Samsung India", "domain": "samsung.com/in", "slug": "samsung-india-samsung-com-in", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "OnePlus India", "domain": "oneplus.in", "slug": "oneplus-india-oneplus-in", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Xiaomi India (Mi)", "domain": "mi.com/in", "slug": "xiaomi-india-mi-mi-com-in", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Realme India", "domain": "realme.com/in", "slug": "realme-india-realme-com-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Oppo India", "domain": "oppo.com/in", "slug": "oppo-india-oppo-com-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Asus India", "domain": "asus.com/in", "slug": "asus-india-asus-com-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Lenovo India", "domain": "lenovo.com/in", "slug": "lenovo-india-lenovo-com-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Dell India", "domain": "dell.com/en-in", "slug": "dell-india-dell-com-en-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "HP India Store", "domain": "hp.com/in-en/shop", "slug": "hp-india-store-hp-com-in-en-shop", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Acer India Store", "domain": "store.acer.com/en-in", "slug": "acer-india-store-store-acer-com-en-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "MD Computers", "domain": "mdcomputers.in", "slug": "md-computers-mdcomputers-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "PrimeABGB", "domain": "primeabgb.com", "slug": "primeabgb-primeabgb-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Vedant Computers", "domain": "vedantcomputers.com", "slug": "vedant-computers-vedantcomputers-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "The IT Depot", "domain": "theitdepot.com", "slug": "the-it-depot-theitdepot-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Nike India", "domain": "nike.in", "slug": "nike-india-nike-in", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Adidas India", "domain": "adidas.co.in", "slug": "adidas-india-adidas-co-in", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Puma India", "domain": "in.puma.com", "slug": "puma-india-in-puma-com", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Reebok India", "domain": "reebok.abfrl.in", "slug": "reebok-india-reebok-abfrl-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Asics India", "domain": "asics.com/in", "slug": "asics-india-asics-com-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Skechers India", "domain": "skechers.in", "slug": "skechers-india-skechers-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Under Armour India", "domain": "underarmour.in", "slug": "under-armour-india-underarmour-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Decathlon India", "domain": "decathlon.in", "slug": "decathlon-india-decathlon-in", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Bata India", "domain": "bata.com/in", "slug": "bata-india-bata-com-in", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Metro Shoes", "domain": "metroshoes.com", "slug": "metro-shoes-metroshoes-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Mochi Shoes", "domain": "mochishoes.com", "slug": "mochi-shoes-mochishoes-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Red Tape India", "domain": "redtape.com", "slug": "red-tape-india-redtape-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Liberty Shoes", "domain": "libertyshoesonline.com", "slug": "liberty-shoes-libertyshoesonline-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Campus Shoes", "domain": "campusshoes.com", "slug": "campus-shoes-campusshoes-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Sparx Shoes (Relaxo)", "domain": "relaxofootwear.com", "slug": "sparx-shoes-relaxo-relaxofootwear-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Paragon Footwear", "domain": "paragonfootwear.com", "slug": "paragon-footwear-paragonfootwear-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Khadim's", "domain": "khadims.com", "slug": "khadim-s-khadims-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Woodland India", "domain": "woodlandworldwide.com", "slug": "woodland-india-woodlandworldwide-com", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Wildcraft India", "domain": "wildcraft.com", "slug": "wildcraft-india-wildcraft-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Lenskart", "domain": "lenskart.com", "slug": "lenskart-lenskart-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Titan Eyeplus", "domain": "titaneyeplus.com", "slug": "titan-eyeplus-titaneyeplus-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Keychron", "domain": "keychron.com", "slug": "keychron-keychron-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Titan India", "domain": "titan.co.in", "slug": "titan-india-titan-co-in", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Fastrack", "domain": "fastrack.in", "slug": "fastrack-fastrack-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Sonata Watches", "domain": "sonatawatches.in", "slug": "sonata-watches-sonatawatches-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Orbitkey", "domain": "orbitkey.com", "slug": "orbitkey-orbitkey-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Helios Watch Store", "domain": "helioswatchstore.com", "slug": "helios-watch-store-helioswatchstore-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Zivame", "domain": "zivame.com", "slug": "zivame-zivame-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Clovia", "domain": "clovia.com", "slug": "clovia-clovia-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Enamor", "domain": "enamor.co.in", "slug": "enamor-enamor-co-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Jockey India", "domain": "jockey.in", "slug": "jockey-india-jockey-in", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Bewakoof", "domain": "bewakoof.com", "slug": "bewakoof-bewakoof-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "The Souled Store", "domain": "thesouledstore.com", "slug": "the-souled-store-thesouledstore-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Snitch", "domain": "snitch.co.in", "slug": "snitch-snitch-co-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Beyoung", "domain": "beyoung.in", "slug": "beyoung-beyoung-in", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "Westside (Tata)", "domain": "westside.com", "slug": "westside-tata-westside-com", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Pantaloons (Aditya Birla)", "domain": "pantaloons.com", "slug": "pantaloons-aditya-birla-pantaloons-com", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Shoppers Stop", "domain": "shoppersstop.com", "slug": "shoppers-stop-shoppersstop-com", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Lifestyle Stores", "domain": "lifestylestores.com", "slug": "lifestyle-stores-lifestylestores-com", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Max Fashion India", "domain": "maxfashion.in", "slug": "max-fashion-india-maxfashion-in", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Fabindia", "domain": "fabindia.com", "slug": "fabindia-fabindia-com", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Manyavar", "domain": "manyavar.com", "slug": "manyavar-manyavar-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Biba India", "domain": "biba.in", "slug": "biba-india-biba-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "W for Woman", "domain": "wforwoman.com", "slug": "w-for-woman-wforwoman-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Aurelia", "domain": "shopforaurelia.com", "slug": "aurelia-shopforaurelia-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Global Desi", "domain": "globaldesi.in", "slug": "global-desi-globaldesi-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "AND India", "domain": "andindia.com", "slug": "and-india-andindia-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Peter England", "domain": "peterengland.abfrl.in", "slug": "peter-england-peterengland-abfrl-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Louis Philippe", "domain": "louisphilippe.abfrl.in", "slug": "louis-philippe-louisphilippe-abfrl-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Van Heusen India", "domain": "vanheusenindia.abfrl.in", "slug": "van-heusen-india-vanheusenindia-abfrl-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Allen Solly", "domain": "allensolly.abfrl.in", "slug": "allen-solly-allensolly-abfrl-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Raymond Next", "domain": "myraymond.com", "slug": "raymond-next-myraymond-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Mufti Jeans", "domain": "muftijeans.in", "slug": "mufti-jeans-muftijeans-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Spykar", "domain": "spykar.com", "slug": "spykar-spykar-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Epomaker", "domain": "epomaker.com", "slug": "epomaker-epomaker-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Killer Jeans", "domain": "killerjeans.com", "slug": "killer-jeans-killerjeans-com", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "Rare Rabbit", "domain": "thehouseofrare.com", "slug": "rare-rabbit-thehouseofrare-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Ketch Online", "domain": "getketch.com", "slug": "ketch-online-getketch-com", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "Nykaa", "domain": "nykaa.com", "slug": "nykaa-nykaa-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Nykaa Man", "domain": "nykaaman.com", "slug": "nykaa-man-nykaaman-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Purplle", "domain": "purplle.com", "slug": "purplle-purplle-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Tira Beauty (Reliance)", "domain": "tirabeauty.com", "slug": "tira-beauty-reliance-tirabeauty-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Mamaearth", "domain": "mamaearth.in", "slug": "mamaearth-mamaearth-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "The Derma Co", "domain": "thedermaco.com", "slug": "the-derma-co-thedermaco-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Aqualogica", "domain": "aqualogica.in", "slug": "aqualogica-aqualogica-in", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "Dr. Sheth's", "domain": "drsheths.com", "slug": "dr-sheth-s-drsheths-com", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "WOW Skin Science", "domain": "buywow.in", "slug": "wow-skin-science-buywow-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Sugar Cosmetics", "domain": "sugarcosmetics.com", "slug": "sugar-cosmetics-sugarcosmetics-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Plum Goodness", "domain": "plumgoodness.com", "slug": "plum-goodness-plumgoodness-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Forest Essentials", "domain": "forestessentialsindia.com", "slug": "forest-essentials-forestessentialsindia-com", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Kama Ayurveda", "domain": "kamaayurveda.in", "slug": "kama-ayurveda-kamaayurveda-in", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Biotique", "domain": "biotique.com", "slug": "biotique-biotique-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Himalaya Wellness", "domain": "himalayawellness.in", "slug": "himalaya-wellness-himalayawellness-in", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Patanjali Ayurved", "domain": "patanjaliayurved.net", "slug": "patanjali-ayurved-patanjaliayurved-net", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Dabur Shop", "domain": "daburshop.com", "slug": "dabur-shop-daburshop-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "mCaffeine", "domain": "mcaffeine.com", "slug": "mcaffeine-mcaffeine-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Minimalist (Be Minimalist)", "domain": "beminimalist.co", "slug": "minimalist-be-minimalist-beminimalist-co", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Dot & Key", "domain": "dotandkey.com", "slug": "dot-key-dotandkey-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Foxtale", "domain": "foxtale.in", "slug": "foxtale-foxtale-in", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "Pilgrim Beauty", "domain": "discoverpilgrim.com", "slug": "pilgrim-beauty-discoverpilgrim-com", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "Just Herbs", "domain": "justherbs.in", "slug": "just-herbs-justherbs-in", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "Juicy Chemistry", "domain": "juicychemistry.com", "slug": "juicy-chemistry-juicychemistry-com", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "The Man Company", "domain": "themancompany.com", "slug": "the-man-company-themancompany-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Beardo", "domain": "beardo.in", "slug": "beardo-beardo-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Bombay Shaving Company", "domain": "bombayshavingcompany.com", "slug": "bombay-shaving-company-bombayshavingcompany-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Ustraa", "domain": "ustraa.com", "slug": "ustraa-ustraa-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "HealthKart", "domain": "healthkart.com", "slug": "healthkart-healthkart-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "MuscleBlaze", "domain": "muscleblaze.com", "slug": "muscleblaze-muscleblaze-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Fast&Up India", "domain": "fastandup.in", "slug": "fast-up-india-fastandup-in", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "MyProtein India", "domain": "myprotein.co.in", "slug": "myprotein-india-myprotein-co-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Pepperfry", "domain": "pepperfry.com", "slug": "pepperfry-pepperfry-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Urban Ladder", "domain": "urbanladder.com", "slug": "urban-ladder-urbanladder-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Wakefit", "domain": "wakefit.co", "slug": "wakefit-wakefit-co", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Duroflex", "domain": "duroflexworld.com", "slug": "duroflex-duroflexworld-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "The Sleep Company", "domain": "thesleepcompany.in", "slug": "the-sleep-company-thesleepcompany-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Kurl-on", "domain": "kurlon.com", "slug": "kurl-on-kurlon-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "WoodenStreet", "domain": "woodenstreet.com", "slug": "woodenstreet-woodenstreet-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Home Centre India", "domain": "homecentre.in", "slug": "home-centre-india-homecentre-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "HomeTown", "domain": "hometown.in", "slug": "hometown-hometown-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "IKEA India", "domain": "ikea.com/in/en", "slug": "ikea-india-ikea-com-in-en", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "D'Decor", "domain": "ddecor.com", "slug": "d-decor-ddecor-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Spaces Home", "domain": "spaces.in", "slug": "spaces-home-spaces-in", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "FirstCry", "domain": "firstcry.com", "slug": "firstcry-firstcry-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Hopscotch India", "domain": "hopscotch.in", "slug": "hopscotch-india-hopscotch-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Mothercare India", "domain": "mothercare.in", "slug": "mothercare-india-mothercare-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Hamleys India", "domain": "hamleys.in", "slug": "hamleys-india-hamleys-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Chicco India", "domain": "chicco.in", "slug": "chicco-india-chicco-in", "country": CountryCode.IN, "tier": StoreTier.TIER_C},
    {"name": "Netmeds", "domain": "netmeds.com", "slug": "netmeds-netmeds-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Tata 1mg", "domain": "1mg.com", "slug": "tata-1mg-1mg-com", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "PharmEasy", "domain": "pharmeasy.in", "slug": "pharmeasy-pharmeasy-in", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "Apollo Pharmacy", "domain": "apollopharmacy.in", "slug": "apollo-pharmacy-apollopharmacy-in", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Medplus Mart", "domain": "medplusmart.com", "slug": "medplus-mart-medplusmart-com", "country": CountryCode.IN, "tier": StoreTier.TIER_B},
    {"name": "BigBasket", "domain": "bigbasket.com", "slug": "bigbasket-bigbasket-com", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Blinkit (Zomato)", "domain": "blinkit.com", "slug": "blinkit-zomato-blinkit-com", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Zepto", "domain": "zeptonow.com", "slug": "zepto-zeptonow-com", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Swiggy Instamart", "domain": "swiggy.com/instamart", "slug": "swiggy-instamart-swiggy-com-instamart", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "DMart Ready", "domain": "dmart.in", "slug": "dmart-ready-dmart-in", "country": CountryCode.IN, "tier": StoreTier.TIER_A},
    {"name": "Amazon UK", "domain": "amazon.co.uk", "slug": "amazon-uk-amazon-co-uk", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Argos UK", "domain": "argos.co.uk", "slug": "argos-uk-argos-co-uk", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Currys UK", "domain": "currys.co.uk", "slug": "currys-uk-currys-co-uk", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "John Lewis UK", "domain": "johnlewis.com", "slug": "john-lewis-uk-johnlewis-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Marks & Spencer UK", "domain": "marksandspencer.com", "slug": "marks-spencer-uk-marksandspencer-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Next UK", "domain": "next.co.uk", "slug": "next-uk-next-co-uk", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "ASOS UK", "domain": "asos.com/gb", "slug": "asos-uk-asos-com-gb", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Boohoo UK", "domain": "boohoo.com", "slug": "boohoo-uk-boohoo-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "PrettyLittleThing UK", "domain": "prettylittlething.com", "slug": "prettylittlething-uk-prettylittlething-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Gymshark UK", "domain": "uk.gymshark.com", "slug": "gymshark-uk-uk-gymshark-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "JD Sports UK", "domain": "jdsports.co.uk", "slug": "jd-sports-uk-jdsports-co-uk", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Sports Direct UK", "domain": "sportsdirect.com", "slug": "sports-direct-uk-sportsdirect-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Glorious Gaming", "domain": "gloriousgaming.com", "slug": "glorious-gaming-gloriousgaming-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "AO.com UK", "domain": "ao.com", "slug": "ao-com-uk-ao-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Overclockers UK", "domain": "overclockers.co.uk", "slug": "overclockers-uk-overclockers-co-uk", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "NuPhy", "domain": "nuphy.com", "slug": "nuphy-nuphy-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Ebuyer UK", "domain": "ebuyer.com", "slug": "ebuyer-uk-ebuyer-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Box.co.uk", "domain": "box.co.uk", "slug": "box-co-uk-box-co-uk", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Richer Sounds UK", "domain": "richersounds.com", "slug": "richer-sounds-uk-richersounds-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Boots UK", "domain": "boots.com", "slug": "boots-uk-boots-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Superdrug UK", "domain": "superdrug.com", "slug": "superdrug-uk-superdrug-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Lookfantastic UK", "domain": "lookfantastic.com", "slug": "lookfantastic-uk-lookfantastic-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Cult Beauty UK", "domain": "cultbeauty.co.uk", "slug": "cult-beauty-uk-cultbeauty-co-uk", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Space NK UK", "domain": "spacenk.com", "slug": "space-nk-uk-spacenk-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Feelunique UK (Sephora UK)", "domain": "sephora.co.uk", "slug": "feelunique-uk-sephora-uk-sephora-co-uk", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Selfridges UK", "domain": "selfridges.com", "slug": "selfridges-uk-selfridges-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Harrods UK", "domain": "harrods.com", "slug": "harrods-uk-harrods-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Harvey Nichols UK", "domain": "harveynichols.com", "slug": "harvey-nichols-uk-harveynichols-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Liberty London", "domain": "libertylondon.com", "slug": "liberty-london-libertylondon-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Fortnum & Mason", "domain": "fortnumandmason.com", "slug": "fortnum-mason-fortnumandmason-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "B&Q UK", "domain": "diy.com", "slug": "b-q-uk-diy-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Screwfix UK", "domain": "screwfix.com", "slug": "screwfix-uk-screwfix-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Toolstation UK", "domain": "toolstation.com", "slug": "toolstation-uk-toolstation-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Wickes UK", "domain": "wickes.co.uk", "slug": "wickes-uk-wickes-co-uk", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Halfords UK", "domain": "halfords.com", "slug": "halfords-uk-halfords-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Dunelm UK", "domain": "dunelm.com", "slug": "dunelm-uk-dunelm-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "The White Company UK", "domain": "thewhitecompany.com", "slug": "the-white-company-uk-thewhitecompany-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Habitat UK", "domain": "habitat.co.uk", "slug": "habitat-uk-habitat-co-uk", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Made.com", "domain": "made.com", "slug": "made-com-made-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Article", "domain": "article.com", "slug": "article-article-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Burrow", "domain": "burrow.com", "slug": "burrow-burrow-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Waterstones UK", "domain": "waterstones.com", "slug": "waterstones-uk-waterstones-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Foyles UK", "domain": "foyles.co.uk", "slug": "foyles-uk-foyles-co-uk", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Blackwell's UK", "domain": "blackwells.co.uk", "slug": "blackwell-s-uk-blackwells-co-uk", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Floyd Home", "domain": "floydhome.com", "slug": "floyd-home-floydhome-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Smyths Toys UK", "domain": "smythstoys.com/uk", "slug": "smyths-toys-uk-smythstoys-com-uk", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "The Entertainer (TheToyShop)", "domain": "thetoyshop.com", "slug": "the-entertainer-thetoyshop-thetoyshop-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Hamleys UK", "domain": "hamleys.com", "slug": "hamleys-uk-hamleys-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Our Place", "domain": "fromourplace.com", "slug": "our-place-fromourplace-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Evans Cycles UK", "domain": "evanscycles.com", "slug": "evans-cycles-uk-evanscycles-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Pro:Direct Sport UK", "domain": "prodirectsport.com", "slug": "pro-direct-sport-uk-prodirectsport-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Schuh UK", "domain": "schuh.co.uk", "slug": "schuh-uk-schuh-co-uk", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Made In Cookware", "domain": "madeincookware.com", "slug": "made-in-cookware-madeincookware-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Size? UK", "domain": "size.co.uk", "slug": "size-uk-size-co-uk", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Footasylum UK", "domain": "footasylum.com", "slug": "footasylum-uk-footasylum-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "END. Clothing UK", "domain": "endclothing.com", "slug": "end-clothing-uk-endclothing-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Flannels UK", "domain": "flannels.com", "slug": "flannels-uk-flannels-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Cotswold Outdoor UK", "domain": "cotswoldoutdoor.com", "slug": "cotswold-outdoor-uk-cotswoldoutdoor-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Amazon Germany", "domain": "amazon.de", "slug": "amazon-germany-amazon-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Otto Germany", "domain": "otto.de", "slug": "otto-germany-otto-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Zalando Germany", "domain": "zalando.de", "slug": "zalando-germany-zalando-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "MediaMarkt Germany", "domain": "mediamarkt.de", "slug": "mediamarkt-germany-mediamarkt-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Saturn Germany", "domain": "saturn.de", "slug": "saturn-germany-saturn-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Cyberport Germany", "domain": "cyberport.de", "slug": "cyberport-germany-cyberport-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Caseking Germany", "domain": "caseking.de", "slug": "caseking-germany-caseking-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Mindfactory Germany", "domain": "mindfactory.de", "slug": "mindfactory-germany-mindfactory-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Alternate Germany", "domain": "alternate.de", "slug": "alternate-germany-alternate-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Notebooksbilliger (NBB)", "domain": "notebooksbilliger.de", "slug": "notebooksbilliger-nbb-notebooksbilliger-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Conrad Electronic DE", "domain": "conrad.de", "slug": "conrad-electronic-de-conrad-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Computeruniverse DE", "domain": "computeruniverse.net", "slug": "computeruniverse-de-computeruniverse-net", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Reichelt Elektronik DE", "domain": "reichelt.de", "slug": "reichelt-elektronik-de-reichelt-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Galaxus Germany", "domain": "galaxus.de", "slug": "galaxus-germany-galaxus-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Digitec Galaxus CH", "domain": "digitec.ch", "slug": "digitec-galaxus-ch-digitec-ch", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Galaxus Switzerland", "domain": "galaxus.ch", "slug": "galaxus-switzerland-galaxus-ch", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Tchibo Germany", "domain": "tchibo.de", "slug": "tchibo-germany-tchibo-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Lidl Germany Online", "domain": "lidl.de", "slug": "lidl-germany-online-lidl-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Kaufland Germany", "domain": "kaufland.de", "slug": "kaufland-germany-kaufland-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "BAUR Germany", "domain": "baur.de", "slug": "baur-germany-baur-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Mytheresa Germany", "domain": "mytheresa.com/de-de", "slug": "mytheresa-germany-mytheresa-com-de-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Breuninger Germany", "domain": "breuninger.com", "slug": "breuninger-germany-breuninger-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "About You Germany", "domain": "aboutyou.de", "slug": "about-you-germany-aboutyou-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Bonprix Germany", "domain": "bonprix.de", "slug": "bonprix-germany-bonprix-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Deichmann Germany", "domain": "deichmann.com", "slug": "deichmann-germany-deichmann-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Snipes Germany", "domain": "snipes.com", "slug": "snipes-germany-snipes-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "BSTN Germany", "domain": "bstn.com", "slug": "bstn-germany-bstn-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Solebox Germany", "domain": "solebox.com", "slug": "solebox-germany-solebox-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Afew Store Germany", "domain": "afew-store.com", "slug": "afew-store-germany-afew-store-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_C},
    {"name": "Overkill Shop Berlin", "domain": "overkillshop.com", "slug": "overkill-shop-berlin-overkillshop-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_C},
    {"name": "Douglas Germany", "domain": "douglas.de", "slug": "douglas-germany-douglas-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Flaconi Germany", "domain": "flaconi.de", "slug": "flaconi-germany-flaconi-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Notino Germany", "domain": "notino.de", "slug": "notino-germany-notino-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Rossmann Germany", "domain": "rossmann.de", "slug": "rossmann-germany-rossmann-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "dm-drogerie markt DE", "domain": "dm.de", "slug": "dm-drogerie-markt-de-dm-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "DocMorris Germany", "domain": "docmorris.de", "slug": "docmorris-germany-docmorris-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Shop Apotheke DE", "domain": "shop-apotheke.com", "slug": "shop-apotheke-de-shop-apotheke-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Hornbach Germany", "domain": "hornbach.de", "slug": "hornbach-germany-hornbach-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "OBI Germany", "domain": "obi.de", "slug": "obi-germany-obi-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Toom Baumarkt DE", "domain": "toom.de", "slug": "toom-baumarkt-de-toom-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "H\u00f6ffner Germany", "domain": "hoeffner.de", "slug": "h-ffner-germany-hoeffner-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "XXXLutz Germany", "domain": "xxxlutz.de", "slug": "xxxlutz-germany-xxxlutz-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "M\u00f6bel Kraft DE", "domain": "moebel-kraft.de", "slug": "m-bel-kraft-de-moebel-kraft-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Home24 Germany", "domain": "home24.de", "slug": "home24-germany-home24-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Westwing Germany", "domain": "westwing.de", "slug": "westwing-germany-westwing-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Zooplus Germany", "domain": "zooplus.de", "slug": "zooplus-germany-zooplus-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Fressnapf Germany", "domain": "fressnapf.de", "slug": "fressnapf-germany-fressnapf-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Thalia Germany", "domain": "thalia.de", "slug": "thalia-germany-thalia-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Hugendubel Germany", "domain": "hugendubel.de", "slug": "hugendubel-germany-hugendubel-de", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Amazon France", "domain": "amazon.fr", "slug": "amazon-france-amazon-fr", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Fnac France", "domain": "fnac.com", "slug": "fnac-france-fnac-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Darty France", "domain": "darty.com", "slug": "darty-france-darty-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Cdiscount France", "domain": "cdiscount.com", "slug": "cdiscount-france-cdiscount-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Rue du Commerce FR", "domain": "rueducommerce.fr", "slug": "rue-du-commerce-fr-rueducommerce-fr", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "LDLC France", "domain": "ldlc.com", "slug": "ldlc-france-ldlc-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Materiel.net France", "domain": "materiel.net", "slug": "materiel-net-france-materiel-net", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Boulanger France", "domain": "boulanger.com", "slug": "boulanger-france-boulanger-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "La Redoute France", "domain": "laredoute.fr", "slug": "la-redoute-france-laredoute-fr", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "ManoMano France", "domain": "manomano.fr", "slug": "manomano-france-manomano-fr", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Fractal Design", "domain": "fractal-design.com", "slug": "fractal-design-fractal-design-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Castorama France", "domain": "castorama.fr", "slug": "castorama-france-castorama-fr", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Brico D\u00e9p\u00f4t France", "domain": "bricodepot.fr", "slug": "brico-d-p-t-france-bricodepot-fr", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Maisons du Monde FR", "domain": "maisonsdumonde.com", "slug": "maisons-du-monde-fr-maisonsdumonde-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Conforama France", "domain": "conforama.fr", "slug": "conforama-france-conforama-fr", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Decathlon France", "domain": "decathlon.fr", "slug": "decathlon-france-decathlon-fr", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Sephora France", "domain": "sephora.fr", "slug": "sephora-france-sephora-fr", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Marionnaud France", "domain": "marionnaud.fr", "slug": "marionnaud-france-marionnaud-fr", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Nocib\u00e9 France", "domain": "nocibe.fr", "slug": "nocib-france-nocibe-fr", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Bol.com Netherlands", "domain": "bol.com", "slug": "bol-com-netherlands-bol-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Coolblue Netherlands", "domain": "coolblue.nl", "slug": "coolblue-netherlands-coolblue-nl", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Coolblue Belgium", "domain": "coolblue.be", "slug": "coolblue-belgium-coolblue-be", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Wehkamp Netherlands", "domain": "wehkamp.nl", "slug": "wehkamp-netherlands-wehkamp-nl", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "De Bijenkorf NL", "domain": "debijenkorf.nl", "slug": "de-bijenkorf-nl-debijenkorf-nl", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Amazon Netherlands", "domain": "amazon.nl", "slug": "amazon-netherlands-amazon-nl", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Amazon Spain", "domain": "amazon.es", "slug": "amazon-spain-amazon-es", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "El Corte Ingl\u00e9s ES", "domain": "elcorteingles.es", "slug": "el-corte-ingl-s-es-elcorteingles-es", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "PC Componentes ES", "domain": "pccomponentes.com", "slug": "pc-componentes-es-pccomponentes-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Worten Spain", "domain": "worten.es", "slug": "worten-spain-worten-es", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "MediaMarkt Spain", "domain": "mediamarkt.es", "slug": "mediamarkt-spain-mediamarkt-es", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Amazon Italy", "domain": "amazon.it", "slug": "amazon-italy-amazon-it", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Unieuro Italy", "domain": "unieuro.it", "slug": "unieuro-italy-unieuro-it", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "ePRICE Italy", "domain": "eprice.it", "slug": "eprice-italy-eprice-it", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Euronics Italy", "domain": "euronics.it", "slug": "euronics-italy-euronics-it", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Zalando Italy", "domain": "zalando.it", "slug": "zalando-italy-zalando-it", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Yoox Italy", "domain": "yoox.com", "slug": "yoox-italy-yoox-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Rinascente Italy", "domain": "rinascente.it", "slug": "rinascente-italy-rinascente-it", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Allegro Poland", "domain": "allegro.pl", "slug": "allegro-poland-allegro-pl", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Morele.net Poland", "domain": "morele.net", "slug": "morele-net-poland-morele-net", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Media Expert Poland", "domain": "mediaexpert.pl", "slug": "media-expert-poland-mediaexpert-pl", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Thermal Grizzly", "domain": "thermal-grizzly.com", "slug": "thermal-grizzly-thermal-grizzly-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "eMAG Romania", "domain": "emag.ro", "slug": "emag-romania-emag-ro", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Alza Czech Republic", "domain": "alza.cz", "slug": "alza-czech-republic-alza-cz", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Mall.cz Czech", "domain": "mall.cz", "slug": "mall-cz-czech-mall-cz", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Amazon Canada", "domain": "amazon.ca", "slug": "amazon-canada-amazon-ca", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Best Buy Canada", "domain": "bestbuy.ca", "slug": "best-buy-canada-bestbuy-ca", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Canadian Tire", "domain": "canadiantire.ca", "slug": "canadian-tire-canadiantire-ca", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Walmart Canada", "domain": "walmart.ca", "slug": "walmart-canada-walmart-ca", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Simons Canada", "domain": "simons.ca", "slug": "simons-canada-simons-ca", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Memory Express CA", "domain": "memoryexpress.com", "slug": "memory-express-ca-memoryexpress-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Schiit Audio", "domain": "schiit.com", "slug": "schiit-audio-schiit-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "JLab Audio", "domain": "jlab.com", "slug": "jlab-audio-jlab-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Costco Canada", "domain": "costco.ca", "slug": "costco-canada-costco-ca", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Shoppers Drug Mart CA", "domain": "shoppersdrugmart.ca", "slug": "shoppers-drug-mart-ca-shoppersdrugmart-ca", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Well.ca Canada", "domain": "well.ca", "slug": "well-ca-canada-well-ca", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Skullcandy", "domain": "skullcandy.com", "slug": "skullcandy-skullcandy-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Sport Chek Canada", "domain": "sportchek.ca", "slug": "sport-chek-canada-sportchek-ca", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Indigo / Chapters CA", "domain": "indigo.ca", "slug": "indigo-chapters-ca-indigo-ca", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Staples Canada", "domain": "staples.ca", "slug": "staples-canada-staples-ca", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Home Depot Canada", "domain": "homedepot.ca", "slug": "home-depot-canada-homedepot-ca", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Rona Canada", "domain": "rona.ca", "slug": "rona-canada-rona-ca", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Kanto Audio", "domain": "kantoaudio.com", "slug": "kanto-audio-kantoaudio-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Golf Town Canada", "domain": "golftown.com", "slug": "golf-town-canada-golftown-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Roots Canada", "domain": "roots.com", "slug": "roots-canada-roots-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Fluance", "domain": "fluance.com", "slug": "fluance-fluance-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Aritzia Canada", "domain": "aritzia.com", "slug": "aritzia-canada-aritzia-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Edifier", "domain": "edifier.com", "slug": "edifier-edifier-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Sephora Canada", "domain": "sephora.com/ca/en", "slug": "sephora-canada-sephora-com-ca-en", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Amazon Australia", "domain": "amazon.com.au", "slug": "amazon-australia-amazon-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "JB Hi-Fi Australia", "domain": "jbhifi.com.au", "slug": "jb-hi-fi-australia-jbhifi-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Harvey Norman AU", "domain": "harveynorman.com.au", "slug": "harvey-norman-au-harveynorman-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "The Good Guys AU", "domain": "thegoodguys.com.au", "slug": "the-good-guys-au-thegoodguys-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Kogan Australia", "domain": "kogan.com/au", "slug": "kogan-australia-kogan-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Kmart Australia", "domain": "kmart.com.au", "slug": "kmart-australia-kmart-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Officeworks AU", "domain": "officeworks.com.au", "slug": "officeworks-au-officeworks-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Creative Labs", "domain": "creative.com", "slug": "creative-labs-creative-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Bluetti", "domain": "bluettipower.com", "slug": "bluetti-bluettipower-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Jackery", "domain": "jackery.com", "slug": "jackery-jackery-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "EcoFlow", "domain": "ecoflow.com", "slug": "ecoflow-ecoflow-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Myer Australia", "domain": "myer.com.au", "slug": "myer-australia-myer-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "David Jones Australia", "domain": "davidjones.com", "slug": "david-jones-australia-davidjones-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Cotton On Australia", "domain": "cottonon.com/au", "slug": "cotton-on-australia-cottonon-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "The Iconic Australia", "domain": "theiconic.com.au", "slug": "the-iconic-australia-theiconic-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "PLE Computers AU", "domain": "ple.com.au", "slug": "ple-computers-au-ple-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Umart Australia", "domain": "umart.com.au", "slug": "umart-australia-umart-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "AnkerWork", "domain": "ankerwork.com", "slug": "ankerwork-ankerwork-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Computer Alliance AU", "domain": "computeralliance.com.au", "slug": "computer-alliance-au-computeralliance-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Focusrite", "domain": "focusrite.com", "slug": "focusrite-focusrite-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Mwave Australia", "domain": "mwave.com.au", "slug": "mwave-australia-mwave-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Centre Com Australia", "domain": "centrecom.com.au", "slug": "centre-com-australia-centrecom-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Shaver Shop Australia", "domain": "shavershop.com.au", "slug": "shaver-shop-australia-shavershop-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Chemist Warehouse AU", "domain": "chemistwarehouse.com.au", "slug": "chemist-warehouse-au-chemistwarehouse-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Priceline Pharmacy AU", "domain": "priceline.com.au", "slug": "priceline-pharmacy-au-priceline-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Mecca Australia", "domain": "mecca.com/en-au", "slug": "mecca-australia-mecca-com-en-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Sephora Australia", "domain": "sephora.com.au", "slug": "sephora-australia-sephora-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Dan Murphy's AU", "domain": "danmurphys.com.au", "slug": "dan-murphy-s-au-danmurphys-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "BWS Australia", "domain": "bws.com.au", "slug": "bws-australia-bws-com-au", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Amazon Japan", "domain": "amazon.co.jp", "slug": "amazon-japan-amazon-co-jp", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Rakuten Ichiba JP", "domain": "rakuten.co.jp", "slug": "rakuten-ichiba-jp-rakuten-co-jp", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Yahoo Shopping Japan", "domain": "shopping.yahoo.co.jp", "slug": "yahoo-shopping-japan-shopping-yahoo-co-jp", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Yodobashi Camera JP", "domain": "yodobashi.com", "slug": "yodobashi-camera-jp-yodobashi-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Bic Camera Japan", "domain": "biccamera.com", "slug": "bic-camera-japan-biccamera-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Sofmap Japan", "domain": "sofmap.com", "slug": "sofmap-japan-sofmap-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Dospara Japan", "domain": "dospara.co.jp", "slug": "dospara-japan-dospara-co-jp", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "e-trend Japan", "domain": "e-trend.co.jp", "slug": "e-trend-japan-e-trend-co-jp", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "DMM.com Japan", "domain": "dmm.com", "slug": "dmm-com-japan-dmm-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Mercari Japan", "domain": "jp.mercari.com", "slug": "mercari-japan-jp-mercari-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "ZOZOTOWN Japan", "domain": "zozo.jp", "slug": "zozotown-japan-zozo-jp", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Uniqlo Japan", "domain": "uniqlo.com/jp", "slug": "uniqlo-japan-uniqlo-com-jp", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "GU Japan", "domain": "gu-global.com/jp", "slug": "gu-japan-gu-global-com-jp", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Muji Japan", "domain": "muji.com/jp", "slug": "muji-japan-muji-com-jp", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Nitori Japan", "domain": "nitori-net.jp", "slug": "nitori-japan-nitori-net-jp", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Loft Japan", "domain": "loft.co.jp", "slug": "loft-japan-loft-co-jp", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Coupang South Korea", "domain": "coupang.com", "slug": "coupang-south-korea-coupang-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Gmarket South Korea", "domain": "gmarket.co.kr", "slug": "gmarket-south-korea-gmarket-co-kr", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "11st South Korea", "domain": "11st.co.kr", "slug": "11st-south-korea-11st-co-kr", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "SSG.COM South Korea", "domain": "ssg.com", "slug": "ssg-com-south-korea-ssg-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Lotte ON South Korea", "domain": "lotteon.com", "slug": "lotte-on-south-korea-lotteon-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Everlane", "domain": "everlane.com", "slug": "everlane-everlane-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Auction South Korea", "domain": "auction.co.kr", "slug": "auction-south-korea-auction-co-kr", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Musinsa South Korea", "domain": "musinsa.com", "slug": "musinsa-south-korea-musinsa-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Olive Young South Korea", "domain": "oliveyoung.co.kr", "slug": "olive-young-south-korea-oliveyoung-co-kr", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Shopee Singapore", "domain": "shopee.sg", "slug": "shopee-singapore-shopee-sg", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Lazada Singapore", "domain": "lazada.sg", "slug": "lazada-singapore-lazada-sg", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Amazon Singapore", "domain": "amazon.sg", "slug": "amazon-singapore-amazon-sg", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Shopee Malaysia", "domain": "shopee.com.my", "slug": "shopee-malaysia-shopee-com-my", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Lazada Malaysia", "domain": "lazada.com.my", "slug": "lazada-malaysia-lazada-com-my", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Shopee Indonesia", "domain": "shopee.co.id", "slug": "shopee-indonesia-shopee-co-id", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Tokopedia Indonesia", "domain": "tokopedia.com", "slug": "tokopedia-indonesia-tokopedia-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "UNTUCKit", "domain": "untuckit.com", "slug": "untuckit-untuckit-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Blibli Indonesia", "domain": "blibli.com", "slug": "blibli-indonesia-blibli-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Shopee Philippines", "domain": "shopee.ph", "slug": "shopee-philippines-shopee-ph", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Lazada Philippines", "domain": "lazada.com.ph", "slug": "lazada-philippines-lazada-com-ph", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Shopee Thailand", "domain": "shopee.co.th", "slug": "shopee-thailand-shopee-co-th", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Central Online Thailand", "domain": "central.co.th", "slug": "central-online-thailand-central-co-th", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Tiki Vietnam", "domain": "tiki.vn", "slug": "tiki-vietnam-tiki-vn", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Mack Weldon", "domain": "mackweldon.com", "slug": "mack-weldon-mackweldon-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Taobao Global", "domain": "world.taobao.com", "slug": "taobao-global-world-taobao-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Tmall Global", "domain": "tmall.com", "slug": "tmall-global-tmall-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Mercado Libre Brazil", "domain": "mercadolivre.com.br", "slug": "mercado-libre-brazil-mercadolivre-com-br", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Amazon Brazil", "domain": "amazon.com.br", "slug": "amazon-brazil-amazon-com-br", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Magazine Luiza (Magalu)", "domain": "magazineluiza.com.br", "slug": "magazine-luiza-magalu-magazineluiza-com-br", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Americanas Brazil", "domain": "americanas.com.br", "slug": "americanas-brazil-americanas-com-br", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Outerknown", "domain": "outerknown.com", "slug": "outerknown-outerknown-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "tentree", "domain": "tentree.com", "slug": "tentree-tentree-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "KaBuM! Brazil", "domain": "kabum.com.br", "slug": "kabum-brazil-kabum-com-br", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Pichau Brazil", "domain": "pichau.com.br", "slug": "pichau-brazil-pichau-com-br", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Terabyteshop Brazil", "domain": "terabyteshop.com.br", "slug": "terabyteshop-brazil-terabyteshop-com-br", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Netshoes Brazil", "domain": "netshoes.com.br", "slug": "netshoes-brazil-netshoes-com-br", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Cotopaxi", "domain": "cotopaxi.com", "slug": "cotopaxi-cotopaxi-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Dafiti Brazil", "domain": "dafiti.com.br", "slug": "dafiti-brazil-dafiti-com-br", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Mercado Libre Mexico", "domain": "mercadolibre.com.mx", "slug": "mercado-libre-mexico-mercadolibre-com-mx", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Amazon Mexico", "domain": "amazon.com.mx", "slug": "amazon-mexico-amazon-com-mx", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Liverpool Mexico", "domain": "liverpool.com.mx", "slug": "liverpool-mexico-liverpool-com-mx", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Topo Designs", "domain": "topodesigns.com", "slug": "topo-designs-topodesigns-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Coppel Mexico", "domain": "coppel.com", "slug": "coppel-mexico-coppel-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Elektra Mexico", "domain": "elektra.mx", "slug": "elektra-mexico-elektra-mx", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Cyberpuerta Mexico", "domain": "cyberpuerta.mx", "slug": "cyberpuerta-mexico-cyberpuerta-mx", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Matador", "domain": "matadorup.com", "slug": "matador-matadorup-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Falabella Chile", "domain": "falabella.com", "slug": "falabella-chile-falabella-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Ripley Chile", "domain": "simple.ripley.cl", "slug": "ripley-chile-simple-ripley-cl", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Paris Chile", "domain": "paris.cl", "slug": "paris-chile-paris-cl", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Noon UAE", "domain": "noon.com", "slug": "noon-uae-noon-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Amazon UAE", "domain": "amazon.ae", "slug": "amazon-uae-amazon-ae", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Amazon Saudi Arabia", "domain": "amazon.sa", "slug": "amazon-saudi-arabia-amazon-sa", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Sharaf DG UAE", "domain": "uae.sharafdg.com", "slug": "sharaf-dg-uae-uae-sharafdg-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Virgin Megastore ME", "domain": "virginmegastore.ae", "slug": "virgin-megastore-me-virginmegastore-ae", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Jarir Bookstore KSA", "domain": "jarir.com", "slug": "jarir-bookstore-ksa-jarir-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "eXtra Stores KSA", "domain": "extra.com", "slug": "extra-stores-ksa-extra-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Namshi Middle East", "domain": "namshi.com", "slug": "namshi-middle-east-namshi-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Ounass Luxury UAE", "domain": "ounass.ae", "slug": "ounass-luxury-uae-ounass-ae", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Jumia Africa", "domain": "jumia.com", "slug": "jumia-africa-jumia-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Takealot South Africa", "domain": "takealot.com", "slug": "takealot-south-africa-takealot-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Incredible Connection ZA", "domain": "incredible.co.za", "slug": "incredible-connection-za-incredible-co-za", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Makro South Africa", "domain": "makro.co.za", "slug": "makro-south-africa-makro-co-za", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Game South Africa", "domain": "game.co.za", "slug": "game-south-africa-game-co-za", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_A},
    {"name": "Superbalist South Africa", "domain": "superbalist.com", "slug": "superbalist-south-africa-superbalist-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Microsoft", "domain": "microsoft.com", "slug": "microsoft-microsoft-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Google Store", "domain": "store.google.com", "slug": "google-store-store-google-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Tesla Shop", "domain": "shop.tesla.com", "slug": "tesla-shop-shop-tesla-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Panasonic Global", "domain": "panasonic.com", "slug": "panasonic-global-panasonic-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Hasselblad", "domain": "hasselblad.com", "slug": "hasselblad-hasselblad-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "GoPro Official", "domain": "gopro.com", "slug": "gopro-official-gopro-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "DJI Store", "domain": "dji.com", "slug": "dji-store-dji-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Insta360", "domain": "insta360.com", "slug": "insta360-insta360-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Garmin US", "domain": "garmin.com", "slug": "garmin-us-garmin-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Polar Electro", "domain": "polar.com", "slug": "polar-electro-polar-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Suunto", "domain": "suunto.com", "slug": "suunto-suunto-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Wahoo Fitness", "domain": "wahoofitness.com", "slug": "wahoo-fitness-wahoofitness-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Whoop", "domain": "whoop.com", "slug": "whoop-whoop-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Oura Ring", "domain": "ouraring.com", "slug": "oura-ring-ouraring-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Withings", "domain": "withings.com", "slug": "withings-withings-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Therabody", "domain": "therabody.com", "slug": "therabody-therabody-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Hyperice", "domain": "hyperice.com", "slug": "hyperice-hyperice-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Peloton", "domain": "onepeloton.com", "slug": "peloton-onepeloton-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "NordicTrack", "domain": "nordictrack.com", "slug": "nordictrack-nordictrack-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Bowflex", "domain": "bowflex.com", "slug": "bowflex-bowflex-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Rogue Fitness", "domain": "roguefitness.com", "slug": "rogue-fitness-roguefitness-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Titan Fitness", "domain": "titan.fitness", "slug": "titan-fitness-titan-fitness", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Rep Fitness", "domain": "repfitness.com", "slug": "rep-fitness-repfitness-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Concept2", "domain": "concept2.com", "slug": "concept2-concept2-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Hydrow", "domain": "hydrow.com", "slug": "hydrow-hydrow-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Tonal", "domain": "tonal.com", "slug": "tonal-tonal-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Eight Sleep", "domain": "eightsleep.com", "slug": "eight-sleep-eightsleep-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Sleep Number", "domain": "sleepnumber.com", "slug": "sleep-number-sleepnumber-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Tempur-Pedic", "domain": "tempurpedic.com", "slug": "tempur-pedic-tempurpedic-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Sealy", "domain": "sealy.com", "slug": "sealy-sealy-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Serta", "domain": "serta.com", "slug": "serta-serta-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Simmons Beautyrest", "domain": "beautyrest.com", "slug": "simmons-beautyrest-beautyrest-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Stearns & Foster", "domain": "stearnsandfoster.com", "slug": "stearns-foster-stearnsandfoster-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Avocado Green Mattress", "domain": "avocadogreenmattress.com", "slug": "avocado-green-mattress-avocadogreenmattress-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Helix Sleep", "domain": "helixsleep.com", "slug": "helix-sleep-helixsleep-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Birch Living", "domain": "birchliving.com", "slug": "birch-living-birchliving-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Layla Sleep", "domain": "laylasleep.com", "slug": "layla-sleep-laylasleep-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Bear Mattress", "domain": "bearmattress.com", "slug": "bear-mattress-bearmattress-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "WinkBeds", "domain": "winkbeds.com", "slug": "winkbeds-winkbeds-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Amerisleep", "domain": "amerisleep.com", "slug": "amerisleep-amerisleep-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Zoma Sleep", "domain": "zomasleep.com", "slug": "zoma-sleep-zomasleep-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Vaya Sleep", "domain": "vayasleep.com", "slug": "vaya-sleep-vayasleep-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Nest Bedding", "domain": "nestbedding.com", "slug": "nest-bedding-nestbedding-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "PlushBeds", "domain": "plushbeds.com", "slug": "plushbeds-plushbeds-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Brentwood Home", "domain": "brentwoodhome.com", "slug": "brentwood-home-brentwoodhome-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Brooklinen", "domain": "brooklinen.com", "slug": "brooklinen-brooklinen-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Parachute Home", "domain": "parachutehome.com", "slug": "parachute-home-parachutehome-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Boll & Branch", "domain": "bollandbranch.com", "slug": "boll-branch-bollandbranch-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Buffy", "domain": "buffy.co", "slug": "buffy-buffy-co", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Cozy Earth", "domain": "cozyearth.com", "slug": "cozy-earth-cozyearth-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Cariloha", "domain": "cariloha.com", "slug": "cariloha-cariloha-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Gravity Blankets", "domain": "gravityblankets.com", "slug": "gravity-blankets-gravityblankets-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Sonos Official", "domain": "sonos.com/shop", "slug": "sonos-official-sonos-com-shop", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Marshall Headphones", "domain": "marshallheadphones.com", "slug": "marshall-headphones-marshallheadphones-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Bang & Olufsen", "domain": "bang-olufsen.com", "slug": "bang-olufsen-bang-olufsen-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Bowers & Wilkins", "domain": "bowerswilkins.com", "slug": "bowers-wilkins-bowerswilkins-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Master & Dynamic", "domain": "masterdynamic.com", "slug": "master-dynamic-masterdynamic-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Devialet", "domain": "devialet.com", "slug": "devialet-devialet-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "KEF Audio", "domain": "kef.com", "slug": "kef-audio-kef-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Polk Audio", "domain": "polkaudio.com", "slug": "polk-audio-polkaudio-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Definitive Technology", "domain": "definitivetechnology.com", "slug": "definitive-technology-definitivetechnology-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Denon", "domain": "denon.com", "slug": "denon-denon-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Marantz", "domain": "marantz.com", "slug": "marantz-marantz-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Pioneer Audio", "domain": "pioneerelectronics.com", "slug": "pioneer-audio-pioneerelectronics-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "NAD Electronics", "domain": "nadelectronics.com", "slug": "nad-electronics-nadelectronics-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Cambridge Audio", "domain": "cambridgeaudio.com", "slug": "cambridge-audio-cambridgeaudio-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Shure", "domain": "shure.com", "slug": "shure-shure-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Audio-Technica Global", "domain": "audio-technica.com/en-us", "slug": "audio-technica-global-audio-technica-com-en-us", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Beyerdynamic", "domain": "beyerdynamic.com", "slug": "beyerdynamic-beyerdynamic-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Grado Labs", "domain": "gradolabs.com", "slug": "grado-labs-gradolabs-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Audeze", "domain": "audeze.com", "slug": "audeze-audeze-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Nomadgoods", "domain": "nomadgoods.com", "slug": "nomadgoods-nomadgoods-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Fifinemic", "domain": "fifinemic.com", "slug": "fifinemic-fifinemic-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Meletrix", "domain": "meletrix.com", "slug": "meletrix-meletrix-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Marinelayer", "domain": "marinelayer.com", "slug": "marinelayer-marinelayer-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Undefeated", "domain": "undefeated.com", "slug": "undefeated-undefeated-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Snipesusa", "domain": "snipesusa.com", "slug": "snipesusa-snipesusa-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Belenka", "domain": "belenka.com", "slug": "belenka-belenka-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Carawayhome", "domain": "carawayhome.com", "slug": "carawayhome-carawayhome-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Spinn", "domain": "spinn.com", "slug": "spinn-spinn-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Enlightenedequipment", "domain": "enlightenedequipment.com", "slug": "enlightenedequipment-enlightenedequipment-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Ekster", "domain": "ekster.com", "slug": "ekster-ekster-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "July", "domain": "july.com", "slug": "july-july-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Dagnedover", "domain": "dagnedover.com", "slug": "dagnedover-dagnedover-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Rejuvenation", "domain": "rejuvenation.com", "slug": "rejuvenation-rejuvenation-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Farmacybeauty", "domain": "farmacybeauty.com", "slug": "farmacybeauty-farmacybeauty-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Dollarshaveclub", "domain": "dollarshaveclub.com", "slug": "dollarshaveclub-dollarshaveclub-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Brickellmensproducts", "domain": "brickellmensproducts.com", "slug": "brickellmensproducts-brickellmensproducts-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Roka", "domain": "roka.com", "slug": "roka-roka-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Brewwatches", "domain": "brewwatches.com", "slug": "brewwatches-brewwatches-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Onyxcoffeelab", "domain": "onyxcoffeelab.com", "slug": "onyxcoffeelab-onyxcoffeelab-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Flybyjing", "domain": "flybyjing.com", "slug": "flybyjing-flybyjing-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Westpaw", "domain": "westpaw.com", "slug": "westpaw-westpaw-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Bellsofsteel", "domain": "bellsofsteel.us", "slug": "bellsofsteel-bellsofsteel-us", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Computerorbit", "domain": "computerorbit.com", "slug": "computerorbit-computerorbit-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Vitalydesign", "domain": "vitalydesign.com", "slug": "vitalydesign-vitalydesign-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Sightglasscoffee", "domain": "sightglasscoffee.com", "slug": "sightglasscoffee-sightglasscoffee-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Sonofatailor", "domain": "sonofatailor.com", "slug": "sonofatailor-sonofatailor-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Smithoptics", "domain": "smithoptics.com", "slug": "smithoptics-smithoptics-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Breville", "domain": "breville.com", "slug": "breville-breville-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Livelyroot", "domain": "livelyroot.com", "slug": "livelyroot-livelyroot-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Jarrow", "domain": "jarrow.com", "slug": "jarrow-jarrow-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Maap", "domain": "maap.cc", "slug": "maap-maap-cc", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Dakine", "domain": "dakine.com", "slug": "dakine-dakine-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Rails", "domain": "rails.com", "slug": "rails-rails-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Reiss", "domain": "reiss.com", "slug": "reiss-reiss-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Allbirds", "domain": "allbirds.com", "slug": "allbirds-allbirds-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Fashion Nova", "domain": "fashionnova.com", "slug": "fashion-nova-fashionnova-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Ritual", "domain": "ritual.com", "slug": "ritual-ritual-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Death Wish Coffee", "domain": "deathwishcoffee.com", "slug": "death-wish-coffee-deathwishcoffee-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Magic Spoon", "domain": "magicspoon.com", "slug": "magic-spoon-magicspoon-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Taylor Stitch", "domain": "taylorstitch.com", "slug": "taylor-stitch-taylorstitch-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Chubbies", "domain": "chubbies.com", "slug": "chubbies-chubbies-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Vessi", "domain": "vessi.com", "slug": "vessi-vessi-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Rothys", "domain": "rothys.com", "slug": "rothys-rothys-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Pura Vida Bracelets", "domain": "puravidabracelets.com", "slug": "pura-vida-bracelets-puravidabracelets-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Mvmt Watches", "domain": "mvmt.com", "slug": "mvmt-watches-mvmt-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Native Union", "domain": "nativeunion.com", "slug": "native-union-nativeunion-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Vollebak", "domain": "vollebak.com", "slug": "vollebak-vollebak-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Pipsnacks", "domain": "pipsnacks.com", "slug": "pipsnacks-pipsnacks-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Ugmonk", "domain": "ugmonk.com", "slug": "ugmonk-ugmonk-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Princess Polly", "domain": "us.princesspolly.com", "slug": "princess-polly-us-princesspolly-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Rhode Skin", "domain": "rhodeskin.com", "slug": "rhode-skin-rhodeskin-com", "country": CountryCode.US, "tier": StoreTier.TIER_B},
    {"name": "Nuzest", "domain": "nuzest.com", "slug": "nuzest-nuzest-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Oodie", "domain": "theoodie.com", "slug": "oodie-theoodie-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
    {"name": "Culture Kings", "domain": "culturekings.com", "slug": "culture-kings-culturekings-com", "country": CountryCode.GLOBAL, "tier": StoreTier.TIER_B},
]

# The stores added after the first 850 (researched candidates, DNS-checked: scripts/validate_store_candidates.py -> scripts/build_extra_stores.py) live in a data file so this
# module stays readable. Same shape as the entries above; `category` is the research hint for the vertical classifier.
def _load_extra_stores() -> List[Dict[str, Any]]:
    import json
    import os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "extra_stores.json")
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as fh:
            rows = json.load(fh)
    except (OSError, ValueError):
        return []
    have = {s["domain"] for s in CANONICAL_STORES}
    out: List[Dict[str, Any]] = []
    for r in rows:
        d = str(r.get("domain", "")).strip().lower()
        if not d or d in have:
            continue
        have.add(d)
        country = {"IN": CountryCode.IN, "US": CountryCode.US}.get(str(r.get("country", "")).upper(), CountryCode.GLOBAL)
        out.append({"name": r.get("name") or d, "domain": d, "slug": r.get("slug") or d.replace(".", "-"), "country": country, "tier": StoreTier.TIER_B,
                    "market": str(r.get("country", "")).upper() or None, "category": r.get("category"), "kind": r.get("kind")})
    return out


CANONICAL_STORES.extend(_load_extra_stores())

# Map domain to canonical store definition
_DOMAIN_INDEX: Dict[str, Dict[str, Any]] = {
    store["domain"]: store for store in CANONICAL_STORES
}


def find_store_by_domain(domain: str) -> Optional[Dict[str, Any]]:
    """Finds registered store metadata by domain, stripping www. prefix."""
    clean_domain = (domain or "").lower().removeprefix("www.").strip()
    return _DOMAIN_INDEX.get(clean_domain)


# Universal regex matching analytics, search session provenance, tracking tags, and bot-triggering URL parameters across all global stores
_TRACKING_PARAM_REGEX = re.compile(
    r'^(utm_.*|gclid|gclsrc|dclid|fbclid|msclkid|zanpid|igshid|mc_eid|twclid|yclid|_ga|_gl|_hsenc|_hsmi|'
    r'from|classtype|ref|ref_|qid|sr|sprefix|crid|dib|dib_tag|keywords|orig_site|'
    r'athcpid|athpgid|athcgid|athznid|athena|spia|bffpdpurl|pt|adid|wmlspartner|veh|'
    r'tag|linkcode|ascsubtag|camp|creative|creativeasin|session-id|session-id-time|sessionid)$',
    re.IGNORECASE,
)


def ikea_reshop_offer_fragment(parts) -> str:
    """IKEA UK identifies a branch-specific secondhand offer in its URL fragment."""
    if ((parts.hostname or "").lower().removeprefix("www.") == "ikea.com"
            and parts.path.rstrip("/") == "/gb/en/second-hand/buy-from-ikea"
            and re.fullmatch(r"/[a-z0-9+%-]+/\d+/?", parts.fragment, re.I)):
        return parts.fragment.rstrip("/")
    return ""


def clean_canonical_product_url(url: str) -> str:
    """
    Unwraps ad tracking redirects and purges bot-triggering and search-provenance query parameters.
    Returns a clean, canonical product URL suitable for organic human navigation across all supported stores.
    """
    raw_url = unwrap_tracking_url(url or "")
    if not raw_url:
        return ""
    try:
        parsed = urllib.parse.urlparse(raw_url)
        if not parsed.scheme or not parsed.netloc:
            return raw_url
        qs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=False)
        clean_qs = [(k, v) for k, v in qs if not _TRACKING_PARAM_REGEX.match(k)]
        new_query = urllib.parse.urlencode(clean_qs)
        return urllib.parse.urlunparse(parsed._replace(query=new_query, fragment=ikea_reshop_offer_fragment(parsed)))
    except Exception:
        return raw_url


def unwrap_tracking_url(url: str) -> str:
    """Recursively unwraps ad-tracking redirect wrappers (e.g. Walmart /sp/track, affiliate URLs)."""
    if not url:
        return ""
    parsed = urllib.parse.urlparse(url)
    qs = urllib.parse.parse_qs(parsed.query)
    for k in ["rd", "url", "target", "dest", "destination", "redirect", "u"]:
        if k in qs and qs[k]:
            target_val = urllib.parse.unquote(qs[k][0])
            if target_val.startswith("http://") or target_val.startswith("https://"):
                return unwrap_tracking_url(target_val)
    return url


def extract_domain_from_url(url: str) -> str:
    """Safely extracts the normalized hostname domain from any URL."""
    clean_url = unwrap_tracking_url(url or "")
    parsed = urllib.parse.urlparse(clean_url)
    return (parsed.netloc or "").lower().removeprefix("www.").strip()


# -----------------------------------------------------------------------------
# 850-STORE RETAIL VERTICAL TAXONOMY & INTEL ROUTER
# -----------------------------------------------------------------------------

class StoreVertical(str, Enum):
    HYPERMARKET = "hypermarket"
    ELECTRONICS_COMPUTING = "electronics_computing"
    AUDIO_PHOTO = "audio_photo"
    APPAREL_FOOTWEAR_SPORTS = "apparel_footwear_sports"
    HOME_KITCHEN_APPLIANCES = "home_kitchen_appliances"
    BEAUTY_HEALTH = "beauty_health"
    GAMING_ENTERTAINMENT = "gaming_entertainment"
    AUTO_PARTS = "auto_parts"
    PET_CARE = "pet_care"
    SPECIALTY_D2C = "specialty_d2c"


def classify_store_vertical(store: Dict[str, Any]) -> StoreVertical:
    """Deterministically classifies any of the 850 canonical stores into its primary retail vertical."""
    d = (store.get("domain") or "").lower()
    n = (store.get("name") or "").lower()
    dn = f"{d} {n}"

    hint = {
        "electronics": StoreVertical.ELECTRONICS_COMPUTING, "fashion": StoreVertical.APPAREL_FOOTWEAR_SPORTS, "sports": StoreVertical.APPAREL_FOOTWEAR_SPORTS,
        "home": StoreVertical.HOME_KITCHEN_APPLIANCES, "beauty": StoreVertical.BEAUTY_HEALTH, "health": StoreVertical.BEAUTY_HEALTH,
        "grocery": StoreVertical.HYPERMARKET, "general": StoreVertical.HYPERMARKET, "auto": StoreVertical.AUTO_PARTS, "toys": StoreVertical.GAMING_ENTERTAINMENT,
    }.get(str(store.get("category") or "").lower())      # the research hint of the stores added after the first 850
    if hint is not None:
        return hint

    if any(k in d for k in [
        "amazon.", "walmart.com", "target.com", "costco.", "samsclub.com", "bjs.com", "ebay.",
        "flipkart.com", "bol.com", "otto.de", "rakuten.", "aliexpress.", "temu.com", "woot.com",
        "biglots.com", "qvc.com", "hsn.com", "overstock.com", "argos.co.uk", "tesco.com", "asda.com",
        "carrefour.", "elcorteingles.", "mercadolibre.", "paytm", "snapdeal", "tata-cliq", "tatacliq.com",
        "shopee.", "lazada.", "kohl"
    ]):
        return StoreVertical.HYPERMARKET

    if any(k in dn for k in [
        "bhphoto", "adorama", "focuscamera", "samys", "keh.com", "mpb.com", "crutchfield",
        "audio-technica", "bose", "sonos", "sennheiser", "jbl", "klipsch", "shure", "rode",
        "beyerdynamic", "grado", "audeze", "denon", "marantz", "yamaha", "pioneer", "onkyo",
        "nad", "cambridgeaudio", "polkaudio", "headphones.com", "audio46", "sweetwater", "guitarcenter"
    ]):
        return StoreVertical.AUDIO_PHOTO

    if any(k in dn for k in [
        "bestbuy", "newegg", "microcenter", "monoprice", "abt.com", "electronic", "buydig",
        "cdw.com", "tigerdirect", "connection.com", "insight.com", "asus", "acer", "msi",
        "dell", "hp.com", "lenovo", "samsung", "sony", "apple.com", "corsair", "razer",
        "logitech", "steelseries", "hyperx", "nzxt", "elgato", "anker", "belkin", "satechi",
        "croma", "reliancedigital", "vijaysales", "poorvika", "sangeetha", "comput", "pc",
        "hardware", "overclockers", "ebuyer", "currys", "scan.co.uk", "box.co.uk", "mindfactory",
        "alternate", "caseking", "notebooksbilliger", "mediamarkt", "saturn.de", "ldlc",
        "cybertek", "pccomponentes", "coolmod", "yodobashi", "biccamera", "harveynorman",
        "jbhifi", "binglee", "pbtech", "computex", "mdcomputers", "vedant", "primeabgb",
        "theitdepot", "computehstore", "memoryc", "centralcomputer"
    ]):
        return StoreVertical.ELECTRONICS_COMPUTING

    if any(k in dn for k in [
        "gamestop", "playstation", "xbox", "nintendo", "steam", "gog.com", "epicgames",
        "blizzard", "bethesda", "ubisoft", "riotgames", "secretlab", "noblechairs", "drop.com",
        "fanatical", "greenmangaming", "humblebundle", "lego", "hasbro", "mattel", "hamleys",
        "firstcry", "hopscotch"
    ]):
        return StoreVertical.GAMING_ENTERTAINMENT

    if any(k in dn for k in [
        "nike", "adidas", "puma", "underarmour", "lululemon", "footlocker", "finishline",
        "champs", "jdsports", "dickssportinggoods", "asics", "newbalance", "reebok", "saucony",
        "brooksrunning", "hoka", "on.com", "gymshark", "aloyoga", "nordstrom", "macys",
        "bloomingdales", "saks", "neimanmarcus", "bergdorf", "dillards", "belk", "jcpenney",
        "gap.com", "oldnavy", "banana", "athleta", "zara", "h&m", "hm.com", "uniqlo",
        "mango", "asos", "boohoo", "shein", "urbanoutfitters", "anthropologie", "freepeople",
        "abercrombie", "hollister", "ae.com", "americaneagle", "aerie", "pacsun", "forever21",
        "express.com", "jcrew", "madewell", "levi", "wrangler", "lee.com", "calvinklein",
        "tommy", "ralphlauren", "lacoste", "brooksbrothers", "myntra", "ajio", "nykaafashion",
        "koovs", "bewakoof", "snitch", "souledstore", "vans", "converse", "dsw",
        "famousfootwear", "zappos", "stockx", "goat.com", "flightclub", "stadiumgoods",
        "academy.com", "basspro", "cabelas", "rei.com", "backcountry", "moosejaw",
        "sierra.com", "patagonia", "thenorthface", "columbia.com", "arcteryx", "salomon",
        "merrell", "timberland", "drmartens", "birkenstock", "crocs", "skechers", "clarks",
        "colehaan", "stevemadden", "aldo", "fanatics", "nflshop", "nba.com", "mlbshop",
        "nhl.com", "fabletics", "revolve", "fwrd", "ssense", "farfetch", "net-a-porter",
        "mrporter", "mytheresa", "matchesfashion", "shopbop", "eastdane", "cos.com",
        "stories.com", "arket", "massimodutti", "tillys", "zumiez", "buckle", "chicos",
        "whitehouseblackmarket", "torrid", "lanebryant", "talbots", "ray-ban", "oakley",
        "sunglasshut", "lenskart", "titan", "fastrack", "fossil", "casio", "timex",
        "citizen", "seiko", "tissot", "tanishq", "kalyan", "malabar", "bluestone",
        "caratlane", "giva", "pandora", "swarovski", "tiffany"
    ]):
        return StoreVertical.APPAREL_FOOTWEAR_SPORTS

    if any(k in dn for k in [
        "homedepot", "lowes", "menards", "acehardware", "truevalue", "bedbathandbeyond",
        "williams-sonoma", "potterybarn", "westelm", "crateandbarrel", "cb2", "rh.com",
        "ethanallen", "ashleyfurniture", "roomstogo", "la-z-boy", "raymourflanigan",
        "pier1", "worldmarket", "surlatable", "build.com", "ikea", "wayfair", "allmodern",
        "jossandmain", "birchlane", "perigold", "hayneedle", "kitchenaid", "cuisinart",
        "lecreuset", "staub", "zwilling", "dyson", "sharkclean", "irobot", "bissell",
        "vitamix", "ninja", "instantpot", "breville", "de-longhi", "delonghi", "nespresso",
        "keurig", "yeti", "stanley1913", "hydroflask", "pepperfry", "urbanladder",
        "wakefit", "livspace", "homecentre", "harborfreight", "northerntool", "toolstation",
        "screwfix"
    ]):
        return StoreVertical.HOME_KITCHEN_APPLIANCES

    if any(k in dn for k in [
        "sephora", "ulta", "bathandbodyworks", "lush", "thebodyshop", "maccosmetics",
        "esteelauder", "clinique", "lancome", "kiehls", "origins", "aveda", "bobbibrown",
        "tarte", "toofaced", "fentybeauty", "rarebeauty", "charlottetilbury", "glossier",
        "moroccanoil", "olaplex", "drunkelephant", "paulaschoice", "supergoop", "nykaa",
        "purplle", "sugarcosmetics", "plumgoodness", "mamaearth", "mcaffeine", "wowskinscience",
        "forestessentials", "kamaayurveda", "boots", "superdrug", "lookfantastic",
        "cultbeauty", "spacenk", "feelunique"
    ]):
        return StoreVertical.BEAUTY_HEALTH

    if any(k in dn for k in [
        "autozone", "advanceautoparts", "oreillyauto", "napaonline", "rockauto",
        "carparts", "summitracing", "jegs"
    ]):
        return StoreVertical.AUTO_PARTS

    if any(k in dn for k in [
        "chewy", "petco", "petsmart", "petflow", "pet-supermarket", "petsathome",
        "zooplus", "heads-up-for-tails", "supertails"
    ]):
        return StoreVertical.PET_CARE

    return StoreVertical.SPECIALTY_D2C


# Pre-computed vertical index mapping domain -> StoreVertical
STORE_VERTICAL_MAP: Dict[str, StoreVertical] = {
    store["domain"]: classify_store_vertical(store) for store in CANONICAL_STORES
}


def get_stores_for_verticals(verticals: List[StoreVertical]) -> List[Dict[str, Any]]:
    """Returns all canonical stores matching the specified retail verticals, prioritizing Tier A stores."""
    v_set = set(verticals)
    stores = [s for s in CANONICAL_STORES if STORE_VERTICAL_MAP.get(s["domain"]) in v_set]
    tier_order = {StoreTier.TIER_A: 0, StoreTier.TIER_B: 1, StoreTier.TIER_C: 2}
    return sorted(stores, key=lambda s: tier_order.get(s.get("tier"), 99))


def infer_verticals_from_product(
    title: str,
    category: Optional[str] = None,
    brand: Optional[str] = None
) -> List[StoreVertical]:
    """
    Intelligently infers relevant retail verticals from product metadata.
    Hypermarket (Amazon, Walmart, Target, etc.) is always included for broad universal coverage.
    """
    t_clean = (title or "").lower()
    c_clean = (category or "").lower()
    b_clean = (brand or "").lower()
    full_text = f"{t_clean} {c_clean} {b_clean}"

    verticals = [StoreVertical.HYPERMARKET]

    # Electronics & Hardware
    if any(k in full_text for k in [
        "processor", "cpu", "gpu", "graphics card", "motherboard", "ram", "ddr4", "ddr5",
        "ssd", "nvme", "intel", "amd", "ryzen", "rtx", "gtx", "radeon", "geforce",
        "laptop", "notebook", "desktop", "monitor", "pc", "computer", "keyboard",
        "mouse", "tablet", "ipad", "router", "power supply", "case", "cooler",
        "echo", "dot", "alexa", "smart speaker", "smart home", "fire tv", "fire stick", "kindle"
    ]) or any(k in c_clean for k in ["electron", "comput", "hardware", "tech"]):
        verticals.append(StoreVertical.ELECTRONICS_COMPUTING)

    # Audio & Photography
    if any(k in full_text for k in [
        "headphone", "earbud", "earphone", "headset", "speaker", "audio", "camera", "lens",
        "mirrorless", "dslr", "microphone", "soundbar", "amplifier", "subwoofer", "bose",
        "echo", "dot", "alexa", "smart speaker"
    ]) or any(k in c_clean for k in ["audio", "photo", "camera", "sound"]):
        verticals.append(StoreVertical.AUDIO_PHOTO)
        verticals.append(StoreVertical.ELECTRONICS_COMPUTING)

    # Apparel & Footwear
    if any(k in full_text for k in [
        "shoe", "sneaker", "boot", "cleat", "running", "jacket", "hoodie", "shirt", "pant",
        "short", "t-shirt", "dress", "jeans", "apparel", "clothing", "wear", "sock",
        "nike", "adidas", "puma", "jordan", "under armour", "lululemon"
    ]) or any(k in c_clean for k in ["apparel", "shoe", "clothing", "footwear", "fashion"]):
        verticals.append(StoreVertical.APPAREL_FOOTWEAR_SPORTS)

    # Home & Kitchen Appliances
    if any(k in full_text for k in [
        "cooker", "fryer", "air fryer", "blender", "oven", "microwave", "toaster",
        "vacuum", "refrigerator", "mixer", "grinder", "kettle", "coffee", "espresso",
        "furniture", "drill", "saw", "tool", "mattress", "pillow", "pan", "pot"
    ]) or any(k in c_clean for k in ["home", "kitchen", "appliance", "furniture", "tool"]):
        verticals.append(StoreVertical.HOME_KITCHEN_APPLIANCES)

    # Beauty & Personal Care
    if any(k in full_text for k in [
        "serum", "cream", "lotion", "lipstick", "mascara", "perfume", "fragrance",
        "cleanser", "shampoo", "conditioner", "sunscreen", "moisturizer", "skincare", "makeup"
    ]) or any(k in c_clean for k in ["beauty", "cosmetic", "skincare", "health"]):
        verticals.append(StoreVertical.BEAUTY_HEALTH)

    # Gaming & Consoles
    if any(k in full_text for k in [
        "playstation", "ps5", "ps4", "xbox", "nintendo", "switch", "controller", "joy-con",
        "console", "game", "steam deck", "vr headset", "oculus"
    ]) or any(k in c_clean for k in ["gaming", "game", "console", "toy"]):
        verticals.append(StoreVertical.GAMING_ENTERTAINMENT)
        verticals.append(StoreVertical.ELECTRONICS_COMPUTING)

    # Fallback to general broad discovery if unclassified
    if len(verticals) == 1:
        verticals.extend([
            StoreVertical.ELECTRONICS_COMPUTING,
            StoreVertical.APPAREL_FOOTWEAR_SPORTS,
            StoreVertical.HOME_KITCHEN_APPLIANCES,
            StoreVertical.SPECIALTY_D2C
        ])

    # Deduplicate while preserving order
    seen = set()
    result = []
    for v in verticals:
        if v not in seen:
            seen.add(v)
            result.append(v)
    return result


ASSET_EXT_RE = re.compile(r"\.(?:ico|png|jpe?g|gif|webp|svg|avif|woff2?|ttf|otf|eot|css|js|map|json|xml|gz|zip|pdf|txt|mp4|webm|mp3)$", re.I)
_NON_PRODUCT_SEGMENTS = frozenset({
    "product-category", "product-archive", "product-tag", "demandware.store",   # WooCommerce archives; Salesforce Commerce service endpoints
    "about", "about-us", "brands", "brand", "plp", "lp", "language", "api", "sitemap", "help", "support", "contact", "contact-us",
    "blog", "stories", "story", "stores", "store-locator", "gift-cards", "giftcards", "careers", "policies", "privacy", "terms",
    "returns", "shipping", "faq", "customer-care", "customer-service", "help-center", "helpcenter", "engagement", "news", "press", "wishlist", "sale", "deals", "new-arrivals", "login", "register", "stylist",
    "cat", "category", "categories", "catalog", "legal", "storelocator", "store-locator", "landing", "content", "discover", "features", "nxt_builder",
    "pharmacy", "terms-of-use", "csr", "accessibility", "community", "locations", "careers",
    "c", "collection", "curated", "label-campaign", "promosi", "event", "events", "information", "pages", "static", "public", "customer", "session",
    "shared-board", "blogs", "article", "articles", "post", "posts", "campaign", "campaigns", "inspiration", "lookbook", "magazine", "journal", "ideas", "advice", "learn", "guides", "reviews",
})
# Slugs that name a policy / legal / editorial page ("return-refund-and-cancellation", "zalando-informativa-sulla-privacy", "csr-and-whistle-blower-policy").
_POLICY_SLUG_RE = re.compile(r"(?:^|[-_])(?:privacy|policy|policies|terms|refund|cancellation|datenschutz|informativa|whistle|faq|cookie|cookies|sitemap|careers|blog|article|lp)(?:[-_.]|$)", re.I)
_PRODUCT_MARKER_SEGMENTS = frozenset({"product", "products", "p", "pd", "pdp", "dp", "item", "items", "ip", "prod", "detail", "buy",
                                        "produkt", "produto", "produit", "producto", "articolo", "artikel"})   # the singular word for "product" in German / Portuguese / French / Spanish / Italian

# Stores whose product URLs have one known shape. When the host matches, that shape decides (the generic heuristics below let their
# category and brand pages through, e.g. tatacliq.com/reebok-online/reebok-black-sports-shoes or croma.com/zeb-store/b/...).
# Path patterns are matched against the lower-cased "path?query".
_STORE_PDP_RULES = tuple((re.compile(h), re.compile(p)) for h, p in (
    (r"(?:^|\.)tatacliq\.com$", r"/p-mp\d+"),
    (r"(?:^|\.)croma\.com$", r"/p/\d+"),
    (r"(?:^|\.)ajio\.com$", r"/p/[0-9a-z_]+"),
    (r"(?:^|\.)jiomart\.com$", r"/(?:p|product)/"),
    (r"(?:^|\.)nykaa(?:fashion)?\.com$", r"/p/\d+"),
    (r"(?:^|\.)meesho\.com$", r"/p/[0-9a-z]+"),
    (r"(?:^|\.)snapdeal\.com$", r"/product/"),
    (r"(?:^|\.)shopsy\.in$", r"/p/itm[0-9a-z]+|pid="),
    (r"(?:^|\.)paytmmall\.com$", r"-pdp"),
    (r"(?:^|\.)1mg\.com$", r"^/(?:drugs|otc)/"),
    (r"(?:^|\.)apollopharmacy\.in$", r"^/(?:otc|medicine)/"),
    (r"(?:^|\.)firstcry\.com$", r"/product-detail"),
    (r"(?:^|\.)ikea\.com$", r"/p/[a-z0-9-]+-[s]?\d{8}"),
    (r"(?:^|\.)costco\.com$", r"\.product\.\d+\.html"),
    (r"(?:^|\.)nike\.com$", r"/t/[^/]+/[a-z0-9]{2,}-?[a-z0-9]*"),
    (r"(?:^|\.)lowes\.com$", r"/pd/"),
    (r"(?:^|\.)wayfair\.(?:com|ca|co\.uk|de)$", r"/pdp/"),
    (r"(?:^|\.)homedepot\.(?:com|ca)$", r"/p(?:roduct)?/"),
    (r"(?:^|\.)hm\.com$", r"productpage\.\d+\.html"),
    (r"(?:^|\.)next\.co\.uk$", r"/style/"),
    (r"(?:^|\.)rei\.com$", r"/product/\d+"),
    (r"(?:^|\.)macys\.com$", r"/shop/product/"),
    (r"(?:^|\.)asos\.com$", r"/prd/\d+"),
    (r"(?:^|\.)etsy\.com$", r"/listing/\d+"),
    (r"(?:^|\.)argos\.co\.uk$", r"/product/\d+"),
    (r"(?:^|\.)johnlewis\.com$", r"/p\d+"),
    (r"(?:^|\.)bol\.com$", r"/p/"),
    (r"(?:^|\.)otto\.de$", r"/p/"),
    (r"(?:^|\.)coupang\.com$", r"/vp/products/\d+"),
    (r"(?:^|\.)mercadoli(?:vre|bre)\.com(?:\.[a-z]{2})?$", r"ml[a-z]-?\d{6,}"),
    (r"(?:^|\.)noon\.com$", r"/p/?$|/p/?\?"),
    (r"(?:^|\.)lazada\.(?:sg|com\.my|com\.ph|co\.th|co\.id|vn)$", r"/products/.*-i\d+"),
    (r"(?:^|\.)shopee\.(?:sg|com\.my|co\.id|ph|co\.th|vn|com\.br|tw)$", r"-i\.\d+\.\d+|/product/\d+/\d+"),
    (r"(?:^|\.)dell\.com$", r"/(?:spd|pd)/"),
    (r"(?:^|\.)decathlon\.(?:in|fr|co\.uk|de|es|it|com)$", r"/p/"),
    (r"(?:^|\.)shoppersstop\.com$", r"/p-[a-z0-9]+"),
    (r"(?:^|\.)(?:lifestylestores|homecentre|maxfashion)\.(?:com|in)$", r"/p/\d+"),
    (r"(?:^|\.)puma\.com$", r"/pd/"),
    (r"(?:^|\.)zalando\.[a-z.]+$", r"/[a-z0-9-]+-[a-z0-9]{9}-[a-z0-9]{3}\.html$"),
    (r"(?:^|\.)liverpool\.com\.mx$", r"/pdp/"),
    (r"(?:^|\.)(?:falabella\.com|sodimac\.(?:cl|com|com\.pe|com\.co))$", r"/product/\d+"),
    (r"^item\.rakuten\.co\.jp$", r"^/[^/]+/[^/]+/?$"),
    (r"(?:^|\.)rakuten\.co\.jp$", r"^/item/"),
    (r"(?:^|\.)mercari\.com$", r"/item/m\d+"),
    (r"(?:^|\.)patagonia\.com$", r"/product/[^/]+/[a-z0-9]+\.html"),
    (r"^(?:www\.)?apple\.com$", r"/shop/(?:buy-[a-z0-9-]+|product/[a-z0-9]+)"),
    (r"(?:^|\.)screwfix\.com$", r"/p/[^/]+/[a-z0-9]+$"),
    (r"(?:^|\.)harborfreight\.com$", r"-\d{5,}\.html$"),
    (r"(?:^|\.)menards\.com$", r"/p-\d+"),
    (r"(?:^|\.)yoox\.com$", r"/item(?:/|$)"),
    (r"(?:^|\.)walgreens\.com$", r"id=prod\d+-product|-product$"),
    (r"(?:^|\.)(?:cabelas|basspro)\.com$", r"/p/"),
    (r"(?:^|\.)advanceautoparts\.com$", r"/p/"),
    (r"(?:^|\.)oreillyauto\.com$", r"/detail/"),
    (r"(?:^|\.)samsclub\.com$", r"/ip/"),
    (r"(?:^|\.)americanas\.com\.br$", r"/produto/\d+"),
    (r"(?:^|\.)tiki\.vn$", r"-p\d+\.html"),
    (r"^item\.jd\.com$", r"^/\d+\.html$"),
    (r"(?:^|\.)jd\.com$", r"^/product/"),
    (r"(?:^|\.)fnp\.com$", r"^/gift/"),
    (r"^(?:www\.)?lenovo\.com$", r"/p/"),
    (r"(?:^|\.)barnesandnoble\.com$", r"^/w/"),
    (r"(?:^|\.)sangeethamobiles\.com$", r"/product-details/"),
    (r"(?:^|\.)poorvika\.com$", r"/p$|/p/"),
    (r"(?:^|\.)(?:bedbathandbeyond|overstock)\.com$", r"/\d+/product\.html"),
    (r"(?:^|\.)alza\.(?:cz|sk|de|at|hu|ro|co\.uk)$", r"-d\d+\.htm"),
    (r"(?:^|\.)dsw\.com$", r"/product/[^/]+/\d+"),
    (r"(?:^|\.)bergdorfgoodman\.com$", r"/p/.*-prod\d+"),
    (r"(?:^|\.)mall\.cz$", r"-\d{8,}"),
    (r"(?:^|\.)biglots\.com$", r"/product/.*(?:/p/\d+|\d+)"),
    (r"(?:^|\.)sierra\.com$", r"~p~[a-z0-9]+"),
    (r"(?:^|\.)(?:fanatics|mlbshop|nflshop|shop\.nhl|store\.nba)\.com$", r"(?:\+|%2b)p-\d+"),
    (r"(?:^|\.)electronicexpress\.com$", r"/catalog/\d+/"),
    (r"(?:^|\.)moosejaw\.com$", r"/product/[^/]+"),
    (r"(?:^|\.)microcenter\.com$", r"/product/\d{5,}/"),
    (r"(?:^|\.)qvc\.com$", r"/p/[^/]+/[A-Z0-9]+"),
))


def is_genuine_product_pdp_url(url: str) -> bool:
    """
    Validates whether a URL points to an authentic Product Detail Page (PDP)
    rather than a search query results page, category listing, or generic portal page.
    """
    if not url or not isinstance(url, str):
        return False

    parsed = urllib.parse.urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return False

    path = parsed.path.lower()
    query = parsed.query.lower()

    if ((parsed.hostname or "").lower().removeprefix("www.") == "ikea.com"
            and path.rstrip("/") == "/gb/en/second-hand/buy-from-ikea"):
        return bool(ikea_reshop_offer_fragment(parsed))
    netloc_early = parsed.netloc.lower()
    for host_re, pdp_re in _STORE_PDP_RULES:
        if host_re.search(netloc_early):
            return bool(pdp_re.search(path + ("?" + query if query else "")))
    # Gap Inc. stores (gap, oldnavy, bananarepublic, athleta): products live under /browse/product.do?pid=..., which the /browse rule below would reject.
    if re.search(r"(?:^|\.)(?:gap|oldnavy\.gap|bananarepublic\.gap|athleta\.gap|gapcanada|oldnavy|bananarepublic|athleta)\.", netloc_early) and path.startswith("/browse/product.do"):
        return "pid=" in query
    # Zara / Inditex: products end in -p<digits>.html, categories in -l<digits>.html.
    if re.search(r"(?:^|\.)(?:zara|massimodutti|bershka|pullandbear|stradivarius|oysho)\.", netloc_early):
        return bool(re.search(r"-p\d{6,}\.html$", path))

    # Reject obvious search, category, or generic listing paths
    # Reject telemetry, tracking, and non-product beacons
    if "/akam/" in path or "pixel_" in path or "/dc/lnc" in path or "~d~" in path:
        return False

    bad_path_patterns = [
        r"^/s/?$",
        r"^/search",
        r"^/catalogsearch",
        r"^/find/?",
        r"^/browse/?",
        r"^/collections/all/?$",
        r"^/category/?",
        r"^/c/?$",
        r"^/sch/?",
        r"^/cart",
        r"^/checkout",
        r"^/account",
        r"^/login",
        r"^/signin",
    ]
    for bp in bad_path_patterns:
        if re.search(bp, path):
            return False

    # Reject search query parameters
    query_params = urllib.parse.parse_qs(query)
    search_query_keys = {"k", "q", "query", "search", "searchterm", "ntt", "keywords"}
    if any(k in search_query_keys for k in query_params.keys()):
        if any(p in path for p in ["/s", "/search", "/find", "/pl", "/sch"]):
            return False

    netloc = parsed.netloc.lower()

    # Amazon: Must contain /dp/ or /gp/product/ or /gp/aw/d/
    if "amazon." in netloc:
        return bool(re.search(r"/(?:dp|gp/product|gp/aw/d)/[A-Z0-9]{10}", url, re.I))

    # Walmart: Must contain /ip/
    if "walmart." in netloc:
        return bool(re.search(r"/ip/(?:[^/]+/)?\d+", url))

    # Target: Must contain /p/
    if "target." in netloc:
        return bool(re.search(r"/p/(?:[^/]+/-/)?A-\d+", url))

    # Best Buy: Must contain /site/.../*.p
    if "bestbuy." in netloc:
        return bool(re.search(r"/site/.+/\d+\.p", url))

    # Newegg: Must contain /p/ or Item=
    if "newegg." in netloc:
        return bool(re.search(r"/p/N\w+", url) or "item=" in query)

    # B&H: Must contain /c/product/
    if "bhphotovideo." in netloc:
        return bool(re.search(r"/c/product/\d+", url))

    # eBay: Must contain /itm/
    if "ebay." in netloc:
        return bool(re.search(r"/itm/(?:[^/]+/)?\d+", url))

    # Flipkart: a product URL always carries /p/itm<id> (or a pid=); /<words>-store and /<words>-hub pages are not products.
    if "flipkart." in netloc:
        return bool(re.search(r"/p/itm[a-z0-9]+", path) or "pid=" in query)

    # Myntra: .../<numeric style id>/buy
    if "myntra." in netloc:
        return bool(re.search(r"/\d{5,}/buy/?$", path))

    # Universal heuristic: positive evidence of a product page is required, not merely "some path".
    if re.search(r"\s|%20", path):
        return False   # "/1800 103 6121": a phone number or prose, not a product slug
    segments = [s for s in path.strip("/").split("/") if s]
    if segments and re.fullmatch(r"c-\d+", segments[-1]):
        return False   # "/fragrance/c-2082": a category id
    if not segments:
        return False
    if ASSET_EXT_RE.search(path):
        return False  # fonts, images, css/js, feeds and documents are never product pages
    if any(seg in _NON_PRODUCT_SEGMENTS for seg in segments) and not (any(seg in _PRODUCT_MARKER_SEGMENTS for seg in segments) or bool(re.search(r"(?:product_id|item_id|sku|pid|art_no|prod_id|route=product/product|id=\d+)\b", query))):
        return False
    if "collections" in segments and "products" not in segments:
        return False  # a collection listing; /collections/x/products/y is a product
    if len(segments) == 1 and segments[0] in ["search", "shop", "products", "items", "catalog", "store"]:
        return False

    last = segments[-1]
    has_marker = any(seg in _PRODUCT_MARKER_SEGMENTS for seg in segments[:-1]) or (
        len(segments) >= 2 and segments[-2] in _PRODUCT_MARKER_SEGMENTS
    )
    if not has_marker and _POLICY_SLUG_RE.search(last):
        return False
    has_id = bool(re.search(r"\d{4,}", last))
    has_query_id = bool(re.search(r"(?:product_id|item_id|sku|pid|art_no|prod_id|route=product/product|id=\d+)\b", query))
    slug_like = last.count("-") >= 2 and not last.endswith(("/", ".xml"))
    return has_marker or has_id or slug_like or has_query_id



