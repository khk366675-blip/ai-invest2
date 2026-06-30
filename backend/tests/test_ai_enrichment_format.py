"""
test_ai_enrichment_format.py
-----------------------------
COST-2C: Enriched Factsheet 출력 형식 표준화 테스트.
"""
import os
from pathlib import Path
from unittest.mock import patch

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
    
    # 테스트용 Basic Factsheet 파일 생성
    factsheet_path = obsidian_dir / "테스트종목.md"
    factsheet_content = """---
종목코드: "000001"
종목명: "테스트종목"
factsheet_type: basic
generated_at: 2026-05-10T10:00:00
data_source_hash: abc123def456
---

# 테스트종목 기초자료
"""
    factsheet_path.write_text(factsheet_content, encoding="utf-8")
    
    return obsidian_dir


def test_enriched_factsheet_starts_with_frontmatter(test_obsidian_dir, monkeypatch, tmp_path):
    """COST-2C: Enriched factsheet가 ---\\n으로 시작하는지 검증."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    
    mock_result = {
        "info": {"name": "테스트종목", "code": "000001", "sector": "테스트업종"},
        "valuation": {"PER": 10.5, "PBR": 1.2},
        "financials": {},
        "market_data": {},
        "price": None,
        "disclosures": [],
        "news": [],
        "ai_summary": [],
    }
    
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            with patch("config.ANTHROPIC_API_KEY", "test-key"):
                with patch("config.OBSIDIAN_STOCKDB_DIR", test_obsidian_dir):
                    with patch("stock_db.main.build_one", return_value=mock_result):
                        with patch("stock_db.source_hash.generate_source_hash", return_value="new_hash_123"):
                            response = client.post(
                                "/factsheets/000001/ai-enrichment",
                                json={"confirm": True, "force": False}
                            )
    
    assert response.status_code == 200
    
    factsheet_path = test_obsidian_dir / "테스트종목.md"
    content = factsheet_path.read_text(encoding="utf-8")
    
    # 파일이 ---\n으로 시작하는지
    assert content.startswith("---\n"), "Factsheet must start with ---\\n"


def test_enriched_factsheet_frontmatter_closing(test_obsidian_dir, monkeypatch, tmp_path):
    """COST-2C: Frontmatter 종료선이 독립된 줄인지 검증."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    
    mock_result = {
        "info": {"name": "테스트종목", "code": "000001", "sector": "테스트업종"},
        "valuation": {"PER": 10.5, "PBR": 1.2},
        "financials": {},
        "market_data": {},
        "price": None,
        "disclosures": [],
        "news": [],
        "ai_summary": [],
    }
    
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            with patch("config.ANTHROPIC_API_KEY", "test-key"):
                with patch("config.OBSIDIAN_STOCKDB_DIR", test_obsidian_dir):
                    with patch("stock_db.main.build_one", return_value=mock_result):
                        with patch("stock_db.source_hash.generate_source_hash", return_value="new_hash_123"):
                            response = client.post(
                                "/factsheets/000001/ai-enrichment",
                                json={"confirm": True, "force": False}
                            )
    
    assert response.status_code == 200
    
    factsheet_path = test_obsidian_dir / "테스트종목.md"
    content = factsheet_path.read_text(encoding="utf-8")
    
    lines = content.split("\n")
    frontmatter_end_idx = None
    for i, line in enumerate(lines[1:], 1):
        if line == "---":
            frontmatter_end_idx = i
            break
    
    assert frontmatter_end_idx is not None, "Frontmatter closing --- not found"
    assert lines[frontmatter_end_idx] == "---", "Frontmatter closing must be standalone ---"


