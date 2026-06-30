"""D-1 Stock Detail — unit tests.

All tests use tmp_path fixtures and monkeypatching.
No external API calls, no LLM calls, no stock_database.db access.
"""
from __future__ import annotations

import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient


# ── helpers ───────────────────────────────────────────────────────────────────

def _write(path, content="content"):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, (dict, list)):
        path.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
    else:
        path.write_text(str(content), encoding="utf-8")
    return path


def _patch_paths(tmp_path, monkeypatch):
    """Redirect all config paths to tmp_path subdirectories."""
    import backend.stock_detail as sd

    radar = tmp_path / "radar"
    factsheets = tmp_path / "factsheets"
    notes = tmp_path / "notes"
    data = tmp_path / "data"
    radar.mkdir(); factsheets.mkdir(); notes.mkdir(); data.mkdir()

    monkeypatch.setattr(sd, "RADAR_PATH", radar)
    monkeypatch.setattr(sd, "FACTSHEETS_PATH", factsheets)
    monkeypatch.setattr(sd, "PORTFOLIO_NOTES_PATH", notes)
    monkeypatch.setattr(sd, "CANDIDATE_REGISTRY_CSV", data / "candidate_registry.csv")
    monkeypatch.setattr(sd, "NEWS_SOURCE_ITEMS_JSON_PATH", data / "news_source_items.json")
    monkeypatch.setattr(sd, "NEWS_IMPACTS_JSON_PATH", data / "news_impacts.json")
    monkeypatch.setattr(sd, "ACTION_QUEUE_JSON_PATH", data / "action_queue.json")
    monkeypatch.setattr(sd, "ACTION_QUEUE_STATE_PATH", data / "action_queue_state.json")
    monkeypatch.setattr(sd, "PORTFOLIO_REPORT_JSON_PATH", data / "portfolio_manager_report.json")
    monkeypatch.setattr(sd, "PORTFOLIO_POSITIONS_PATH", data / "portfolio_positions.csv")

    return sd, radar, factsheets, notes, data


def _client(monkeypatch):
    import backend.main as main
    return TestClient(main.app)


# ── Test 1: 모든 artifact 없어도 helper가 정상 dict 반환 ──────────────────────

def test_empty_env_returns_valid_dict(tmp_path, monkeypatch):
    sd, *_ = _patch_paths(tmp_path, monkeypatch)

    result = sd.build_stock_detail("000660")

    assert isinstance(result, dict)
    assert result["code"] == "000660"
    assert "summary" in result
    assert "freshness" in result
    assert "source_status" in result
    assert "warnings" in result
    assert "missing_sections" in result
    assert "filings" in result and isinstance(result["filings"], list)
    assert "naver_news" in result and isinstance(result["naver_news"], list)
    assert "action_queue" in result and isinstance(result["action_queue"], list)


# ── Test 2: candidate_registry row 매칭 ──────────────────────────────────────

def test_candidate_registry_row_matched(tmp_path, monkeypatch):
    sd, _, _, _, data = _patch_paths(tmp_path, monkeypatch)

    df = pd.DataFrame([{
        "code": "000660", "name": "SK하이닉스", "action": "watchlist",
        "conviction": "medium", "weight_pct": "0.0", "watch_weight_pct": "1.5",
        "quality_score": "72", "investment_score": "65", "risk_score": "45",
    }])
    df.to_csv(data / "candidate_registry.csv", index=False, encoding="utf-8-sig")

    result = sd.build_stock_detail("000660")

    assert result["candidate"]["name"] == "SK하이닉스"
    assert result["candidate"]["action"] == "watchlist"
    assert result["source_status"]["candidate_registry"] == "ok"
    assert "candidate_registry" not in result["missing_sections"]


# ── Test 3: factsheet 없음 → needs_pipeline ───────────────────────────────────

def test_no_factsheet_gives_needs_pipeline(tmp_path, monkeypatch):
    sd, *_ = _patch_paths(tmp_path, monkeypatch)

    result = sd.build_stock_detail("000660")

    assert result["summary"]["pipeline_status"] == "needs_pipeline"
    assert result["factsheet"]["exists"] is False


# ── Test 4: factsheet 있고 debate 없음 → needs_factsheet_review ──────────────

def test_factsheet_no_debate_gives_needs_factsheet_review(tmp_path, monkeypatch):
    sd, _, factsheets, notes, _ = _patch_paths(tmp_path, monkeypatch)

    # Write a factsheet with matching code in frontmatter
    fs_content = (
        "---\n"
        "종목명: SK하이닉스\n"
        '종목코드: "000660"\n'
        "현재가: 120000\n"
        "---\n\n"
        "## 밸류에이션\n| PER | 12.5 |\n"
    )
    _write(factsheets / "SK하이닉스.md", fs_content)

    result = sd.build_stock_detail("000660")

    assert result["summary"]["pipeline_status"] == "needs_factsheet_review"
    assert result["factsheet"]["exists"] is True
    assert result["summary"]["has_factsheet"] is True
    assert result["summary"]["has_debate_note"] is False


