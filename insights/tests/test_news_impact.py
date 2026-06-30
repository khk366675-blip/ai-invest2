import csv
import json


def _patch_paths(tmp_path, monkeypatch):
    import insights.news_impact as ni

    paths = {
        "registry": tmp_path / "candidate_registry.csv",
        "positions": tmp_path / "portfolio_positions.csv",
        "events": tmp_path / "upcoming_events.json",
        "radar": tmp_path / "radar_outputs",
        "source_items": tmp_path / "news_source_items.json",
        "json": tmp_path / "news_impacts.json",
        "md": tmp_path / "news_impacts.md",
    }
    monkeypatch.setattr(ni, "CANDIDATE_REGISTRY_CSV", paths["registry"])
    monkeypatch.setattr(ni, "PORTFOLIO_POSITIONS_PATH", paths["positions"])
    monkeypatch.setattr(ni, "UPCOMING_EVENTS_JSON_PATH", paths["events"])
    monkeypatch.setattr(ni, "RADAR_PATH", paths["radar"])
    monkeypatch.setattr(ni, "NEWS_SOURCE_ITEMS_JSON_PATH", paths["source_items"])
    monkeypatch.setattr(ni, "NEWS_IMPACTS_JSON_PATH", paths["json"])
    monkeypatch.setattr(ni, "NEWS_IMPACTS_MD_PATH", paths["md"])
    return ni, paths


