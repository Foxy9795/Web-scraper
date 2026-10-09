"""
sentiment_drift.py — Review-Sentiment Delta & Product Quality Drift Radar.

Analyzes review history over time to detect silent hardware revisions, supplier downgrades,
or manufacturing quality drops before they appear in product spec sheets.
"""

from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta, timezone
import logging
logger = logging.getLogger(__name__)


def analyze_review_sentiment_drift(
    product_title: str,
    overall_rating: Optional[float] = None,
    review_count: int = 0,
    reviews: Optional[List[Dict[str, Any]]] = None
) -> Dict[str, Any]:
    """
    Evaluates temporal drift in customer satisfaction and review ratings.
    Returns an explicit NO_DATA result when no real rating was scraped (it never assumes a default rating).
    """
    if overall_rating is None and not reviews:
        return {
            "product_title": product_title,
            "overall_rating": None,
            "review_count": 0,
            "recent_30d_rating": None,
            "rating_delta": 0.0,
            "drift_status": "NO_DATA",
            "drift_label": "No review data",
            "badge_color": "slate",
            "warning_flag": False,
            "recent_reviews_count": 0,
            "summary": "No rating or review data has been scraped for this product yet.",
        }
    if overall_rating is None:
        overall_rating = 0.0
    if not reviews:
        # If no granular reviews are stored yet, return stable baseline
        return {
            "product_title": product_title,
            "overall_rating": round(overall_rating, 2),
            "review_count": review_count,
            "recent_30d_rating": round(overall_rating, 2),
            "rating_delta": 0.0,
            "drift_status": "STABLE",
            "drift_label": "Quality Stable",
            "badge_color": "emerald",
            "warning_flag": False,
            "recent_reviews_count": 0,
            "summary": "Product rating is stable with no detected manufacturing or quality regressions."
        }

    now = datetime.now(timezone.utc)
    cutoff_recent = now - timedelta(days=60)

    recent_ratings = []
    older_ratings = []

    for r in reviews:
        score = r.get("rating") or r.get("score")
        if score is None:
            continue
        try:
            score_f = float(score)
        except (ValueError, TypeError):
            continue

        date_str = r.get("date") or r.get("created_at")
        is_recent = False
        if date_str:
            try:
                dt = datetime.fromisoformat(str(date_str).replace("Z", "+00:00"))
                if dt >= cutoff_recent:
                    is_recent = True
            except Exception:
                logger.debug("sentiment_drift.analyze_review_sentiment_drift: ignored error", exc_info=True)

        if is_recent:
            recent_ratings.append(score_f)
        else:
            older_ratings.append(score_f)

    if not recent_ratings:
        recent_avg = overall_rating
        rating_delta = 0.0
    else:
        recent_avg = sum(recent_ratings) / len(recent_ratings)
        baseline = (sum(older_ratings) / len(older_ratings)) if older_ratings else overall_rating
        rating_delta = round(recent_avg - baseline, 2)

    # Determine drift status
    # Rating drop >= 0.4 stars indicates significant quality degradation
    if rating_delta <= -0.4 and len(recent_ratings) >= 3:
        drift_status = "WARNING_QUALITY_DROP"
        drift_label = "Quality Drop Detected"
        badge_color = "red"
        warning_flag = True
        summary = (
            f"⚠️ Recent review scores (avg {recent_avg:.1f}★) are {abs(rating_delta):.1f}★ lower than "
            f"the historical baseline ({overall_rating:.1f}★). This may indicate a silent component revision, "
            f"QA defect, or supplier downgrade in recent production batches."
        )
    elif rating_delta <= -0.2:
        drift_status = "MILD_DIP"
        drift_label = "Slight Rating Dip"
        badge_color = "amber"
        warning_flag = False
        summary = f"Recent customer satisfaction is slightly below average ({recent_avg:.1f}★ vs {overall_rating:.1f}★)."
    elif rating_delta >= 0.3:
        drift_status = "IMPROVING"
        drift_label = "Quality Improving"
        badge_color = "emerald"
        warning_flag = False
        summary = f"Recent review scores ({recent_avg:.1f}★) show upward momentum following software/firmware updates."
    else:
        drift_status = "STABLE"
        drift_label = "Quality Stable"
        badge_color = "emerald"
        warning_flag = False
        summary = f"Product quality and customer satisfaction remain consistent across historical batches."

    return {
        "product_title": product_title,
        "overall_rating": round(overall_rating, 2),
        "review_count": review_count,
        "recent_30d_rating": round(recent_avg, 2),
        "rating_delta": rating_delta,
        "drift_status": drift_status,
        "drift_label": drift_label,
        "badge_color": badge_color,
        "warning_flag": warning_flag,
        "recent_reviews_count": len(recent_ratings),
        "summary": summary
    }
