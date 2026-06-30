"""Tests for portfolio CRUD operations (state.py) and JSON report generation (manager.py)."""


def _make_position(**kwargs):
    base = {
        "asset_type": "stock",
        "ticker": "005930",
        "name": "삼성전자",
        "sector": "반도체",
        "theme": "AI인프라",
        "current_weight_pct": "5.0",
        "target_weight_pct": "5.0",
        "conviction": "high",
        "risk_level": "medium",
        "liquidity": "high",
        "currency": "KRW",
        "entry_reason": "테스트",
        "exit_trigger": "테스트",
    }
    base.update(kwargs)
    return base


# ── list_positions ─────────────────────────────────────────────────────────

def test_list_positions_empty_file(tmp_path):
    from portfolio.state import list_positions, save_positions, FIELDS

    path = tmp_path / "positions.csv"
    save_positions([], path)
    result = list_positions(path)
    assert result == []


def test_list_positions_nonexistent_file(tmp_path):
    from portfolio.state import list_positions

    path = tmp_path / "nonexistent.csv"
    result = list_positions(path)
    assert result == []


# ── add_position ──────────────────────────────────────────────────────────

def test_add_position_requires_ticker(tmp_path):
    from portfolio.state import add_position, save_positions

    path = tmp_path / "positions.csv"
    save_positions([], path)
    result = add_position({"name": "이름만"}, path)
    assert result["ok"] is False
    assert "ticker" in result["error"]


def test_add_position_creates_new_row(tmp_path):
    from portfolio.state import add_position, list_positions, save_positions, FIELDS

    path = tmp_path / "positions.csv"
    save_positions([], path)
    pos = _make_position()
    result = add_position(pos, path)

    assert result["ok"] is True
    assert result.get("updated") is False
    rows = list_positions(path)
    assert len(rows) == 1
    assert rows[0]["ticker"] == "005930"
    assert set(rows[0].keys()) == set(FIELDS)


def test_add_position_duplicate_ticker_updates(tmp_path):
    from portfolio.state import add_position, list_positions, save_positions

    path = tmp_path / "positions.csv"
    save_positions([], path)
    add_position(_make_position(current_weight_pct="5.0"), path)
    result = add_position(_make_position(current_weight_pct="8.0"), path)

    assert result["ok"] is True
    assert result.get("updated") is True
    rows = list_positions(path)
    assert len(rows) == 1
    assert rows[0]["current_weight_pct"] == "8.0"


# ── update_position ───────────────────────────────────────────────────────

def test_update_position_not_found(tmp_path):
    from portfolio.state import update_position, save_positions

    path = tmp_path / "positions.csv"
    save_positions([], path)
    result = update_position("NONEXISTENT", {"name": "X"}, path)
    assert result["ok"] is False


def test_update_position_changes_fields(tmp_path):
    from portfolio.state import add_position, list_positions, save_positions, update_position

    path = tmp_path / "positions.csv"
    save_positions([], path)
    add_position(_make_position(), path)

    result = update_position("005930", {"current_weight_pct": "12.0", "conviction": "low"}, path)
    assert result["ok"] is True
    rows = list_positions(path)
    assert rows[0]["current_weight_pct"] == "12.0"
    assert rows[0]["conviction"] == "low"


def test_update_position_preserves_other_fields(tmp_path):
    from portfolio.state import add_position, list_positions, save_positions, update_position

    path = tmp_path / "positions.csv"
    save_positions([], path)
    add_position(_make_position(), path)
    update_position("005930", {"sector": "디스플레이"}, path)

    rows = list_positions(path)
    assert rows[0]["sector"] == "디스플레이"
    assert rows[0]["name"] == "삼성전자"


# ── delete_position ───────────────────────────────────────────────────────

def test_delete_position_not_found(tmp_path):
    from portfolio.state import delete_position, save_positions

    path = tmp_path / "positions.csv"
    save_positions([], path)
    result = delete_position("NOBODY", path)
    assert result["ok"] is False


def test_delete_position_removes_row(tmp_path):
    from portfolio.state import add_position, delete_position, list_positions, save_positions

    path = tmp_path / "positions.csv"
    save_positions([], path)
    add_position(_make_position(ticker="AAA"), path)
    add_position(_make_position(ticker="BBB"), path)

    result = delete_position("AAA", path)
    assert result["ok"] is True
    rows = list_positions(path)
    assert len(rows) == 1
    assert rows[0]["ticker"] == "BBB"


# ── CSV field preservation ────────────────────────────────────────────────

def test_csv_fields_preserved_after_crud(tmp_path):
    from portfolio.state import (
        FIELDS, add_position, delete_position, list_positions,
        save_positions, update_position,
    )

    path = tmp_path / "positions.csv"
    save_positions([], path)
    add_position(_make_position(ticker="T1"), path)
    add_position(_make_position(ticker="T2"), path)
    update_position("T1", {"risk_level": "high"}, path)
    delete_position("T2", path)

    rows = list_positions(path)
    assert len(rows) == 1
    assert set(rows[0].keys()) == set(FIELDS)


# ── build_portfolio_manager_json ──────────────────────────────────────────

def test_json_report_required_keys():
    from portfolio.manager import build_portfolio_manager_json

    result = build_portfolio_manager_json([], [])
    required = {"generated_at", "market_regime", "summary", "warnings",
                "recommended_actions", "risk_clusters", "candidates", "scenarios"}
    assert required.issubset(result.keys())


def test_json_report_summary_keys():
    from portfolio.manager import build_portfolio_manager_json

    result = build_portfolio_manager_json([], [])
    summary = result["summary"]
    assert "total_weight_pct" in summary
    assert "cash_weight_pct" in summary
    assert "position_count" in summary
    assert "candidate_count" in summary
    assert "risk_level" in summary
    assert "new_buy_allowed" in summary


def test_json_report_empty_positions_no_crash():
    from portfolio.manager import build_portfolio_manager_json

    result = build_portfolio_manager_json(candidates=[], positions=[])
    assert result["summary"]["position_count"] == 0
    assert isinstance(result["warnings"], list)
    assert isinstance(result["recommended_actions"], list)
    assert isinstance(result["candidates"], list)


def test_json_report_risk_level_high_when_warning():
    from portfolio.manager import build_portfolio_manager_json
    from portfolio.state import _normalize_row

    # Single stock weight > 10% triggers high severity warning
    positions = [
        _normalize_row({
            "asset_type": "stock", "ticker": "T1", "name": "Big",
            "sector": "X", "theme": "Y", "current_weight_pct": "15.0",
            "target_weight_pct": "15.0", "conviction": "high",
            "risk_level": "high", "liquidity": "high", "currency": "KRW",
        }),
        _normalize_row({
            "asset_type": "cash", "ticker": "KRW", "name": "현금",
            "sector": "", "theme": "", "current_weight_pct": "85.0",
            "target_weight_pct": "85.0", "conviction": "none",
            "risk_level": "low", "liquidity": "high", "currency": "KRW",
        }),
    ]
    result = build_portfolio_manager_json(candidates=[], positions=positions)
    assert result["summary"]["risk_level"] == "high"


# ── write_portfolio_manager_json ──────────────────────────────────────────

def test_write_portfolio_manager_json(tmp_path):
    import json
    from portfolio.manager import build_portfolio_manager_json, write_portfolio_manager_json

    data = build_portfolio_manager_json([], [])
    out = tmp_path / "report.json"
    write_portfolio_manager_json(data, out)

    assert out.exists()
    loaded = json.loads(out.read_text(encoding="utf-8"))
    assert "summary" in loaded
