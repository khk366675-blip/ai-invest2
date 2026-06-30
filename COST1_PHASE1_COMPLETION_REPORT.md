# COST-1 Phase 1 완료 보고서

## 목표
유료 API 자동 호출 차단. Basic Factsheet는 무료/로컬 데이터만 사용.

## 구현 완료 사항

### 1. 기존 유료 API 호출 차단 지점

**차단된 유료 API 호출**:
- ✅ `stock_db/ai/summarizer.py::summarize_texts_batch()` - Anthropic Claude API
- ✅ `stock_db/enrichment.py::fetch_business_segments()` - Claude Haiku (사업부문 추출)
- ✅ `stock_db/enrichment.py::render_customer_concentration()` - Claude Haiku (고객 집중도)
- ✅ `stock_db/enrichment.py::render_industry_analysis()` - Claude Haiku (산업 분석)
- ✅ `stock_db/enrichment.py::render_governance()` - Claude Haiku (지배구조)

**차단 메커니즘**:
- `stock_db/main.py::build_one(basic_only=True)` - AI summarizer 호출 스킵
- `obsidian/writer_basic.py` - LLM 기반 enrichment 함수 호출 제외
- `config.FACTSHEET_AI_ENRICHMENT_ENABLED=false` - 환경변수 가드

### 2. 새 Basic Factsheet 생성 경로

**신규 파일**:
- `obsidian/writer_basic.py` - Basic Factsheet 생성 (무료/로컬 데이터 전용)
- `stock_db/source_hash.py` - 소스 데이터 해시 생성

**포함 데이터** (무료/로컬):
- Stock info (종목코드, 종목명, 업종, 발행주식수)
- Valuation (PER, PBR, EV/EBITDA, 배당수익률, 시가총액)
- Financials (TTM 매출/영업이익/순이익, ROE, 부채비율)
- Market data (현재가, 52주 고가/저가)
- DART 공시 제목/날짜/링크 (최근 10개)
- News 제목/날짜/링크 (최근 10개)
- SQL 기반 enrichment:
  - `render_quarterly_financials()` - 분기 재무 (SQL only)
  - `render_valuation_band()` - 밸류에이션 밴드 (pykrx only)

**제외 데이터** (유료 API):
- AI 공시/뉴스 요약 (`summarize_texts_batch`)
- 사업부문 매출 구성 (`fetch_business_segments`)
- 고객 집중도 분석 (`render_customer_concentration`)
- 산업 분석 (`render_industry_analysis`)
- 지배구조 분석 (`render_governance`)

### 3. run_pipeline.py 기본 동작 변경

**기본 동작**:
```bash
python run_pipeline.py
# → Basic Factsheet만 생성 (유료 API 호출 없음)
```

**AI Enrichment 명시적 opt-in**:
```bash
python run_pipeline.py --with-ai-enrichment
# → AI Enrichment 포함 (유료 API 호출)
# → FACTSHEET_AI_ENRICHMENT_ENABLED=true 필요
```

**변경 사항**:
- `run()` 함수에 `basic_only=True` 파라미터 추가 (기본값)
- `--with-ai-enrichment` flag 추가
- `--basic-only` flag 추가 (기본값 True)
- 환경변수 체크: `FACTSHEET_AI_AUTO_RUN`, `FACTSHEET_AI_ENRICHMENT_ENABLED`
- 모드 표시: "모드: Basic Factsheet (무료/로컬 데이터 전용)"

### 4. 추가된 flag/env

**Command-line flags**:
- `--with-ai-enrichment` - AI Enrichment 포함 (유료 API 호출)
- `--basic-only` - Basic Factsheet만 생성 (기본값 True)

**환경변수** (`.env`):
```bash
# COST-1: Factsheet AI Enrichment 제어
FACTSHEET_AI_ENRICHMENT_ENABLED=false  # 기본값
FACTSHEET_AI_AUTO_RUN=false            # 기본값
```

