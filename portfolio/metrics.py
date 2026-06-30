"""Rule-based portfolio metrics calculator.

No LLM calls, no external API calls, no trading.
Calculates basic portfolio metrics from portfolio_positions.csv data (weight-based).
Price-based metrics (volatility, beta, sharpe, drawdown) require market data and
are not calculated here.
"""

from __future__ import annotations

from collections import defaultdict


def _parse_float(v: object) -> float:
    try:
        return float(str(v or "0").replace("%", "").replace(",", "").strip())
    except ValueError:
        return 0.0


def calculate_portfolio_metrics(positions: list[dict]) -> dict:
    """Calculate basic portfolio metrics from portfolio_positions rows.

    Returns a dict with weight-based metrics and structured warnings.
    Price-dependent metrics are returned as null with a reason note.
    """
    by_sector: defaultdict[str, float] = defaultdict(float)
    by_theme: defaultdict[str, float] = defaultdict(float)
    by_asset_type: defaultdict[str, float] = defaultdict(float)
    high_risk_weight = 0.0
    max_single = 0.0
    cash_weight = 0.0
    warnings: list[dict] = []

    for row in positions:
        weight = _parse_float(row.get("current_weight_pct"))
        asset_type = str(row.get("asset_type", "")).strip().lower()
        sector = str(row.get("sector", "")).strip()
        theme = str(row.get("theme", "")).strip()
        risk_level = str(row.get("risk_level", "")).strip().lower()
        ticker = str(row.get("ticker", "")).strip()

        if asset_type:
            by_asset_type[asset_type] += weight
        if sector and asset_type != "cash":
            by_sector[sector] += weight
        if theme and asset_type != "cash":
            by_theme[theme] += weight
        if risk_level == "high":
            high_risk_weight += weight
        if asset_type == "cash":
            cash_weight += weight
        elif asset_type == "stock":
            max_single = max(max_single, weight)
            if weight > 10.0:
                warnings.append({
                    "type": "single_position",
                    "severity": "high",
                    "message": f"단일 종목 비중 10% 초과: {ticker} {weight:.1f}%",
                })

    total_weight = sum(by_asset_type.values())

    if total_weight > 0 and (total_weight < 95.0 or total_weight > 105.0):
        warnings.append({
            "type": "other",
            "severity": "medium",
            "message": f"총 비중이 95~105% 범위 밖: {total_weight:.1f}%",
        })
    if cash_weight < 5.0:
        warnings.append({
            "type": "cash",
            "severity": "medium",
            "message": f"현금 비중 5% 미만: {cash_weight:.1f}%",
        })
    if high_risk_weight > 20.0:
        warnings.append({
            "type": "high_risk",
            "severity": "high",
            "message": f"고위험 자산 비중 20% 초과: {high_risk_weight:.1f}%",
        })

    non_cash_count = sum(
        1 for row in positions
        if str(row.get("asset_type", "")).strip().lower() != "cash"
    )

    return {
        "total_weight_pct": round(total_weight, 1),
        "cash_weight_pct": round(cash_weight, 1),
        "position_count": non_cash_count,
        "max_single_position_pct": round(max_single, 1),
        "sector_weights": {k: round(v, 1) for k, v in sorted(by_sector.items())},
        "theme_weights": {k: round(v, 1) for k, v in sorted(by_theme.items())},
        "high_risk_weight_pct": round(high_risk_weight, 1),
        "warnings": warnings,
        "volatility": None,
        "beta": None,
        "sharpe": None,
        "drawdown": None,
        "_note": "volatility/beta/sharpe/drawdown require price data — not calculated",
    }
