from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from src.backtest.engine import BUY_FEE, BUY_SLIPPAGE, SELL_FEE, SELL_SLIPPAGE, SELL_TAX
from src.data.universe import UNIVERSE
from src.strategies.momentum_strategy import current_signal

ORDER_COLUMNS = [
    "date",
    "signal_date",
    "tic",
    "name",
    "action",
    "current_quantity",
    "current_price",
    "current_value",
    "current_weight",
    "target_weight",
    "target_value",
    "diff_value",
    "order_quantity",
    "estimated_trade_value",
    "estimated_fee",
    "estimated_tax",
    "estimated_slippage",
    "reason",
]


@dataclass
class OrderPlanResult:
    plan: pd.DataFrame
    signals: pd.DataFrame
    risk_checks: list[str]
    generated_at: str
    signal_date: str
    price_date: str
    next_rebalance_date: str
    total_assets: float
    cash: float
    target_stock_weight: float
    target_cash_weight: float
    projected_cash: float


def load_holdings(path: str | Path) -> pd.DataFrame:
    holdings = pd.read_csv(path, dtype={"tic": str})
    required = {"tic", "name", "quantity", "avg_price"}
    missing = required - set(holdings.columns)
    if missing:
        raise ValueError(f"holdings file missing columns: {sorted(missing)}")
    holdings = holdings.copy()
    holdings["tic"] = holdings["tic"].astype(str).str.zfill(6)
    holdings["name"] = holdings["name"].fillna("")
    holdings["quantity"] = pd.to_numeric(holdings["quantity"], errors="coerce").fillna(0).astype(int)
    holdings["avg_price"] = pd.to_numeric(holdings["avg_price"], errors="coerce").fillna(0.0)
    return holdings


def latest_price_map(data: pd.DataFrame, price_date: str) -> dict[str, float]:
    day = data.loc[data["date"] == price_date]
    return {str(row.tic).zfill(6): float(row.close) for row in day.itertuples(index=False)}


def resolve_signal_date(data: pd.DataFrame, asof: str) -> str:
    dates = sorted(data.loc[data["date"] <= asof, "date"].unique())
    if not dates:
        raise ValueError(f"no price data on or before {asof}")
    return str(dates[-1])


def next_monthly_rebalance_date(price_date: str) -> str:
    current = pd.Timestamp(price_date)
    first_next_month = (current + pd.offsets.MonthBegin(1)).normalize()
    if first_next_month.weekday() >= 5:
        first_next_month = first_next_month + pd.offsets.BDay(1)
    return first_next_month.strftime("%Y-%m-%d")


def _name_map(holdings: pd.DataFrame) -> dict[str, str]:
    names = {code: name for code, name in UNIVERSE}
    for row in holdings.itertuples(index=False):
        if row.name:
            names[str(row.tic).zfill(6)] = str(row.name)
    return names


def _trade_costs(action: str, qty: int, price: float) -> tuple[float, float, float, float]:
    gross = float(qty) * float(price)
    if action == "BUY":
        fee = gross * BUY_FEE
        tax = 0.0
        slippage = gross * BUY_SLIPPAGE
    elif action == "SELL":
        fee = gross * SELL_FEE
        tax = gross * SELL_TAX
        slippage = gross * SELL_SLIPPAGE
    else:
        fee = tax = slippage = 0.0
    return gross, fee, tax, slippage


