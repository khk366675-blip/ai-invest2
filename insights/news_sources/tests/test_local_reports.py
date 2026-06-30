from pathlib import Path


def test_missing_obsidian_path_does_not_crash(tmp_path):
    from insights.news_sources.local_reports import fetch_local_report_items

    result = fetch_local_report_items(reports_path=tmp_path / "missing")

    assert result["status"] in {"empty", "error"}
    assert result["items"] == []


def test_recent_news_section_extracts_item(tmp_path):
    from insights.news_sources.local_reports import fetch_local_report_items

    report = tmp_path / "SampleCo.md"
    report.write_text(
        """---
code: "000001"
name: "SampleCo"
---
# SampleCo

## 최근 뉴스
- 2026-05-06 SampleCo wins new order
""",
        encoding="utf-8",
    )

    result = fetch_local_report_items(reports_path=tmp_path)

    assert result["status"] == "ok"
    assert result["items"][0]["source_type"] == "news"
    assert result["items"][0]["code"] == "000001"


def test_recent_filing_section_extracts_filing_item(tmp_path):
    from insights.news_sources.local_reports import fetch_local_report_items

    report = tmp_path / "FilingCo.md"
    report.write_text(
        """---
code: "000002"
name: "FilingCo"
---
## 최근 공시
- 2026-05-06 단일판매 공급계약 체결
""",
        encoding="utf-8",
    )

    result = fetch_local_report_items(reports_path=tmp_path)

    assert result["items"][0]["source_type"] == "filing"
    assert result["items"][0]["category"] == "filing"


def test_limit_per_report_is_applied(tmp_path):
    from insights.news_sources.local_reports import fetch_local_report_items

    report = tmp_path / "LimitCo.md"
    report.write_text(
        """---
code: "000003"
name: "LimitCo"
---
## 최근 뉴스
- first
- second
- third
""",
        encoding="utf-8",
    )

    result = fetch_local_report_items(limit_per_report=2, reports_path=tmp_path)

    assert len(result["items"]) == 2


def test_no_stock_database_is_required(tmp_path):
    from insights.news_sources.local_reports import fetch_local_report_items

    report = tmp_path / "NoDb.md"
    report.write_text("## 최근 뉴스\n- local only\n", encoding="utf-8")

    result = fetch_local_report_items(reports_path=tmp_path)

    assert "stock_database" not in result
    assert result["status"] == "ok"

