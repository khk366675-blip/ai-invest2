from __future__ import annotations

import argparse

from _bootstrap import ROOT, load_yaml, resolve_date
from src.backtest.engine import run_backtest
from src.backtest.metrics import benchmark_curve, cash_exposure, monthly_returns, summary
from src.backtest.report import write_basic_report, write_charts
from src.data.krx_loader import ensure_results_dir, fetch_kospi_benchmark, fetch_stock_data
from src.strategies.variants import get_variant


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    config = load_yaml(args.config)
    start = str(config["start_date"])
    end = resolve_date(config.get("end_date", "latest"))
    variant = get_variant(config.get("strategy", "Variant A"))
    frequency = config.get("rebalance_frequency", variant.get("rebalance_frequency", "monthly"))
    out = ensure_results_dir(ROOT / config.get("output_dir", "results/korea_rally_2020_2021"))
    data, excluded = fetch_stock_data(str(config["data_start"]), end)
    kospi = fetch_kospi_benchmark(start, end)
    equity, positions, trades, signals = run_backtest(data, variant, start, end, frequency)
    bench = benchmark_curve(kospi, equity)
    equity.to_csv(out / "equity_curve.csv", index=False, encoding="utf-8-sig")
    bench.to_csv(out / "benchmark_curve.csv", index=False, encoding="utf-8-sig")
    positions.to_csv(out / "positions.csv", index=False, encoding="utf-8-sig")
    trades.to_csv(out / "trades.csv", index=False, encoding="utf-8-sig")
    monthly_returns(equity).to_csv(out / "monthly_returns.csv", index=False, encoding="utf-8-sig")
    cash_exposure(equity, positions).to_csv(out / "cash_exposure.csv", index=False, encoding="utf-8-sig")
    signals.to_csv(out / "signals.csv", index=False, encoding="utf-8-sig")
    metrics = summary(equity, bench, trades)
    metrics["excluded_tickers"] = excluded
    write_basic_report(metrics, out)
    write_charts(equity, bench, out)
    print(f"Saved outputs to {out}")


if __name__ == "__main__":
    main()

