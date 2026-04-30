# ai-invest — CLAUDE.md

## 프로젝트 한 줄 요약
퀀트 스크리너(Radar) → 멀티소스 데이터 수집(stock_db) → Claude AI 분석 → Obsidian 노트 자동 생성

---

## 아키텍처

```
Radar_A/B/C/D.py  →  오늘의후보_*.csv  →  run_pipeline.py
                                               │
                                    obsidian/reader.py (CSV 병합/중복제거)
                                               │
                                    stock_db/main.build_one()  (ThreadPoolExecutor workers=5)
                                      ├─ collectors/market.py      pykrx: 주가/수급/52주고저
                                      ├─ collectors/financial.py   DART: TTM 재무/분기추이/ICR
                                      ├─ collectors/valuation.py   PER/PBR/EV_EBITDA/배당
                                      ├─ collectors/text_data.py   DART 공시 + Naver RSS 뉴스
                                      └─ collectors/macro.py       BOK API 거시지표
                                               │
                                    ai/summarizer.py  (Claude Haiku: 감성/요약/리스크 JSON)
                                               │
                                    db/storage.save_all()   →   data/stock_database.db
                                               │
                                    obsidian/writer.py       →   OBSIDIAN_PATH/*.md
```

---

## 핵심 개발 규칙

| 규칙 | 내용 |
|------|------|
| **설정 중앙화** | 새 상수·경로·TTL은 반드시 `config.py`에 추가. 하드코딩 절대 금지 |
| **캐싱 필수** | 모든 외부 API 호출은 `cache/manager.py` 통해 TTL 캐싱 |
| **독립 예외 처리** | 개별 collector 실패가 `build_one()` 전체를 죽이면 안 됨 |
| **KRX fallback** | `stock_info.py`의 `market_listing_cache.csv` fallback 로직 유지 |
| **인코딩** | 모든 파일 I/O는 `utf-8` (CSV는 `utf-8-sig`) |

---

## 알려진 버그 수정 이력 (재발 방지)

### valuation.py — 단위 오류 (2026-04-30 수정)
- DART API 반환값은 **백만원**, `market_cap`은 **원** 단위 → PER/PBR 10^6배 오차
- 수정: `market_cap_mmkrw = market_cap / 1_000_000` 변환 후 DART 기반 계산에 적용
- `market_cap_eok` (억원 정수) 키 추가

### financial.py — 분기값 오산출 (2026-04-30 수정)
- Q2/Q3/Q4에서 prev_fs 없을 때 H1/9M **누적값**을 분기값으로 오인 반환
- 수정: `prev_rc is None`(Q1)인 경우만 누적=분기, 나머지는 `None` 반환
- 캐시 키: `market_data_v2_` → `market_data_v3_` (stale 캐시 무효화)

### storage.py + schema.py — financials 미저장 (2026-04-30 수정)
- DataFrame 형식 기대하나 processed dict 수신 → quarterly 리스트로 저장으로 수정
- valuations 테이블: TTM 지표 7종 추가 (`ttm_rev/op/ni/ocf/roe/debt_ratio/icr`)
- `schema.py`에 ALTER TABLE 마이그레이션 추가 (기존 DB 호환)

### debate_agent — Judge 응답 잘림 + retry 무효 (2026-04-30 수정)
- `config.yaml`의 `max_tokens_judge: 1000`이 너무 작아 adaptive thinking + 마크다운 5섹션 + JSON이 잘림 → JSON 파싱 실패
- 수정: `max_tokens_judge: 4000`으로 증가
- `judge.py` retry 로직 버그: tenacity `@retry` 데코레이터는 같은 인자로 재호출하므로 `prev_response`가 항상 `""` → 수정 메시지가 절대 전달 안 됨
- 수정: tenacity 제거, 명시적 for 루프로 교체 — 실패 시 이전 응답(`text`)을 다음 메시지에 직접 첨부
- `main.py` `_dry_run()` 인코딩 버그: `open(...).read()` → `path.read_text(encoding="utf-8")`

### 앱 UI 실행 오류 — venv에 fastapi/uvicorn 미설치 (2026-04-30 수정)
- `.venv` (Python 3.14.3)이 활성 환경이나 fastapi·uvicorn이 Python 3.11에만 설치돼 있었음
- `backend.main` import 불가 → `uvicorn backend.main:app` 기동 실패
- 수정: `.venv` Python으로 재설치
  ```
  .venv/Scripts/python.exe -m pip install fastapi "uvicorn[standard]"
  ```
