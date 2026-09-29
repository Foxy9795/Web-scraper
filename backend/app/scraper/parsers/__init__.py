"""
DOM Selector Parsers Module.
NOTE: The primary runtime execution cascade uses `app.scraper.stores.get_parser_for_url`
which integrates these dedicated parsers alongside platform engines and universal fallbacks.
"""
from typing import Optional, List
from app.scraper.base_parser import StoreParser, extract_domain
from app.scraper.parsers.amazon_us import AmazonUSParser
from app.scraper.parsers.amazon_in import AmazonINParser
from app.scraper.parsers.walmart import WalmartParser
from app.scraper.parsers.bestbuy import BestBuyParser
from app.scraper.parsers.flipkart import FlipkartParser
from app.scraper.parsers.target import TargetParser
from app.scraper.parsers.costco import CostcoParser
from app.scraper.parsers.samsclub import SamsClubParser
from app.scraper.parsers.newegg import NeweggParser
from app.scraper.parsers.bhphoto import BHPhotoParser
from app.scraper.parsers.ebay import EbayParser
from app.scraper.parsers.nike import NikeParser
from app.scraper.parsers.croma import CromaParser
from app.scraper.parsers.reliancedigital import RelianceDigitalParser

ALL_PARSERS: List[StoreParser] = [
    AmazonUSParser(),
    AmazonINParser(),
    WalmartParser(),
    BestBuyParser(),
    FlipkartParser(),
    TargetParser(),
    CostcoParser(),
    SamsClubParser(),
    NeweggParser(),
    BHPhotoParser(),
    EbayParser(),
    NikeParser(),
    CromaParser(),
    RelianceDigitalParser(),
]


def get_parser_for_url(url: str) -> Optional[StoreParser]:
    """Find the dedicated parser for a given store URL or domain."""
    domain = extract_domain(url)
    for parser in ALL_PARSERS:
        if parser.matches_domain(domain):
            return parser
    return None


__all__ = [
    "ALL_PARSERS",
    "get_parser_for_url",
    "AmazonUSParser",
    "AmazonINParser",
    "WalmartParser",
    "BestBuyParser",
    "FlipkartParser",
    "TargetParser",
    "CostcoParser",
    "SamsClubParser",
    "NeweggParser",
    "BHPhotoParser",
    "EbayParser",
    "NikeParser",
    "CromaParser",
    "RelianceDigitalParser",
]
