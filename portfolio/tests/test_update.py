import csv


def _write_debate_result(path, *, code="214450", name="TestCo", action="watchlist"):
    include = "true" if action == "include" else "false"
    weight = "2.0" if action == "include" else "0.0"
    watch_weight = "1.5" if action in {"watchlist", "data_required"} else "0.0"
    path.write_text(
        "\n".join(
            [
                "---",
                f'code: "{code}"',
                f'name: "{name}"',
                "date: 2026-05-03",
                f"action: {action}",
                f"include: {include}",
                f"weight_pct: {weight}",
                f"watch_weight_pct: {watch_weight}",
                "conviction: medium",
                "---",
                "",
                "# Debate Result",
                "",
            ]
        ),
        encoding="utf-8",
    )


def _write_positions(path):
    from portfolio.state import FIELDS

    row = {
        "asset_type": "cash",
        "ticker": "KRW",
        "name": "Cash",
        "sector": "cash",
        "theme": "cash",
        "current_weight_pct": "100",
        "target_weight_pct": "100",
        "conviction": "none",
        "risk_level": "low",
        "liquidity": "high",
        "currency": "KRW",
        "entry_reason": "",
        "exit_trigger": "",
        "updated_at": "2026-05-03T00:00:00",
    }
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerow(row)


def _patch_update_paths(tmp_path, monkeypatch, action="watchlist"):
    from portfolio import registry
    from portfolio import update

    debate_dir = tmp_path / "debates"
    debate_dir.mkdir()
    _write_debate_result(debate_dir / "TestCo_20260503.md", action=action)

    registry_path = tmp_path / "candidate_registry.csv"
    positions_path = tmp_path / "portfolio_positions.csv"
    report_path = tmp_path / "portfolio_manager_report.md"
    json_report_path = tmp_path / "portfolio_manager_report.json"
    snapshot_path = tmp_path / "market_snapshot.json"
    _write_positions(positions_path)

    monkeypatch.setattr(update, "CANDIDATE_REGISTRY_CSV", registry_path)
    monkeypatch.setattr(update, "PORTFOLIO_POSITIONS_PATH", positions_path)
    monkeypatch.setattr(update, "PORTFOLIO_REPORT_PATH", report_path)
    monkeypatch.setattr(update, "PORTFOLIO_REPORT_JSON_PATH", json_report_path)
    monkeypatch.setattr(update, "MARKET_SNAPSHOT_JSON_PATH", snapshot_path)
    empty_radar = tmp_path / "empty_radar"
    empty_radar.mkdir()
    monkeypatch.setattr(
        update,
        "build_registry",
        lambda output_path: registry.build_registry(input_dirs=[debate_dir], output_path=output_path, db_dirs=[], radar_path=empty_radar),
    )
    return update, registry_path, report_path, json_report_path


def _assert_update_success(result, registry_path, report_path, json_report_path):
    assert result["ok"] is True
    assert result["candidate_count"] == 1
    assert result["watchlist_count"] == 1
    assert result["include_count"] == 0
    assert registry_path.exists()
    assert report_path.exists()
    assert json_report_path.exists()
    assert result["registry_path"].endswith("candidate_registry.csv")
    assert result["portfolio_report_path"].endswith("portfolio_manager_report.md")
    assert result["json_report_path"].endswith("portfolio_manager_report.json")


def test_update_portfolio_builds_registry_and_report(tmp_path, monkeypatch):
    update, registry_path, report_path, json_report_path = _patch_update_paths(tmp_path, monkeypatch)

    result = update.update_portfolio("risk_off")

    _assert_update_success(result, registry_path, report_path, json_report_path)
    assert "risk_off" in report_path.read_text(encoding="utf-8")
    assert result["requested_market_regime"] == "risk_off"
    assert result["effective_market_regime"] == "risk_off"
    assert result["market_snapshot_used"] is False
    assert result["warnings"] == []


def test_update_portfolio_keeps_explicit_neutral_regime(tmp_path, monkeypatch):
    update, registry_path, report_path, json_report_path = _patch_update_paths(tmp_path, monkeypatch)

    result = update.update_portfolio("neutral")

    _assert_update_success(result, registry_path, report_path, json_report_path)
    assert "neutral" in report_path.read_text(encoding="utf-8")
    assert result["requested_market_regime"] == "neutral"
    assert result["effective_market_regime"] == "neutral"


def test_update_portfolio_keeps_explicit_risk_on_regime(tmp_path, monkeypatch):
    update, registry_path, report_path, json_report_path = _patch_update_paths(tmp_path, monkeypatch)

    result = update.update_portfolio("risk_on")

    _assert_update_success(result, registry_path, report_path, json_report_path)
    assert "risk_on" in report_path.read_text(encoding="utf-8")
    assert result["requested_market_regime"] == "risk_on"
    assert result["effective_market_regime"] == "risk_on"


def test_update_portfolio_auto_uses_risk_on_snapshot(tmp_path, monkeypatch):
    update, registry_path, report_path, json_report_path = _patch_update_paths(tmp_path, monkeypatch)
    monkeypatch.setattr(update, "load_market_snapshot", lambda: {"market_regime": "risk_on"})

    result = update.update_portfolio("auto")

    _assert_update_success(result, registry_path, report_path, json_report_path)
    assert "risk_on" in report_path.read_text(encoding="utf-8")
    assert result["requested_market_regime"] == "auto"
    assert result["effective_market_regime"] == "risk_on"
    assert result["market_snapshot_used"] is True
    assert result["warnings"] == []


def test_update_portfolio_auto_uses_neutral_snapshot(tmp_path, monkeypatch):
    update, registry_path, report_path, json_report_path = _patch_update_paths(tmp_path, monkeypatch)
    monkeypatch.setattr(update, "load_market_snapshot", lambda: {"market_regime": "neutral"})

    result = update.update_portfolio("auto")

    _assert_update_success(result, registry_path, report_path, json_report_path)
    assert "neutral" in report_path.read_text(encoding="utf-8")
    assert result["effective_market_regime"] == "neutral"
    assert result["market_snapshot_used"] is True


def test_update_portfolio_auto_falls_back_to_neutral_on_snapshot_failure(tmp_path, monkeypatch):
    update, registry_path, report_path, json_report_path = _patch_update_paths(tmp_path, monkeypatch)

    def fail_snapshot():
        raise RuntimeError("snapshot unavailable")

    monkeypatch.setattr(update, "load_market_snapshot", fail_snapshot)

    result = update.update_portfolio("auto")

    _assert_update_success(result, registry_path, report_path, json_report_path)
    assert "neutral" in report_path.read_text(encoding="utf-8")
    assert result["requested_market_regime"] == "auto"
    assert result["effective_market_regime"] == "neutral"
    assert result["market_snapshot_used"] is False
    assert any("fallback to neutral" in warning for warning in result["warnings"])


def test_update_cli_accepts_auto_choice():
    from portfolio import update

    args = update.build_arg_parser().parse_args(["--market-regime", "auto"])

    assert args.market_regime == "auto"


def test_update_portfolio_returns_error_for_invalid_regime():
    from portfolio.update import update_portfolio

    result = update_portfolio("bad_regime")

    assert result["ok"] is False
    assert "market_regime" in result["error"]
    assert "auto" in result["error"]
    assert result["message"] == "포트폴리오 업데이트 실패"
