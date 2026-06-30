"""Google news source stub.

External Google calls are intentionally not implemented yet. Future
implementation must be candidate-scoped and pass the safety helpers before
items can flow into News Impact or Action Queue.
"""

from __future__ import annotations

from datetime import datetime


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def fetch_google_news_items(*args, **kwargs) -> dict:
    return {
        "source": "google_news",
        "items": [],
        "status": "not_implemented",
        "warnings": [
            "Google news source is not implemented. Future implementation must use candidate-scoped target universe, dedupe, quality filter, matching confidence, and cache.",
        ],
        "metadata": {
            "requires_target_universe": True,
            "full_market_scan_allowed": False,
            "safety_filters_required": ["dedupe", "quality_filter", "matching_confidence", "cache"],
        },
        "generated_at": _now_iso(),
    }