# ── Test 5: factsheet + debate → reviewed ────────────────────────────────────

def test_factsheet_and_debate_gives_reviewed(tmp_path, monkeypatch):
    sd, _, factsheets, notes, _ = _patch_paths(tmp_path, monkeypatch)

    fs_content = (
        "---\n"
        "종목명: SK하이닉스\n"
        '종목코드: "000660"\n'
        "---\n\n## 내용\n"
    )
    _write(factsheets / "SK하이닉스.md", fs_content)

    debate_content = (
        "# SK하이닉스 000660 debate\n\n"
        "```json\n"
        '{"include": false, "action": "watchlist", "conviction": "medium", '
        '"weight_pct": 0.0, "watch_weight_pct": 1.5, '
        '"quality_score": 72, "investment_score": 65, "risk_score": 45, '
        '"max_position_pct": 5.0, "position_rationale": "test", '
        '"unresolved_issues": [], "rationale": "test", "risks": [], "watchlist": []}\n'
        "```\n"
    )
    _write(notes / "SK하이닉스_2026-05-07.md", debate_content)

    result = sd.build_stock_detail("000660")

    assert result["summary"]["pipeline_status"] == "reviewed"
    assert result["debate"]["exists"] is True
    assert result["debate"]["action"] == "watchlist"
    assert result["debate"]["conviction"] == "medium"


# ── Test 6: DART filings만 해당 종목으로 필터링 ──────────────────────────────

def test_dart_filings_filtered_by_code(tmp_path, monkeypatch):
    sd, _, _, _, data = _patch_paths(tmp_path, monkeypatch)

    items = {
        "items": [
            {
                "id": "f1", "source": "dart_filings", "source_type": "filing",
                "code": "000660", "name": "SK하이닉스",
                "title": "단일판매계약체결", "date": "2026-05-07",
                "url": "http://dart.fss.or.kr/1", "summary": "계약 체결",
                "category": "contract", "themes": [], "raw_text": "",
                "verified": True, "metadata": {"importance_hint": "high"},
            },
            {
                "id": "f2", "source": "dart_filings", "source_type": "filing",
                "code": "005930", "name": "삼성전자",
                "title": "삼성전자 공시", "date": "2026-05-07",
                "url": "http://dart.fss.or.kr/2", "summary": "삼성",
                "category": "other", "themes": [], "raw_text": "",
                "verified": True, "metadata": {},
            },
        ]
    }
    _write(data / "news_source_items.json", items)

    result = sd.build_stock_detail("000660")

    assert len(result["filings"]) == 1
    assert result["filings"][0]["title"] == "단일판매계약체결"
    # Samsung filing must not appear
    titles = [f["title"] for f in result["filings"]]
    assert "삼성전자 공시" not in titles


# ── Test 7: Naver news만 해당 종목으로 필터링 ─────────────────────────────────

def test_naver_news_filtered_by_code(tmp_path, monkeypatch):
    sd, _, _, _, data = _patch_paths(tmp_path, monkeypatch)

    items = {
        "items": [
            {
                "id": "n1", "source": "naver_news", "source_type": "news",
                "code": "000660", "name": "SK하이닉스",
                "title": "SK하이닉스 HBM 수주", "date": "2026-05-07",
                "url": "https://news.example.com/1", "summary": "HBM",
                "category": "company", "themes": [], "raw_text": "",
                "verified": False,
                "metadata": {"match_status": "strong", "match_confidence": 0.85, "quality": "medium"},
            },
            {
                "id": "n2", "source": "naver_news", "source_type": "news",
                "code": "005930", "name": "삼성전자",
                "title": "삼성전자 뉴스", "date": "2026-05-07",
                "url": "https://news.example.com/2", "summary": "삼성",
                "category": "company", "themes": [], "raw_text": "",
                "verified": False, "metadata": {},
            },
        ]
    }
    _write(data / "news_source_items.json", items)

    result = sd.build_stock_detail("000660")

    assert len(result["naver_news"]) == 1
    assert result["naver_news"][0]["title"] == "SK하이닉스 HBM 수주"
    assert result["naver_news"][0]["review_only"] is True
    assert result["naver_news"][0]["direct_action_allowed"] is False
    assert "삼성전자 뉴스" not in [n["title"] for n in result["naver_news"]]