- **주의**: 새 패키지는 항상 `.venv` Python으로 설치할 것. `pip install`만 치면 다른 환경에 들어갈 수 있음

---

## 주요 파일 경로

| 파일 | 역할 |
|------|------|
| `config.py` | 전체 설정 중앙화 (API키·경로·TTL·AI 파라미터) |
| `run_pipeline.py` | CLI 진입점 |
| `stock_db/main.py` | `build_one(stock_name)` — 단일 종목 오케스트레이터 |
| `stock_db/collectors/financial.py` | DART TTM 재무, 분기 추이, ICR |
| `stock_db/collectors/valuation.py` | PER/PBR/EV_EBITDA 계산 |
| `stock_db/db/schema.py` | SQLite DDL + 마이그레이션 |
| `stock_db/db/storage.py` | `save_all(results)` — SQLite 영구 저장 |
| `stock_db/ai/summarizer.py` | Claude API 호출 (배치 텍스트 → JSON) |
| `stock_db/cache/manager.py` | TTL 캐시 get/set |
| `obsidian/reader.py` | RADAR CSV 읽기/병합 |
| `obsidian/writer.py` | Obsidian .md 노트 생성 |

---

## 자주 쓰는 명령어

```bash
# 파이프라인 전체 실행 (RADAR CSV 자동 읽기)
python run_pipeline.py

# 특정 종목만 수동 실행
python run_pipeline.py --stocks 삼성전자 SK하이닉스

# 종목 목록 확인만 (수집 안 함)
python run_pipeline.py --dry-run

# 설정 상태 점검
python config.py

# 앱 전체 실행 (백엔드 + 프론트엔드 동시 시작)
dev.bat

# 백엔드만 실행
uvicorn backend.main:app --reload --port 8000

# 프론트엔드만 실행
cd frontend && npm run dev

# 새 패키지 설치 시 반드시 venv Python 사용
.venv/Scripts/python.exe -m pip install <패키지명>
```

---

## 환경 변수 (.env)

| 변수 | 용도 | 필수 |
|------|------|------|
| `DART_API_KEY` | DART 재무/공시 수집 | 필수 |
| `ANTHROPIC_API_KEY` | Claude AI 분석 | 권장 |
| `BOK_API_KEY` | 거시경제 지표 | 선택 |
| `RADAR_PATH` | 스크리너 CSV 출력 경로 | 선택 (기본: `data/radar_outputs`) |
| `OBSIDIAN_PATH` | Obsidian 노트 저장 경로 | 필수 |

---

## AI 모델 설정

- `config.AI_MODEL = "claude-haiku-4-5"` — AI 요약/감성 분석 (비용 최소화)
- `config.AI_BATCH_SIZE = 10` — 한 번의 API 호출당 텍스트 수
- `config.AI_MAX_TOKENS = 2000`
- 출력 형식: `{summary, sentiment, risk_tags}` JSON 배열

---

## Radar 전략 개요

| 스크립트 | 전략 | 선별 기준 요약 |
|---------|------|--------------|
| `Radar_A.py` | 낙폭과대 대형주 | 시총 1조↑, 고점 대비 -40%↓, OCF 흑자, ICR≥5.0 |
| `Radar_B.py` | 소외된 고성장 중소형주 | 시총 1천~5천억, OCF≥OP, OPM 10%+, Z-Score 랭킹 |
| `Radar_C.py` | 구조적 성장 주도주 | 시총 상위 30, 60일선 상회, 2분기 연속 QoQ 성장, FCF>0, ICR≥3.0, OPM≥30% |
| `Radar_D.py` | Smart Money 이상 징후 | 내부자 매수 3억↑, 거래대금 3배, 외인/기관 순매수, CB/BW 발행 감지 |

---

## 캐시 구조

| 파일 | 내용 | TTL |
|------|------|-----|
| `prices_cache.db` | pykrx 주가 (Radar 공용) | 1일 |
| `fundamentals_cache.db` | DART 재무 (Radar 공용) | 90일 |
| `market_listing_cache.csv` | KRX 상장 종목 목록 | 수동 갱신 |
| `data/.cache/` | collector별 TTL 캐시 | 종류별 상이 |

캐시 키 현행 버전: `market_data_v3_` (v2 이하는 stale)
