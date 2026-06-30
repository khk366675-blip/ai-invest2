"""Refresh the Dashboard Operation Board from current source-of-truth files."""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from typing import Any, Callable

from operations.cleanup_generated import cleanup_generated_artifacts


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _step_summary(result: Any) -> dict:
    if not isinstance(result, dict):
        return {}
    if isinstance(result.get("summary"), dict):
        return result["summary"]
    keys = [
        "candidate_count",
        "include_count",
        "watchlist_count",
        "data_required_count",
        "exclude_count",
        "effective_market_regime",
    ]
    return {key: result[key] for key in keys if key in result}


def _step_warnings(result: Any) -> list[str]:
    if not isinstance(result, dict):
        return []
    warnings = result.get("warnings") or []
    if isinstance(warnings, list):
        return [str(w) for w in warnings if str(w).strip()]
    return [str(warnings)]


def _step_metadata(result: Any) -> dict:
    """Step 결과에서 경량 메타데이터만 추출 (대용량 데이터 전체 저장 방지)."""
    if not isinstance(result, dict):
        return {}
    keys = [
        "deleted_count", "existing_count",
        "file_path", "json_report_path",
        "effective_market_regime", "mode",
    ]
    meta = {}
    for key in keys:
        if key in result:
            val = result[key]
            if isinstance(val, (str, int, float, bool)) or val is None:
                meta[key] = val
    # summary가 있으면 숫자 요약만 포함
    summary = result.get("summary")
    if isinstance(summary, dict):
        for k, v in summary.items():
            if isinstance(v, (int, float, bool)) or v is None:
                meta.setdefault(k, v)
    return meta


def _run_step(name: str, func: Callable[[], Any], steps: dict, warnings: list[str]) -> Any:
    t0 = time.monotonic()
    try:
        result = func()
        duration = round(time.monotonic() - t0, 3)
        step_warnings = _step_warnings(result)
        steps[name] = {
            "status": "ok",
            "duration_seconds": duration,
            "warnings": step_warnings,
            "error": None,
            "metadata": _step_metadata(result),
        }
        warnings.extend(f"{name}: {w}" for w in step_warnings)
        return result
    except Exception as exc:
        duration = round(time.monotonic() - t0, 3)
        message = f"{name} failed: {exc}"
        steps[name] = {
            "status": "error",
            "duration_seconds": duration,
            "warnings": [],
            "error": str(exc),
            "metadata": {},
        }
        warnings.append(message)
        return None


def _overall_status(steps: dict) -> str:
    """Step 결과들로 전체 실행 상태 판정."""
    error_count = sum(1 for s in steps.values() if s.get("status") == "error")
    ok_count = sum(1 for s in steps.values() if s.get("status") in ("ok", "warning"))
    warning_count = sum(len(s.get("warnings") or []) for s in steps.values())

    if error_count == 0 and warning_count == 0:
        return "ok"
    if error_count == 0 and warning_count > 0:
        return "warning"
    if error_count > 0 and ok_count > 0:
        return "partial"
    return "error"


# upstream 실패 시 downstream에 남길 의존성 경고 규칙
_DEPENDENCY_RULES: list[tuple[str, str]] = [
    (
        "portfolio_update",
        "news_impacts/action_queue may use stale candidate/portfolio inputs",
    ),
    (
        "news_sources",
        "news_impacts may miss source updates",
    ),
    (
        "market_snapshot",
        "dashboard market context may be stale/fallback",
    ),
]


def _dependency_warnings(steps: dict) -> list[str]:
    result = []
    for failed_step, msg in _DEPENDENCY_RULES:
        if steps.get(failed_step, {}).get("status") == "error":
            result.append(f"{failed_step} failed; {msg}")
    return result