# ── Test 8: Naver weak news는 news_impacts에 없어도 정상 ────────────────────

def test_naver_weak_news_not_in_news_impacts(tmp_path, monkeypatch):
    sd, _, _, _, data = _patch_paths(tmp_path, monkeypatch)

    # Naver item for 000660
    items = {
        "items": [{
            "id": "n1", "source": "naver_news", "source_type": "news",
            "code": "000660", "name": "SK하이닉스",
            "title": "SK하이닉스 단신", "date": "2026-05-07",
            "url": "", "summary": "", "category": "company",
            "themes": [], "raw_text": "", "verified": False,
            "metadata": {"match_status": "weak", "match_confidence": 0.25},
        }]
    }
    _write(data / "news_source_items.json", items)

    # news_impacts has no entry for 000660
    ni = {"impacts": [], "what_to_watch": []}
    _write(data / "news_impacts.json", ni)

    result = sd.build_stock_detail("000660")

    assert len(result["naver_news"]) == 1, "weak news should appear in naver_news section"
    assert result["naver_news"][0]["review_only"] is True
    assert result["news_impacts"]["impacts"] == [], "weak naver news must NOT create an impact"
    assert result["news_impacts"]["what_to_watch"] == []


# ── Test 9: action_queue 해당 종목 item만 반환 ────────────────────────────────

def test_action_queue_filtered_by_code(tmp_path, monkeypatch):
    sd, _, _, _, data = _patch_paths(tmp_path, monkeypatch)

    aq = {
        "generated_at": "2026-05-07T00:00:00",
        "items": [
            {
                "id": "aq_sk1", "type": "pipeline_required", "status": "open",
                "code": "000660", "name": "SK하이닉스",
                "title": "SK하이닉스 pipeline 필요", "reason": "no factsheet",
                "action_hint": "pipeline_required", "priority": "high",
                "due_date": None, "related_filings": [],
                "metadata": {},
            },
            {
                "id": "aq_ss1", "type": "review", "status": "open",
                "code": "005930", "name": "삼성전자",
                "title": "삼성전자 리뷰", "reason": "",
                "action_hint": "review", "priority": "medium",
                "due_date": None, "related_filings": [],
                "metadata": {},
            },
        ],
    }
    _write(data / "action_queue.json", aq)

    result = sd.build_stock_detail("000660")

    assert len(result["action_queue"]) == 1
    assert result["action_queue"][0]["id"] == "aq_sk1"
    assert result["summary"]["open_action_count"] == 1


# ── Test 10: JSON 파싱 실패 시 전체 실패하지 않고 warning ────────────────────

def test_corrupt_json_does_not_crash(tmp_path, monkeypatch):
    sd, _, _, _, data = _patch_paths(tmp_path, monkeypatch)

    # Write intentionally broken JSON files
    _write(data / "news_source_items.json", "{broken json [")
    _write(data / "news_impacts.json", "not json at all")
    _write(data / "action_queue.json", "<<<>>>")

    result = sd.build_stock_detail("000660")

    assert isinstance(result, dict)
    assert result["code"] == "000660"
    # Warnings must mention parse failures
    assert any("파싱 실패" in w or "JSON" in w for w in result["warnings"])
    # Sections degrade gracefully
    assert result["filings"] == []
    assert result["naver_news"] == []
    assert result["action_queue"] == []


# ── Test 11: stock_database.db 없이 동작 ──────────────────────────────────────

def test_no_stock_database_db(tmp_path, monkeypatch):
    """build_stock_detail must never read or require stock_database.db."""
    sd, _, _, _, data = _patch_paths(tmp_path, monkeypatch)

    # Ensure DB file does not exist in tmp
    db_path = tmp_path / "stock_database.db"
    assert not db_path.exists()

    result = sd.build_stock_detail("000660")

    assert isinstance(result, dict)
    # No crash, no reference to DB path in warnings
    db_refs = [w for w in result.get("warnings", []) if "stock_database" in w.lower()]
    assert not db_refs, f"Unexpected DB reference in warnings: {db_refs}"


# ── Test 12: buy/sell/order/trading action 필드가 생성되지 않음 ───────────────

def test_no_trading_action_fields(tmp_path, monkeypatch):
    sd, _, _, _, data = _patch_paths(tmp_path, monkeypatch)

    result = sd.build_stock_detail("000660")

    forbidden = {"buy", "sell", "order", "trading_action", "execute", "auto_trade"}
    result_str = json.dumps(result, ensure_ascii=False).lower()
    for field in forbidden:
        assert f'"{field}"' not in result_str, f"Forbidden field '{field}' found in response"


# ── Test 13: source_status/missing_sections가 채워짐 ─────────────────────────

