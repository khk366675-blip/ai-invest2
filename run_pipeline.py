"""
run_pipeline.py
---------------
전체 파이프라인 진입점.

실행 흐름:
  1. obsidian/reader.py  → RADAR_PATH에서 종목명 리스트 읽기
  2. stock_db/main.py    → 종목별 데이터 수집 + AI 분석
  3. obsidian/writer.py  → 결과를 Obsidian 노트로 저장

사용법:
  python run_pipeline.py                   # 최신 RADAR_PATH 자동 사용
  python run_pipeline.py --dry-run         # 종목 목록만 확인, 수집 안 함
  python run_pipeline.py --stocks 삼성전자 SK하이닉스   # 수동 지정
"""

import argparse
import sys
import time
from datetime import datetime

import config
from obsidian.reader import read_candidates
from obsidian.writer import save_stock_note, save_index_note
from stock_db.main   import build_one


# ── 출력 헬퍼 ──────────────────────────────────────────────────────────────

def _log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")

def _hr(char: str = "─", width: int = 56):
    print(char * width)


# ── 파이프라인 ─────────────────────────────────────────────────────────────

def run(stock_names: list[str], dry_run: bool = False) -> list[dict]:
    """
    종목 리스트를 받아 전체 파이프라인 실행.
    dry_run=True 이면 목록만 출력하고 실제 수집은 하지 않는다.
    """
    _hr("=")
    _log(f"ai-invest 파이프라인 시작")
    _log(f"대상 종목 {len(stock_names)}개: {stock_names}")
    _hr("=")

    if dry_run:
        _log("[DRY-RUN] 실제 수집은 하지 않습니다.")
        for i, name in enumerate(stock_names, 1):
            print(f"  {i:>2}. {name}")
        return []

    results   = []
    failed    = []
    started   = time.time()

    for i, name in enumerate(stock_names, 1):
        _hr()
        _log(f"[{i}/{len(stock_names)}] {name} 수집 시작")

        try:
            result = build_one(name)          # stock_db/main.py

            if result:
                save_stock_note(result)       # obsidian/writer.py
                results.append(result)
                _log(f"[{i}/{len(stock_names)}] {name} 완료")
            else:
                _log(f"[{i}/{len(stock_names)}] {name} 수집 실패 (결과 없음)")
                failed.append(name)

        except Exception as e:
            _log(f"[{i}/{len(stock_names)}] {name} 오류: {e}")
            failed.append(name)

    # 인덱스 노트는 모든 종목 완료 후 한 번만 생성
    if results:
        _hr()
        _log("Obsidian 인덱스 노트 생성 중...")
        save_index_note(stock_names, results)

    # 완료 요약
    elapsed = time.time() - started
    _hr("=")
    _log(f"파이프라인 완료 - {elapsed:.1f}초 소요")
    _log(f"성공: {len(results)}개  /  실패: {len(failed)}개")
    if failed:
        _log(f"실패 종목: {failed}")
    _log(f"Obsidian StockDB 경로: {config.OBSIDIAN_STOCKDB_DIR}")
    _hr("=")

    return results


# ── 진입점 ─────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="ai-invest 전체 파이프라인 실행"
    )
    parser.add_argument(
        "--stocks", nargs="+", metavar="종목명",
        help="수동으로 종목명 지정 (예: --stocks 삼성전자 SK하이닉스)"
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="종목 목록만 확인하고 실제 수집은 하지 않음"
    )
    parser.add_argument(
        "--skip-validate", action="store_true",
        help="config 검증 단계 스킵"
    )
    args = parser.parse_args()

    # 1. 설정 검증
    if not args.skip_validate:
        if not config.validate():
            _log("설정 오류로 종료합니다. .env 파일을 확인하세요.")
            sys.exit(1)

    # 2. 종목 리스트 확보
    if args.stocks:
        # 수동 지정
        stock_names = args.stocks
        _log(f"수동 지정 종목: {stock_names}")
    else:
        # RADAR_PATH에서 자동 읽기
        _log(f"RADAR_PATH 읽기: {config.RADAR_PATH}")
        try:
            stock_names = read_candidates(config.RADAR_PATH)
        except FileNotFoundError as e:
            _log(f"ERROR: {e}")
            _log("Radar_*.py 를 먼저 실행하거나 --stocks 로 종목을 직접 지정하세요.")
            sys.exit(1)

    if not stock_names:
        _log("종목 리스트가 비어 있습니다. 종료합니다.")
        sys.exit(0)

    # 3. 파이프라인 실행
    run(stock_names, dry_run=args.dry_run)


if __name__ == "__main__":
    main()