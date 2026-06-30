from __future__ import annotations

import argparse

from _bootstrap import ROOT, load_yaml, resolve_date
from src.analysis.compare_variants import compare_variants
from src.data.krx_loader import ensure_results_dir, fetch_kospi_benchmark, fetch_stock_data
from src.strategies.variants import MAX_POSITION_VARIANTS, VARIANTS


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    config = load_yaml(args.config)
    start = str(config["start_date"])
    end = resolve_date(config.get("end_date", "latest"))
    out = ensure_results_dir(ROOT / config.get("output_dir", "results/korea_rally_2020_2021"))
    data, _excluded = fetch_stock_data(str(config["data_start"]), end)
    kospi = fetch_kospi_benchmark(start, end)
    comparison = compare_variants(data, kospi, VARIANTS + MAX_POSITION_VARIANTS, start, end)
    comparison.to_csv(out / "variant_comparison.csv", index=False, encoding="utf-8-sig")
    print(comparison.to_string(index=False))


if __name__ == "__main__":
    main()