def test_source_status_and_missing_sections_populated(tmp_path, monkeypatch):
    sd, _, _, _, data = _patch_paths(tmp_path, monkeypatch)

    result = sd.build_stock_detail("000660")

    ss = result["source_status"]
    assert isinstance(ss, dict)
    # All tracked sections should appear
    for key in ("candidate_registry", "radar", "factsheet", "debate_note",
                "news_source_items", "news_impacts", "action_queue"):
        assert key in ss, f"Missing source_status key: {key}"
    # With no data files, most sections are "missing" or "error" or "not_configured"
    statuses = set(ss.values())
    assert statuses <= {"ok", "missing", "error", "not_configured"}
    # missing_sections is a list
    assert isinstance(result["missing_sections"], list)


# ── Test 14: FastAPI endpoint가 정상 응답 ─────────────────────────────────────

def test_fastapi_endpoint_returns_200(tmp_path, monkeypatch):
    import backend.stock_detail as sd
    import backend.main as main

    # Patch stock_detail module paths
    radar = tmp_path / "radar"
    factsheets = tmp_path / "factsheets"
    notes = tmp_path / "notes"
    data = tmp_path / "data"
    radar.mkdir(); factsheets.mkdir(); notes.mkdir(); data.mkdir()

    monkeypatch.setattr(sd, "RADAR_PATH", radar)
    monkeypatch.setattr(sd, "FACTSHEETS_PATH", factsheets)
    monkeypatch.setattr(sd, "PORTFOLIO_NOTES_PATH", notes)
    monkeypatch.setattr(sd, "CANDIDATE_REGISTRY_CSV", data / "candidate_registry.csv")
    monkeypatch.setattr(sd, "NEWS_SOURCE_ITEMS_JSON_PATH", data / "news_source_items.json")
    monkeypatch.setattr(sd, "NEWS_IMPACTS_JSON_PATH", data / "news_impacts.json")
    monkeypatch.setattr(sd, "ACTION_QUEUE_JSON_PATH", data / "action_queue.json")
    monkeypatch.setattr(sd, "ACTION_QUEUE_STATE_PATH", data / "action_queue_state.json")
    monkeypatch.setattr(sd, "PORTFOLIO_REPORT_JSON_PATH", data / "portfolio_manager_report.json")
    monkeypatch.setattr(sd, "PORTFOLIO_POSITIONS_PATH", data / "portfolio_positions.csv")

    client = TestClient(main.app)
    response = client.get("/stocks/000660/detail")

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == "000660"
    assert "summary" in body
    assert "source_status" in body
    assert "pipeline_status" in body["summary"]
    # No trading fields
    body_str = json.dumps(body).lower()
    for bad in ('"buy"', '"sell"', '"order"'):
        assert bad not in body_str


# ── Test 15 (bonus): action_queue state override 적용 ────────────────────────

def test_action_queue_state_override_applied(tmp_path, monkeypatch):
    sd, _, _, _, data = _patch_paths(tmp_path, monkeypatch)

    aq = {
        "generated_at": "2026-05-07T00:00:00",
        "items": [{
            "id": "aq_test1", "type": "review", "status": "open",
            "code": "000660", "name": "SK하이닉스",
            "title": "리뷰 필요", "reason": "", "action_hint": "review",
            "priority": "medium", "due_date": None,
            "related_filings": [], "metadata": {},
        }],
    }
    _write(data / "action_queue.json", aq)

    # State override: user marked it done
    state = {
        "updated_at": "2026-05-07T12:00:00",
        "items": {"aq_test1": {"status": "done", "user_note": "확인 완료", "snoozed_until": None}},
    }
    _write(data / "action_queue_state.json", state)

    result = sd.build_stock_detail("000660")

    assert len(result["action_queue"]) == 1
    item = result["action_queue"][0]
    assert item["status"] == "done"
    assert item["user_note"] == "확인 완료"
    # Done item does not count as open
    assert result["summary"]["open_action_count"] == 0


# ── Test 16 (bonus): news_impacts related_candidates 매칭 ───────────────────

