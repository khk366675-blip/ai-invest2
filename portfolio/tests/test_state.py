import csv


def test_init_creates_sample_file(tmp_path):
    from portfolio.state import FIELDS, init_positions, load_positions

    path = tmp_path / "portfolio_positions.csv"

    assert init_positions(path) is True
    assert path.exists()

    rows = load_positions(path)
    assert len(rows) == 1
    assert rows[0]["status"] == "cash"
    assert rows[0]["code"] == "000000"
    assert rows[0]["name"] == "현금"
    assert rows[0]["current_weight_pct"] == "100.0"

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
    assert header == FIELDS


def test_init_does_not_overwrite_existing_file(tmp_path):
    from portfolio.state import init_positions

    path = tmp_path / "portfolio_positions.csv"
    path.write_text("sentinel\n", encoding="utf-8")

    assert init_positions(path) is False
    assert path.read_text(encoding="utf-8") == "sentinel\n"


def test_summarize_portfolio_groups_weights():
    from portfolio.state import summarize_portfolio

    rows = [
        {
            "code": "000000",
            "name": "현금",
            "status": "cash",
            "current_weight_pct": "10",
            "target_weight_pct": "10",
            "avg_price": "",
            "quantity": "",
            "market_value": "",
            "memo": "",
            "updated_at": "2026-05-10T09:00:00",
        },
        {
            "code": "000001",
            "name": "성장주A",
            "status": "holding",
            "current_weight_pct": "7.5",
            "target_weight_pct": "7.5",
            "avg_price": "50000",
            "quantity": "10",
            "market_value": "500000",
            "memo": "",
            "updated_at": "2026-05-10T09:00:00",
        },
        {
            "code": "000002",
            "name": "관심주B",
            "status": "watch",
            "current_weight_pct": "82.5",
            "target_weight_pct": "82.5",
            "avg_price": "",
            "quantity": "",
            "market_value": "",
            "memo": "",
            "updated_at": "2026-05-10T09:00:00",
        },
    ]

    summary = summarize_portfolio(rows)

    assert summary["total_weight_pct"] == 100.0
    assert summary["cash_weight_pct"] == 10.0
    assert summary["by_status"] == {"cash": 10.0, "holding": 7.5, "watch": 82.5}
    assert summary["warnings"] == []


def test_summarize_portfolio_generates_guardrail_warnings():
    from portfolio.state import summarize_portfolio

    rows = [
        {
            "code": "000000",
            "name": "현금",
            "status": "cash",
            "current_weight_pct": "3",
            "target_weight_pct": "3",
            "avg_price": "",
            "quantity": "",
            "market_value": "",
            "memo": "",
            "updated_at": "2026-05-10T09:00:00",
        },
        {
            "code": "000001",
            "name": "고비중주",
            "status": "holding",
            "current_weight_pct": "12",
            "target_weight_pct": "12",
            "avg_price": "100000",
            "quantity": "100",
            "market_value": "10000000",
            "memo": "",
            "updated_at": "2026-05-10T09:00:00",
        },
        {
            "code": "000002",
            "name": "중비중주",
            "status": "holding",
            "current_weight_pct": "15",
            "target_weight_pct": "15",
            "avg_price": "50000",
            "quantity": "200",
            "market_value": "10000000",
            "memo": "",
            "updated_at": "2026-05-10T09:00:00",
        },
    ]

    summary = summarize_portfolio(rows)
    warnings = " | ".join(summary["warnings"])

    assert summary["total_weight_pct"] == 30.0
    assert summary["single_name_max_weight_pct"] == 15.0
    assert "total current_weight_pct outside 95~105%" in warnings
    assert "single stock weight over 10%" in warnings
    assert "cash weight below 5%" in warnings



def test_load_positions_with_status_not_configured(tmp_path):
    """Test that missing file returns not_configured status."""
    from portfolio.state import load_positions_with_status

    path = tmp_path / "portfolio_positions.csv"
    # File doesn't exist

    result = load_positions_with_status(path)

    assert result["source_status"] == "not_configured"
    assert result["positions"] == []
    assert result["warnings"] == []


def test_load_positions_with_status_ok(tmp_path):
    """Test that existing file with valid data returns ok status."""
    from portfolio.state import init_positions, load_positions_with_status

    path = tmp_path / "portfolio_positions.csv"
    init_positions(path)

    result = load_positions_with_status(path)

    assert result["source_status"] == "ok"
    assert len(result["positions"]) == 1
    assert result["positions"][0]["status"] == "cash"
    assert result["warnings"] == []


def test_load_positions_with_status_error(tmp_path):
    """Test that malformed file returns error status."""
    from portfolio.state import load_positions_with_status

    path = tmp_path / "portfolio_positions.csv"
    # Write binary garbage that will cause encoding error
    path.write_bytes(b"\xff\xfe\x00\x00invalid binary data")

    result = load_positions_with_status(path)

    assert result["source_status"] == "error"
    assert result["positions"] == []
    assert len(result["warnings"]) > 0
    assert "parse error" in result["warnings"][0].lower()
