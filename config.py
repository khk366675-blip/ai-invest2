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
DART_API_KEY     = os.getenv("DART_API_KEY", "")
BOK_API_KEY      = os.getenv("BOK_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# 필수 키 누락 경고 (실행 중단은 하지 않음 — 모듈별로 처리)
_REQUIRED_KEYS = {
    "DART_API_KEY": DART_API_KEY,
    "ANTHROPIC_API_KEY": ANTHROPIC_API_KEY,
}
for _name, _val in _REQUIRED_KEYS.items():
    if not _val:
        print(f"[config] WARNING: {_name} 가 .env에 없습니다.")


# ── 경로 설정 ──────────────────────────────────────────────────────────────

# Radar가 종목후보 CSV 파일들을 저장하는 폴더 경로
# Radar_*.py 는 이 경로에 오늘의후보_*.csv 결과를 씁니다
RADAR_PATH = Path(
    os.getenv("RADAR_PATH", str(_ROOT / "data" / "radar_outputs"))
)

# Obsidian 저장 경로 (개별 종목 노트 및 인덱스 노트)
OBSIDIAN_PATH = Path(
    os.getenv("OBSIDIAN_PATH", str(Path.home() / "Documents" / "ObsidianVault" / "StockDB"))
)

# 하위 스크립트와의 호환성을 위해 이름 유지
OBSIDIAN_STOCKDB_DIR = OBSIDIAN_PATH

# 로컬 데이터 디렉터리
DATA_DIR  = _ROOT / "data"
CACHE_DIR = DATA_DIR / ".cache"
DB_PATH   = DATA_DIR / "stock_database.db"

# 필요한 디렉터리 자동 생성
for _dir in [DATA_DIR, CACHE_DIR, OBSIDIAN_STOCKDB_DIR]:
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