def test_enriched_factsheet_no_invalid_strings(test_obsidian_dir, monkeypatch, tmp_path):
    """COST-2C: null---, true--- 같은 잘못된 문자열이 없는지 검증."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    
    mock_result = {
        "info": {"name": "테스트종목", "code": "000001", "sector": "테스트업종"},
        "valuation": {"PER": 10.5, "PBR": 1.2},
        "financials": {},
        "market_data": {},
        "price": None,
        "disclosures": [],
        "news": [],
        "ai_summary": [],
    }
    
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            with patch("config.ANTHROPIC_API_KEY", "test-key"):
                with patch("config.OBSIDIAN_STOCKDB_DIR", test_obsidian_dir):
                    with patch("stock_db.main.build_one", return_value=mock_result):
                        with patch("stock_db.source_hash.generate_source_hash", return_value="new_hash_123"):
                            response = client.post(
                                "/factsheets/000001/ai-enrichment",
                                json={"confirm": True, "force": False}
                            )
    
    assert response.status_code == 200
    
    factsheet_path = test_obsidian_dir / "테스트종목.md"
    content = factsheet_path.read_text(encoding="utf-8")
    
    # 잘못된 문자열이 없는지
    assert "null---" not in content, "Invalid frontmatter: null--- found"
    assert "true---" not in content, "Invalid frontmatter: true--- found"
    assert "false---" not in content, "Invalid frontmatter: false--- found"


def test_enriched_factsheet_metadata_not_in_body(test_obsidian_dir, monkeypatch, tmp_path):
    """COST-2C: Metadata key가 본문에 노출되지 않는지 검증."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    
    mock_result = {
        "info": {"name": "테스트종목", "code": "000001", "sector": "테스트업종"},
        "valuation": {"PER": 10.5, "PBR": 1.2},
        "financials": {},
        "market_data": {},
        "price": None,
        "disclosures": [],
        "news": [],
        "ai_summary": [],
    }
    
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            with patch("config.ANTHROPIC_API_KEY", "test-key"):
                with patch("config.OBSIDIAN_STOCKDB_DIR", test_obsidian_dir):
                    with patch("stock_db.main.build_one", return_value=mock_result):
                        with patch("stock_db.source_hash.generate_source_hash", return_value="new_hash_123"):
                            response = client.post(
                                "/factsheets/000001/ai-enrichment",
                                json={"confirm": True, "force": False}
                            )
    
    assert response.status_code == 200
    
    factsheet_path = test_obsidian_dir / "테스트종목.md"
    content = factsheet_path.read_text(encoding="utf-8")
    
    lines = content.split("\n")
    frontmatter_end_idx = None
    for i, line in enumerate(lines[1:], 1):
        if line == "---":
            frontmatter_end_idx = i
            break
    
    body = "\n".join(lines[frontmatter_end_idx + 1:])
    
    # Metadata key가 본문에 노출되지 않는지
    assert "ai_enrichment_used:" not in body, "Metadata key ai_enrichment_used exposed in body"
    assert "ai_enrichment_model:" not in body, "Metadata key ai_enrichment_model exposed in body"
    assert "ai_enrichment_generated_at:" not in body, "Metadata key ai_enrichment_generated_at exposed in body"


def test_enriched_factsheet_body_starts_with_heading(test_obsidian_dir, monkeypatch, tmp_path):
    """COST-2C: 본문이 frontmatter 종료 후 정상 Markdown heading으로 시작하는지 검증."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    
    mock_result = {
        "info": {"name": "테스트종목", "code": "000001", "sector": "테스트업종"},
        "valuation": {"PER": 10.5, "PBR": 1.2},
        "financials": {},
        "market_data": {},
        "price": None,
        "disclosures": [],
        "news": [],
        "ai_summary": [],
    }
    
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            with patch("config.ANTHROPIC_API_KEY", "test-key"):
                with patch("config.OBSIDIAN_STOCKDB_DIR", test_obsidian_dir):
                    with patch("stock_db.main.build_one", return_value=mock_result):
                        with patch("stock_db.source_hash.generate_source_hash", return_value="new_hash_123"):
                            response = client.post(
                                "/factsheets/000001/ai-enrichment",
                                json={"confirm": True, "force": False}
                            )
    
    assert response.status_code == 200
    
    factsheet_path = test_obsidian_dir / "테스트종목.md"
    content = factsheet_path.read_text(encoding="utf-8")
    
    lines = content.split("\n")
    frontmatter_end_idx = None
    for i, line in enumerate(lines[1:], 1):
        if line == "---":
            frontmatter_end_idx = i
            break
    
    body_lines = [l for l in lines[frontmatter_end_idx + 1:] if l.strip()]
    
    # 본문이 ## heading으로 시작하는지
    assert len(body_lines) > 0, "Body is empty"
    assert body_lines[0].startswith("##"), f"Body must start with ## heading, got: {body_lines[0]}"


def test_enriched_factsheet_section_order(test_obsidian_dir, monkeypatch, tmp_path):
    """COST-2C: Enriched factsheet 섹션 순서 검증."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    
    mock_result = {
        "info": {"name": "테스트종목", "code": "000001", "sector": "테스트업종"},
        "valuation": {"PER": 10.5, "PBR": 1.2},
        "financials": {},
        "market_data": {},
        "price": None,
        "disclosures": [{"rcept_dt": "2026-05-01", "report_nm": "사업보고서", "rcept_no": "12345"}],
        "news": [{"title": "테스트 뉴스", "link": "http://test.com", "date": "2026-05-01"}],
        "ai_summary": [{"summary": "AI 요약", "sentiment": "positive", "risk_tags": []}],
    }
    
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            with patch("config.ANTHROPIC_API_KEY", "test-key"):
                with patch("config.OBSIDIAN_STOCKDB_DIR", test_obsidian_dir):
                    with patch("stock_db.main.build_one", return_value=mock_result):
                        with patch("stock_db.source_hash.generate_source_hash", return_value="new_hash_123"):
                            response = client.post(
                                "/factsheets/000001/ai-enrichment",
                                json={"confirm": True, "force": False}
                            )
    
    assert response.status_code == 200
    
    factsheet_path = test_obsidian_dir / "테스트종목.md"
    content = factsheet_path.read_text(encoding="utf-8")
    
    # 표준 섹션 순서
    expected_sections = [
        "## 밸류에이션",
        "## 주가 현황",
        "## 재무 요약",
        "## AI 공시/뉴스 분석",
        "## 최근 공시",
        "## 최근 뉴스",
        "## 관련",
    ]
    
    section_positions = {}
    for section in expected_sections:
        pos = content.find(section)
        if pos >= 0:
            section_positions[section] = pos
    
    # 섹션이 순서대로 나타나는지 확인
    prev_pos = -1
    for section in expected_sections:
        if section in section_positions:
            curr_pos = section_positions[section]
            assert curr_pos > prev_pos, f"Section {section} out of order (pos={curr_pos}, prev={prev_pos})"
            prev_pos = curr_pos


