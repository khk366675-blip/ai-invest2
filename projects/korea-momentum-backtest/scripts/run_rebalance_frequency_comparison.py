from __future__ import annotations

import argparse

from _bootstrap import ROOT, load_yaml, resolve_date
from src.analysis.rebalance_frequency import compare_rebalance_frequency
from src.data.krx_loader import ensure_results_dir, fetch_kospi_benchmark, fetch_stock_data
from src.strategies.variants import get_variant


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    config = load_yaml(args.config)
    start = str(config["start_date"])
    end = resolve_date(config.get("end_date", "latest"))
    out = ensure_results_dir(ROOT / config.get("output_dir", "results"))
    data, _excluded = fetch_stock_data(str(config["data_start"]), end)
    kospi = fetch_kospi_benchmark(start, end)
    result = compare_rebalance_frequency(data, kospi, get_variant(config.get("strategy", "Variant A")), start, end, config.get("threshold", {}))
    result.to_csv(out / "rebalance_frequency_comparison.csv", index=False, encoding="utf-8-sig")
    print(result.to_string(index=False))


if __name__ == "__main__":
    main()

