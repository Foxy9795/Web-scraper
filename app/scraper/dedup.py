import re
from typing import Set

# Common e-commerce generic stop words that do not distinguish a product model
STOP_WORDS: Set[str] = {
    "the", "a", "an", "and", "or", "for", "with", "in", "on", "by", "to",
    "edition", "color", "official", "original", "authentic", "brand", "new",
    "premium", "genuine", "pack", "bundle", "set", "item", "product", "online",
    "buy", "store", "sale", "discount", "offer", "india", "usa"
}


def normalize_tokens(text: str) -> Set[str]:
    """
    Normalizes a product title string into a filtered set of lowercase alphanumeric tokens.
    """
    if not text:
        return set()
    # Strip non-alphanumeric characters and lowercase
    cleaned = re.sub(r"[^a-zA-Z0-9\s]", " ", text.lower())
    tokens = set(cleaned.split())
    # Remove single characters and common stop words
    return {t for t in tokens if len(t) > 1 and t not in STOP_WORDS}


def calculate_token_similarity(title_a: str, title_b: str) -> float:
    """
    Calculates the Jaccard similarity coefficient between the normalized token sets of two titles.
    Returns a score between 0.0 (completely disjoint) and 1.0 (exact token match).
    """
    tokens_a = normalize_tokens(title_a)
    tokens_b = normalize_tokens(title_b)

    if not tokens_a or not tokens_b:
        return 0.0

    intersection = len(tokens_a.intersection(tokens_b))
    union = len(tokens_a.union(tokens_b))

    if union == 0:
        return 0.0

    return round(intersection / union, 4)
