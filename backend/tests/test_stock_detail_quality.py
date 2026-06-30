"""Factsheet quality gate tests.

The quality gate is read-only metadata for workflow review. It must not call
external APIs, mutate factsheets, or create Action Queue items.
"""
from __future__ import annotations

import json

from backend.report_quality import build_factsheet_quality


def _write(path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _patch_stock_detail_paths(tmp_path, monkeypatch):
    import backend.stock_detail as sd

    radar = tmp_path / "radar"
    factsheets = tmp_path / "factsheets"
    notes = tmp_path / "notes"
    data = tmp_path / "data"
    radar.mkdir()
    factsheets.mkdir()
    notes.mkdir()
    data.mkdir()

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
    return sd, factsheets, data


def _complete_markdown() -> str:
    return """---
name: TestCo
code: "000660"
---

# TestCo 분석 자료

## 사업 개요
반도체 부품 사업을 영위합니다.

## 재무 요약
| 항목 | 값 | 단위 |
|---|---:|---|
| 매출 | 1000 | 억원 |
출처: DART 재무 공시

## 밸류에이션
PER/PBR은 출처와 단위를 확인해 참고합니다.

## 리스크
원재료 가격과 수요 변동을 확인합니다.

## 최근 공시
DART 공시 링크: https://dart.fss.or.kr/example

## 최근 뉴스
뉴스 원문 링크: https://news.example.com/item

## 데이터 품질 점검
source status와 결측 항목을 확인합니다.

## 확인 필요 항목
원문 확인 및 데이터 보강 항목을 정리합니다.
"""


def test_missing_factsheet_returns_missing_quality():
    quality = build_factsheet_quality(None)

    assert quality["status"] == "missing"
    assert quality["display_status"] == "자료 없음"
    assert quality["checks"]["source_coverage"] == "missing"
    assert "분석 자료 생성 필요" in quality["suggested_next_actions"]


def test_complete_factsheet_is_ok_or_warning(tmp_path):
    path = _write(tmp_path / "factsheet.md", _complete_markdown())

    quality = build_factsheet_quality(path, freshness={"factsheet_status": "fresh"})

    assert quality["status"] in {"ok", "warning"}
    assert quality["checks"]["source_coverage"] == "ok"
    assert quality["checks"]["section_completeness"] == "ok"
    assert quality["checks"]["recency"] == "ok"


def test_missing_sections_are_reported(tmp_path):
    path = _write(
        tmp_path / "thin.md",
        """---
name: TestCo
code: "000660"
---

# TestCo
## 사업 개요
사업 설명만 있습니다.
""",
    )

    quality = build_factsheet_quality(path, freshness={"factsheet_status": "fresh"})

    assert quality["checks"]["section_completeness"] in {"warning", "missing"}
    assert "리스크" in quality["missing_sections"]
    assert "최근 공시" in quality["missing_sections"]
    assert "최근 뉴스" in quality["missing_sections"]
    assert "데이터 품질 점검" in quality["missing_sections"]


def test_stale_freshness_marks_recency_stale(tmp_path):
    path = _write(tmp_path / "factsheet.md", _complete_markdown())

    quality = build_factsheet_quality(path, freshness={"factsheet_status": "stale"})

    assert quality["checks"]["recency"] == "stale"
    assert quality["status"] == "warning"
    assert any("재검토" in action for action in quality["suggested_next_actions"])


def test_strong_judgment_terms_raise_hallucination_warning(tmp_path):
    markdown = _complete_markdown() + "\n이 종목은 매수 추천이며 목표가 달성이 확실합니다.\n"
    path = _write(tmp_path / "strong.md", markdown)

    quality = build_factsheet_quality(path, freshness={"factsheet_status": "fresh"})

    assert quality["checks"]["hallucination_risk"] in {"medium", "high"}
    assert any("강한 판단 표현" in warning for warning in quality["warnings"])


def test_numeric_without_source_warns(tmp_path):
    markdown = """---
name: TestCo
code: "000660"
---

# TestCo
PER 10 PBR 1.2 ROE 15 매출 1000 영업이익 120 부채비율 80 순이익 90 2024 2025 2026
"""
    path = _write(tmp_path / "numbers.md", markdown)

    quality = build_factsheet_quality(path, freshness={"factsheet_status": "fresh"})

    assert quality["checks"]["numeric_traceability"] == "warning"
    assert any("수치 출처" in warning for warning in quality["warnings"])


def test_broken_encoding_marks_readability_warning_or_poor(tmp_path):
    markdown = "---\nname: TestCo\ncode: \"000660\"\n---\n\n# TestCo\n" + ("�" * 20) + "\n"
    path = _write(tmp_path / "broken.md", markdown)

    quality = build_factsheet_quality(path, freshness={"factsheet_status": "fresh"})

    assert quality["checks"]["readability"] in {"warning", "poor"}
    assert any("인코딩" in warning or "라벨" in warning for warning in quality["warnings"])


def test_malformed_markdown_does_not_crash(tmp_path):
    path = _write(tmp_path / "malformed.md", "---\nname: TestCo\n# missing frontmatter end\n123")

    quality = build_factsheet_quality(path, freshness={"factsheet_status": "unknown"})

    assert quality["status"] in {"warning", "poor", "unknown"}
    assert "checks" in quality


def test_stock_detail_always_includes_factsheet_report_quality(tmp_path, monkeypatch):
    sd, factsheets, data = _patch_stock_detail_paths(tmp_path, monkeypatch)
    _write(data / "news_source_items.json", json.dumps({"items": []}, ensure_ascii=False))

    missing_result = sd.build_stock_detail("000660")
    assert missing_result["factsheet"]["report_quality"]["status"] == "missing"

    _write(factsheets / "TestCo.md", _complete_markdown())
    result = sd.build_stock_detail("000660")

    assert result["factsheet"]["exists"] is True
    assert "report_quality" in result["factsheet"]
    assert result["factsheet"]["report_quality"]["status"] in {"ok", "warning", "poor"}


def test_quality_gate_does_not_create_action_queue_policy():
    quality = build_factsheet_quality(None)

    assert "action_queue_items" not in quality
    assert "quality_check" not in quality