def _write_csv(path, fieldnames, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _registry_fields():
    return [
        "code",
        "name",
        "action",
        "conviction",
        "quality_score",
        "investment_score",
        "risk_score",
        "theme",
        "key_issues",
        "monitoring_triggers",
        "risk_summary",
    ]


def _position_fields():
    return [
        "asset_type",
        "ticker",
        "name",
        "sector",
        "theme",
        "current_weight_pct",
        "target_weight_pct",
        "conviction",
        "risk_level",
        "liquidity",
        "currency",
        "entry_reason",
        "exit_trigger",
        "updated_at",
    ]


def _required_keys():
    return {
        "generated_at",
        "version",
        "mode",
        "summary",
        "impacts",
        "what_to_watch",
        "warnings",
        "source_status",
        "coverage",
    }


def test_build_news_impacts_returns_required_keys(tmp_path, monkeypatch):
    ni, _ = _patch_paths(tmp_path, monkeypatch)

    result = ni.build_news_impacts()

    assert _required_keys() <= set(result)
    assert result["version"] == "0.1"
    assert result["mode"] == "schema_only"
    assert isinstance(result["impacts"], list)
    assert isinstance(result["what_to_watch"], list)


def test_missing_sources_do_not_fail(tmp_path, monkeypatch):
    ni, _ = _patch_paths(tmp_path, monkeypatch)

    result = ni.build_news_impacts()

    assert result["summary"]["what_to_watch_count"] == 0
    assert result["source_status"]["candidate_registry"] == "missing"
    assert result["source_status"]["portfolio_positions"] == "missing"
    assert result["coverage"]["db_required"] is False


def test_candidate_registry_creates_analyzed_candidate(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_csv(
        paths["registry"],
        _registry_fields(),
        [{
            "code": "000001",
            "name": "CandidateCo",
            "action": "watchlist",
            "conviction": "medium",
            "quality_score": "75",
            "investment_score": "60",
            "risk_score": "30",
            "theme": "AI",
            "key_issues": "watch issue",
            "monitoring_triggers": "",
            "risk_summary": "",
        }],
    )

    result = ni.build_news_impacts()

    item = result["what_to_watch"][0]
    assert item["code"] == "000001"
    assert item["status"] == "analyzed_candidate"
    assert item["next_action"] == "review"
    assert item["quality_score"] == 75


def test_candidate_data_required_becomes_pipeline_required(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_csv(
        paths["registry"],
        _registry_fields(),
        [{
            "code": "000002",
            "name": "NeedData",
            "action": "data_required",
            "conviction": "low",
            "quality_score": "",
            "investment_score": "",
            "risk_score": "20",
            "theme": "",
            "key_issues": "missing data",
            "monitoring_triggers": "",
            "risk_summary": "",
        }],
    )

    result = ni.build_news_impacts()
    item = result["what_to_watch"][0]

    assert item["status"] == "data_required"
    assert item["next_action"] == "pipeline_required"
    assert result["summary"]["data_required_count"] == 1


def test_portfolio_positions_creates_portfolio_holding(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_csv(
        paths["positions"],
        _position_fields(),
        [{
            "asset_type": "stock",
            "ticker": "000003",
            "name": "HoldingCo",
            "sector": "Tech",
            "theme": "Robotics",
            "current_weight_pct": "8.5",
            "target_weight_pct": "7",
            "conviction": "medium",
            "risk_level": "high",
            "liquidity": "",
            "currency": "KRW",
            "entry_reason": "",
            "exit_trigger": "breakdown",
            "updated_at": "2026-05-06",
        }],
    )

    result = ni.build_news_impacts()
    item = result["what_to_watch"][0]

    assert item["status"] == "portfolio_holding"
    assert item["next_action"] == "risk_check"
    assert item["current_weight_pct"] == 8.5


def test_radar_csv_included_without_db(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_csv(
        paths["radar"] / "오늘의후보_A.csv",
        ["code", "name", "theme"],
        [{"code": "000004", "name": "RadarCo", "theme": "Display"}],
    )

    result = ni.build_news_impacts()
    item = result["what_to_watch"][0]

    assert item["code"] == "000004"
    assert item["status"] == "radar_candidate"
    assert item["source"] == "radar_outputs"


def test_radar_needs_pipeline_true_becomes_pipeline_required(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_csv(
        paths["radar"] / "오늘의후보_F.csv",
        ["code", "name", "needs_pipeline", "local_db_found"],
        [{"code": "000005", "name": "RadarFCo", "needs_pipeline": "true", "local_db_found": "false"}],
    )

    result = ni.build_news_impacts()
    item = result["what_to_watch"][0]

    assert item["status"] == "pipeline_required"
    assert item["next_action"] == "pipeline_required"
    assert "pipeline 검토 필요" in item["reason"]


def test_radar_low_confidence_event_match_adds_warning(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_csv(
        paths["radar"] / "오늘의후보_F.csv",
        [
            "code",
            "name",
            "needs_pipeline",
            "local_db_found",
            "event_match_status",
            "rejected_event_count",
            "low_confidence_event_count",
        ],
        [{
            "code": "079370",
            "name": "제우스",
            "needs_pipeline": "true",
            "local_db_found": "false",
            "event_match_status": "rejected",
            "rejected_event_count": "1",
            "low_confidence_event_count": "0",
        }],
    )

    result = ni.build_news_impacts()
    item = result["what_to_watch"][0]

    assert "뉴스 매칭 재검증 필요" in item["reason"]
    assert "뉴스 매칭 재검증 필요" in item["warnings"]


def test_upcoming_events_related_codes_add_hint(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    paths["events"].write_text(
        json.dumps({
            "events": [{
                "date": "2026-05-14",
                "title": "Company event",
                "category": "company",
                "importance": "high",
                "action_hint": "review",
                "related_codes": ["000006"],
                "related_names": ["EventCo"],
                "related_themes": ["Semis"],
                "note": "watch",
            }]
        }, ensure_ascii=False),
        encoding="utf-8",
    )

    result = ni.build_news_impacts()
    item = result["what_to_watch"][0]

    assert item["code"] == "000006"
    assert item["next_action"] == "risk_check"
    assert "upcoming_events" in item["source"]


def test_write_news_impacts_creates_json_and_markdown(tmp_path, monkeypatch):
    ni, paths = _patch_paths(tmp_path, monkeypatch)

    result = ni.write_news_impacts()

    assert paths["json"].exists()
    assert paths["md"].exists()
    assert result["summary"]["what_to_watch_count"] == 0


def test_markdown_contains_required_sections(tmp_path, monkeypatch):
    ni, _ = _patch_paths(tmp_path, monkeypatch)

    markdown = ni.build_news_impacts_markdown(ni.build_news_impacts())

    for section in [
        "# News Impact",
        "## Summary",
        "## What to Watch",
        "## Impacts",
        "## Warnings",
        "## Source Status",
        "## Coverage",
    ]:
        assert section in markdown


def test_no_stock_database_is_required(tmp_path, monkeypatch):
    ni, _ = _patch_paths(tmp_path, monkeypatch)

    result = ni.build_news_impacts()

    assert "stock_database" not in result["source_status"]
    assert result["coverage"]["db_required"] is False


# ── C-2C: Naver 뉴스 → News Impact 제한 연결 테스트 ──────────────────────────────


def _naver_item_dict(
    code="000660",
    name="SK하이닉스",
    title="SK하이닉스 반도체 관련 뉴스",
    date="2026-05-07",
    match_status="medium",
    match_confidence=0.72,
    news_quality="high",
    news_quality_score=80,
    review_only=True,
    direct_action_allowed=False,
    url="https://example.com/news/1",
):
    """Helper: Naver news source item with safety metadata."""
    return {
        "id": "nsi_test_naver",
        "source": "naver_news",
        "source_type": "news",
        "code": code,
        "name": name,
        "title": title,
        "date": date,
        "url": url,
        "summary": "",
        "category": "company",
        "themes": [],
        "raw_text": "",
        "verified": False,
        "metadata": {
            "match_status": match_status,
            "match_confidence": match_confidence,
            "news_quality": news_quality,
            "news_quality_score": news_quality_score,
            "review_only": review_only,
            "direct_action_allowed": direct_action_allowed,
        },
    }


def _write_source_items(path, items):
    path.write_text(
        json.dumps({"items": items, "sources": {}}, ensure_ascii=False),
        encoding="utf-8",
    )


def test_weak_naver_news_does_not_create_impact(tmp_path, monkeypatch):
    """C-2C: match_status=weak Naver 뉴스는 impact 생성 안 됨."""
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(paths["source_items"], [
        _naver_item_dict(match_status="weak", match_confidence=0.35),
    ])

    result = ni.build_news_impacts()

    naver_impacts = [i for i in result["impacts"] if i.get("source") == "naver_news"]
    assert len(naver_impacts) == 0


def test_high_quality_weak_match_naver_does_not_create_impact(tmp_path, monkeypatch):
    """C-2C: quality=high라도 match_status=weak면 impact 생성 금지."""
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(paths["source_items"], [
        _naver_item_dict(match_status="weak", match_confidence=0.35, news_quality="high"),
    ])

    result = ni.build_news_impacts()

    naver_impacts = [i for i in result["impacts"] if i.get("source") == "naver_news"]
    assert len(naver_impacts) == 0


def test_rejected_naver_news_does_not_create_impact(tmp_path, monkeypatch):
    """C-2C: match_status=rejected Naver 뉴스는 impact 생성 안 됨."""
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(paths["source_items"], [
        _naver_item_dict(match_status="rejected", match_confidence=0.0),
    ])

    result = ni.build_news_impacts()

    naver_impacts = [i for i in result["impacts"] if i.get("source") == "naver_news"]
    assert len(naver_impacts) == 0


def test_low_quality_naver_news_does_not_create_impact(tmp_path, monkeypatch):
    """C-2C: news_quality=low Naver 뉴스는 impact 생성 안 됨."""
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(paths["source_items"], [
        _naver_item_dict(match_status="medium", match_confidence=0.72, news_quality="low"),
    ])

    result = ni.build_news_impacts()

    naver_impacts = [i for i in result["impacts"] if i.get("source") == "naver_news"]
    assert len(naver_impacts) == 0


def test_medium_match_naver_news_creates_impact(tmp_path, monkeypatch):
    """C-2C: match_status=medium + news_quality=high → impact 생성, 보수적 속성 유지."""
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(paths["source_items"], [
        _naver_item_dict(match_status="medium", match_confidence=0.72, news_quality="high"),
    ])

    result = ni.build_news_impacts()

    naver_impacts = [i for i in result["impacts"] if i.get("source") == "naver_news"]
    assert len(naver_impacts) == 1
    impact = naver_impacts[0]
    assert impact["impact_score"] <= ni.NAVER_NEWS_IMPACT_SCORE_CAP
    assert impact["action_hints"] == ["review_source"]
    assert impact["review_only"] is True
    assert impact["direct_action_allowed"] is False
    assert impact["metadata"]["source_reliability"] == "title_description_only"
    assert impact["metadata"]["lower_confidence_than_dart"] is True
    assert impact["metadata"]["action_queue_urgency_allowed"] is False
    assert "risk_check" not in impact["action_hints"]
    assert "pipeline_required" not in impact["action_hints"]


def test_naver_impact_score_is_capped(tmp_path, monkeypatch):
    """C-2C: Naver impact_score는 NAVER_NEWS_IMPACT_SCORE_CAP 이하."""
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    # strong match with very high confidence
    _write_source_items(paths["source_items"], [
        _naver_item_dict(match_status="strong", match_confidence=0.95, news_quality="high"),
    ])

    result = ni.build_news_impacts()

    naver_impacts = [i for i in result["impacts"] if i.get("source") == "naver_news"]
    if naver_impacts:
        assert naver_impacts[0]["impact_score"] <= ni.NAVER_NEWS_IMPACT_SCORE_CAP


def test_naver_impact_metadata_has_required_fields(tmp_path, monkeypatch):
    """C-2C: Naver impact metadata에 review_only/direct_action_allowed/source_reliability 포함."""
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(paths["source_items"], [
        _naver_item_dict(match_status="medium", match_confidence=0.72, news_quality="high"),
    ])

    result = ni.build_news_impacts()

    naver_impacts = [i for i in result["impacts"] if i.get("source") == "naver_news"]
    assert len(naver_impacts) == 1
    meta = naver_impacts[0]["metadata"]
    assert meta["review_only"] is True
    assert meta["direct_action_allowed"] is False
    assert meta["source_reliability"] == "title_description_only"
    assert meta["lower_confidence_than_dart"] is True
    assert meta["action_queue_urgency_allowed"] is False


def test_naver_impact_does_not_generate_risk_check_or_pipeline(tmp_path, monkeypatch):
    """C-2C: Naver impact는 risk_check/pipeline_required를 직접 만들지 않음."""
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(paths["source_items"], [
        _naver_item_dict(match_status="strong", match_confidence=0.95, news_quality="high"),
    ])

    result = ni.build_news_impacts()

    for impact in result["impacts"]:
        if impact.get("source") == "naver_news":
            hints = impact.get("action_hints") or []
            assert "risk_check" not in hints
            assert "pipeline_required" not in hints


def test_dart_filing_impact_unaffected_by_naver_gate(tmp_path, monkeypatch):
    """C-2C: DART filing impact 기존 동작이 Naver gate와 공존해도 깨지지 않음."""
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(paths["source_items"], [
        {
            "id": "nsi_dart_1",
            "source": "dart_filings",
            "source_type": "filing",
            "code": "005930",
            "name": "삼성전자",
            "title": "단일판매·공급계약체결",
            "date": "2026-05-07",
            "url": "https://dart.fss.or.kr/x",
            "metadata": {"importance_hint": "positive_contract", "rcept_no": "20260507001234"},
            "themes": [],
        },
        _naver_item_dict(match_status="weak", match_confidence=0.35),  # blocked
    ])

    result = ni.build_news_impacts()

    dart_impacts = [i for i in result["impacts"] if i.get("source_type") == "filing"]
    naver_impacts = [i for i in result["impacts"] if i.get("source") == "naver_news"]
    assert len(dart_impacts) == 1
    assert dart_impacts[0]["impact_score"] == 65   # FILING_IMPACT_SCORES["positive_contract"]
    assert len(naver_impacts) == 0


def test_google_news_items_never_create_impact(tmp_path, monkeypatch):
    """C-2C: google_news source item은 어떤 조건이어도 impact 생성 안 됨."""
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(paths["source_items"], [{
        "id": "nsi_google_1",
        "source": "google_news",
        "source_type": "news",
        "title": "SK하이닉스 big news",
        "code": "000660",
        "name": "SK하이닉스",
        "date": "2026-05-07",
        "url": "https://example.com",
        "metadata": {
            "match_status": "strong",
            "match_confidence": 0.95,
            "news_quality": "high",
            "review_only": True,
            "direct_action_allowed": False,
        },
        "themes": [],
    }])

    result = ni.build_news_impacts()

    google_impacts = [i for i in result["impacts"] if i.get("source") == "google_news"]
    assert len(google_impacts) == 0


def test_naver_partial_or_missing_key_status_does_not_fail(tmp_path, monkeypatch):
    """C-2C: source_items에 naver partial/missing_key 상태여도 news_impact 생성 실패 안 함."""
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    # items 빈 배열, sources에 partial 표시
    paths["source_items"].write_text(
        json.dumps({
            "items": [],
            "sources": {"naver_news": {"status": "partial", "item_count": 0}},
        }, ensure_ascii=False),
        encoding="utf-8",
    )

    result = ni.build_news_impacts()

    assert isinstance(result["impacts"], list)
    assert isinstance(result["what_to_watch"], list)
    naver_impacts = [i for i in result["impacts"] if i.get("source") == "naver_news"]
    assert len(naver_impacts) == 0


def test_naver_without_review_only_flag_is_blocked(tmp_path, monkeypatch):
    """C-2C: review_only=False이거나 direct_action_allowed=True면 gate 통과 불가."""
    ni, paths = _patch_paths(tmp_path, monkeypatch)
    _write_source_items(paths["source_items"], [
        _naver_item_dict(
            match_status="medium",
            match_confidence=0.72,
            news_quality="high",
            review_only=False,          # 비정상: safety filter 미통과 item
            direct_action_allowed=True,
        ),
    ])

    result = ni.build_news_impacts()

    naver_impacts = [i for i in result["impacts"] if i.get("source") == "naver_news"]
    assert len(naver_impacts) == 0
