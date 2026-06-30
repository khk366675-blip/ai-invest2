"""
test_ai_enrichment.py
---------------------
COST-2 AI Enrichment API 테스트.
"""
import json
import os
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient

# backend/main.py를 import하기 전에 환경변수 설정
os.environ["BACKEND_API_TOKEN"] = ""  # auth 비활성화
os.environ["OBSIDIAN_PATH"] = str(Path(__file__).parent / "test_obsidian")

from backend.main import app

client = TestClient(app)


@pytest.fixture
def test_obsidian_dir(tmp_path):
    """테스트용 Obsidian 디렉토리 생성."""
    obsidian_dir = tmp_path / "test_obsidian"
    obsidian_dir.mkdir()
    
    # 테스트용 Factsheet 파일 생성
    factsheet_path = obsidian_dir / "테스트종목.md"
    factsheet_content = """---
종목코드: "000001"
종목명: "테스트종목"
factsheet_type: basic
generated_at: 2026-05-10T10:00:00
data_source_hash: abc123def456
ai_enrichment:
  used: false
  model: null
  generated_at: null
  source_hash: null
  estimated_cost: null
---

# 테스트종목 (000001)

## 밸류에이션

| 항목 | 값 |
|---|---:|
| PER | 10.5 |
| PBR | 1.2 |

## 재무 요약

| 항목 | 값 |
|---|---:|
| 매출액 | 1,000억원 |
| 영업이익 | 100억원 |
"""
    factsheet_path.write_text(factsheet_content, encoding="utf-8")
    
    return obsidian_dir


def test_status_endpoint_returns_correct_cache_status(test_obsidian_dir, monkeypatch):
    """Status endpoint가 올바른 cache_status를 반환하는지 테스트."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")
    
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            response = client.get("/factsheets/000001/ai-enrichment/status")
    
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["code"] == "000001"
    assert data["factsheet_exists"] is True
    assert data["factsheet_type"] == "basic"
    assert data["has_enrichment"] is False
    assert data["cache_status"] == "not_enriched"
    assert "estimated_cost" in data
    # Full paid pipeline 비용 추정 확인 (기존 ~$0.004보다 높아야 함)
    assert data["estimated_cost"] > 0.01  # 최소 $0.01 이상
    assert data["estimated_input_tokens"] >= 50000  # 공시/뉴스 본문 포함
    assert data["estimated_output_tokens"] >= 8000  # 각종 분석 섹션 포함
    # enrichment_targets에 full enriched 섹션들이 포함되어 있는지 확인
    assert "AI 공시/뉴스 분석" in data["enrichment_targets"]
    assert "재무 시계열" in data["enrichment_targets"]
    assert "밸류에이션 밴드" in data["enrichment_targets"]
    assert "사업부문 매출 구성" in data["enrichment_targets"]
    assert "지배구조 정보" in data["enrichment_targets"]
    assert "데이터 품질 점검" in data["enrichment_targets"]


def test_post_without_confirm_is_rejected(test_obsidian_dir, monkeypatch):
    """confirm=true 없이 POST 요청 시 거부되는지 테스트."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        response = client.post(
            "/factsheets/000001/ai-enrichment",
            json={"confirm": False, "force": False}
        )
    
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is False
    assert "confirm=true 필수" in data["error"]


def test_post_with_disabled_enrichment_is_rejected(test_obsidian_dir, monkeypatch):
    """FACTSHEET_AI_ENRICHMENT_ENABLED=false일 때 POST 요청 거부 테스트."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "false")
    
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", False):
            response = client.post(
                "/factsheets/000001/ai-enrichment",
                json={"confirm": True, "force": False}
            )
    
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is False
    assert "FACTSHEET_AI_ENRICHMENT_ENABLED=false" in data["error"]


def test_source_unchanged_without_force_is_rejected(test_obsidian_dir, monkeypatch):
    """source_hash 동일 + force=false일 때 재실행 거부 테스트."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")
    
    # Factsheet에 이전 보강 기록 추가
    factsheet_path = test_obsidian_dir / "테스트종목.md"
    enriched_content = """---
종목코드: "000001"
종목명: "테스트종목"
factsheet_type: enriched
generated_at: 2026-05-10T10:00:00
data_source_hash: abc123def456
ai_enrichment:
  used: true
  model: claude-haiku-4-5-20251001
  generated_at: 2026-05-10T09:00:00
  source_hash: abc123def456
  estimated_cost: 0.0012
---

# 테스트종목 (000001)
"""
    factsheet_path.write_text(enriched_content, encoding="utf-8")
    
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            with patch("config.ANTHROPIC_API_KEY", "test-key"):
                response = client.post(
                    "/factsheets/000001/ai-enrichment",
                    json={"confirm": True, "force": False}
                )
    
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is False
    assert "원자료 변경 없음" in data["error"]
    assert data["cache_status"] == "source_unchanged"