def build_monthly_order_plan(
    data: pd.DataFrame,
    holdings: pd.DataFrame,
    cash: float,
    variant: dict,
    asof: str,
    generated_at: str | None = None,
) -> OrderPlanResult:
    generated_at = generated_at or pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S")
    signal_date = resolve_signal_date(data, asof)
    price_date = signal_date
    signals = current_signal(data, signal_date, variant)
    max_position = float(variant.get("max_position", 0.25))

    selected = signals.loc[signals["selected"]].copy()
    target_weights = {str(row.tic).zfill(6): float(row.target_weight) for row in selected.itertuples(index=False)}
    prices = latest_price_map(data, price_date)
    holdings = holdings.copy()
    holdings["tic"] = holdings["tic"].astype(str).str.zfill(6)
    names = _name_map(holdings)

    risk_checks: list[str] = []
    if target_weights and max(target_weights.values()) > max_position + 1e-12:
        raise ValueError("target weight exceeds max_position")
    if sum(target_weights.values()) > 1.0 + 1e-12:
        raise ValueError("target stock weight exceeds 100%")
    risk_checks.append("PASS: target weights respect max_position and total stock exposure limits")

    current_qty = holdings.set_index("tic")["quantity"].to_dict() if not holdings.empty else {}
    current_values: dict[str, float] = {}
    price_missing: set[str] = set()
    for tic, qty in current_qty.items():
        price = prices.get(tic)
        if price is None:
            current_values[tic] = 0.0
            price_missing.add(tic)
        else:
            current_values[tic] = int(qty) * price
    if price_missing:
        risk_checks.append(f"WARN: missing price data; orders excluded for {', '.join(sorted(price_missing))}")

    total_assets = float(cash) + sum(current_values.values())
    if total_assets <= 0:
        raise ValueError("total assets must be positive")

    rows_by_tic: dict[str, dict] = {}
    universe_tics = set(current_qty) | set(target_weights)
    for tic in sorted(universe_tics):
        price = prices.get(tic)
        qty = int(current_qty.get(tic, 0))
        current_value = float(current_values.get(tic, 0.0))
        target_weight = float(target_weights.get(tic, 0.0))
        target_value = total_assets * target_weight
        diff_value = target_value - current_value
        reason = "target_rebalance"
        if tic in price_missing or price is None:
            reason = "price_data_missing_order_excluded"
        rows_by_tic[tic] = {
            "date": generated_at.split(" ")[0],
            "signal_date": signal_date,
            "tic": tic,
            "name": names.get(tic, ""),
            "action": "HOLD",
            "current_quantity": qty,
            "current_price": price if price is not None else 0.0,
            "current_value": current_value,
            "current_weight": current_value / total_assets,
            "target_weight": target_weight,
            "target_value": target_value,
            "diff_value": diff_value,
            "order_quantity": 0,
            "estimated_trade_value": 0.0,
            "estimated_fee": 0.0,
            "estimated_tax": 0.0,
            "estimated_slippage": 0.0,
            "reason": reason,
        }

    projected_cash = float(cash)
    sell_tics = [tic for tic, row in rows_by_tic.items() if row["diff_value"] < 0 and row["current_price"] > 0]
    for tic in sell_tics:
        row = rows_by_tic[tic]
        desired_qty = int(abs(row["diff_value"]) // row["current_price"])
        qty = min(desired_qty, int(row["current_quantity"]))
        if qty <= 0:
            row["reason"] = "already_near_target"
            continue
        gross, fee, tax, slippage = _trade_costs("SELL", qty, row["current_price"])
        row.update({
            "action": "SELL",
            "order_quantity": qty,
            "estimated_trade_value": gross,
            "estimated_fee": fee,
            "estimated_tax": tax,
            "estimated_slippage": slippage,
            "reason": "reduce_or_exit_to_target",
        })
        projected_cash += gross - fee - tax - slippage

    buy_candidates = []
    rank_map = signals.dropna(subset=["momentum_rank"]).set_index("tic")["momentum_rank"].to_dict() if not signals.empty else {}
    for tic, row in rows_by_tic.items():
        if row["diff_value"] > 0 and row["current_price"] > 0:
            buy_candidates.append((float(rank_map.get(tic, 9999.0)), tic))
    for _rank, tic in sorted(buy_candidates):
        row = rows_by_tic[tic]
        desired_qty = int(row["diff_value"] // (row["current_price"] * (1.0 + BUY_FEE + BUY_SLIPPAGE)))
        affordable_qty = int(projected_cash // (row["current_price"] * (1.0 + BUY_FEE + BUY_SLIPPAGE)))
        qty = max(0, min(desired_qty, affordable_qty))
        if qty <= 0:
            row["reason"] = "cash_limited_no_order" if desired_qty > 0 else "already_near_target"
            continue
        gross, fee, tax, slippage = _trade_costs("BUY", qty, row["current_price"])
        row.update({
            "action": "BUY",
            "order_quantity": qty,
            "estimated_trade_value": gross,
            "estimated_fee": fee,
            "estimated_tax": tax,
            "estimated_slippage": slippage,
            "reason": "buy_to_target",
        })
        projected_cash -= gross + fee + slippage

    if projected_cash < -1e-6:
        raise ValueError("projected cash is negative after order sizing")
    risk_checks.append("PASS: buy orders are scaled to available cash including estimated fees and slippage")
    risk_checks.append("PASS: sell quantities do not exceed current holdings")
    risk_checks.append("PASS: this module creates a review plan only; no broker API or order execution is called")

    plan = pd.DataFrame(rows_by_tic.values(), columns=ORDER_COLUMNS).sort_values(["action", "tic"]).reset_index(drop=True)
    plan.loc[plan["order_quantity"].eq(0), "action"] = "HOLD"
    return OrderPlanResult(
        plan=plan,
        signals=signals,
        risk_checks=risk_checks,
        generated_at=generated_at,
        signal_date=signal_date,
        price_date=price_date,
        next_rebalance_date=next_monthly_rebalance_date(price_date),
        total_assets=total_assets,
        cash=float(cash),
        target_stock_weight=sum(target_weights.values()),
        target_cash_weight=max(0.0, 1.0 - sum(target_weights.values())),
        projected_cash=projected_cash,
    )


def _money(value: float) -> str:
    return f"{value:,.0f} KRW"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _markdown_table(rows: list[dict], columns: list[str]) -> str:
    if not rows:
        return "- None\n"
    lines = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join(["---"] * len(columns)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(row.get(col, "")) for col in columns) + " |")
    return "\n".join(lines) + "\n"


def build_order_plan_report(result: OrderPlanResult) -> str:
    plan = result.plan.copy()
    display_cols = ["tic", "name", "action", "current_quantity", "current_weight", "target_weight", "order_quantity", "reason"]
    table_frame = plan.copy()
    table_frame["current_weight"] = table_frame["current_weight"].map(_pct)
    table_frame["target_weight"] = table_frame["target_weight"].map(_pct)
    sections = {}
    for action in ["BUY", "SELL", "HOLD"]:
        rows = table_frame.loc[table_frame["action"].eq(action), display_cols].to_dict("records")
        sections[action] = _markdown_table(rows, display_cols)
    summary = plan.groupby("action")["estimated_trade_value"].sum().to_dict()

    return "\n".join([
        "# Monthly Order Plan",
        "",
        "This file is a paper trading review plan only. It is not an order instruction.",
        "No broker API, order routing, or automated execution is connected.",
        "",
        "## Summary",
        "",
        f"- Generated at: {result.generated_at}",
        f"- Signal date: {result.signal_date}",
        f"- Price date: {result.price_date}",
        f"- Next monthly rebalance reference date: {result.next_rebalance_date}",
        f"- Current total assets: {_money(result.total_assets)}",
        f"- Current cash: {_money(result.cash)}",
        f"- Projected cash after estimated trades: {_money(result.projected_cash)}",
        f"- Target stock weight: {_pct(result.target_stock_weight)}",
        f"- Target cash weight: {_pct(result.target_cash_weight)}",
        "",
        "## Order Summary",
        "",
        f"- BUY estimated trade value: {_money(float(summary.get('BUY', 0.0)))}",
        f"- SELL estimated trade value: {_money(float(summary.get('SELL', 0.0)))}",
        f"- HOLD rows: {int(plan['action'].eq('HOLD').sum())}",
        "",
        "## BUY",
        "",
        sections["BUY"],
        "## SELL",
        "",
        sections["SELL"],
        "## HOLD",
        "",
        sections["HOLD"],
        "## Risk Checks",
        "",
        "\n".join(f"- {check}" for check in result.risk_checks),
        "",
        "## Warning",
        "",
        "- Review manually before any action.",
        "- This project does not place orders.",
        "- Monthly rebalance remains the only operating rebalance cycle; daily monitoring is alert-only.",
        "",
    ])


def write_order_plan(result: OrderPlanResult, outdir: str | Path) -> tuple[Path, Path]:
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    csv_path = out / "order_plan.csv"
    md_path = out / "order_plan.md"
    result.plan.to_csv(csv_path, index=False, encoding="utf-8-sig")
    md_path.write_text(build_order_plan_report(result), encoding="utf-8")
    return csv_path, md_path
