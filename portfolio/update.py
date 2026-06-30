# -*- coding: utf-8 -*-
# portfolio/update.py
# -------------------
# Orchestrates candidate registry updates and portfolio manager reports.
# See AGENTS.md for detailed business policies and rules.

import os
import csv
import json
import argparse
from datetime import datetime
from pathlib import Path

from config import (
    CANDIDATE_REGISTRY_CSV,
    PORTFOLIO_POSITIONS_PATH,
    PORTFOLIO_REPORT_PATH,
    PORTFOLIO_REPORT_JSON_PATH,
    MARKET_SNAPSHOT_JSON_PATH,
)
from portfolio.registry import build_registry
from portfolio.manager import (
    load_candidate_registry,
    load_portfolio_positions,
    build_portfolio_manager_report,
    write_portfolio_manager_report,
    build_portfolio_manager_json,
    write_portfolio_manager_json,
)

def load_market_snapshot():
    """
    Loads the market snapshot JSON file. Raises RuntimeError if missing or malformed.
    """
    path = Path(MARKET_SNAPSHOT_JSON_PATH)
    if not path.exists():
        raise RuntimeError(f"Market snapshot file not found: {path}")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        raise RuntimeError(f"Failed to load market snapshot: {e}")

def update_portfolio(market_regime: str = "auto"):
    """
    Updates the portfolio candidate registry and generates portfolio reports.
    Supports auto-regime detection from market snapshot or manual regimes.
    """
    allowed_regimes = {"auto", "risk_off", "neutral", "risk_on"}
    if market_regime not in allowed_regimes:
        return {
            "ok": False,
            "error": f"Invalid market_regime: {market_regime} (allowed: auto, risk_off, neutral, risk_on)",
            "message": "포트폴리오 업데이트 실패"
        }

    requested_market_regime = market_regime
    effective_market_regime = "neutral"
    market_snapshot_used = False
    warnings = []

    # Auto regime detection
    if market_regime == "auto":
        try:
            snapshot = load_market_snapshot()
            effective_market_regime = snapshot.get("market_regime", "neutral")
            market_snapshot_used = True
        except Exception as e:
            effective_market_regime = "neutral"
            market_snapshot_used = False
            warnings.append(f"Auto regime detection failed, fallback to neutral: {e}")
    else:
        effective_market_regime = market_regime
        market_snapshot_used = False

    try:
        # 1. Build registry
        build_registry(output_path=CANDIDATE_REGISTRY_CSV)

        # 2. Load candidates and positions
        candidates = load_candidate_registry(CANDIDATE_REGISTRY_CSV)
        positions = load_portfolio_positions(PORTFOLIO_POSITIONS_PATH)

        # 3. Generate and write markdown report
        report_md = build_portfolio_manager_report(candidates, positions, effective_market_regime)
        write_portfolio_manager_report(report_md, PORTFOLIO_REPORT_PATH)

        # 4. Generate and write JSON report
        report_json = build_portfolio_manager_json(candidates, positions, effective_market_regime)
        write_portfolio_manager_json(report_json, PORTFOLIO_REPORT_JSON_PATH)

        # Count candidates by action
        watchlist_count = sum(1 for c in candidates if str(c.get("action", "")).strip().lower() in ("watchlist", "watch", "speculative_watch"))
        include_count = sum(1 for c in candidates if str(c.get("action", "")).strip().lower() == "include")

        return {
            "ok": True,
            "candidate_count": len(candidates),
            "watchlist_count": watchlist_count,
            "include_count": include_count,
            "registry_path": str(CANDIDATE_REGISTRY_CSV),
            "portfolio_report_path": str(PORTFOLIO_REPORT_PATH),
            "json_report_path": str(PORTFOLIO_REPORT_JSON_PATH),
            "requested_market_regime": requested_market_regime,
            "effective_market_regime": effective_market_regime,
            "market_snapshot_used": market_snapshot_used,
            "warnings": warnings
        }
    except Exception as e:
        return {
            "ok": False,
            "error": str(e),
            "message": "포트폴리오 업데이트 실패"
        }

def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Update portfolio candidate registry and build briefings")
    parser.add_argument(
        "--market-regime",
        choices=["auto", "risk_off", "neutral", "risk_on"],
        default="auto",
        help="Market regime context for portfolio gates"
    )
    return parser

def main() -> None:
    args = build_arg_parser().parse_args()
    result = update_portfolio(args.market_regime)
    if result["ok"]:
        print(f"Portfolio update succeeded!")
        print(f"Requested regime: {result['requested_market_regime']}")
        print(f"Effective regime: {result['effective_market_regime']}")
        print(f"Candidates registry count: {result['candidate_count']}")
    else:
        print(f"Portfolio update failed: {result.get('error') or result.get('message')}")

if __name__ == "__main__":
    main()
