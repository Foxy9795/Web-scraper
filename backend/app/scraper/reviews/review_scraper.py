import logging
import re
from typing import List, Dict, Any, Optional
from bs4 import BeautifulSoup

logger = logging.getLogger("pricehound.review_scraper")


def extract_reviews_from_html(html: str, domain: str = "") -> List[Dict[str, Any]]:
    """
    Extracts real customer reviews directly from the scraped HTML page.
    Returns a list of structured review dictionaries.
    """
    if not html:
        return []

    soup = BeautifulSoup(html, "lxml")
    dom = (domain or "").lower().removeprefix("www.")
    reviews: List[Dict[str, Any]] = []

    # 1. Amazon Reviews ([data-hook="review"])
    if "amazon" in dom:
        review_elements = soup.select("div[data-hook='review']")
        for el in review_elements[:10]:
            author_el = el.select_one("span.a-profile-name")
            rating_el = el.select_one("i[data-hook='review-star-rating'] span.a-icon-alt, i.a-icon-star span.a-icon-alt")
            title_el = el.select_one("a[data-hook='review-title'] span, span[data-hook='review-title']")
            body_el = el.select_one("span[data-hook='review-body'] span, div[data-hook='review-collapsed'] span")
            date_el = el.select_one("span[data-hook='review-date']")

            body = body_el.get_text(strip=True) if body_el else ""
            if not body:
                continue

            rating = 5.0
            if rating_el:
                m = re.search(r"([\d.]+)\s+out of", rating_el.get_text(strip=True))
                if m:
                    try:
                        rating = float(m.group(1))
                    except ValueError:
                        pass

            reviews.append({
                "author": author_el.get_text(strip=True) if author_el else "Amazon Customer",
                "rating": rating,
                "title": title_el.get_text(strip=True) if title_el else None,
                "body": body,
                "verified_purchase": True,
                "review_date": date_el.get_text(strip=True) if date_el else None,
            })
        if reviews:
            return reviews

    # 2. Generic Schema.org & Microdata Reviews ([itemprop="review"])
    schema_reviews = soup.select("[itemprop='review'], div.review, div.review-item, div.user-review")
    for el in schema_reviews[:10]:
        author_el = el.select_one("[itemprop='author'], .author, .reviewer-name")
        rating_el = el.select_one("[itemprop='reviewRating'], .rating, .star-rating")
        body_el = el.select_one("[itemprop='reviewBody'], .review-text, .comment-body, p")

        body = body_el.get_text(strip=True) if body_el else ""
        if not body or len(body) < 15:
            continue

        rating = 5.0
        if rating_el:
            m = re.search(r"([\d.]+)", rating_el.get_text(strip=True))
            if m:
                try:
                    rating = float(m.group(1))
                except ValueError:
                    pass

        reviews.append({
            "author": author_el.get_text(strip=True) if author_el else "Verified Buyer",
            "rating": min(5.0, max(1.0, rating)),
            "title": None,
            "body": body,
            "verified_purchase": True,
            "review_date": None,
        })

    return reviews