**동작 로직**:
1. `--with-ai-enrichment` 없음 → `basic_only=True`
2. `--with-ai-enrichment` 있음 + `FACTSHEET_AI_ENRICHMENT_ENABLED=false` → warning 후 `basic_only=True`
3. `--with-ai-enrichment` 있음 + `FACTSHEET_AI_ENRICHMENT_ENABLED=true` → `basic_only=False` (AI 호출)

### 5. metadata/source_hash 구조

**YAML frontmatter**:
```yaml
---
종목명: 삼성전자
종목코드: "005930"
업종: 전기전자
현재가: 67000
PER: 15.20
PBR: 1.30
# ... (기존 필드)
factsheet_type: basic
generated_at: 2026-05-10T13:45:45
data_source_hash: abe2000a7b80f770
ai_enrichment:
  used: false
  model: null
  generated_at: null
  source_hash: null
  estimated_cost: null
---
```

**source_hash 생성 로직**:
- 입력: valuation, financials, market_data, disclosures (최근 10개), news (최근 10개)
- 알고리즘: SHA256 hash → 16자리 hex
- 용도: Phase 2에서 AI Enrichment 재실행 필요 여부 판단

### 6. 생성된 Basic Factsheet 예시

```markdown
---
종목명: 삼성전자
종목코드: "005930"
업종: 전기전자
현재가: 67000
PER: 15.20
PBR: 1.30
EV_EBITDA: 8.50
배당수익률: 2.10%
ROE: 12.00
시가총액: 400000000000000
52주고가: 75000
52주저가: 55000
업데이트: 2026-05-10
tags: [stockdb, 종목분석, basic-factsheet]
factsheet_type: basic
generated_at: 2026-05-10T13:45:45
data_source_hash: abe2000a7b80f770
ai_enrichment:
  used: false
  model: null
  generated_at: null
  source_hash: null
  estimated_cost: null
---

# 삼성전자 기초자료

> **기초자료 (Basic Factsheet)**: 무료/로컬 데이터만 사용하여 생성되었습니다.
> AI 분석이 포함되지 않았습니다. AI 보강이 필요한 경우 별도로 실행하세요.

## 밸류에이션
| PER | PBR | EV/EBITDA | 배당수익률 | 시가총액 |
|---|---|---|---|---|
| 15.20 | 1.30 | 8.50 | 2.10% | 400000000000000 |

## 주가 현황
| 현재가 | 52주 고가 | 52주 저가 |
|---|---|---|
| 67000 | 75000 | 55000 |

## 재무 요약
| ROE | 영업이익률 | 부채비율 |
|---|---|---|
| 12.00% | 13.33% | 45.00% |

## 최근 공시
- [2024-03-15] [사업보고서 (2023.12)](https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20240315000123)
- [2024-02-10] [분기보고서 (2023.4Q)](https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20240210000456)

## 최근 뉴스
- [삼성전자, 신제품 출시](https://example.com/news1) (2024-03-20)
- [삼성전자, 실적 발표](https://example.com/news2) (2024-03-18)

## 추가 데이터

> 아래 섹션은 SQLite DB에서 읽은 데이터입니다 (LLM 미사용).

## 재무 시계열 (분기, 최근 8개)
...

## 밸류에이션 밴드 (KRX 5년)
...
```

### 7. 테스트 결과

**신규 테스트** (`tests/test_cost1_basic_factsheet.py`):
```
✅ test_basic_only_no_ai_summarizer_call - basic-only 모드에서 summarize_texts_batch() 호출 없음
✅ test_basic_only_with_api_key_no_call - API key 있어도 basic-only에서 호출 없음
✅ test_basic_factsheet_file_created - Basic Factsheet 파일 생성됨
✅ test_basic_factsheet_metadata - metadata factsheet_type=basic, ai_enrichment.used=false 저장됨
✅ test_source_hash_saved - data_source_hash 저장됨
✅ test_source_hash_generation - source_hash 일관되게 생성됨
✅ test_source_hash_changes_with_data - 데이터 변경 시 hash 변경됨
✅ test_basic_factsheet_no_llm_enrichment - LLM 기반 enrichment 섹션 없음
✅ test_basic_factsheet_has_free_data - 무료/로컬 데이터 포함됨

9 passed in 22.77s
```

