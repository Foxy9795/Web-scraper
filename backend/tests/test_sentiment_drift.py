import pytest
from datetime import datetime, timezone, timedelta
from app.services.sentiment_drift import analyze_review_sentiment_drift


def test_sentiment_drift_stable():
    res = analyze_review_sentiment_drift(
        product_title="Sony WH-1000XM5 Headphones",
        overall_rating=4.7,
        review_count=500
    )

    assert res is not None
    assert res["drift_status"] == "STABLE"
    assert res["warning_flag"] is False


def test_sentiment_drift_quality_drop_detection():
    now = datetime.now(timezone.utc)
    reviews = [
        {"rating": 5.0, "date": (now - timedelta(days=100)).isoformat()},
        {"rating": 5.0, "date": (now - timedelta(days=90)).isoformat()},
        {"rating": 5.0, "date": (now - timedelta(days=80)).isoformat()},
        # Recent reviews indicate quality drop
        {"rating": 3.0, "date": (now - timedelta(days=10)).isoformat()},
        {"rating": 2.0, "date": (now - timedelta(days=5)).isoformat()},
        {"rating": 3.0, "date": (now - timedelta(days=2)).isoformat()},
    ]

    res = analyze_review_sentiment_drift(
        product_title="Budget NVMe SSD 1TB",
        overall_rating=4.8,
        review_count=6,
        reviews=reviews
    )

    assert res is not None
    assert res["drift_status"] == "WARNING_QUALITY_DROP"
    assert res["warning_flag"] is True
    assert res["rating_delta"] <= -0.4