def test_basic_factsheet_unchanged(test_obsidian_dir, monkeypatch, tmp_path):
    """COST-2C: Basic Factsheet 출력은 기존대로 유지되는지 검증."""
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    
    from stock_db.main import build_one
    from obsidian.writer_basic import save_basic_factsheet
    from stock_db.source_hash import generate_source_hash
    
    # Mock build_one
    mock_result = {
        "info": {"name": "테스트종목", "code": "000001", "sector": "테스트업종"},
        "valuation": {"PER": 10.5, "PBR": 1.2},
        "financials": {},
        "market_data": {},
        "price": None,
        "disclosures": [],
        "news": [],
    }
    
    source_hash = generate_source_hash(mock_result)
    
    with patch("config.OBSIDIAN_STOCKDB_DIR", test_obsidian_dir):
        factsheet_path = save_basic_factsheet(mock_result, source_hash)
    
    content = factsheet_path.read_text(encoding="utf-8")
    
    # Basic Factsheet 특징 검증
    assert "factsheet_type: basic" in content
    assert "# 테스트종목 기초자료" in content
    assert "기초자료 (Basic Factsheet)" in content
    assert "AI 분석이 포함되지 않았습니다" in content
    
    # AI 섹션이 없는지 확인
    assert "## AI 공시/뉴스 분석" not in content
    assert "**AI 요약**" not in content


def test_enriched_factsheet_failure_preserves_basic(test_obsidian_dir, monkeypatch, tmp_path):
    """COST-2C: Paid generation 실패 시 기존 Factsheet가 보존되는지 검증."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    
    # 원본 Basic Factsheet 내용 저장
    factsheet_path = test_obsidian_dir / "테스트종목.md"
    original_content = factsheet_path.read_text(encoding="utf-8")
    
    # build_one이 실패하도록 mock
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            with patch("config.ANTHROPIC_API_KEY", "test-key"):
                with patch("stock_db.main.build_one", side_effect=Exception("Test failure")):
                    response = client.post(
                        "/factsheets/000001/ai-enrichment",
                        json={"confirm": True, "force": False}
                    )
    
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is False
    assert "AI 보강 실패" in data["error"]
    
    # 원본 Factsheet가 보존되었는지 확인
    restored_content = factsheet_path.read_text(encoding="utf-8")
    assert restored_content == original_content, "Original factsheet not preserved after failure"


def test_enriched_factsheet_no_double_quotes(test_obsidian_dir, monkeypatch, tmp_path):
    """COST-2C: generated_at에 이중 따옴표가 없는지 검증."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    
    mock_result = {
        "info": {"name": "테스트종목", "code": "000001", "sector": "테스트업종"},
        "valuation": {"PER": 10.5, "PBR": 1.2},
        "financials": {},
        "market_data": {},
        "price": None,
        "disclosures": [],
        "news": [],
        "ai_summary": [],
    }
    
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            with patch("config.ANTHROPIC_API_KEY", "test-key"):
                with patch("config.OBSIDIAN_STOCKDB_DIR", test_obsidian_dir):
                    with patch("stock_db.main.build_one", return_value=mock_result):
                        with patch("stock_db.source_hash.generate_source_hash", return_value="new_hash_123"):
                            response = client.post(
                                "/factsheets/000001/ai-enrichment",
                                json={"confirm": True, "force": False}
                            )
    
    assert response.status_code == 200
    
    factsheet_path = test_obsidian_dir / "테스트종목.md"
    content = factsheet_path.read_text(encoding="utf-8")
    
    # 이중 따옴표 패턴이 없는지 확인
    assert '""2026' not in content, "Double quotes found in datetime: \"\"2026"
    assert '""20' not in content, "Double quotes found in datetime: \"\"20"
    assert '""' not in content, "Double quotes found in content"


