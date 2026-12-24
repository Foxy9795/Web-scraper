from urllib.parse import urlparse
import re
from typing import Dict, Type

from app.scraper.base_parser import BaseStoreParser
from app.scraper.stores.amazon_us import AmazonUSParser
from app.scraper.stores.amazon_in import AmazonINParser
from app.scraper.stores.asus import AsusParser
from app.scraper.stores.walmart import WalmartParser
from app.scraper.stores.target import TargetParser
from app.scraper.stores.bestbuy import BestBuyParser
from app.scraper.stores.nike import NikeParser
from app.scraper.stores.gamestop import GameStopParser
from app.scraper.stores.newegg import NeweggParser
from app.scraper.stores.costco import CostcoParser
from app.scraper.stores.bhphoto import BHPhotoParser
from app.scraper.stores.flipkart import FlipkartParser, AjioParser
from app.scraper.stores.croma import CromaParser
from app.scraper.stores.reliancedigital import RelianceDigitalParser
from app.scraper.stores.myntra import MyntraParser
from app.scraper.stores.tatacliq import TataCliqParser
from app.scraper.stores.microcenter import MicroCenterParser
from app.scraper.stores.ebay import EbayParser
from app.scraper.stores.currys import CurrysParser
from app.scraper.stores.cyberport import CyberportParser
from app.scraper.stores.argos import ArgosParser
from app.scraper.stores.sephora import SephoraUSParser
from app.scraper.stores.samsclub import SamsClubParser
from app.scraper.stores.shopify_universal import ShopifyUniversalParser
from app.scraper.stores.woocommerce_universal import WooCommerceUniversalParser as WooCommerceUniversalParser
from app.scraper.stores.magento_universal import MagentoUniversalParser as MagentoUniversalParser
from app.scraper.stores.generic import GenericStoreParser
from app.scraper.stores.selector_table import SELECTOR_TABLE_PARSERS
from app.scraper.stores.bjs import BjsParser

PARSER_REGISTRY: Dict[str, Type[BaseStoreParser]] = {
    "asus.com": AsusParser,
    # Top Tier Enterprise Stores (Rule 3 Compliance)
    "amazon.com": AmazonUSParser,
    "amazon.in": AmazonINParser,
    "amazon.co.uk": AmazonUSParser,
    "amazon.ca": AmazonUSParser,
    "amazon.de": AmazonUSParser,
    "amazon.co.jp": AmazonUSParser,
    "walmart.com": WalmartParser,
    "target.com": TargetParser,
    "bestbuy.com": BestBuyParser,
    "gamestop.com": GameStopParser,
    "nike.com": NikeParser,
    "nike.in": NikeParser,
    "newegg.com": NeweggParser,
    "costco.com": CostcoParser,
    "samsclub.com": SamsClubParser,
    "bhphotovideo.com": BHPhotoParser,
    "microcenter.com": MicroCenterParser,
    "ebay.com": EbayParser,
    "ebay.co.uk": EbayParser,
    "ebay.de": EbayParser,
    "ebay.in": EbayParser,
    "currys.co.uk": CurrysParser,
    "cyberport.de": CyberportParser,
    "argos.co.uk": ArgosParser,
    "flipkart.com": FlipkartParser,
    "myntra.com": MyntraParser,
    "croma.com": CromaParser,
    "ajio.com": AjioParser,
    "reliancedigital.in": RelianceDigitalParser,
    "tatacliq.com": TataCliqParser,
    "sephora.com": SephoraUSParser,
    
    # Universal Platform Engine Shortcuts
    "myshopify.com": ShopifyUniversalParser,
    "shopify.com": ShopifyUniversalParser,
}

# per-domain price selectors for markup-only stores (stores/selector_table.py)
PARSER_REGISTRY.update(SELECTOR_TABLE_PARSERS)
PARSER_REGISTRY["bjs.com"] = BjsParser

# hand-made parsers added after the first 850 stores (one module per store in stores/extra/)
from app.scraper.stores.extra import register_all as _register_extra_parsers

_register_extra_parsers(PARSER_REGISTRY)


def get_parser_for_url(url: str) -> BaseStoreParser:
    """
    Returns the dedicated store parser based on domain, or universal platform / generic fallback.
    """
    parsed = urlparse(url or "")
    domain = (parsed.netloc or "").lower().removeprefix("www.").strip()

    if domain in PARSER_REGISTRY:
        parser = PARSER_REGISTRY[domain]()
        # AmazonUSParser serves amazon.co.uk/.ca/.de/.co.jp too: the instance must carry the *requested* domain,
        # otherwise currency is inferred from "amazon.com" and every UK/DE/JP price is labelled USD.
        parser.domain = domain
        return parser

    # Every other Amazon storefront (amazon.ae, .sa, .nl, .com.br, .com.mx, .fr, .it, .es, .com.au, .sg ...) has the same page layout: without this they fell to the generic
    # parser, which reads no buy-box price ("page read, no price found" for pages that show AED 1,233.00).
    if re.fullmatch(r"amazon\.(?:com?\.)?[a-z]{2,3}", domain) and domain != "amazon.in":
        parser = AmazonUSParser()
        parser.domain = domain
        return parser

    # Known Shopify brands
    if any(s in domain for s in ["allbirds.com", "gymshark.com", "alphalete.com", "kyliecosmetics.com", "glossier.com", "decathlon.com"]):
        return ShopifyUniversalParser(domain=domain)

    # Check Shopify / WooCommerce / Magento indicators in domain or fallback to Universal Base
    return GenericStoreParser(domain=domain)