def test_successful_enrichment_uses_paid_pipeline(test_obsidian_dir, monkeypatch, tmp_path):
    """성공적인 AI 보강 시 기존 유료 pipeline을 사용하는지 테스트."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    
    # Mock build_one() to return full result dict
    mock_result = {
        "info": {"name": "테스트종목", "code": "000001", "sector": "테스트업종"},
        "valuation": {"PER": 10.5, "PBR": 1.2, "market_cap": 1000000000000},
        "financials": {"ttm_roe": 0.15},
        "market_data": {"현재가": 50000},
        "price": None,
        "disclosures": [{"rcept_dt": "2026-05-01", "report_nm": "사업보고서", "rcept_no": "12345"}],
        "news": [{"title": "테스트 뉴스", "link": "http://test.com", "date": "2026-05-01"}],
        "ai_summary": [
            {"summary": "AI 요약 1", "sentiment": "positive", "risk_tags": ["리스크1"]},
            {"summary": "AI 요약 2", "sentiment": "neutral", "risk_tags": []},
        ],
    }
    
    # Mock save_stock_note() to create enriched factsheet
    def mock_save_stock_note(data):
        factsheet_path = test_obsidian_dir / "테스트종목.md"
        enriched_content = """---
종목코드: "000001"
종목명: "테스트종목"
factsheet_type: enriched
---

# 테스트종목 (000001)

## AI 공시/뉴스 분석
- AI 요약 1
- AI 요약 2

## 재무 시계열 (분기, 최근 8개)
| 분기 | 매출(억) | 영업이익(억) |
|---|---|---|
| 2025.4Q | 1,000 | 100 |

## 밸류에이션 밴드 (KRX 5년)
| 지표 | 현재 | 5년 평균 |
|---|---|---|
| PER | 10.5 | 12.0 |

## 사업부문 매출 구성 (FY2025)
| 사업부문 | 매출 비중 |
|---|---|
| 주력사업 | 80.0% |

## 지배구조 정보
최대주주: 테스트홀딩스 (35.0%)

## 데이터 품질 점검
전체 품질 점수: 85/100
"""
        factsheet_path.write_text(enriched_content, encoding="utf-8")
        return factsheet_path
    
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            with patch("config.ANTHROPIC_API_KEY", "test-key"):
                with patch("stock_db.main.build_one", return_value=mock_result):
                    with patch("obsidian.writer.save_stock_note", side_effect=mock_save_stock_note):
                        with patch("stock_db.source_hash.generate_source_hash", return_value="new_hash_123"):
                            response = client.post(
                                "/factsheets/000001/ai-enrichment",
                                json={"confirm": True, "force": False}
                            )
    
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["factsheet_type"] == "enriched"
    assert "AI 공시/뉴스 분석" in data["sections_added"]
    assert "재무 시계열" in data["sections_added"]
    assert "밸류에이션 밴드" in data["sections_added"]
    assert "사업부문 매출 구성" in data["sections_added"]
    assert "지배구조 정보" in data["sections_added"]
    assert "데이터 품질 점검" in data["sections_added"]
    
    # Factsheet 파일이 full enriched 형식인지 확인
    factsheet_path = test_obsidian_dir / "테스트종목.md"
    updated_content = factsheet_path.read_text(encoding="utf-8")
    assert "factsheet_type: enriched" in updated_content
    assert "AI 공시/뉴스 분석" in updated_content
    assert "재무 시계열" in updated_content
    assert "밸류에이션 밴드" in updated_content
    assert "사업부문 매출 구성" in updated_content
    assert "지배구조 정보" in updated_content
    assert "데이터 품질 점검" in updated_content
    # Lightweight append 형식이 아님을 확인
    assert "AI 보강 메모" not in updated_content
    assert "AI 투자 포인트 후보" not in updated_content


def test_status_endpoint_with_missing_factsheet(test_obsidian_dir, monkeypatch):
    """Factsheet 파일이 없을 때 status endpoint 응답 테스트."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        response = client.get("/factsheets/999999/ai-enrichment/status")
    
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is False
    assert data["factsheet_exists"] is False
    assert data["can_run"] is False
    assert data["cache_status"] == "factsheet_missing"


