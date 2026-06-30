"""
test_cost1_basic_factsheet.py
------------------------------
COST-1 Phase 1 테스트: Basic Factsheet 무료 API 전용 검증.

필수 테스트:
1. basic-only 모드에서 summarize_texts_batch() 호출되지 않음
2. basic-only 모드에서 enrichment LLM 함수 호출되지 않음
3. Anthropic API key가 있어도 basic-only에서는 API 호출 없음
4. Basic Factsheet 파일 생성됨
5. metadata factsheet_type=basic, ai_enrichment.used=false 저장됨
6. data_source_hash 저장됨
"""
import pytest
from unittest.mock import patch, MagicMock, call
from pathlib import Path
import tempfile
import pandas as pd


@pytest.fixture
def mock_config(monkeypatch, tmp_path):
    """config 경로를 tmp_path로 변경."""
    import config
    monkeypatch.setattr(config, "OBSIDIAN_STOCKDB_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "FACTSHEET_AI_ENRICHMENT_ENABLED", False)
    monkeypatch.setattr(config, "FACTSHEET_AI_AUTO_RUN", False)
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "test-key-present")
    return config


@pytest.fixture
def sample_data():
    """테스트용 샘플 데이터."""
    return {
        "info": {
            "code": "005930",
            "name": "삼성전자",
            "sector": "전기전자",
            "shares": 5969782550,
        },
        "valuation": {
            "PER": 15.2,
            "PBR": 1.3,
            "EV_EBITDA": 8.5,
            "dividend_yield": 2.1,
            "market_cap": 400000000000000,
        },
        "financials": {
            "ttm_rev": 3000000,
            "ttm_op": 400000,
            "ttm_ni": 300000,
            "ttm_roe": 0.12,
            "debt_ratio": 0.45,
        },
        "market_data": {
            "현재가": 67000,
            "52주_고가": 75000,
            "52주_저가": 55000,
        },
        "price": pd.DataFrame({
            "close": [67000, 68000, 67500],
            "high": [68000, 69000, 68500],
            "low": [66000, 67000, 66500],
        }),
        "disclosures": [
            {
                "rcept_dt": "2024-03-15",
                "report_nm": "사업보고서 (2023.12)",
                "rcept_no": "20240315000123",
            }
        ],
        "news": [
            {
                "title": "삼성전자, 신제품 출시",
                "link": "https://example.com/news1",
                "date": "2024-03-20",
            }
        ],
        "ai_summary": [],  # basic-only에서는 비어있어야 함
    }


def test_basic_only_no_ai_summarizer_call(mock_config, sample_data, monkeypatch):
    """basic-only 모드에서 summarize_texts_batch() 호출되지 않음."""
    from stock_db.ai import summarizer
    
    mock_summarize = MagicMock(return_value=[])
    monkeypatch.setattr(summarizer, "summarize_texts_batch", mock_summarize)
    
    # build_one with basic_only=True
    from stock_db import main
    
    # Mock all collectors
    monkeypatch.setattr(main.stock_info, "get_stock_code", lambda x: sample_data["info"])
    monkeypatch.setattr(main.financial, "get_corp_code", lambda x: "00123456")
    monkeypatch.setattr(main.market, "get_price_data", lambda x: sample_data["price"])
    monkeypatch.setattr(main.market, "get_investor_trend", lambda x: None)
    monkeypatch.setattr(main.market, "get_pykrx_fundamentals", lambda x: {})
    monkeypatch.setattr(main.financial, "get_market_data", lambda x: sample_data["market_data"])
    monkeypatch.setattr(main.financial, "get_dart_financials", lambda x: sample_data["financials"])
    monkeypatch.setattr(main.text_data, "get_news", lambda x: sample_data["news"])
    monkeypatch.setattr(main.text_data, "get_disclosures", lambda x: sample_data["disclosures"])
    monkeypatch.setattr(main.valuation, "calc_valuation", lambda *args: sample_data["valuation"])
    monkeypatch.setattr(main, "save_all", lambda x: None)
    
    result = main.build_one("삼성전자", basic_only=True)
    
    # summarize_texts_batch가 호출되지 않았는지 확인
    assert mock_summarize.call_count == 0, "basic-only 모드에서 AI summarizer가 호출되었습니다!"
    assert result is not None
    assert result["ai_summary"] == []


def test_basic_only_with_api_key_no_call(mock_config, sample_data, monkeypatch):
    """Anthropic API key가 있어도 basic-only에서는 호출 없음."""
    from stock_db.ai import summarizer
    
    # API key가 설정되어 있음을 확인
    assert mock_config.ANTHROPIC_API_KEY == "test-key-present"
    
    mock_summarize = MagicMock(return_value=[])
    monkeypatch.setattr(summarizer, "summarize_texts_batch", mock_summarize)
    
    from stock_db import main
    
    # Mock all collectors
    monkeypatch.setattr(main.stock_info, "get_stock_code", lambda x: sample_data["info"])
    monkeypatch.setattr(main.financial, "get_corp_code", lambda x: "00123456")
    monkeypatch.setattr(main.market, "get_price_data", lambda x: sample_data["price"])
    monkeypatch.setattr(main.market, "get_investor_trend", lambda x: None)
    monkeypatch.setattr(main.market, "get_pykrx_fundamentals", lambda x: {})
    monkeypatch.setattr(main.financial, "get_market_data", lambda x: sample_data["market_data"])
    monkeypatch.setattr(main.financial, "get_dart_financials", lambda x: sample_data["financials"])
    monkeypatch.setattr(main.text_data, "get_news", lambda x: sample_data["news"])
    monkeypatch.setattr(main.text_data, "get_disclosures", lambda x: sample_data["disclosures"])
    monkeypatch.setattr(main.valuation, "calc_valuation", lambda *args: sample_data["valuation"])
    monkeypatch.setattr(main, "save_all", lambda x: None)
    
    result = main.build_one("삼성전자", basic_only=True)
    
    # API key가 있어도 호출되지 않음
    assert mock_summarize.call_count == 0
    assert result["ai_summary"] == []