def _write_run_status(run_status: dict) -> None:
    try:
        from config import REFRESH_BOARD_STATUS_JSON_PATH
        REFRESH_BOARD_STATUS_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
        REFRESH_BOARD_STATUS_JSON_PATH.write_text(
            json.dumps(run_status, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:
        print(f"[refresh_board] WARNING: run_status 저장 실패: {exc}")


def refresh_board(cleanup_first: bool = False, market_regime: str = "auto") -> dict:
    steps: dict[str, dict] = {}
    warnings: list[str] = []
    total_start = time.monotonic()
    cleanup_result = None

    if cleanup_first:
        t0 = time.monotonic()
        try:
            cleanup_result = cleanup_generated_artifacts(dry_run=False)
            duration = round(time.monotonic() - t0, 3)
            cleanup_warnings = _step_warnings(cleanup_result)
            steps["cleanup_generated"] = {
                "status": "ok" if not cleanup_warnings else "warning",
                "duration_seconds": duration,
                "warnings": cleanup_warnings,
                "error": None,
                "metadata": {
                    "existing_count": cleanup_result.get("existing_count", 0),
                    "deleted_count": len(cleanup_result.get("deleted") or []),
                },
            }
            warnings.extend(f"cleanup_generated: {w}" for w in cleanup_warnings)
        except Exception as exc:
            duration = round(time.monotonic() - t0, 3)
            steps["cleanup_generated"] = {
                "status": "error",
                "duration_seconds": duration,
                "warnings": [],
                "error": str(exc),
                "metadata": {},
            }
            warnings.append(f"cleanup_generated failed: {exc}")

    from events.calendar import write_upcoming_events
    from insights.action_queue import write_action_queue
    from insights.news_impact import write_news_impacts
    from insights.news_sources.collector import write_news_source_items
    from market.snapshot import write_market_snapshot
    from portfolio.update import update_portfolio

    _run_step(
        "portfolio_update",
        lambda: update_portfolio(market_regime=market_regime),
        steps,
        warnings,
    )
    _run_step("market_snapshot", write_market_snapshot, steps, warnings)
    _run_step("upcoming_events", write_upcoming_events, steps, warnings)
    _run_step("news_sources", write_news_source_items, steps, warnings)
    _run_step("news_impacts", write_news_impacts, steps, warnings)
    _run_step("action_queue", write_action_queue, steps, warnings)

    total_duration = round(time.monotonic() - total_start, 3)

    status = _overall_status(steps)
    dep_warnings = _dependency_warnings(steps)
    failed_steps = [n for n, s in steps.items() if s.get("status") == "error"]
    error_count = len(failed_steps)
    ok_count = sum(1 for s in steps.values() if s.get("status") in ("ok", "warning"))
    total_warning_count = sum(len(s.get("warnings") or []) for s in steps.values())

    run_status = {
        "generated_at": _now_iso(),
        "status": status,
        "summary": {
            "total_steps": len(steps),
            "ok_count": ok_count,
            "error_count": error_count,
            "warning_count": total_warning_count,
            "duration_seconds": total_duration,
            "failed_steps": failed_steps,
        },
        "dependency_warnings": dep_warnings,
        "steps": steps,
    }

    _write_run_status(run_status)

    return {
        "generated_at": run_status["generated_at"],
        "cleanup_first": cleanup_first,
        "market_regime": market_regime,
        "cleanup": cleanup_result,
        "steps": steps,
        "warnings": warnings,
        "run_status": run_status,
    }


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Refresh Dashboard Operation Board artifacts")
    parser.add_argument("--cleanup-generated", action="store_true", help="Delete generated artifacts before refresh")
    parser.add_argument("--market-regime", default="auto", choices=["auto", "neutral", "risk_on", "risk_off"])
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    result = refresh_board(cleanup_first=args.cleanup_generated, market_regime=args.market_regime)
    rs = result.get("run_status", {})
    print(f"generated_at: {result['generated_at']}")
    print(f"status: {rs.get('status', 'unknown')}")
    for name, step in result["steps"].items():
        err = f" error={step['error']}" if step.get("error") else ""
        dur = f" ({step.get('duration_seconds', 0):.2f}s)"
        print(f"  {name}: {step['status']}{dur}{err}")
        for w in step.get("warnings") or []:
            print(f"    [WARN] {w}")
    for dw in rs.get("dependency_warnings") or []:
        print(f"  [DEP] {dw}")


if __name__ == "__main__":
    main()
