import json

from insights.tests.test_news_impact import _patch_paths, _registry_fields, _write_csv


def _dart_item(code="000660", title="단일판매ㆍ공급계약체결", importance="positive_contract", action="review", direction="bullish", rcept_no="20260506000123", url=None):
    if url is None:
        url = f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept_no}"
    return {
        "id": f"nsi_{rcept_no}",
        "source": "dart_filings",
        "source_type": "filing",
        "date": "2026-05-06",
        "title": title,
        "code": code,
        "name": "DartCo",
        "url": url,
        "summary": "",
        "category": "filing",
        "themes": [],
        "raw_text": "",
        "verified": True,
        "metadata": {
            "corp_code": "00126380",
            "report_nm": title,
            "rcept_no": rcept_no,
            "importance_hint": importance,
            "direction_hint": direction,
            "action_hint": action,
        },
    }


def _write_source_items(path, items):
    path.write_text(
        json.dumps({"generated_at": "2026-05-06T00:00:00", "items": items}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def test_missing_news_source_items_does_not_fail(tmp_path, monkeypatch):
    ni, _ = _patch_paths(tmp_path, monkeypatch)

    result = ni.build_news_impacts()

    assert result["source_status"]["news_source_items"] == "missing"
    assert result["summary"]["filing_impact_count"] == 0


def test_dart_positive_contract_creates_filing_impact(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(paths["source_items"], [_dart_item()])

    result = ni.build_news_impacts()
    impact = result["impacts"][0]

    assert impact["source_type"] == "filing"
    assert impact["source_title"] == "단일판매ㆍ공급계약체결"
    assert impact["impact_score"] == 65
    assert impact["direction"] == "bullish"
    assert "review" in impact["action_hints"]


def test_dart_item_url_is_propagated_to_impact(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    url = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260506000123"
    _write_source_items(paths["source_items"], [_dart_item(url=url)])

    result = ni.build_news_impacts()
    impact = result["impacts"][0]

    assert impact["url"] == url
    assert impact["metadata"]["url"] == url
    assert impact["metadata"]["rcept_no"] == "20260506000123"


def test_dart_item_url_is_propagated_to_what_to_watch_related_filings(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    url = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260506000123"
    _write_source_items(paths["source_items"], [_dart_item(code="000660", url=url)])

    result = ni.build_news_impacts()
    watch = next(item for item in result["what_to_watch"] if item["code"] == "000660")
    filing = watch["related_filings"][0]

    assert filing["url"] == url
    assert filing["date"] == "2026-05-06"
    assert filing["impact_score"] == 65
    assert filing["direction"] == "bullish"


def test_dart_item_without_url_does_not_fail(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(paths["source_items"], [_dart_item(url="")])

    result = ni.build_news_impacts()
    impact = result["impacts"][0]

    assert impact["url"] == ""
    assert impact["metadata"]["url"] == ""


def test_dart_dilution_risk_becomes_high_risk_impact(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(
        paths["source_items"],
        [_dart_item(title="전환사채권발행결정", importance="dilution_risk", action="risk_check", direction="bearish")],
    )

    result = ni.build_news_impacts()
    impact = result["impacts"][0]

    assert impact["impact_score"] >= 75
    assert impact["direction"] == "bearish"
    assert "risk_check" in impact["action_hints"]


def test_sort_impacts_for_display_prioritizes_risk_and_high_score():
    import insights.news_impact as ni

    impacts = [
        {"source_type": "filing", "source_title": "Low review", "source_date": "2026-05-06", "impact_score": 30, "direction": "unknown", "action_hints": ["review"]},
        {"source_type": "filing", "source_title": "Risk filing", "source_date": "2026-05-01", "impact_score": 75, "direction": "bearish", "action_hints": ["risk_check"]},
        {"source_type": "macro_event", "source_title": "High macro", "source_date": "2026-05-06", "impact_score": 80, "direction": "unknown", "action_hints": ["review"]},
    ]

    sorted_impacts = ni.sort_impacts_for_display(impacts)

    assert sorted_impacts[0]["source_title"] == "Risk filing"
    assert sorted_impacts[1]["source_title"] == "High macro"


def test_dart_item_enriches_existing_watch_reason(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_csv(
        paths["registry"],
        _registry_fields(),
        [{
            "code": "000660",
            "name": "DartCo",
            "action": "watchlist",
            "conviction": "medium",
            "quality_score": "70",
            "investment_score": "60",
            "risk_score": "20",
            "theme": "",
            "key_issues": "",
            "monitoring_triggers": "",
            "risk_summary": "",
        }],
    )
    _write_source_items(paths["source_items"], [_dart_item(code="000660")])

    result = ni.build_news_impacts()
    item = next(item for item in result["what_to_watch"] if item["code"] == "000660")

    assert "DART 공시: 단일판매ㆍ공급계약체결 (2026-05-06)" in item["reason"]
    assert item["next_action"] == "review"


def test_risk_filing_upgrades_watch_to_risk_check(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_csv(
        paths["registry"],
        _registry_fields(),
        [{
            "code": "000660",
            "name": "DartCo",
            "action": "watchlist",
            "conviction": "medium",
            "quality_score": "70",
            "investment_score": "60",
            "risk_score": "20",
            "theme": "",
            "key_issues": "",
            "monitoring_triggers": "",
            "risk_summary": "",
        }],
    )
    _write_source_items(
        paths["source_items"],
        [_dart_item(code="000660", title="불성실공시법인지정", importance="disclosure_risk", action="risk_check", direction="bearish")],
    )

    result = ni.build_news_impacts()
    item = next(item for item in result["what_to_watch"] if item["code"] == "000660")

    assert item["next_action"] == "risk_check"
    assert "DART risk filing detected: disclosure_risk" in item["warnings"]
    assert item["max_impact_score"] >= 75
    assert item["filing_impact_count"] == 1
    assert item["risk_filing_count"] == 1
    assert item["latest_filing_date"] == "2026-05-06"


def test_new_dart_code_creates_filing_watch(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(paths["source_items"], [_dart_item(code="123456")])

    result = ni.build_news_impacts()
    item = next(item for item in result["what_to_watch"] if item["code"] == "123456")

    assert item["status"] == "filing_watch"
    assert item["source"] == "dart_filings"
    assert item["next_action"] == "review"


def test_duplicate_dart_items_create_one_impact(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(paths["source_items"], [_dart_item(), _dart_item(code="000660")])

    result = ni.build_news_impacts()

    assert result["summary"]["filing_impact_count"] == 1


def test_related_filings_are_deduped_on_what_to_watch(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(paths["source_items"], [_dart_item(), _dart_item(code="000660")])

    result = ni.build_news_impacts()
    watch = next(item for item in result["what_to_watch"] if item["code"] == "000660")

    assert len(watch["related_filings"]) == 1


def test_filing_summary_counts_are_present(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(
        paths["source_items"],
        [
            _dart_item(),
            _dart_item(code="005930", title="전환사채권발행결정", importance="dilution_risk", action="risk_check", direction="bearish", rcept_no="20260506000999"),
        ],
    )

    result = ni.build_news_impacts()
    summary = result["summary"]

    assert summary["filing_impact_count"] == 2
    assert summary["dart_filing_count"] == 2
    assert summary["high_impact_filing_count"] == 1
    assert summary["risk_filing_count"] == 1
    assert summary["risk_impact_count"] == 1
    assert summary["review_impact_count"] == 1
    assert summary["recent_impact_count"] == 2
    assert summary["actionable_impact_count"] == 2
    assert result["source_status"]["news_source_items"] == "ok"


def test_top_lists_are_generated(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(
        paths["source_items"],
        [
            _dart_item(title="Low filing", importance="unknown", action="review", direction="unknown"),
            _dart_item(code="005930", title="Risk filing", importance="dilution_risk", action="risk_check", direction="bearish", rcept_no="20260506000999"),
        ],
    )

    result = ni.build_news_impacts()

    assert result["top_impacts"][0]["source_title"] == "Risk filing"
    assert result["top_filing_impacts"][0]["source_title"] == "Risk filing"
    assert result["risk_impacts"][0]["source_title"] == "Risk filing"
    assert result["recent_impacts"]


def test_markdown_contains_filing_impacts_section(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(paths["source_items"], [_dart_item()])

    markdown = ni.build_news_impacts_markdown(ni.build_news_impacts())

    assert "## Filing Impacts" in markdown
    assert "단일판매ㆍ공급계약체결" in markdown


def test_markdown_contains_filing_url_when_available(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    url = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260506000123"
    _write_source_items(paths["source_items"], [_dart_item(url=url)])

    markdown = ni.build_news_impacts_markdown(ni.build_news_impacts())

    assert url in markdown


def test_dart_mapping_does_not_require_stock_database(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(paths["source_items"], [_dart_item()])

    result = ni.build_news_impacts()

    assert "stock_database" not in result["source_status"]
    assert result["coverage"]["db_required"] is False
