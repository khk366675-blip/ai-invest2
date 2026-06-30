"""Manual portfolio position state.

This module manages a user-editable CSV with current portfolio weights.
It is rule-based and does not connect to brokerage accounts, trade, optimize,
or call an LLM.

P-1 Schema (simplified, operational):
- code: 6-digit stock code (normalized)
- name: stock name
- status: holding / watch / candidate / excluded / cash / unknown
- current_weight_pct: current portfolio weight percentage
- target_weight_pct: target portfolio weight percentage
- avg_price: average purchase price (optional)
- quantity: number of shares (optional)
- market_value: current market value (optional)
- memo: user notes
- updated_at: last update timestamp
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from config import PORTFOLIO_POSITIONS_PATH


FIELDS = [
    "asset_type",
    "ticker",
    "code",
    "name",
    "status",
    "sector",
    "theme",
    "current_weight_pct",
    "target_weight_pct",
    "conviction",
    "risk_level",
    "liquidity",
    "currency",
    "entry_reason",
    "exit_trigger",
    "avg_price",
    "quantity",
    "market_value",
    "memo",
    "updated_at",
]

STATUSES = {"holding", "watch", "candidate", "excluded", "cash", "unknown"}


def _default_path(path: Path | None) -> Path:
    return path or PORTFOLIO_POSITIONS_PATH


def _parse_float(value: object) -> float | None:
    """Parse float value, return None if invalid."""
    try:
        val = float(str(value or "").replace("%", "").replace(",", "").strip())
        return val if val != 0.0 else None
    except ValueError:
        return None


def _parse_int(value: object) -> int | None:
    """Parse int value, return None if invalid."""
    try:
        val = int(str(value or "").replace(",", "").strip())
        return val if val != 0 else None
    except ValueError:
        return None


def _normalize_code(code: str) -> str:
    """Normalize stock code to 6 digits with leading zeros."""
    code = str(code).strip()
    if code.isdigit():
        return code.zfill(6)
    return code


def _fmt_number(value: float | None) -> str:
    if value is None:
        return ""
    if abs(value) < 0.00001:
        return ""
    return f"{value:.1f}"


def _normalize_row(row: dict) -> dict[str, str]:
    """Normalize a row to P-1 schema."""
    # Handle legacy ticker -> code migration
    code = row.get("code", "") or row.get("ticker", "")
    code = _normalize_code(code)
    
    name = str(row.get("name", "") or "").strip()
    status = str(row.get("status", "") or "unknown").strip().lower()
    if status not in STATUSES:
        status = "unknown"
    
    current_weight = _parse_float(row.get("current_weight_pct"))
    target_weight = _parse_float(row.get("target_weight_pct"))
    avg_price = _parse_float(row.get("avg_price"))
    quantity = _parse_int(row.get("quantity"))
    market_value = _parse_float(row.get("market_value"))
    memo = str(row.get("memo", "") or "").strip()
    updated_at = str(row.get("updated_at", "") or "").strip()
    
    if not updated_at:
        updated_at = datetime.now().isoformat(timespec="seconds")
    
    return {
        "code": code,
        "name": name,
        "status": status,
        "current_weight_pct": _fmt_number(current_weight),
        "target_weight_pct": _fmt_number(target_weight),
        "avg_price": _fmt_number(avg_price),
        "quantity": str(quantity) if quantity is not None else "",
        "market_value": _fmt_number(market_value),
        "memo": memo,
        "updated_at": updated_at,
    }


def _sample_rows() -> list[dict[str, str]]:
    now = datetime.now().isoformat(timespec="seconds")
    return [
        {
            "code": "000000",
            "name": "현금",
            "status": "cash",
            "current_weight_pct": "100.0",
            "target_weight_pct": "100.0",
            "avg_price": "",
            "quantity": "",
            "market_value": "",
            "memo": "수동 편집용 초기 현금 포지션",
            "updated_at": now,
        }
    ]


def load_positions(path: Path | None = None) -> list[dict]:
    """Load manual portfolio positions from CSV."""
    target = _default_path(path)
    if not target.exists():
        return []
    with target.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = []
        seen_codes = set()
        for row in reader:
            normalized = _normalize_row(row)
            code = normalized["code"]
            # Handle duplicates: last row wins
            if code in seen_codes:
                rows = [r for r in rows if r["code"] != code]
            rows.append(normalized)
            seen_codes.add(code)
        return rows


def load_positions_with_status(path: Path | None = None) -> dict:
    """Load portfolio positions with source_status and warnings.
    
    Returns:
        {
            "positions": [...],
            "source_status": "ok" | "not_configured" | "error",
            "warnings": [...]
        }
    """
    target = _default_path(path)
    warnings: list[str] = []
    
    # File doesn't exist - this is normal for new users
    if not target.exists():
        return {
            "positions": [],
            "source_status": "not_configured",
            "warnings": [],
        }
    
    # File exists - try to load it
    try:
        with target.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            rows = []
            seen_codes = set()
            for row in reader:
                normalized = _normalize_row(row)
                code = normalized["code"]
                # Handle duplicates: last row wins
                if code in seen_codes:
                    rows = [r for r in rows if r["code"] != code]
                rows.append(normalized)
                seen_codes.add(code)
            
            # File loaded successfully
            return {
                "positions": rows,
                "source_status": "ok",
                "warnings": warnings,
            }
    except Exception as exc:
        # Parse error - this is a real problem
        warnings.append(f"Portfolio positions file parse error: {type(exc).__name__}")
        return {
            "positions": [],
            "source_status": "error",
            "warnings": warnings,
        }


def save_positions(rows: list[dict], path: Path | None = None) -> None:
    """Save manual portfolio positions to CSV."""
    target = _default_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(_normalize_row(row))


def init_positions(path: Path | None = None) -> bool:
    """Create a sample positions CSV. Returns False when file already exists."""
    target = _default_path(path)
    if target.exists():
        return False
    save_positions(_sample_rows(), target)
    return True


def summarize_portfolio(rows: list[dict]) -> dict:
    """Summarize portfolio weights and basic risk guardrails."""
    by_status: defaultdict[str, float] = defaultdict(float)
    by_asset_type: defaultdict[str, float] = defaultdict(float)
    by_sector: defaultdict[str, float] = defaultdict(float)
    by_theme: defaultdict[str, float] = defaultdict(float)
    
    warnings: list[str] = []
    total_weight = 0.0
    cash_weight = 0.0
    single_name_max = 0.0
    high_risk_weight = 0.0

    for row in rows:
        status = str(row.get("status", "")).strip().lower()
        weight = _parse_float(row.get("current_weight_pct")) or 0.0
        code = row.get("code", "") or row.get("ticker", "")
        name = row.get("name", "")

        # backward compatibility: if code/ticker is Cash, enforce status cash
        if str(code).lower() == "krw" or name == "Cash" or name == "현금":
            status = "cash"

        if status:
            by_status[status] += weight
        
        total_weight += weight
        
        # Get extra fields safely for report details
        asset_type = str(row.get("asset_type") or "").strip()
        sector = str(row.get("sector") or "").strip()
        theme = str(row.get("theme") or "").strip()
        risk_level = str(row.get("risk_level") or "").strip().lower()
        
        if status == "cash":
            cash_weight += weight
            by_asset_type["cash"] += weight
            by_sector["cash"] += weight
            by_theme["cash"] += weight
        else:
            if not asset_type:
                asset_type = "stock"
            if not sector:
                sector = "unknown"
            if not theme:
                theme = "unknown"
                
            by_asset_type[asset_type] += weight
            by_sector[sector] += weight
            by_theme[theme] += weight
            
            if risk_level == "high":
                high_risk_weight += weight
            
            if status == "holding":
                single_name_max = max(single_name_max, weight)
                if weight > 10.0:
                    warnings.append(f"single stock weight over 10%: {code} {name} {weight:.1f}%")
        
        if status and status not in STATUSES:
            warnings.append(f"unknown status: {status} for {code} {name}")

    if total_weight < 95.0 or total_weight > 105.0:
        warnings.append(f"total current_weight_pct outside 95~105%: {total_weight:.1f}%")
    if cash_weight < 5.0 and total_weight > 0:
        warnings.append(f"cash weight below 5%: {cash_weight:.1f}%")

    return {
        "total_weight_pct": round(total_weight, 1),
        "cash_weight_pct": round(cash_weight, 1),
        "by_status": _round_map(by_status),
        "by_asset_type": _round_map(by_asset_type),
        "by_sector": _round_map(by_sector),
        "by_theme": _round_map(by_theme),
        "high_risk_weight_pct": round(high_risk_weight, 1),
        "single_name_max_weight_pct": round(single_name_max, 1),
        "warnings": warnings,
    }


def _round_map(values: dict[str, float]) -> dict[str, float]:
    return {key: round(val, 1) for key, val in sorted(values.items())}


def _print_summary(summary: dict) -> None:
    print(f"total_weight_pct\t{summary['total_weight_pct']}")
    print(f"cash_weight_pct\t{summary['cash_weight_pct']}")
    print(f"single_name_max_weight_pct\t{summary['single_name_max_weight_pct']}")
    print("by_status")
    for key, value in summary["by_status"].items():
        print(f"  {key}\t{value}")
    print("warnings")
    if summary["warnings"]:
        for warning in summary["warnings"]:
            print(f"  - {warning}")
    else:
        print("  - none")


def list_positions(path: Path | None = None) -> list[dict]:
    """Return all portfolio positions as a list of dicts."""
    return load_positions(path)


def get_position_by_code(code: str, path: Path | None = None) -> dict | None:
    """Get a single position by code. Returns None if not found."""
    code = _normalize_code(code)
    rows = load_positions(path)
    for row in rows:
        if row.get("code") == code:
            return row
    return None


def add_position(position: dict, path: Path | None = None) -> dict:
    """Add a new position. If code already exists, update it instead."""
    code = _normalize_code(str(position.get("code", "")).strip())
    if not code:
        return {"ok": False, "error": "code is required"}
    rows = load_positions(path)
    for i, row in enumerate(rows):
        if row.get("code") == code:
            merged = {**row, **position}
            merged["code"] = code
            merged["updated_at"] = datetime.now().isoformat(timespec="seconds")
            rows[i] = _normalize_row(merged)
            save_positions(rows, path)
            return {"ok": True, "position": rows[i], "updated": True}
    position["code"] = code
    position["updated_at"] = datetime.now().isoformat(timespec="seconds")
    new_row = _normalize_row(position)
    rows.append(new_row)
    save_positions(rows, path)
    return {"ok": True, "position": new_row, "updated": False}


def update_position(code: str, updates: dict, path: Path | None = None) -> dict:
    """Update fields of an existing position identified by code."""
    code = _normalize_code(str(code).strip())
    rows = load_positions(path)
    for i, row in enumerate(rows):
        if row.get("code") == code:
            merged = {**row, **updates}
            merged["code"] = code
            merged["updated_at"] = datetime.now().isoformat(timespec="seconds")
            rows[i] = _normalize_row(merged)
            save_positions(rows, path)
            return {"ok": True, "position": rows[i]}
    return {"ok": False, "error": f"code not found: {code}"}


def delete_position(code: str, path: Path | None = None) -> dict:
    """Delete a position by code."""
    code = _normalize_code(str(code).strip())
    rows = load_positions(path)
    new_rows = [row for row in rows if row.get("code") != code]
    if len(new_rows) == len(rows):
        return {"ok": False, "error": f"code not found: {code}"}
    save_positions(new_rows, path)
    return {"ok": True, "deleted": code}


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage manual portfolio position state")
    sub = parser.add_subparsers(dest="command", required=True)

    init_p = sub.add_parser("init", help="Create sample data/portfolio_positions.csv")
    init_p.add_argument("--path", type=Path, default=PORTFOLIO_POSITIONS_PATH)

    summary_p = sub.add_parser("summary", help="Summarize current portfolio positions")
    summary_p.add_argument("--path", type=Path, default=PORTFOLIO_POSITIONS_PATH)

    args = parser.parse_args()
    if args.command == "init":
        created = init_positions(args.path)
        if created:
            print(f"created {args.path}")
            print("Edit this CSV manually with your actual portfolio weights before using Portfolio Manager.")
        else:
            print(f"exists {args.path} -- not overwritten")
    elif args.command == "summary":
        _print_summary(summarize_portfolio(load_positions(args.path)))


if __name__ == "__main__":
    main()