def test_news_impacts_related_candidates_matched(tmp_path, monkeypatch):
    sd, _, _, _, data = _patch_paths(tmp_path, monkeypatch)

    ni = {
        "generated_at": "2026-05-07T00:00:00",
        "impacts": [
            {
                "id": "ni_sk1",
                "source_type": "filing",
                "source_id": "202605070001",
                "source_title": "계약 체결",
                "source_date": "2026-05-07",
                "category": "filing",
                "impact_score": 70,
                "direction": "bullish",
                "what_it_means": ["계약 내용 검토 필요"],
                "related_candidates": [{"code": "000660", "name": "SK하이닉스"}],
                "related_portfolio": [],
                "action_hints": ["review"],
                "warnings": [],
            },
            {
                "id": "ni_ss1",
                "source_type": "filing",
                "source_id": "202605070002",
                "source_title": "삼성 공시",
                "source_date": "2026-05-07",
                "category": "filing",
                "impact_score": 60,
                "direction": "neutral",
                "what_it_means": [],
                "related_candidates": [{"code": "005930", "name": "삼성전자"}],
                "related_portfolio": [],
                "action_hints": [],
                "warnings": [],
            },
        ],
        "what_to_watch": [],
    }
    _write(data / "news_impacts.json", ni)

    result = sd.build_stock_detail("000660")

    assert len(result["news_impacts"]["impacts"]) == 1
    assert result["news_impacts"]["impacts"][0]["id"] == "ni_sk1"
    assert result["source_status"]["news_impacts"] == "ok"


# ── Test 17: non-dart source는 filings에 들어가지 않음 ───────────────────────

def test_non_dart_sources_excluded_from_filings(tmp_path, monkeypatch):
    """filings 섹션은 source == 'dart_filings' 만 포함해야 한다.
    local_reports, google_news, future_source 등은 filings에 섞이면 안 된다."""
    sd, _, _, _, data = _patch_paths(tmp_path, monkeypatch)

    items = {
        "items": [
            {
                "id": "d1", "source": "dart_filings", "source_type": "filing",
                "code": "000660", "name": "SK하이닉스",
                "title": "DART 공시 제목", "date": "2026-05-07",
                "url": "http://dart.fss.or.kr/d1", "summary": "",
                "category": "contract", "themes": [], "raw_text": "",
                "verified": True, "metadata": {},
            },
            {
                "id": "l1", "source": "local_reports", "source_type": "report",
                "code": "000660", "name": "SK하이닉스",
                "title": "로컬 리포트 제목", "date": "2026-05-07",
                "url": "", "summary": "",
                "category": "report", "themes": [], "raw_text": "",
                "verified": False, "metadata": {},
            },
            {
                "id": "g1", "source": "google_news", "source_type": "news",
                "code": "000660", "name": "SK하이닉스",
                "title": "구글 뉴스 제목", "date": "2026-05-07",
                "url": "https://news.google.com/g1", "summary": "",
                "category": "company", "themes": [], "raw_text": "",
                "verified": False, "metadata": {},
            },
            {
                "id": "f1", "source": "future_source", "source_type": "news",
                "code": "000660", "name": "SK하이닉스",
                "title": "미래 소스 제목", "date": "2026-05-07",
                "url": "", "summary": "",
                "category": "company", "themes": [], "raw_text": "",
                "verified": False, "metadata": {},
            },
        ]
    }
    _write(data / "news_source_items.json", items)

    result = sd.build_stock_detail("000660")

    assert len(result["filings"]) == 1, "Only dart_filings should appear in filings"
    assert result["filings"][0]["title"] == "DART 공시 제목"

    filing_titles = {f["title"] for f in result["filings"]}
    assert "로컬 리포트 제목" not in filing_titles
    assert "구글 뉴스 제목" not in filing_titles
    assert "미래 소스 제목" not in filing_titles


# ── Test 18: Factsheet structured.valuation 파싱 ─────────────────────────────

def test_factsheet_structured_valuation_parsed(tmp_path, monkeypatch):
    """밸류에이션 섹션 markdown table → structured.valuation 파싱 확인."""
    sd, _, factsheets, _, _ = _patch_paths(tmp_path, monkeypatch)

    fs_content = (
        "---\n"
        "종목명: SK하이닉스\n"
        '종목코드: "000660"\n'
        "---\n\n"
        "## 밸류에이션\n"
        "| 항목 | 값 |\n"
        "|---|---|\n"
        "| PER | 12.5배 |\n"
        "| PBR | 1.8배 |\n"
        "| EV/EBITDA | 7.3배 |\n"
        "| 배당수익률 | 0.3% |\n"
        "| 시가총액 | 87조 |\n"
    )
    _write(factsheets / "SK하이닉스.md", fs_content)

    result = sd.build_stock_detail("000660")

    assert result["factsheet"]["exists"] is True
    structured = result["factsheet"].get("structured")
    assert structured is not None, "structured 필드가 없음"
    val = structured.get("valuation")
    assert val is not None, "valuation이 None"
    assert val.get("PER") == "12.5배"
    assert val.get("PBR") == "1.8배"
    assert val.get("EV/EBITDA") == "7.3배"
    assert val.get("배당수익률") == "0.3%"
    assert val.get("시가총액") == "87조"
    assert structured.get("parse_status") in ("ok", "partial")


