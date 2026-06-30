import csv
import json
from datetime import datetime


def _patch_paths(tmp_path, monkeypatch):
    import insights.news_sources.dart_filings as dart

    paths = {
        "candidate": tmp_path / "candidate_registry.csv",
        "positions": tmp_path / "portfolio_positions.csv",
        "radar": tmp_path / "radar",
        "news_impacts": tmp_path / "news_impacts.json",
        "cache": tmp_path / "cache" / "dart_filings.json",
    }
    paths["radar"].mkdir(parents=True)
    monkeypatch.setattr(dart, "CANDIDATE_REGISTRY_CSV", paths["candidate"])
    monkeypatch.setattr(dart, "PORTFOLIO_POSITIONS_PATH", paths["positions"])
    monkeypatch.setattr(dart, "RADAR_PATH", paths["radar"])
    monkeypatch.setattr(dart, "NEWS_IMPACTS_JSON_PATH", paths["news_impacts"])
    monkeypatch.setattr(dart, "DART_CACHE_PATH", paths["cache"])
    return dart, paths


def _write_csv(path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def test_classify_positive_contract():
    from insights.news_sources.dart_filings import classify_dart_filing_title

    result = classify_dart_filing_title("단일판매ㆍ공급계약체결")

    assert result == {
        "importance_hint": "positive_contract",
        "direction_hint": "bullish",
        "action_hint": "review",
    }


def test_classify_convertible_bond_risk():
    from insights.news_sources.dart_filings import classify_dart_filing_title

    result = classify_dart_filing_title("전환사채권발행결정")

    assert result["importance_hint"] == "dilution_risk"
    assert result["direction_hint"] == "bearish"
    assert result["action_hint"] == "risk_check"


def test_classify_disclosure_risk():
    from insights.news_sources.dart_filings import classify_dart_filing_title

    result = classify_dart_filing_title("불성실공시법인지정")

    assert result["importance_hint"] == "disclosure_risk"
    assert result["direction_hint"] == "bearish"
    assert result["action_hint"] == "risk_check"


def test_collect_targets_from_local_sources(tmp_path, monkeypatch):
    dart, paths = _patch_paths(tmp_path, monkeypatch)
    _write_csv(paths["positions"], ["ticker", "name"], [{"ticker": "000660", "name": "SK하이닉스"}])
    _write_csv(paths["candidate"], ["code", "name"], [{"code": "005930", "name": "삼성전자"}])
    _write_csv(paths["radar"] / "오늘의후보_F.csv", ["code", "name"], [{"code": "079370", "name": "제우스"}])
    paths["news_impacts"].write_text(
        json.dumps({"what_to_watch": [{"code": "478340", "name": "나라스페이스"}]}, ensure_ascii=False),
        encoding="utf-8",
    )

    result = dart.collect_dart_target_codes(max_codes=10)

    assert result["codes"] == ["000660", "005930", "478340", "079370"]
    assert result["metadata"]["000660"]["sources"] == ["portfolio_positions"]
    assert "radar_outputs" in result["metadata"]["079370"]["sources"]


def test_invalid_code_is_skipped_with_warning(tmp_path, monkeypatch):
    dart, paths = _patch_paths(tmp_path, monkeypatch)
    _write_csv(paths["candidate"], ["code", "name"], [{"code": "BAD", "name": "Bad"}])

    result = dart.collect_dart_target_codes(max_codes=10)

    assert result["codes"] == []
    assert any("invalid DART target code" in warning for warning in result["warnings"])


def test_fetch_dart_filing_items_returns_normalized_items(tmp_path, monkeypatch):
    dart, paths = _patch_paths(tmp_path, monkeypatch)
    monkeypatch.setattr(dart, "DART_API_KEY", "key")
    monkeypatch.setattr(dart, "_make_dart_client", lambda api_key: object())
    monkeypatch.setattr(
        dart,
        "_fetch_dart_rows_for_code",
        lambda client, code, name, days: (
            "00126380",
            [{"rcept_dt": "20260506", "report_nm": "단일판매ㆍ공급계약체결", "rcept_no": "20260506000123"}],
        ),
    )

    result = dart.fetch_dart_filing_items(codes=["000660"], force_refresh=True)

    assert result["status"] == "ok"
    item = result["items"][0]
    assert item["source"] == "dart_filings"
    assert item["source_type"] == "filing"
    assert item["date"] == "2026-05-06"
    assert item["code"] == "000660"
    assert item["metadata"]["importance_hint"] == "positive_contract"
    assert item["metadata"]["action_hint"] == "review"


def test_missing_api_key_does_not_crash(tmp_path, monkeypatch):
    dart, paths = _patch_paths(tmp_path, monkeypatch)
    monkeypatch.setattr(dart, "DART_API_KEY", "")

    result = dart.fetch_dart_filing_items(codes=["000660"], force_refresh=True)

    assert result["status"] in {"error", "empty"}
    assert result["items"] == []


def test_fresh_cache_returns_without_fetch(tmp_path, monkeypatch):
    dart, paths = _patch_paths(tmp_path, monkeypatch)
    monkeypatch.setattr(dart, "DART_API_KEY", "key")
    codes_hash = dart._codes_hash(["000660"], 30)
    paths["cache"].parent.mkdir(parents=True)
    paths["cache"].write_text(
        json.dumps(
            {
                "generated_at": datetime.now().isoformat(timespec="seconds"),
                "source": "dart_filings",
                "days_back": 30,
                "codes_hash": codes_hash,
                "codes": ["000660"],
                "target_sources": {"000660": {"name": "SK하이닉스", "sources": ["manual"]}},
                "items": [{"source": "dart_filings", "source_type": "filing", "date": "2026-05-06", "title": "cached"}],
                "warnings": [],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(dart, "_make_dart_client", lambda api_key: (_ for _ in ()).throw(AssertionError("fetch called")))

    result = dart.fetch_dart_filing_items(codes=["000660"], days_back=30)

    assert result["status"] == "cached"
    assert result["metadata"]["cache_used"] is True


def test_cache_hash_mismatch_does_not_reuse_cache(tmp_path, monkeypatch):
    dart, paths = _patch_paths(tmp_path, monkeypatch)
    monkeypatch.setattr(dart, "DART_API_KEY", "key")
    paths["cache"].parent.mkdir(parents=True)
    paths["cache"].write_text(
        json.dumps(
            {
                "generated_at": datetime.now().isoformat(timespec="seconds"),
                "days_back": 30,
                "codes_hash": dart._codes_hash(["005930"], 30),
                "codes": ["005930"],
                "items": [{"source": "dart_filings", "source_type": "filing", "date": "2026-05-06", "title": "wrong"}],
                "warnings": [],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    called = {"fetch": False}
    monkeypatch.setattr(dart, "_make_dart_client", lambda api_key: object())

    def fake_fetch(client, code, name, days):
        called["fetch"] = True
        return "00126380", []

    monkeypatch.setattr(dart, "_fetch_dart_rows_for_code", fake_fetch)

    result = dart.fetch_dart_filing_items(codes=["000660"], days_back=30)

    assert called["fetch"] is True
    assert result["status"] == "empty"


def test_validation_failure_item_is_excluded(tmp_path, monkeypatch):
    dart, paths = _patch_paths(tmp_path, monkeypatch)
    monkeypatch.setattr(dart, "DART_API_KEY", "key")
    monkeypatch.setattr(dart, "_make_dart_client", lambda api_key: object())
    monkeypatch.setattr(
        dart,
        "_fetch_dart_rows_for_code",
        lambda client, code, name, days: ("00126380", [{"rcept_dt": "20260506", "report_nm": "", "rcept_no": "1"}]),
    )

    result = dart.fetch_dart_filing_items(codes=["000660"], force_refresh=True)

    assert result["items"] == []
    assert any("item skipped" in warning for warning in result["warnings"])


def test_no_stock_database_is_required(tmp_path, monkeypatch):
    dart, paths = _patch_paths(tmp_path, monkeypatch)
    _write_csv(paths["radar"] / "오늘의후보_A.csv", ["code", "name"], [{"code": "000660", "name": "SK하이닉스"}])

    result = dart.collect_dart_target_codes()

    assert result["codes"] == ["000660"]


def test_registry_and_collector_include_dart_status(monkeypatch):
    import insights.news_sources.collector as collector
    import insights.news_sources.registry as registry

    def fake_dart(**kwargs):
        return {"source": "dart_filings", "items": [], "status": "empty", "warnings": [], "generated_at": "x"}

    monkeypatch.setitem(registry.FETCHERS, "dart_filings", fake_dart)
    result = registry.fetch_all_news_sources(enabled_sources=["dart_filings", "naver_news", "google_news"])

    assert result["sources"]["dart_filings"]["status"] == "empty"
    assert result["sources"]["naver_news"]["status"] in {
        "ok", "cached", "partial", "empty", "missing_key", "error"
    }
    assert result["sources"]["google_news"]["status"] == "not_implemented"

    collected = collector.collect_news_source_items(enabled_sources=["dart_filings"])
    assert "dart_filings" in collected["sources"]