def test_post_with_missing_factsheet(test_obsidian_dir, monkeypatch):
    """Factsheet 파일이 없을 때 POST 요청 거부 테스트."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")
    
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            response = client.post(
                "/factsheets/999999/ai-enrichment",
                json={"confirm": True, "force": False}
            )
    
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is False
    assert "Factsheet 파일을 찾을 수 없습니다" in data["error"]


def test_force_enrichment_with_source_unchanged(test_obsidian_dir, monkeypatch, tmp_path):
    """force=true일 때 source_unchanged 상태에서도 실행되는지 테스트."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    
    # Factsheet에 이전 보강 기록 추가
    factsheet_path = test_obsidian_dir / "테스트종목.md"
    enriched_content = """---
종목코드: "000001"
종목명: "테스트종목"
factsheet_type: enriched
generated_at: 2026-05-10T10:00:00
data_source_hash: abc123def456
ai_enrichment:
  used: true
  model: claude-haiku-4-5-20251001
  generated_at: 2026-05-10T09:00:00
  source_hash: abc123def456
  estimated_cost: 0.0012
---

# 테스트종목 (000001)
"""
    factsheet_path.write_text(enriched_content, encoding="utf-8")
    
    # Mock build_one() to return full result dict
    mock_result = {
        "info": {"name": "테스트종목", "code": "000001", "sector": "테스트업종"},
        "valuation": {"PER": 10.5, "PBR": 1.2},
        "financials": {},
        "market_data": {},
        "price": None,
        "disclosures": [],
        "news": [],
        "ai_summary": [{"summary": "강제 재보강 테스트", "sentiment": "positive", "risk_tags": []}],
    }
    
    # Mock save_stock_note()
    def mock_save_stock_note(data):
        enriched_content = """---
종목코드: "000001"
종목명: "테스트종목"
factsheet_type: enriched
---

# 테스트종목 (000001)

## AI 공시/뉴스 분석
- 강제 재보강 테스트
"""
        factsheet_path.write_text(enriched_content, encoding="utf-8")
        return factsheet_path
    
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            with patch("config.ANTHROPIC_API_KEY", "test-key"):
                with patch("stock_db.main.build_one", return_value=mock_result):
                    with patch("obsidian.writer.save_stock_note", side_effect=mock_save_stock_note):
                        with patch("stock_db.source_hash.generate_source_hash", return_value="new_hash_456"):
                            response = client.post(
                                "/factsheets/000001/ai-enrichment",
                                json={"confirm": True, "force": True}
                            )
    
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["factsheet_type"] == "enriched"
    
    # Factsheet 파일이 업데이트되었는지 확인
    updated_content = factsheet_path.read_text(encoding="utf-8")
    assert "강제 재보강 테스트" in updated_content


def test_status_endpoint_detects_flat_enriched_metadata(test_obsidian_dir, monkeypatch):
    """Flat COST-2 metadata should be treated as AI enrichment complete."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")

    factsheet_path = test_obsidian_dir / "테스트종목.md"
    factsheet_path.write_text("""---
종목코드: "000001"
종목명: "테스트종목"
factsheet_type: enriched
generated_at: 2026-05-10T10:00:00
data_source_hash: abc123def456
ai_enrichment_used: true
ai_enrichment_model: claude-haiku-4-5-20251001
ai_enrichment_generated_at: 2026-05-10T09:00:00
ai_enrichment_source_hash: abc123def456
ai_enrichment_estimated_cost: null
---

# 테스트종목 (000001)
""", encoding="utf-8")

    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            response = client.get("/factsheets/000001/ai-enrichment/status")

    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["factsheet_type"] == "enriched"
    assert data["has_enrichment"] is True
    assert data["is_enriched"] is True
    assert data["ai_enrichment_used"] is True
    assert data["cache_status"] == "source_unchanged"
    assert data["needs_rerun"] is False
    assert data["status_label"] == "AI 보강 완료"
    assert data["generated_at"] == "2026-05-10T09:00:00"
    assert data["model"] == "claude-haiku-4-5-20251001"


def test_status_endpoint_detects_generated_at_as_enriched(test_obsidian_dir, monkeypatch):
    """generated_at alone is enough to avoid showing a completed file as not enriched."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")

    factsheet_path = test_obsidian_dir / "테스트종목.md"
    factsheet_path.write_text("""---
종목코드: "000001"
종목명: "테스트종목"
factsheet_type: basic
data_source_hash: abc123def456
ai_enrichment_generated_at: 2026-05-10T09:00:00
---

# 테스트종목 (000001)
""", encoding="utf-8")

    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            response = client.get("/factsheets/000001/ai-enrichment/status")

    assert response.status_code == 200
    data = response.json()
    assert data["is_enriched"] is True
    assert data["cache_status"] == "enriched_unknown_source"
    assert data["status_label"] == "AI 보강 완료"


def test_status_endpoint_metadata_parse_fallback_is_graceful(test_obsidian_dir, monkeypatch):
    """Malformed frontmatter should not crash the free status check."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")

    factsheet_path = test_obsidian_dir / "테스트종목.md"
    factsheet_path.write_text("""---
종목코드: "000001"
종목명: "테스트종목"
broken: [unterminated
---

# 테스트종목 (000001)
""", encoding="utf-8")

    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            response = client.get("/factsheets/000001/ai-enrichment/status")

    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["is_enriched"] is False
    assert data["cache_status"] == "not_enriched"
