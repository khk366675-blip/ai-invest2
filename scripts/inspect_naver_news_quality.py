"""Diagnostic script for inspecting Naver news collection quality.

Usage:
    .venv\\Scripts\\python.exe scripts\\inspect_naver_news_quality.py
    .venv\\Scripts\\python.exe scripts\\inspect_naver_news_quality.py --max-codes 10 --display 5 --force-refresh

This tool is diagnostic-only. It does not modify any data files or affect
the normal refresh_board pipeline.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Ensure project root is on sys.path when run directly
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def _fmt(value: object, width: int = 60) -> str:
    text = str(value or "").strip()
    return text[:width] + "…" if len(text) > width else text


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect Naver news collection quality")
    parser.add_argument("--max-codes", type=int, default=10)
    parser.add_argument("--display", type=int, default=5)
    parser.add_argument("--days-back", type=int, default=14)
    parser.add_argument("--force-refresh", action="store_true")
    args = parser.parse_args()

    from insights.news_sources.naver_news import fetch_naver_news_items

    print(f"\n{'='*70}")
    print(f"Naver News Quality Inspector")
    print(f"  max_codes={args.max_codes}  display={args.display}"
          f"  days_back={args.days_back}  force_refresh={args.force_refresh}")
    print(f"{'='*70}\n")

    result = fetch_naver_news_items(
        max_codes=args.max_codes,
        display=args.display,
        days_back=args.days_back,
        force_refresh=args.force_refresh,
    )

    meta = result.get("metadata") or {}
    print(f"Status         : {result['status']}")
    print(f"Generated at   : {result.get('generated_at', '-')}")
    print(f"Target count   : {meta.get('target_count', '-')}")
    print(f"Raw item count : {meta.get('raw_item_count', '-')}")
    print(f"Duplicates rm  : {meta.get('duplicates_removed', '-')}")
    print(f"Excluded count : {meta.get('excluded_count', '-')}")
    print(f"Weak count     : {meta.get('weak_count', '-')}")
    print(f"Safe item count: {meta.get('safe_item_count', '-')}")
    print(f"Cache used     : {meta.get('cache_used', False)}")
    print(f"Full mkt scan  : {meta.get('full_market_scan_allowed', False)}")
    print(f"Safety filters : {meta.get('safety_filters_applied', True)}")

    warnings = result.get("warnings") or []
    if warnings:
        print(f"\nWarnings ({len(warnings)}):")
        for w in warnings[:10]:
            print(f"  ! {_fmt(w, 90)}")
        if len(warnings) > 10:
            print(f"  ... ({len(warnings) - 10} more warnings omitted)")

    items = result.get("items") or []
    print(f"\n{'─'*70}")
    print(f"Items ({len(items)}):")
    if not items:
        print("  (no items)")
    else:
        header = f"  {'code':<8} {'name':<14} {'match':<8} {'conf':>5} {'qual':<8} {'rev':>5}  title"
        print(header)
        print(f"  {'─'*7} {'─'*13} {'─'*7} {'─'*5} {'─'*7} {'─'*5}  {'─'*40}")
        for item in items:
            m = item.get("metadata") or {}
            code = item.get("code", "")
            name = _fmt(item.get("name", ""), 12)
            match_st = m.get("match_status", "?")
            conf = f"{m.get('match_confidence', 0):.2f}"
            qual = m.get("news_quality", "?")
            review = "yes" if m.get("review_only") else "no"
            title = _fmt(item.get("title", ""), 50)
            print(f"  {code:<8} {name:<14} {match_st:<8} {conf:>5} {qual:<8} {review:>5}  {title}")

    print(f"\n{'='*70}\n")


if __name__ == "__main__":
    main()
