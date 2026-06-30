from __future__ import annotations

import argparse

from _bootstrap import ROOT, load_yaml, resolve_date
from src.analysis.current_signal import build_current_signal
from src.data.krx_loader import ensure_results_dir, fetch_stock_data
from src.strategies.variants import get_variant


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    config = load_yaml(args.config)
    end = resolve_date(config.get("end_date", "latest"))
    out = ensure_results_dir(ROOT / config.get("output_dir", "results/korea_rally_2020_2021"))
    data, _excluded = fetch_stock_data(str(config["data_start"]), end)
    signal = build_current_signal(data, get_variant(config.get("strategy", "Variant A")))
    signal.to_csv(out / "current_signal.csv", index=False, encoding="utf-8-sig")
    print(signal.loc[signal["selected"]].to_string(index=False))


if __name__ == "__main__":
    main()