# ── Test 19: 한글 컬럼/값 포함 테이블 파싱 ──────────────────────────────────

def test_factsheet_structured_korean_values_preserved(tmp_path, monkeypatch):
    """한글 단위(억/조/%), 쉼표 포함 값이 문자열로 그대로 보존되는지 확인."""
    sd, _, factsheets, _, _ = _patch_paths(tmp_path, monkeypatch)

    fs_content = (
        "---\n"
        "종목명: 삼성전자\n"
        '종목코드: "005930"\n'
        "---\n\n"
        "## 밸류에이션\n"
        "| PER | 13,500원 |\n"
        "| PBR | 1.2배 |\n"
        "| 시가총액 | 447조 2,000억 |\n"
        "## 재무 요약\n"
        "| 매출(TTM) | 300조 |\n"
        "| 영업이익(TTM) | 30조 |\n"
        "| OPM | 10% |\n"
    )
    _write(factsheets / "삼성전자.md", fs_content)

    result = sd.build_stock_detail("005930")

    structured = result["factsheet"].get("structured", {})
    val = structured.get("valuation") or {}
    fin = structured.get("financial_summary") or []

    assert val.get("PBR") == "1.2배"
    assert val.get("시가총액") == "447조 2,000억"
    assert any(item["key"] == "매출(TTM)" and item["value"] == "300조" for item in fin)
    assert any(item["key"] == "OPM" and item["value"] == "10%" for item in fin)


# ── Test 20: 빈 테이블 → parse_warnings 반환 ────────────────────────────────

def test_factsheet_structured_empty_section_warning(tmp_path, monkeypatch):
    """밸류에이션 섹션은 있으나 파싱 가능한 행이 없으면 parse_warnings 포함 확인."""
    sd, _, factsheets, _, _ = _patch_paths(tmp_path, monkeypatch)

    fs_content = (
        "---\n"
        "종목명: 테스트종목\n"
        '종목코드: "000001"\n'
        "---\n\n"
        "## 밸류에이션\n"
        "밸류에이션 데이터 준비 중입니다.\n"
    )
    _write(factsheets / "테스트종목.md", fs_content)

    result = sd.build_stock_detail("000001")

    structured = result["factsheet"].get("structured", {})
    assert structured.get("valuation") is None or structured.get("valuation") == {}
    warnings = structured.get("parse_warnings", [])
    assert any("밸류에이션" in w or "파싱 실패" in w or "직접 확인" in w for w in warnings), (
        f"예상 경고 문구 없음: {warnings}"
    )


# ── Test 21: API 응답에 factsheet.structured.valuation 포함 ─────────────────

def test_factsheet_structured_in_api_response(tmp_path, monkeypatch):
    """FastAPI /stocks/{code}/detail 응답에 factsheet.structured가 포함되는지 확인."""
    import backend.stock_detail as sd_mod
    import backend.main as main

    radar = tmp_path / "radar"
    factsheets = tmp_path / "factsheets"
    notes = tmp_path / "notes"
    data = tmp_path / "data"
    radar.mkdir(); factsheets.mkdir(); notes.mkdir(); data.mkdir()

    monkeypatch.setattr(sd_mod, "RADAR_PATH", radar)
    monkeypatch.setattr(sd_mod, "FACTSHEETS_PATH", factsheets)
    monkeypatch.setattr(sd_mod, "PORTFOLIO_NOTES_PATH", notes)
    monkeypatch.setattr(sd_mod, "CANDIDATE_REGISTRY_CSV", data / "candidate_registry.csv")
    monkeypatch.setattr(sd_mod, "NEWS_SOURCE_ITEMS_JSON_PATH", data / "news_source_items.json")
    monkeypatch.setattr(sd_mod, "NEWS_IMPACTS_JSON_PATH", data / "news_impacts.json")
    monkeypatch.setattr(sd_mod, "ACTION_QUEUE_JSON_PATH", data / "action_queue.json")
    monkeypatch.setattr(sd_mod, "ACTION_QUEUE_STATE_PATH", data / "action_queue_state.json")
    monkeypatch.setattr(sd_mod, "PORTFOLIO_REPORT_JSON_PATH", data / "portfolio_manager_report.json")
    monkeypatch.setattr(sd_mod, "PORTFOLIO_POSITIONS_PATH", data / "portfolio_positions.csv")

    fs_content = (
        "---\n"
        "종목명: SK하이닉스\n"
        '종목코드: "000660"\n'
        "---\n\n"
        "## 밸류에이션\n"
        "| PER | 15.2배 |\n"
        "| PBR | 2.1배 |\n"
        "| 시가총액 | 110조 |\n"
    )
    _write(factsheets / "SK하이닉스.md", fs_content)

    from fastapi.testclient import TestClient
    client = TestClient(main.app)
    response = client.get("/stocks/000660/detail")

    assert response.status_code == 200
    body = response.json()
    assert body["factsheet"]["exists"] is True
    structured = body["factsheet"].get("structured")
    assert structured is not None, "structured 필드 없음"
    val = structured.get("valuation") or {}
    assert val.get("PER") == "15.2배"
    assert val.get("PBR") == "2.1배"
    assert val.get("시가총액") == "110조"


