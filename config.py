"""
config.py
---------
프로젝트 전체 공유 설정.
모든 모듈은 이 파일에서만 설정을 가져온다.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# ── .env 로딩 ──────────────────────────────────────────────────────────────
# 이 파일 기준으로 프로젝트 루트의 .env를 로딩
_ROOT = Path(__file__).parent
load_dotenv(_ROOT / ".env")


# ── API 키 ─────────────────────────────────────────────────────────────────
DART_API_KEY      = os.getenv("DART_API_KEY", "")
BOK_API_KEY       = os.getenv("BOK_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
NAVER_CLIENT_ID   = os.getenv("NAVER_CLIENT_ID", "")
NAVER_CLIENT_SECRET = os.getenv("NAVER_CLIENT_SECRET", "")

# 필수 키 누락 경고 (실행 중단은 하지 않음 — 모듈별로 처리)
_REQUIRED_KEYS = {
    "DART_API_KEY": DART_API_KEY,
    "ANTHROPIC_API_KEY": ANTHROPIC_API_KEY,
}
for _name, _val in _REQUIRED_KEYS.items():
    if not _val:
        print(f"[config] WARNING: {_name} 가 .env에 없습니다.")


# ── AI Enrichment 설정 ──────────────────────────────────────────────────────
FACTSHEET_AI_ENRICHMENT_ENABLED = (
    os.getenv("FACTSHEET_AI_ENRICHMENT_ENABLED", "true").lower() == "true"
)
FACTSHEET_AI_AUTO_RUN = (
    os.getenv("FACTSHEET_AI_AUTO_RUN", "false").lower() == "true"
)


# ── 경로 설정 ──────────────────────────────────────────────────────────────

# Radar가 종목후보 CSV 파일들을 저장하는 폴더 경로
# Radar_*.py 는 이 경로에 오늘의후보_*.csv 결과를 씁니다
RADAR_PATH = Path(
    os.getenv("RADAR_PATH", str(_ROOT / "data" / "radar_outputs"))
)
RADAR_SUMMARY_MD = RADAR_PATH / "오늘의후보_요약.md"

# Obsidian 저장 경로 (개별 종목 노트 및 인덱스 노트)
_DEFAULT_VAULT_PATH = RADAR_PATH.parent if RADAR_PATH.name == "00_Radar" else _ROOT
OBSIDIAN_VAULT_PATH = Path(os.getenv("OBSIDIAN_VAULT_PATH", str(_DEFAULT_VAULT_PATH)))
FACTSHEETS_PATH = Path(os.getenv("FACTSHEETS_PATH", str(OBSIDIAN_VAULT_PATH / "01_Factsheets")))
REPORTS_PATH = Path(os.getenv("REPORTS_PATH", str(OBSIDIAN_VAULT_PATH / "02_Reports")))
PORTFOLIO_NOTES_PATH = Path(os.getenv("PORTFOLIO_NOTES_PATH", str(OBSIDIAN_VAULT_PATH / "03_Portfolio" / "notes")))
OBSIDIAN_PATH = Path(os.getenv("OBSIDIAN_PATH", str(FACTSHEETS_PATH)))

# 하위 스크립트와의 호환성을 위해 이름 유지
OBSIDIAN_STOCKDB_DIR = OBSIDIAN_PATH

# 로컬 데이터 디렉터리
DATA_DIR  = _ROOT / "data"
CACHE_DIR = DATA_DIR / ".cache"
DB_PATH   = DATA_DIR / "stock_database.db"
HISTORY_DIR = Path(os.getenv("HISTORY_DIR", str(DATA_DIR / "history")))

# Portfolio candidate registry
CANDIDATE_REGISTRY_CSV = DATA_DIR / "candidate_registry.csv"
PORTFOLIO_POSITIONS_PATH = DATA_DIR / "portfolio_positions.csv"
PORTFOLIO_REPORT_PATH = DATA_DIR / "portfolio_manager_report.md"
PORTFOLIO_REPORT_JSON_PATH = DATA_DIR / "portfolio_manager_report.json"
MACRO_SNAPSHOT_PATH = DATA_DIR / "macro_snapshot.yaml"
ASSET_UNIVERSE_CSV = DATA_DIR / "asset_universe.csv"
PORTFOLIO_CONSTRUCTOR_INPUT_PATH = DATA_DIR / "portfolio_constructor_input.md"

# Market risk meter default (0~100 scale, 50 = neutral)
MARKET_RISK_METER_DEFAULT = 50

# Market Snapshot 저장 경로
MARKET_SNAPSHOT_JSON_PATH = DATA_DIR / "market_snapshot.json"
MARKET_SNAPSHOT_MD_PATH   = DATA_DIR / "market_snapshot.md"
MARKET_DATA_CACHE_PATH = CACHE_DIR / "market_data" / "market_risk_inputs.json"
MARKET_DATA_CACHE_TTL_HOURS = 36
MARKET_DATA_MAX_STALE_DAYS = 7

# Market manual override (breadth/flows 수동 입력)
# 실제 파일: data/market_manual_override.json (gitignore 대상, JSON 우선)
# 레거시 파일: data/market_manual_override.yaml (gitignore 대상, YAML fallback)
# 예시 파일: data/market_manual_override.example.json
MARKET_MANUAL_OVERRIDE_JSON_PATH = DATA_DIR / "market_manual_override.json"
MARKET_MANUAL_OVERRIDE_PATH = DATA_DIR / "market_manual_override.yaml"
MARKET_MANUAL_OVERRIDE_STALE_DAYS = 7

# Upcoming Events storage (rule-based, manual + local CSV sources)
UPCOMING_EVENTS_JSON_PATH = DATA_DIR / "upcoming_events.json"
UPCOMING_EVENTS_MD_PATH = DATA_DIR / "upcoming_events.md"
MACRO_EVENTS_PATH = DATA_DIR / "macro_events.yaml"
MACRO_EVENTS_AUTO_JSON_PATH = DATA_DIR / "macro_events_auto.json"
MACRO_EVENTS_SOURCE_STATUS_PATH = DATA_DIR / "macro_events_source_status.json"
MACRO_EVENTS_CACHE_DIR = CACHE_DIR / "macro_events"
MACRO_EVENTS_CACHE_TTL_DAYS = 7

# Action Queue storage (rule-based local insight queue)
ACTION_QUEUE_JSON_PATH = DATA_DIR / "action_queue.json"
ACTION_QUEUE_MD_PATH = DATA_DIR / "action_queue.md"
ACTION_QUEUE_STATE_PATH = DATA_DIR / "action_queue_state.json"
FOCUSED_STOCKS_JSON_PATH = DATA_DIR / "focused_stocks.json"
PRICE_SCENARIOS_JSON_PATH = DATA_DIR / "price_scenarios.json"

# Refresh Board run status (operations/refresh_board.py writes this)
REFRESH_BOARD_STATUS_JSON_PATH = DATA_DIR / "refresh_board_status.json"

# News Impact storage (schema-only local watch framework)
NEWS_IMPACTS_JSON_PATH = DATA_DIR / "news_impacts.json"
NEWS_IMPACTS_MD_PATH = DATA_DIR / "news_impacts.md"
NEWS_SOURCE_CACHE_DIR = CACHE_DIR / "news_sources"
NEWS_SOURCE_ITEMS_JSON_PATH = DATA_DIR / "news_source_items.json"
NEWS_SOURCE_STATUS_JSON_PATH = DATA_DIR / "news_source_status.json"
NEWS_SOURCE_CACHE_TTL_DAYS = 1

# Radar_E: Turnaround / Distressed Optionality
RADAR_E_MARKET_CAP_MIN = 30_000_000_000
RADAR_E_MARKET_CAP_MAX = 700_000_000_000
RADAR_E_TOP_N = 4
RADAR_E_PIPELINE_CANDIDATE_MAX = 3
RADAR_E_DANGER_EXCLUDE_THRESHOLD = 30
RADAR_E_UNIVERSE_CSV = _ROOT / "market_listing_cache.csv"
RADAR_E_PRICE_CACHE_DB = _ROOT / "prices_cache.db"
RADAR_E_STAGE1_LIMIT = 40
RADAR_E_EVENT_CACHE_DB = DATA_DIR / "radar_e_event_cache.sqlite"
RADAR_E_EVENT_CACHE_VERSION = "v1"
RADAR_E_EVENT_LOOKBACK_DAYS = 90
RADAR_E_EVENT_MAX_DISCLOSURES = 5
RADAR_E_EVENT_MAX_NEWS = 5

# Radar_F: Early Growth / Emerging Compounder
RADAR_F_MARKET_CAP_MIN = 50_000_000_000
RADAR_F_MARKET_CAP_MAX = 1_000_000_000_000
RADAR_F_TOP_N = 4
RADAR_F_PIPELINE_CANDIDATE_MAX = 4
RADAR_F_SURVIVAL_RISK_EXCLUDE_THRESHOLD = 30
RADAR_F_UNIVERSE_CSV = _ROOT / "market_listing_cache.csv"
RADAR_F_PRICE_CACHE_DB = _ROOT / "prices_cache.db"
RADAR_F_STAGE1_LIMIT = 40
RADAR_F_EVENT_CACHE_DB = DATA_DIR / "radar_f_event_cache.sqlite"
RADAR_F_EVENT_CACHE_VERSION = "v1"
RADAR_F_EVENT_LOOKBACK_DAYS = 90
RADAR_F_EVENT_MAX_DISCLOSURES = 5
RADAR_F_EVENT_MAX_NEWS = 5

# 필요한 디렉터리 자동 생성
for _dir in [DATA_DIR, CACHE_DIR, MACRO_EVENTS_CACHE_DIR, NEWS_SOURCE_CACHE_DIR, OBSIDIAN_STOCKDB_DIR]:
    try:
        _dir.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        print(f"[config] WARNING: {_dir} 생성 실패 ({e})")


# ── 캐시 TTL (초) ──────────────────────────────────────────────────────────
TTL = {
    "price":      86_400,       # 주가: 1일
    "financial":  7_776_000,    # 재무: 90일
    "news":       3_600,        # 뉴스: 1시간
    "disclosure": 3_600,        # 공시: 1시간
    "macro":      86_400,       # 매크로: 1일
    "valuation":  86_400,       # 밸류에이션: 1일
}


# ── 수집 설정 ──────────────────────────────────────────────────────────────
PRICE_YEARS      = 5      # 주가 수집 연수
INVESTOR_DAYS    = 120    # 수급 수집 일수
SHORT_DAYS       = 60     # 공매도 수집 일수
MAX_NEWS_ITEMS   = 30     # 뉴스 최대 수집 건수
MAX_DISC_ITEMS   = 20     # 공시 최대 수집 건수

# AI 분석 배치 크기 (한 번의 API 호출에 처리할 텍스트 수)
AI_BATCH_SIZE    = 10
AI_MODEL         = "claude-haiku-4-5"   # 비용 최소화
AI_MAX_TOKENS    = 2_000

# stock_db 병렬 수집 워커 수
COLLECTOR_WORKERS = 5

# LLM enrichment 디버그 모드 — True 이면 캐시 스킵하고 매번 LLM 재호출
DEBUG_CUSTOMER_CONCENTRATION = False


# ── 헬퍼 ───────────────────────────────────────────────────────────────────
def validate() -> bool:
    """실행 전 필수 설정 점검. 문제 있으면 False 반환."""
    ok = True

    if not DART_API_KEY:
        print("[config] ERROR: DART_API_KEY 없음 → 재무/공시 수집 불가")
        ok = False

    if not ANTHROPIC_API_KEY:
        print("[config] WARNING: ANTHROPIC_API_KEY 없음 → AI 분석 스킵됨")
        # AI는 선택적이므로 ok는 유지

    if not OBSIDIAN_PATH.exists():
        print(f"[config] ERROR: OBSIDIAN_PATH 없음 → {OBSIDIAN_PATH}")
        ok = False

    if not RADAR_PATH.exists():
        print(f"[config] WARNING: RADAR_PATH 폴더 없음 → {RADAR_PATH}")
        print("         Radar_*.py 를 먼저 실행하세요.")
        ok = False

    return ok


if __name__ == "__main__":
    # python config.py 로 직접 실행하면 설정 상태 출력
    print("=" * 50)
    print("ai-invest 설정 확인")
    print("=" * 50)
    print(f"RADAR_PATH          : {RADAR_PATH}")
    print(f"OBSIDIAN_PATH       : {OBSIDIAN_PATH}")
    print(f"DB_PATH             : {DB_PATH}")
    print(f"CACHE_DIR           : {CACHE_DIR}")
    print(f"DART_API_KEY        : {'설정됨' if DART_API_KEY else '없음'}")
    print(f"BOK_API_KEY         : {'설정됨' if BOK_API_KEY else '없음'}")
    print(f"ANTHROPIC_API_KEY   : {'설정됨' if ANTHROPIC_API_KEY else '없음'}")
    print()
    result = validate()
    print()
    print("상태:", "정상" if result else "문제 있음")