def test_enriched_factsheet_yaml_parseable(test_obsidian_dir, monkeypatch, tmp_path):
    """COST-2C: Frontmatter YAML을 yaml.safe_load로 파싱할 수 있는지 검증."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    
    mock_result = {
        "info": {"name": "테스트종목", "code": "000001", "sector": "테스트업종"},
        "valuation": {"PER": 10.5, "PBR": 1.2},
        "financials": {},
        "market_data": {},
        "price": None,
        "disclosures": [],
        "news": [],
        "ai_summary": [],
    }
    
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            with patch("config.ANTHROPIC_API_KEY", "test-key"):
                with patch("config.OBSIDIAN_STOCKDB_DIR", test_obsidian_dir):
                    with patch("stock_db.main.build_one", return_value=mock_result):
                        with patch("stock_db.source_hash.generate_source_hash", return_value="new_hash_123"):
                            response = client.post(
                                "/factsheets/000001/ai-enrichment",
                                json={"confirm": True, "force": False}
                            )
    
    assert response.status_code == 200
    
    factsheet_path = test_obsidian_dir / "테스트종목.md"
    content = factsheet_path.read_text(encoding="utf-8")
    
    # Frontmatter 추출
    lines = content.split("\n")
    assert lines[0] == "---", "Frontmatter must start with ---"
    
    frontmatter_end_idx = None
    for i, line in enumerate(lines[1:], 1):
        if line == "---":
            frontmatter_end_idx = i
            break
    
    assert frontmatter_end_idx is not None, "Frontmatter closing --- not found"
    
    frontmatter_text = "\n".join(lines[1:frontmatter_end_idx])
    
    # YAML 파싱 시도
    import yaml
    try:
        parsed = yaml.safe_load(frontmatter_text)
        assert parsed is not None, "Parsed YAML is None"
        assert isinstance(parsed, dict), "Parsed YAML is not a dict"
    except yaml.YAMLError as e:
        pytest.fail(f"Frontmatter YAML parsing failed: {e}")


def test_enriched_factsheet_code_is_string(test_obsidian_dir, monkeypatch, tmp_path):
    """COST-2C: 종목코드가 문자열로 유지되는지 검증 (leading zero 보존)."""
    monkeypatch.setenv("OBSIDIAN_PATH", str(test_obsidian_dir))
    monkeypatch.setenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    
    mock_result = {
        "info": {"name": "테스트종목", "code": "000001", "sector": "테스트업종"},
        "valuation": {"PER": 10.5, "PBR": 1.2},
        "financials": {},
        "market_data": {},
        "price": None,
        "disclosures": [],
        "news": [],
        "ai_summary": [],
    }
    
    with patch("backend.main.OBSIDIAN", test_obsidian_dir):
        with patch("config.FACTSHEET_AI_ENRICHMENT_ENABLED", True):
            with patch("config.ANTHROPIC_API_KEY", "test-key"):
                with patch("config.OBSIDIAN_STOCKDB_DIR", test_obsidian_dir):
                    with patch("stock_db.main.build_one", return_value=mock_result):
                        with patch("stock_db.source_hash.generate_source_hash", return_value="new_hash_123"):
                            response = client.post(
                                "/factsheets/000001/ai-enrichment",
                                json={"confirm": True, "force": False}
                            )
    
    assert response.status_code == 200
    
    factsheet_path = test_obsidian_dir / "테스트종목.md"
    content = factsheet_path.read_text(encoding="utf-8")
    
    # 종목코드가 quoted string으로 저장되었는지 확인
    assert '종목코드: "000001"' in content, "종목코드 must be quoted string to preserve leading zeros"
    
    # YAML 파싱 후 문자열인지 확인
    lines = content.split("\n")
    frontmatter_end_idx = None
    for i, line in enumerate(lines[1:], 1):
        if line == "---":
            frontmatter_end_idx = i
            break
    
    frontmatter_text = "\n".join(lines[1:frontmatter_end_idx])
    
    import yaml
    parsed = yaml.safe_load(frontmatter_text)
    assert isinstance(parsed["종목코드"], str), "종목코드 must be string type"
    assert parsed["종목코드"] == "000001", "종목코드 must preserve leading zeros"

