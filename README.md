# ai-invest — Project Anti-Gravity (AI 가치투자 파이프라인)

> **이 README는 AI 에이전트용 핵심 아키텍처 가이드입니다.**
> 새 세션에서 투입될 때 이 파일을 먼저 읽으면 전체 구조를 즉시 파악할 수 있습니다.

---

## 한 줄 요약

퀀트 스크리너(Radar) → 멀티소스 데이터 수집(stock_db) → Claude AI 분석 → Obsidian 노트 자동 생성

---

## 파일 구조 (현재 기준: 2026-04-29)

```
ai-invest/
│
│  ── 설정 ──────────────────────────────────────────────────────────────────
├── .env                       # API 키 및 경로 (Git 제외)
│                              #   DART_API_KEY, BOK_API_KEY, ANTHROPIC_API_KEY
│                              #   RADAR_PATH (스크리너 CSV 출력 경로)
│                              #   OBSIDIAN_PATH (Obsidian 노트 저장 경로)
├── config.py                  # 모든 모듈의 설정 중앙화 (상수, 경로, TTL, AI 파라미터)
│
│  ── 진입점 ─────────────────────────────────────────────────────────────────
├── run_pipeline.py            # 전체 파이프라인 CLI 진입점
│                              #   python run_pipeline.py                  # RADAR_PATH 자동 읽기
│                              #   python run_pipeline.py --stocks 삼성전자  # 수동 지정
│                              #   python run_pipeline.py --dry-run         # 목록만 확인
│
│  ── STEP 1: 퀀트 스크리너 ─────────────────────────────────────────────────
├── Radar_A.py                 # 전략 A: 낙폭과대 대형주
│                              #   - 시총 1조↑, 고점 대비 -40% 이하, OCF 흑자, ICR >= 5.0
├── Radar_B.py                 # 전략 B: 소외된 고성장 중소형주 (Z-Score 랭킹)
│                              #   - 시총 1천~5천억, TTM OCF >= TTM OP, OPM 10%+
│                              #   - 고병렬(15 Workers), 상위 2종목 선별
├── Radar_C.py                 # 전략 C: 구조적 성장 주도주
│                              #   - 시총 상위 30, 60일선 상회, 2분기 연속 QoQ 성장
│                              #   - FCF > 0, ICR >= 3.0, OPM >= 30%
├── Radar_D.py                 # 전략 D: Smart Money 이상 징후 포착
│                              #   - 내부자 매수 3억↑, 거래대금 3배 폭발, 외인/기관 순매수
│                              #   - CB/BW 발행 감지 (365일 Lookback)
│   ※ 공통: pykrx + OpenDartReader + FinanceDataReader 사용
│   ※ 공통 캐시: prices_cache.db, fundamentals_cache.db (루트 SQLite)
│   ※ 출력: RADAR_PATH/오늘의후보_{A|B|C|D}.csv
│
│  ── STEP 2: 데이터 수집 & AI 분석 ─────────────────────────────────────────
├── stock_db/
│   ├── main.py                # build_one(stock_name) — 단일 종목 파이프라인 오케스트레이터
│   │                          #   ThreadPoolExecutor(workers=5)로 아래 collectors 병렬 실행
│   │                          #   → valuation 계산 → AI 분석 → SQLite 저장
│   │
│   ├── collectors/
│   │   ├── stock_info.py      # 종목코드, 업종, 발행주수 조회 (FDR / market_listing_cache.csv fallback)
│   │   ├── market.py          # pykrx: 주가 OHLCV, 수급(외인/기관/개인), 52주 고저, 펀더멘털
│   │   ├── financial.py       # OpenDartReader: TTM 재무(매출/영업익/OCF/순이익), 분기 추이, ICR
│   │   │                      #   corp_code 조회 + DART API 직접 호출(사업보고서 본문 파싱 포함)
│   │   ├── valuation.py       # PER / PBR / EV_EBITDA / 배당수익률 계산
│   │   ├── text_data.py       # DART 공시 목록 + Naver RSS 뉴스 (제목/요약/링크)
│   │   └── macro.py           # 거시경제 지표 (BOK API)
│   │
│   ├── ai/
│   │   └── summarizer.py      # Claude API (claude-3-haiku) 호출
│   │                          #   입력: 공시/뉴스 텍스트 배치
│   │                          #   출력: {summary, sentiment, risk_tags} JSON 배열
│   │
│   ├── cache/
│   │   └── manager.py         # TTL 기반 로컬 캐시 (get_cache / set_cache)
│   │                          #   TTL: price=1일, financial=90일, news=1시간, disclosure=1시간
│   │
│   └── db/
│       ├── schema.py          # SQLite DDL (8개 테이블 정의)
│       └── storage.py         # save_all(results) — 수집 결과를 stock_database.db에 영구 저장
│
│  ── STEP 3: Obsidian 노트 생성 ────────────────────────────────────────────
├── obsidian/
│   ├── reader.py              # RADAR_PATH의 오늘의후보_*.csv 전부 읽어 중복 제거 후 종목 리스트 반환
│   └── writer.py             # 종목 노트 생성: {종목명}.md (YAML Frontmatter + MD 테이블)
│                              # 인덱스 노트 생성: _인덱스.md (전체 종목 요약 테이블)
│                              # 저장 위치: OBSIDIAN_PATH (Dataview 호환 Frontmatter)
│
│  ── 캐시 및 데이터 파일 (자동 생성) ────────────────────────────────────────
├── prices_cache.db            # pykrx 주가 캐시 (~22MB, Radar_* 공용)
├── fundamentals_cache.db      # DART 재무 캐시 (~500KB, Radar_* 공용)
├── market_listing_cache.csv   # KRX 상장 종목 목록 캐시 (FDR 차단 시 fallback)
├── docs_cache/
│   └── opendartreader_corp_codes_*.pkl  # DART Corp 코드 캐시
├── data/
│   ├── stock_database.db      # 메인 SQLite DB (stock_db 파이프라인 수집 결과)
│   └── .cache/                # collector별 개별 TTL 캐시
│
│  ── 스크리너 출력 결과 (Radar 실행 후 생성) ───────────────────────────────
├── 오늘의후보_B.csv             # Radar_B 당일 선별 종목
├── 오늘의후보_C.csv             # Radar_C 당일 선별 종목
├── 오늘의후보_D.csv             # Radar_D 당일 선별 종목
│
│  ── 기타 ────────────────────────────────────────────────────────────────────
├── training_source/
│   └── DMS_Golden.md          # 투자 전략 참고 문서 (DMS 골든 전략)
├── accounts.txt               # 증권 계좌 정보 (보관용)
├── 01_Factsheets/             # 팩트시트 저장 폴더 (현재 비어 있음)
├── factsheets/                # 팩트시트 저장 폴더 (현재 비어 있음)
└── tmp/                       # 임시 파일
```