def test_basic_factsheet_file_created(mock_config, sample_data):
    """Basic Factsheet 파일이 생성됨."""
    from obsidian.writer_basic import save_basic_factsheet
    from stock_db.source_hash import generate_source_hash
    
    source_hash = generate_source_hash(sample_data)
    output_path = save_basic_factsheet(sample_data, source_hash)
    
    assert output_path.exists()
    assert output_path.name == "삼성전자.md"
    
    content = output_path.read_text(encoding="utf-8")
    assert "factsheet_type: basic" in content
    assert "ai_enrichment_used: false" in content


def test_basic_factsheet_metadata(mock_config, sample_data):
    """metadata에 factsheet_type=basic, ai_enrichment.used=false 저장됨."""
    from obsidian.writer_basic import save_basic_factsheet
    from stock_db.source_hash import generate_source_hash
    
    source_hash = generate_source_hash(sample_data)
    output_path = save_basic_factsheet(sample_data, source_hash)
    
    content = output_path.read_text(encoding="utf-8")
    
    # YAML frontmatter 파싱
    assert "---" in content
    frontmatter = content.split("---")[1]
    
    assert "factsheet_type: basic" in frontmatter
    assert "ai_enrichment_used: false" in frontmatter
    assert "ai_enrichment_model: null" in frontmatter
    assert "ai_enrichment_generated_at: null" in frontmatter


def test_source_hash_saved(mock_config, sample_data):
    """data_source_hash가 저장됨."""
    from obsidian.writer_basic import save_basic_factsheet
    from stock_db.source_hash import generate_source_hash
    
    source_hash = generate_source_hash(sample_data)
    output_path = save_basic_factsheet(sample_data, source_hash)
    
    content = output_path.read_text(encoding="utf-8")
    
    assert f"data_source_hash: {source_hash}" in content
    assert len(source_hash) == 16  # SHA256 16자리


def test_source_hash_generation():
    """source_hash가 일관되게 생성됨."""
    from stock_db.source_hash import generate_source_hash
    
    data1 = {
        "info": {"code": "005930", "name": "삼성전자"},
        "valuation": {"PER": 15.2},
        "financials": {"ttm_rev": 3000000},
        "market_data": {"현재가": 67000},
        "disclosures": [],
        "news": [],
    }
    
    data2 = {
        "info": {"code": "005930", "name": "삼성전자"},
        "valuation": {"PER": 15.2},
        "financials": {"ttm_rev": 3000000},
        "market_data": {"현재가": 67000},
        "disclosures": [],
        "news": [],
    }
    
    hash1 = generate_source_hash(data1)
    hash2 = generate_source_hash(data2)
    
    assert hash1 == hash2
    assert len(hash1) == 16


def test_source_hash_changes_with_data():
    """데이터가 바뀌면 source_hash도 바뀜."""
    from stock_db.source_hash import generate_source_hash
    
    data1 = {
        "info": {"code": "005930"},
        "valuation": {"PER": 15.2},
        "financials": {},
        "market_data": {},
        "disclosures": [],
        "news": [],
    }
    
    data2 = {
        "info": {"code": "005930"},
        "valuation": {"PER": 16.5},  # 변경됨
        "financials": {},
        "market_data": {},
        "disclosures": [],
        "news": [],
    }
    
    hash1 = generate_source_hash(data1)
    hash2 = generate_source_hash(data2)
    
    assert hash1 != hash2


def test_basic_factsheet_no_llm_enrichment(mock_config, sample_data):
    """Basic Factsheet에 LLM 기반 enrichment 섹션이 없음."""
    from obsidian.writer_basic import save_basic_factsheet
    from stock_db.source_hash import generate_source_hash
    
    source_hash = generate_source_hash(sample_data)
    output_path = save_basic_factsheet(sample_data, source_hash)
    
    content = output_path.read_text(encoding="utf-8")
    
    # LLM 기반 섹션이 없어야 함
    assert "## 사업부문 매출 구성" not in content
    assert "## 지배구조" not in content
    assert "## 산업 분석" not in content
    assert "## 고객 집중도" not in content
    
    # SQL 기반 섹션은 있어야 함
    assert "## 추가 데이터" in content
    assert "LLM 미사용" in content


def test_basic_factsheet_has_free_data(mock_config, sample_data):
    """Basic Factsheet에 무료/로컬 데이터가 포함됨."""
    from obsidian.writer_basic import save_basic_factsheet
    from stock_db.source_hash import generate_source_hash
    
    source_hash = generate_source_hash(sample_data)
    output_path = save_basic_factsheet(sample_data, source_hash)
    
    content = output_path.read_text(encoding="utf-8")
    
    # 기본 정보
    assert "삼성전자" in content
    assert "005930" in content
    
    # 밸류에이션
    assert "## 밸류에이션" in content
    assert "15.2" in content  # PER
    
    # 재무 요약
    assert "## 재무 요약" in content
    
    # 공시/뉴스 (제목만, AI 요약 없음)
    assert "## 최근 공시" in content
    assert "사업보고서" in content
    assert "## 최근 뉴스" in content
    assert "신제품 출시" in content
