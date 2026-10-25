import re
import logging
from typing import Optional, Tuple, List
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession
from rapidfuzz import fuzz
from app.models.product import Product
from app.services.gtin import gtin_variants, valid_gtin
from app.services.product_identity import normalize_mpn, mpn_in_title
from app.scraper.entity_matcher import is_exact_entity_match

logger = logging.getLogger("pricehound.matching")

# Stopwords & marketing filler to strip for clean token matching
MARKETING_FILLER = [
    r"\bhot deal\b",
    r"\bbest seller\b",
    r"\bfree shipping\b",
    r"\bauthentic\b",
    r"\bofficial\b",
    r"\bnew arrival\b",
    r"\blimited edition\b",
    r"\bhigh quality\b",
    r"\bon sale\b",
    r"\blowest price\b",
    r"\bfree delivery\b",
    r"\b100% original\b",
]

# Normalization replacement pairs
UNIT_REPLACEMENTS = [
    (r"\b(\d+)\s*(gb|tb|mb)\b", r"\1\2"),
    (r"\b(\d+)\s*(inch|in|\")\b", r"\1-inch"),
    (r"\bwi-fi\b", "wifi"),
    (r"\bbluetooth\b", "bt"),
    (r"\bwireless\b", "wireless"),
]


def normalize_title(title: str) -> str:
    """Cleans title by removing marketing noise, unifying storage/screen units, and lowercasing."""
    if not title:
        return ""
    
    t = title.lower().strip()
    # Strip marketing filler
    for pattern in MARKETING_FILLER:
        t = re.sub(pattern, " ", t, flags=re.IGNORECASE)

    # Unify unit spacing
    for pattern, repl in UNIT_REPLACEMENTS:
        t = re.sub(pattern, repl, t, flags=re.IGNORECASE)

    # Clean redundant punctuation and multiple spaces
    t = re.sub(r"[\(\)\[\]\{\}\|,]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def compute_title_similarity(title1: str, title2: str) -> float:
    """
    Computes rapidfuzz token-set similarity between two titles.
    Returns float score between 0.0 and 1.0.
    """
    norm1 = normalize_title(title1)
    norm2 = normalize_title(title2)
    if not norm1 or not norm2:
        return 0.0
    
    # rapidfuzz token_set_ratio is robust against word reorderings & subsets
    ratio = fuzz.token_set_ratio(norm1, norm2)
    return round(ratio / 100.0, 3)


async def resolve_or_create_product(
    db: AsyncSession,
    scraped_title: str,
    gtin: Optional[str] = None,
    category: str = "Electronics",
    brand: Optional[str] = None,
    image_url: Optional[str] = None,
    image_candidates: Optional[List[str]] = None,
    threshold: float = 0.80,
    mpn: Optional[str] = None,
) -> Tuple[Product, float]:
    """
    Resolves a scraped store listing to an existing canonical Product entity or creates a new one.
    
    Resolution hierarchy:
      1. Exact GTIN / UPC / EAN barcode match (Confidence = 1.0)
      2. Normalized Rapidfuzz Token-Set Fuzzy Matching within category (Confidence >= threshold)
      3. Create new canonical Product entity (Confidence = 1.0)
    """
    clean_title = scraped_title.strip()[:500]

    # 1. Exact GTIN Match: only a REAL barcode (legal length + GS1 check digit, services/gtin.py) may merge products at confidence 1.0.
    #    A store's internal id, "0000000000000" or a truncated number in a gtin field must never do that; it is also not stored.
    clean_gtin = valid_gtin(gtin)
    if clean_gtin:
        stmt = select(Product).where(Product.gtin.in_(gtin_variants(clean_gtin)))      # UPC-A, EAN-13 and GTIN-14 spellings of one barcode
        matched_gtin_prod = (await db.execute(stmt)).scalars().first()
        if matched_gtin_prod:
            logger.info(f"[Entity Match] GTIN exact match found: {matched_gtin_prod.canonical_name} (GTIN: {clean_gtin})")
            _update_product_imagery(matched_gtin_prod, image_url, image_candidates)
            await db.commit()
            return matched_gtin_prod, 1.0

    # 1b. Manufacturer part number: the same brand AND the same MPN (given by the page's own mpn/model field, or spelled in the title of a product already
    #     carrying that MPN) is the same product on another store, whatever the marketing titles say (spec noise like "28Gbps / HDMI 2.1" must not veto it).
    #     Never across different brands. Barcode-less pages are the common case, so this is what links a page read in the extension to the tracked product.
    clean_mpn = normalize_mpn(mpn)
    mpn_candidates = []
    if clean_mpn:
        mpn_candidates = list((await db.execute(select(Product).where(Product.mpn == clean_mpn))).scalars().all())
    else:
        with_mpn = (await db.execute(select(Product).where(Product.mpn.is_not(None)).limit(5000))).scalars().all()
        mpn_candidates = [p for p in with_mpn if mpn_in_title(p.mpn, clean_title)]
    for cand in mpn_candidates:
        if brand and cand.brand and brand.strip().lower() != cand.brand.strip().lower():
            continue
        logger.info(f"[Entity Match] MPN match: '{clean_title}' -> '{cand.canonical_name}' (MPN: {cand.mpn})")
        _update_product_imagery(cand, image_url, image_candidates)
        if clean_gtin and not cand.gtin:
            cand.gtin = clean_gtin
        await db.commit()
        return cand, 0.97

    # 2. Fuzzy Title Resolution with SQL Candidate Pre-Filtering (O(k) instead of O(N))
    normalized = normalize_title(clean_title)
    tokens = [t for t in normalized.split() if len(t) >= 3][:5]

    filters = []
    if brand and brand.strip():
        filters.append(Product.brand.ilike(f"%{brand.strip()}%"))
        filters.append(Product.title.ilike(f"%{brand.strip()}%"))
    for t in tokens:
        filters.append(Product.title.ilike(f"%{t}%"))

    stmt = select(Product)
    if category and category != "General":
        stmt = stmt.where(Product.category == category)
    if filters:
        stmt = stmt.where(or_(*filters))
    stmt = stmt.limit(50)

    candidates = (await db.execute(stmt)).scalars().all()
    
    # Fallback to category recent items if token filter produced no candidates
    if not candidates:
        fallback_stmt = select(Product)
        if category and category != "General":
            fallback_stmt = fallback_stmt.where(Product.category == category)
        fallback_stmt = fallback_stmt.order_by(Product.id.desc()).limit(50)
        candidates = (await db.execute(fallback_stmt)).scalars().all()

    best_candidate: Optional[Product] = None
    best_score: float = 0.0

    for cand in candidates:
        if clean_mpn and cand.mpn and clean_mpn != cand.mpn:
            continue        # two known, different part numbers: never the same product, however alike the titles
        cand_title = cand.title or cand.canonical_name
        # 1. Exact Invariant Validation (Storage, RAM, Model Code, Size, Condition, Chip Tier, Accessory Exclusion)
        match_score, is_match = is_exact_entity_match(
            target_title=cand_title,
            candidate_title=clean_title,
            target_brand=cand.brand,
            candidate_brand=brand
        )
        if not is_match:
            continue

        # 2. Token-Set Similarity Evaluation
        score = compute_title_similarity(clean_title, cand_title)
        if score >= threshold and score > best_score:
            best_score = score
            best_candidate = cand

    if best_candidate:
        logger.info(
            f"[Entity Match] Invariant-verified match: '{clean_title}' -> '{best_candidate.canonical_name}' (Score: {best_score})"
        )
        _update_product_imagery(best_candidate, image_url, image_candidates)
        if clean_mpn and not best_candidate.mpn:
            best_candidate.mpn = clean_mpn
        if clean_gtin and not best_candidate.gtin:
            best_candidate.gtin = clean_gtin
        await db.commit()
        return best_candidate, best_score

    # 3. Create New Canonical Product
    new_product = Product(
        canonical_name=clean_title,
        category=category,
        brand=brand,
        gtin=clean_gtin,
        mpn=clean_mpn,
        image_url=image_url,
        description=f"Auto-resolved catalog entity for {clean_title}"
    )
    if image_candidates:
        new_product.images_list = image_candidates
    elif image_url:
        new_product.images_list = [image_url]

    db.add(new_product)
    await db.commit()
    await db.refresh(new_product)
    logger.info(f"[Entity Match] Created new canonical Product ID {new_product.id}: {new_product.canonical_name}")
    return new_product, 1.0


def _update_product_imagery(product: Product, new_image_url: Optional[str], new_candidates: Optional[List[str]]):
    """Safely updates canonical image and multi-angle gallery with higher-fidelity authentic imagery."""
    from app.services.image_resolver import is_valid_product_image_url
    if new_image_url and is_valid_product_image_url(new_image_url):
        # If product currently lacks an image, or has a generic/placeholder image, upgrade it
        current_img = product.image_url or ""
        is_bad_current = not current_img or any(k in current_img.lower() for k in ["og-image", "social-share", "logo", "blank", "placeholder", "-01.jpg"])
        if is_bad_current:
            product.image_url = new_image_url

    if new_candidates:
        merged = list(product.images_list)
        merged.extend(c for c in new_candidates if c and is_valid_product_image_url(c))
        if merged:
            product.images_list = merged       # the setter keeps one URL per picture
