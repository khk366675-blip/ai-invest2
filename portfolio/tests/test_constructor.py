import csv


def _write_macro(path):
    path.write_text(
        "\n".join(
            [
                "date: 2026-05-04",
                "market_regime: risk_off",
                "kospi_trend: down",
                "kosdaq_trend: sideways",
                "usdkrw_view: rising",
                "interest_rate_view: stable",
                "inflation_view: stable",
                "global_risk: high",
                "notes:",
                "  - test macro note",
            ]
        ),
        encoding="utf-8",
    )


def _write_universe(path):
    rows = [
        {
            "asset_type": "cash",
            "ticker": "KRW",
            "name": "KRW Cash",
            "sector": "cash",
            "theme": "cash",
            "risk_level": "low",
            "liquidity": "high",
            "currency": "KRW",
            "role": "cash_buffer",
            "enabled": "true",
        },
        {
            "asset_type": "etf",
            "ticker": "SEMICON",
            "name": "Semiconductor ETF",
            "sector": "Semiconductor",
            "theme": "Semiconductor",
            "risk_level": "high",
            "liquidity": "high",
            "currency": "KRW",
            "role": "sector_exposure",
            "enabled": "true",
        },
        {
            "asset_type": "etf",
            "ticker": "DISABLED",
            "name": "Disabled ETF",
            "sector": "Disabled",
            "theme": "Disabled",
            "risk_level": "medium",
            "liquidity": "medium",
            "currency": "KRW",
            "role": "sector_exposure",
            "enabled": "false",
        },
    ]
    from portfolio.constructor import UNIVERSE_FIELDS

    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=UNIVERSE_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def _candidate(action="watchlist"):
    return {
        "code": "123456",
        "name": "CandidateCo",
        "action": action,
        "watch_weight_pct": "1.5",
        "quality_score": "82",
        "investment_score": "68",
        "risk_score": "45",
        "sector": "Beauty",
        "theme": "Beauty Medical",
    }


def test_sample_macro_snapshot_loads():
    from portfolio.constructor import load_macro_snapshot

    macro = load_macro_snapshot()

    assert macro["market_regime"] == "neutral"
    assert macro["global_risk"] == "medium"
    assert isinstance(macro["notes"], list)


def test_asset_universe_loads_enabled_only(tmp_path):
    from portfolio.constructor import load_asset_universe

    universe_path = tmp_path / "asset_universe.csv"
    _write_universe(universe_path)

    rows = load_asset_universe(universe_path)

    assert [row["ticker"] for row in rows] == ["KRW", "SEMICON"]
    assert all(row["enabled"] == "true" for row in rows)


def test_constructor_input_report_created_with_watchlist_and_opportunities(tmp_path):
    from portfolio.constructor import (
        build_constructor_input,
        load_asset_universe,
        load_macro_snapshot,
        write_constructor_input,
    )

    macro_path = tmp_path / "macro_snapshot.yaml"
    universe_path = tmp_path / "asset_universe.csv"
    output_path = tmp_path / "portfolio_constructor_input.md"
    _write_macro(macro_path)
    _write_universe(universe_path)

    report = build_constructor_input(
        load_macro_snapshot(macro_path),
        load_asset_universe(universe_path),
        [_candidate("watchlist")],
        starting_cash_pct=100,
    )
    write_constructor_input(report, output_path)

    assert output_path.exists()
    assert "# Portfolio Constructor Input" in report
    assert "starting_cash_pct: 100.0%" in report
    assert "시장국면: risk_off" in report
    assert "| CandidateCo (123456) | watchlist | 1.5% |" in report
    assert "watchlist는 실제 편입 금지" in report
    assert "sector Beauty: 후보 1개, universe 자산 0개" in report
    assert "sector Semiconductor: 후보 0개, universe 자산 1개" in report
    assert "Disabled ETF" not in report


def test_candidate_registry_loader(tmp_path):
    from portfolio.constructor import load_candidate_registry

    path = tmp_path / "candidate_registry.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(_candidate().keys()))
        writer.writeheader()
        writer.writerow(_candidate())

    rows = load_candidate_registry(path)

    assert rows[0]["name"] == "CandidateCo"
    assert rows[0]["action"] == "watchlist"