---

## 데이터 흐름 요약

```
[수동 실행]                [자동 실행]
Radar_A/B/C/D.py  ──→  run_pipeline.py
     │                       │
     ↓                       ↓
오늘의후보_*.csv    →   obsidian/reader.py   (CSV 병합, 중복 제거)
                            │
                            ↓
                    stock_db/main.build_one()   (종목별 병렬 수집)
                       ├─ collectors/market.py      (pykrx 주가/수급)
                       ├─ collectors/financial.py   (DART 재무)
                       ├─ collectors/text_data.py   (공시+뉴스)
                       ├─ collectors/valuation.py   (PER/PBR/EV)
                       └─ collectors/macro.py       (거시 지표)
                            │
                            ↓
                    ai/summarizer.py             (Claude Haiku: 감성/요약/리스크)
                            │
                            ↓
                    db/storage.save_all()        (SQLite 영구 저장)
                            │
                            ↓
                    obsidian/writer.py           (Obsidian .md 노트 생성)
```

---

## 핵심 개발 규칙

| 규칙 | 내용 |
|------|------|
| 설정 중앙화 | 새 상수/경로는 반드시 `config.py`에 추가, 하드코딩 금지 |
| 캐싱 필수 | 모든 외부 API 호출은 `cache/manager.py` 통해 TTL 캐싱 |
| 독립 예외 처리 | 개별 collector 실패가 `build_one()` 전체를 죽이면 안 됨 |
| KRX fallback | `stock_info.py`의 `market_listing_cache.csv` fallback 로직 유지 |
| 인코딩 | 모든 파일 I/O는 `utf-8` (CSV는 `utf-8-sig`) |

