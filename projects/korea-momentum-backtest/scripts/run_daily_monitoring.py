from __future__ import annotations

import argparse

from _bootstrap import ROOT, load_yaml, resolve_date
from src.analysis.daily_monitoring import build_daily_monitoring_status
from src.data.krx_loader import ensure_results_dir, fetch_kospi_benchmark, fetch_stock_data
from src.strategies.variants import get_variant


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    config = load_yaml(args.config)
    start = str(config["start_date"])
    end = resolve_date(config.get("end_date", "latest"))
    out = ensure_results_dir(ROOT / "results")
    data, _excluded = fetch_stock_data(str(config["data_start"]), end)
    kospi = fetch_kospi_benchmark(start, end)
    status = build_daily_monitoring_status(data, kospi, get_variant(config.get("strategy", "Variant A")))
    status.to_csv(out / "daily_monitoring_status.csv", index=False, encoding="utf-8-sig")
    report = (
        "# Daily Monitoring Report\n\n"
        "Alert-only. No orders are generated.\n\n"
        "```csv\n"
        f"{status.to_csv(index=False)}"
        "```\n"
    )
    (out / "daily_monitoring_report.md").write_text(report, encoding="utf-8")
    print(status.to_string(index=False))


if __name__ == "__main__":
    main()
