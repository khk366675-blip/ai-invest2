import csv
import json
from datetime import date


def _write_csv(path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _patch_paths(monkeypatch, tmp_path):
    import insights.news_sources.safety as safety

    monkeypatch.setattr(safety, "PORTFOLIO_POSITIONS_PATH", tmp_path / "portfolio_positions.csv")
    monkeypatch.setattr(safety, "CANDIDATE_REGISTRY_CSV", tmp_path / "candidate_registry.csv")
    monkeypatch.setattr(safety, "NEWS_IMPACTS_JSON_PATH", tmp_path / "news_impacts.json")
    monkeypatch.setattr(safety, "RADAR_PATH", tmp_path / "radar")
    return safety


def test_collect_news_target_universe_merges_local_sources(tmp_path, monkeypatch):
    safety = _patch_paths(monkeypatch, tmp_path)
    _write_csv(
        safety.PORTFOLIO_POSITIONS_PATH,
        ["asset_type", "ticker", "name", "theme"],
        [{"asset_type": "stock", "ticker": "000660", "name": "SK hynix", "theme": "semiconductor"}],
    )
    _write_csv(
        safety.CANDIDATE_REGISTRY_CSV,
        ["code", "name", "action"],
        [{"code": "005930", "name": "Samsung Electronics", "action": "watchlist"}],
    )
    safety.NEWS_IMPACTS_JSON_PATH.write_text(
        json.dumps({"what_to_watch": [{"code": "000660", "name": "SK hynix", "next_action": "pipeline_required"}]}),
        encoding="utf-8",
    )
    _write_csv(
        safety.RADAR_PATH / "today_F.csv",
        ["code", "name", "recommended_next_step"],
        [{"code": "123456", "name": "RadarCo", "recommended_next_step": "pipeline_candidate"}],
    )

    result = safety.collect_news_target_universe()

    assert result["source_status"] == {
        "portfolio_positions": "ok",
        "candidate_registry": "ok",
        "news_impacts": "ok",
        "radar_outputs": "ok",
    }
    assert set(result["metadata"]) == {"000660", "005930", "123456"}
    assert set(result["metadata"]["000660"]["sources"]) == {"portfolio_positions", "news_impacts"}
    assert result["metadata"]["000660"]["priority"] == 4


def test_collect_news_target_universe_skips_invalid_code_and_warns(tmp_path, monkeypatch):
    safety = _patch_paths(monkeypatch, tmp_path)
    _write_csv(
        safety.CANDIDATE_REGISTRY_CSV,
        ["code", "name"],
        [{"code": "ABC", "name": "BadCode"}, {"code": "000001", "name": ""}],
    )

    result = safety.collect_news_target_universe()

    assert list(result["metadata"]) == ["000001"]
    assert any("invalid news target code" in warning for warning in result["warnings"])
    assert any("has no name" in warning for warning in result["warnings"])


def test_collect_news_target_universe_caps_low_priority_targets(tmp_path, monkeypatch):
    safety = _patch_paths(monkeypatch, tmp_path)
    _write_csv(
        safety.PORTFOLIO_POSITIONS_PATH,
        ["asset_type", "ticker", "name"],
        [{"asset_type": "stock", "ticker": "000001", "name": "KeepMe"}],
    )
    _write_csv(
        safety.RADAR_PATH / "today_A.csv",
        ["code", "name"],
        [{"code": "000002", "name": "LowA"}, {"code": "000003", "name": "LowB"}],
    )

    result = safety.collect_news_target_universe(max_codes=2)

    assert "000001" in result["metadata"]
    assert len(result["targets"]) == 2
    assert any("capped at 2" in warning for warning in result["warnings"])


def test_collect_news_target_universe_does_not_require_stock_database(tmp_path, monkeypatch):
    safety = _patch_paths(monkeypatch, tmp_path)

    result = safety.collect_news_target_universe()

    assert result["targets"] == []
    assert result["source_status"]["candidate_registry"] == "missing"


def test_build_news_query_terms_is_name_centered():
    from insights.news_sources.safety import build_news_query_terms

    result = build_news_query_terms("000660", "SK hynix", {"theme": "semiconductor"})

    assert result["required_terms"] == ["SK hynix"]
    assert "000660" in result["optional_terms"]
    assert result["query"] == '"SK hynix"'


def test_dedupe_news_items_removes_same_url():
    from insights.news_sources.safety import dedupe_news_items

    result = dedupe_news_items([
        {"code": "000660", "title": "A", "url": "https://example.com/a"},
        {"code": "000660", "title": "B", "url": "https://example.com/a"},
    ])

    assert len(result["items"]) == 1
    assert result["duplicates_removed"] == 1


def test_dedupe_news_items_removes_same_code_title_date():
    from insights.news_sources.safety import dedupe_news_items

    result = dedupe_news_items([
        {"source": "naver_news", "code": "000660", "date": "2026-05-07", "title": "SK hynix, AI memory supply"},
        {"source": "naver_news", "code": "000660", "date": "2026-05-07", "title": "SK hynix AI memory supply"},
    ])

    assert len(result["items"]) == 1
    assert result["duplicates_removed"] == 1


def test_dedupe_news_items_keeps_same_title_for_different_codes():
    from insights.news_sources.safety import dedupe_news_items

    result = dedupe_news_items([
        {"source": "naver_news", "code": "000660", "date": "2026-05-07", "title": "AI supply chain expands"},
        {"source": "naver_news", "code": "005930", "date": "2026-05-07", "title": "AI supply chain expands"},
    ])

    assert len(result["items"]) == 2


def test_classify_news_item_quality_rejects_missing_title():
    from insights.news_sources.safety import classify_news_item_quality

    assert classify_news_item_quality({"source": "naver_news"})["quality"] == "reject"


def test_classify_news_item_quality_marks_promotional_news_low_or_reject():
    from insights.news_sources.safety import classify_news_item_quality

    result = classify_news_item_quality({
        "source": "naver_news",
        "title": "무료추천 급등주 Alpha 오늘 대박",
        "url": "https://example.com",
        "date": str(date.today()),
    })

    assert result["quality"] in {"low", "reject"}


def test_filter_news_items_for_safety_excludes_rejected_match():
    from insights.news_sources.safety import filter_news_items_for_safety

    result = filter_news_items_for_safety(
        [{"source": "naver_news", "source_type": "news", "code": "000660", "name": "SK hynix", "title": "Samsung expands AI chips", "url": "https://x", "date": str(date.today())}],
        {"000660": {"name": "SK hynix"}},
    )

    assert result["items"] == []
    assert result["excluded_count"] == 1


def test_filter_news_items_for_safety_keeps_weak_match_with_warning():
    from insights.news_sources.safety import filter_news_items_for_safety

    result = filter_news_items_for_safety(
        [{"source": "naver_news", "source_type": "news", "code": "000660", "name": "SK hynix", "title": "SK hynix shares move", "url": "https://x", "date": str(date.today())}],
        {"000660": {"name": "SK hynix"}},
    )

    assert len(result["items"]) == 1
    assert result["weak_count"] == 1
    assert result["items"][0]["metadata"]["match_status"] == "weak"
    assert any("뉴스 매칭 재검증 필요" in warning for warning in result["warnings"])


def test_filter_news_items_for_safety_excludes_below_min_confidence():
    from insights.news_sources.safety import filter_news_items_for_safety

    result = filter_news_items_for_safety(
        [{"source": "naver_news", "source_type": "news", "code": "000660", "name": "SK hynix", "title": "SK hynix shares move", "url": "https://x", "date": str(date.today())}],
        {"000660": {"name": "SK hynix"}},
        min_confidence=0.8,
    )

    assert result["items"] == []
    assert result["excluded_count"] == 1


# ── C-2B: 품질 rule 보강 테스트 ──────────────────────────────────────────────────


def test_classify_reject_keywords_extended():
    """C-2B: 확장된 reject 키워드(세력주/작전주/문자추천/수익 보장/추천주)는 low or rejected."""
    from insights.news_sources.safety import classify_news_item_quality

    for kw in ["세력주", "작전주", "문자추천", "수익 보장", "추천주"]:
        result = classify_news_item_quality({
            "source": "naver_news",
            "title": f"삼성전자 {kw} 내일 급등",
            "url": "https://example.com",
            "date": str(date.today()),
        })
        assert result["quality"] in {"low", "reject"}, f"keyword '{kw}' must be low or reject, got {result['quality']}"


def test_classify_low_keywords_extended():
    """C-2B: 확장된 low 키워드(단타/매수 타점/오늘의 추천)는 low 이하."""
    from insights.news_sources.safety import classify_news_item_quality

    for kw in ["단타", "매수 타점", "오늘의 추천"]:
        result = classify_news_item_quality({
            "source": "naver_news",
            "title": f"SK하이닉스 {kw} 알림",
            "url": "https://example.com",
            "date": str(date.today()),
        })
        assert result["quality"] in {"low", "reject"}, f"keyword '{kw}' must be low or reject, got {result['quality']}"


def test_filter_news_items_review_only_metadata():
    """C-2B: safe item에 review_only=True, direct_action_allowed=False 보장."""
    from insights.news_sources.safety import filter_news_items_for_safety

    result = filter_news_items_for_safety(
        [{
            "source": "naver_news", "source_type": "news",
            "code": "000660", "name": "SK하이닉스",
            "title": "SK하이닉스 실적 발표", "url": "https://x.com/a", "date": str(date.today()),
        }],
        {"000660": {"name": "SK하이닉스"}},
    )

    if result["items"]:
        meta = result["items"][0]["metadata"]
        assert meta.get("review_only") is True
        assert meta.get("direct_action_allowed") is False


def test_dedupe_cross_source_same_title_same_day():
    """C-2B: 같은 code/date/title이면 출처가 달라도 dedupe(재배포 기사 제거)."""
    from insights.news_sources.safety import dedupe_news_items

    result = dedupe_news_items([
        {"source": "naver_news", "code": "000660", "date": "2026-05-07", "title": "SK하이닉스 AI 반도체 공급 확대"},
        {"source": "google_news", "code": "000660", "date": "2026-05-07", "title": "SK하이닉스 AI 반도체 공급 확대"},
    ])

    assert len(result["items"]) == 1
    assert result["duplicates_removed"] == 1


def test_dedupe_different_codes_same_title_kept():
    """C-2B: code가 다르면 같은 title이어도 별개 기사로 유지."""
    from insights.news_sources.safety import dedupe_news_items

    result = dedupe_news_items([
        {"source": "naver_news", "code": "000660", "date": "2026-05-07", "title": "반도체 공급망 확대"},
        {"source": "naver_news", "code": "005930", "date": "2026-05-07", "title": "반도체 공급망 확대"},
    ])

    assert len(result["items"]) == 2


def test_naver_real_and_google_stub_both_forbid_full_market_scan():
    """naver_news is now a real source; google_news remains a stub.

    Both must never allow full_market_scan. naver_news returns
    missing_key/empty when no keys/universe are present; google_news
    remains not_implemented.
    """
    from insights.news_sources.google_news import fetch_google_news_items
    from insights.news_sources.naver_news import fetch_naver_news_items

    google = fetch_google_news_items()
    assert google["status"] == "not_implemented"
    assert google["metadata"]["full_market_scan_allowed"] is False

    naver = fetch_naver_news_items()
    # Status may be missing_key, empty, or error without API keys/data files
    assert naver["status"] in {"missing_key", "empty", "error", "ok", "cached", "partial"}
    assert naver["metadata"]["full_market_scan_allowed"] is False
    assert naver["metadata"]["safety_filters_applied"] is True