# ── Test 22: 가로형 5-column valuation header/value table 파싱 ──────────────────
# | PER | PBR | EV/EBITDA | 배당수익률 | 시가총액 |
# |---|---|---|---|---|
# | 3.2 | 0.4 | 2.1 | 5.1% | 8,000억 |
def test_horizontal_valuation_table_parsed():
    """5-column horizontal header/value table → PER=3.2, PBR=0.4, etc."""
    from backend.stock_detail import _parse_md_table_kv

    text = (
        "| PER | PBR | EV/EBITDA | 배당수익률 | 시가총액 |\n"
        "|---|---|---|---|---|\n"
        "| 3.2 | 0.4 | 2.1 | 5.1% | 8,000억 |\n"
    )
    result = _parse_md_table_kv(text)

    assert result.get("PER") == "3.2", f"PER 값 틀림: {result}"
    assert result.get("PBR") == "0.4", f"PBR 값 틀림: {result}"
    assert result.get("EV/EBITDA") == "2.1", f"EV/EBITDA 값 틀림: {result}"
    assert result.get("배당수익률") == "5.1%", f"배당수익률 값 틀림: {result}"
    assert result.get("시가총액") == "8,000억", f"시가총액 값 틀림: {result}"


# ── Test 23: 2-column 가로형 재무 table 파싱 ────────────────────────────────────
# | ROE | 영업이익률 |
# |---|---|
# | 3.58% | 5.47% |
def test_horizontal_financial_2col_table_parsed():
    """2-column horizontal financial table → ROE=3.58%, 영업이익률=5.47%."""
    from backend.stock_detail import _parse_md_table_kv

    text = (
        "| ROE | 영업이익률 |\n"
        "|---|---|\n"
        "| 3.58% | 5.47% |\n"
    )
    result = _parse_md_table_kv(text)

    assert result.get("ROE") == "3.58%", f"ROE 값 틀림: {result}"
    assert result.get("영업이익률") == "5.47%", f"영업이익률 값 틀림: {result}"


# ── Test 24: [항목|값] 헤더 포함 세로형 key/value table 정상 파싱 ────────────────
# | 항목 | 값 |
# |---|---|
# | PER | 3.2 |
# | PBR | 0.4 |
def test_vertical_label_header_table_parsed():
    """vertical_label_header format ([항목|값] first row) → PER=3.2, PBR=0.4."""
    from backend.stock_detail import _parse_md_table_kv

    text = (
        "| 항목 | 값 |\n"
        "|---|---|\n"
        "| PER | 3.2 |\n"
        "| PBR | 0.4 |\n"
    )
    result = _parse_md_table_kv(text)

    assert result.get("PER") == "3.2", f"PER 값 틀림: {result}"
    assert result.get("PBR") == "0.4", f"PBR 값 틀림: {result}"
    # The label header row itself must NOT become a key
    assert "항목" not in result, "헤더 행이 key로 잘못 파싱됨"


# ── Test 25: 2-column 가로형 헤더 테이블이 세로형 key/value로 오파싱되지 않음 ───
# | ROE | 영업이익률 | 이 세로형으로 파싱되면 ROE→영업이익률이 되어 버그
def test_2col_metric_header_not_misread_as_kv():
    """| ROE | 영업이익률 | is a horizontal header row, not key→value.

    If misread as vertical, result["ROE"] == "영업이익률" — that is the bug.
    The correct parse produces result["ROE"] == "3.58%".
    """
    from backend.stock_detail import _parse_md_table_kv

    text = (
        "| ROE | 영업이익률 |\n"
        "|---|---|\n"
        "| 3.58% | 5.47% |\n"
    )
    result = _parse_md_table_kv(text)

"    assert result.get("ROE") != "영업이익률", (
        "버그 재발: ROE의 값이 '영업이익률'로 오파싱됨 — 가로형 헤더를 세로형으로 잘못 인식"
    )
    assert result.get("ROE") == "3.58%", f"ROE 값이 기대값(3.58%)과 다름: {result}"