---

## 사용 중인 주요 라이브러리

| 라이브러리 | 용도 |
|-----------|------|
| `pykrx` | 주가 OHLCV, 수급, 52주 고저, 펀더멘털 |
| `OpenDartReader` | DART 재무제표, 공시 |
| `FinanceDataReader` | KRX 상장 종목 목록, 보조 데이터 |
| `anthropic` | Claude AI (claude-3-haiku) 요약/감성 분석 |
| `feedparser` | Naver 뉴스 RSS 파싱 |
| `pandas`, `numpy` | 데이터 처리 |
| `tqdm` | 진행률 표시 |

---

## 작업 진행 현황

| 날짜 | 작업 내용 | 상태 |
|------|-----------|------|
| 2026-04-29 | 프로젝트 전체 파일 구조 파악 및 README.md 완전 재작성 | ✅ 완료 |
| 2026-04-29 | debate_agent/ 멀티에이전트 토론 시스템 구현 (Steps 1~8) | ✅ 완료 |
| 2026-04-29 | frontend/ Next.js 앱 + backend/ FastAPI 서버 구현 (Vercel 배포용) | ✅ 완료 |
| 2026-04-30 | 재무데이터 부정확성 3종 버그 수정 (아래 참고) | ✅ 완료 |

### 2026-04-30 재무데이터 버그 수정 내역

| 파일 | 버그 | 수정 내용 |
|------|------|-----------|
| `collectors/valuation.py` | **[CRITICAL] 단위 오류** — DART 값은 백만원, market_cap은 원으로 단위 불일치 → PER/PBR 10^6배 오차, EV/EBITDA 완전히 틀림 | `market_cap_mmkrw = market_cap / 1_000_000` 변환 후 DART 기반 계산에 적용. `market_cap_eok` (정수 억원) 키 추가 |
| `collectors/financial.py` | **[IMPORTANT] Q2/Q3/Q4 이전 분기 데이터 없을 때 누적값 반환** — prev_fs가 None이면 H1/9M 누적값을 분기값으로 오인 | `prev_rc is None` (Q1) 여부로 먼저 분기하여, Q2+ 이전 데이터 없으면 `None` 반환. 캐시 키 v2 → v3 bump |
| `db/storage.py` | **[MINOR] financials 테이블 미저장** — DataFrame 형식 기대하나 processed dict 수신 | `quarterly` 리스트에서 분기별 지표를 저장하도록 수정. valuations에 TTM 지표 7종 추가 저장 |
| `db/schema.py` | valuations 테이블에 TTM 컬럼 없음 | `ALTER TABLE` 마이그레이션으로 ttm_rev/op/ni/ocf/roe/debt_ratio/icr 추가 |

---

## 웹 앱 배포 가이드 (frontend/ + backend/)

### 구조
```
[Vercel] frontend/ (Next.js)
    ↕ BACKEND_URL
[로컬 or Railway] backend/ (FastAPI)
```

### 1. 프론트엔드 — Vercel 배포

1. GitHub에 레포 푸시
2. vercel.com → New Project → `ai-invest` 선택
3. **Root Directory**: `frontend`
4. **Environment Variables** 추가:
   - `APP_PASSWORD` = 실행 버튼 비밀번호
   - `BACKEND_URL`  = FastAPI 서버 주소 (예: `https://my-backend.railway.app`)

### 2. 백엔드 — 로컬 실행

```bash
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload --port 8000
```

`.env`의 `RADAR_PATH`, `OBSIDIAN_PATH`, `DECISIONS_DIR` 자동 로드.

### 3. 백엔드 — Railway 배포 (선택)

1. railway.app → New Project → GitHub 연결
2. **Root Directory**: `backend`
3. **Start Command**: `uvicorn main:app --host 0.0.0.0 --port $PORT`
4. Environment Variables에 `RADAR_PATH`, `OBSIDIAN_PATH`, `DECISIONS_DIR` 설정
