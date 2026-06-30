from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


def pct(value: float) -> str:
    return "-" if pd.isna(value) else f"{value * 100:.2f}%"


def write_basic_report(summary: dict, output_dir: Path, title: str = "Korea Momentum Backtest") -> None:
    lines = [
        f"# {title}",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Strategy Return | {pct(summary['strategy_return'])} |",
        f"| KOSPI Return | {pct(summary['kospi_return'])} |",
        f"| Excess Return | {pct(summary['excess_return'])} |",
        f"| CAGR | {pct(summary['cagr'])} |",
        f"| Volatility | {pct(summary['annualized_volatility'])} |",
        f"| Sharpe | {summary['sharpe']:.3f} |",
        f"| Max Drawdown | {pct(summary['max_drawdown'])} |",
        f"| Trades | {summary['number_of_trades']} |",
        f"| Turnover | {summary['turnover']:.3f} |",
        f"| Trade Cost | {summary['total_trade_cost']:,.0f} |",
        "",
        "## Limitations",
        "",
        "- Survivorship bias is possible because the universe is fixed.",
        "- Dividends are not included.",
        "- Execution assumes rebalance-day close.",
        "- Trading halt and administrative issue handling is simplified.",
        "- This project does not connect to a broker API and does not place orders.",
    ]
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_charts(equity: pd.DataFrame, benchmark: pd.DataFrame, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    plt.figure(figsize=(10, 5))
    plt.plot(pd.to_datetime(equity["date"]), equity["portfolio_value"], label="Strategy")
    plt.plot(pd.to_datetime(benchmark["date"]), benchmark["benchmark_value"], label="KOSPI")
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_dir / "equity_curve.png", dpi=150)
    plt.close()
    dd = equity["portfolio_value"] / equity["portfolio_value"].cummax() - 1.0
    plt.figure(figsize=(10, 4))
    plt.plot(pd.to_datetime(equity["date"]), dd)
    plt.tight_layout()
    plt.savefig(output_dir / "drawdown.png", dpi=150)
    plt.close()