def test_chat_markdown_debate_note_parsed_to_v2(tmp_path, monkeypatch):
    """Verify that a chat-based pure markdown debate note is dynamically parsed to debate_v2 rounds/synthesis with no warning."""
    sd, _, _, notes, _ = _patch_paths(tmp_path, monkeypatch)

    debate_md = (
        "---
"
        "title: \"키스트론 (475430) Debate 검토 메모\"
"
        "stock_name: \"키스트론\"
"
        "stock_code: \"475430\"
"
        "source_report: \"키스트론_2026-05-27.md\"
"
        "document_type: \"debate_review\"
"
        "created_at: \"2026-05-27\"
"
        "recommendation: \"none\"
"
        "auto_trade: false
"
        "---

"
        "# 키스트론 (475430) Debate 검토 메모

"
        "## 1. Debate Summary
"
        "- 1. AI 인프라 수혜의 '실체' 논쟁
"
        "- 2. 밸류에이션의 양면성

"
        "## 2. Bull Case
"
        "키스트론은 AI 인프라 수혜의 구조적 수혜주다.

"
        "## 3. Bear Case
"
        "키스트론의 밸류에이션은 단기 과열 분위다.

"
        "## 4. Skeptical Contrarian / Variant View
"
        "삼성전기 1.5조는 키스트론 직접 수혜가 아니다.

"
        "## 7. 확인 필요 질문
"
        "- 리드와이어 매출의 실제 규모와 마진은?
"
        "- 신공장 가동 시점과 캐파는?
"
    )
    _write(notes / "키스트론_475430_debate_2026-05-27.md", debate_md)

    result = sd.build_stock_detail("475430")

    # Verify no warning is appended
    assert not any("파싱 실패" in w for w in result.get("warnings", []
<truncated 1131 bytes>


def test_chat_markdown_debate_note_parsed_to_v2(tmp_path, monkeypatch):
    """Verify that a chat-based pure markdown debate note is dynamically parsed to debate_v2 rounds/synthesis with no warning."""
    sd, _, _, notes, _ = _patch_paths(tmp_path, monkeypatch)

    debate_md = (
        "---\n"
        "title: \"키스트론 (475430) Debate 검토 메모\"\n"
        "stock_name: \"키스트론\"\n"
        "stock_code: \"475430\"\n"
        "source_report: \"키스트론_2026-05-27.md\"\n"
        "document_type: \"debate_review\"\n"
        "created_at: \"2026-05-27\"\n"
        "recommendation: \"none\"\n"
        "auto_trade: false\n"
        "---\n\n"
        "# 키스트론 (475430) Debate 검토 메모\n\n"
        "## 1. Debate Summary\n"
        "- 1. AI 인프라 수혜의 '실체' 논쟁\n"
        "- 2. 밸류에이션의 양면성\n\n"
        "## 2. Bull Case\n"
        "키스트론은 AI 인프라 수혜의 구조적 수혜주다.\n\n"
        "## 3. Bear Case\n"
        "키스트론의 밸류에이션은 단기 과열 분위다.\n\n"
        "## 4. Skeptical Contrarian / Variant View\n"
        "삼성전기 1.5조는 키스트론 직접 수혜가 아니다.\n\n"
        "## 7. 확인 필요 질문\n"
        "- 리드와이어 매출의 실제 규모와 마진은?\n"
        "- 신공장 가동 시점과 캐파는?\n"
    )
    _write(notes / "키스트론_475430_debate_2026-05-27.md", debate_md)

    result = sd.build_stock_detail("475430")

    # Verify no warning is appended
    assert not any("파싱 실패" in w for w in result.get("warnings", []))

    # Verify debate properties
    deb = result["debate"]
    assert deb["exists"] is True
    assert deb["version"] == "debate_v2"
    
    # Verify rounds
    rounds = deb["rounds"]
    assert len(rounds) == 1
    assert rounds[0]["round"] == 1
    assert rounds[0]["type"] == "opening_arguments"
    
    msgs = rounds[0]["messages"]
    assert len(msgs) == 3
    
    bull_msg = next(m for m in msgs if m["perspective"] == "bull")
    assert "구조적 수혜주다" in bull_msg["content"]
    
    bear_msg = next(m for m in msgs if m["perspective"] == "bear")
    assert "단기 과열 분위다" in bear_msg["content"]
    
    skeptical_msg = next(m for m in msgs if m["perspective"] == "skeptical")
    assert "직접 수혜가 아니다" in skeptical_msg["content"]

    # Verify synthesis lists
    synth = deb["synthesis"]
    assert len(synth["key_debates"]) == 2
    assert "AI 인프라 수혜" in synth["key_debates"][0]
    assert len(synth["must_check_data"]) == 2
    assert "실제 규모" in synth["must_check_data"][0]