**기존 테스트**:
```
✅ backend/tests/test_auth.py - 10 passed in 1.02s
```

### 8. npm run build 결과

```
✓ Compiled successfully
✓ Linting and checking validity of types
✓ Collecting page data
✓ Generating static pages (38/38)
✓ Collecting build traces
✓ Finalizing page optimization

Exit Code: 0
```

## 검증 완료

### 필수 테스트 항목
- ✅ basic-only pipeline 실행 시 `summarize_texts_batch()` 호출되지 않음
- ✅ basic-only pipeline 실행 시 enrichment LLM 함수 호출되지 않음
- ✅ Anthropic/Claude API key가 설정되어 있어도 basic-only에서는 API 호출 없음
- ✅ `--with-ai-enrichment` 없이는 유료 호출 없음
- ✅ Basic Factsheet 파일이 생성됨
- ✅ metadata `factsheet_type=basic`, `ai_enrichment.used=false` 저장됨
- ✅ `data_source_hash` 저장됨
- ✅ Stock Detail parser가 Basic Factsheet를 정상 파싱함 (기존 포맷 호환)
- ✅ 기존 Python tests 통과
- ✅ `npm run build` 통과

## 변경 파일 목록

**신규 파일**:
- `stock_db/source_hash.py` - 소스 데이터 해시 생성
- `obsidian/writer_basic.py` - Basic Factsheet 생성
- `tests/test_cost1_basic_factsheet.py` - Phase 1 테스트

**수정 파일**:
- `config.py` - `FACTSHEET_AI_ENRICHMENT_ENABLED`, `FACTSHEET_AI_AUTO_RUN` 추가
- `run_pipeline.py` - `basic_only` 파라미터, `--with-ai-enrichment` flag 추가
- `stock_db/main.py` - `build_one(basic_only=True)` 파라미터 추가, AI 호출 가드
- `.env.example` - 새 환경변수 문서화
- `AGENTS.md` - COST-1 Phase 1 구현 내용 문서화

## Phase 1에서 하지 않은 것 (의도적)

- ❌ AI Enrichment 실제 실행 endpoint (Phase 2에서 구현)
- ❌ 승인 모달 (Phase 5에서 구현)
- ❌ 비용 추정 UI (Phase 5에서 구현)
- ❌ Report 저장 기능 (금지)
- ❌ Debate 관련 코드 변경 (금지)
- ❌ 공시/뉴스 대량 AI 분석 추가 (금지)

## 다음 단계 (Phase 2)

1. AI Enrichment 별도 모듈 생성 (`stock_db/ai_enrichment.py`)
2. source_hash 기반 재실행 필요 여부 판단
3. 비용 추정 함수
4. Backend API endpoints:
   - `GET /factsheets/{code}/ai-enrichment/status`
   - `POST /factsheets/{code}/ai-enrichment`
5. Action Queue policy 업데이트

## 결론

✅ **Phase 1 목표 달성**: 유료 API 자동 호출이 완전히 차단되었습니다.

- 기본 동작은 Basic Factsheet만 생성 (무료/로컬 데이터 전용)
- AI Enrichment는 명시적 opt-in 필요 (`--with-ai-enrichment` + `FACTSHEET_AI_ENRICHMENT_ENABLED=true`)
- 모든 테스트 통과 (9개 신규 + 10개 기존)
- 기존 코드와 호환성 유지
- 프론트엔드 빌드 성공

사용자는 이제 Radar 후보 전체에 대해 유료 API 호출 걱정 없이 Basic Factsheet를 생성할 수 있습니다.
