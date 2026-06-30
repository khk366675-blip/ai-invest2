"""Small runner for Radar scripts.

By default, ``--radar all`` keeps the existing conservative behavior and runs
only Radar A-D. Radar F is high-risk discovery and runs only when explicitly
requested with ``--radar F`` or ``--include-high-risk``.
"""

from __future__ import annotations

import argparse
import csv
import os
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

import config


ROOT = Path(__file__).resolve().parent
RADAR_SCRIPTS = {
    "A": ROOT / "Radar_A.py",
    "B": ROOT / "Radar_B.py",
    "C": ROOT / "Radar_C.py",
    "D": ROOT / "Radar_D.py",
    "E": ROOT / "Radar_E.py",
    "F": ROOT / "Radar_F.py",
}
DEFAULT_ALL_RADARS = ("A", "B", "C", "D")
SUMMARY_RADARS = ("A", "B", "C", "D", "E", "F")
# RADAR-QUALITY-001: Radar B/C는 DART 73개 종목 추출 + Z-score 계산에 2~5분 소요.
# 이전 default 120s는 CSV 저장 직전 timeout으로 데이터 손실 유발. 기본값 600s로 상향.
RADAR_TIMEOUT_SEC = int(os.getenv("RADAR_TIMEOUT_SEC", "600"))
RADAR_TITLES = {
    "A": "시장 주도주 / 추세 돌파 후보",
    "B": "중소형 가치·품질 후보",
    "C": "대형 구조 성장 후보",
    "D": "Smart Money 이상 징후 후보",
    "E": "Turnaround Optionality Candidate",
    "F": "Early Growth Candidate",
}
RADAR_DESCRIPTIONS = {
    "A": "가격·거래대금 흐름 기준 시장 주도력/추세 돌파 검토 후보",
    "B": "중소형 가치·품질 검토 후보",
    "C": "대형 구조 성장 검토 후보",
    "D": "Smart Money 수급/거래대금 이상 징후 후보",
    "E": "낙폭 회복/턴어라운드 high-risk 발견 후보",
    "F": "초기 성장/Emerging Compounder high-risk 발견 후보",
}


def resolve_radars(radar: str, include_high_risk: bool = False) -> list[str]:
    selected = radar.upper()
    if selected == "ALL":
        radars = list(DEFAULT_ALL_RADARS)
        if include_high_risk:
            radars.extend(["E", "F"])
        return radars
    if selected not in RADAR_SCRIPTS:
        raise ValueError(f"unknown radar: {radar}")
    return [selected]


def run_selected_radars(radars: list[str]) -> list[str]:
    warnings: list[str] = []
    for radar in radars:
        script = RADAR_SCRIPTS[radar]
        if not script.exists():
            raise FileNotFoundError(script)
        try:
            try:
                subprocess.run([sys.executable, str(script)], cwd=ROOT, check=True, timeout=RADAR_TIMEOUT_SEC)
            except TypeError as exc:
                if "timeout" not in str(exc):
                    raise
                subprocess.run([sys.executable, str(script)], cwd=ROOT, check=True)
        except subprocess.TimeoutExpired:
            # RADAR-QUALITY-001: timeout 시 CSV가 이미 저장되어 있을 가능성 체크.
            # 일부 Radar(B/C 등)는 데이터 추출 직후 CSV 저장 → timeout이 save 직전·직후
            # 사이에 떨어지면 partial success 또는 데이터 손실. 이를 가시화.
            csv_path = config.RADAR_PATH / f"오늘의후보_{radar}.csv"
            csv_exists = csv_path.exists()
            csv_fresh = (
                csv_exists
                and (datetime.now().timestamp() - csv_path.stat().st_mtime) < RADAR_TIMEOUT_SEC + 60
            )
            if csv_fresh:
                message = (
                    f"Radar {radar} timed out after {RADAR_TIMEOUT_SEC}s but CSV exists "
                    f"(possibly partial); inspect {csv_path.name}."
                )
            else:
                message = (
                    f"Radar {radar} timed out after {RADAR_TIMEOUT_SEC}s and no fresh CSV — "
                    f"data may be lost. Re-run with longer RADAR_TIMEOUT_SEC."
                )
            print(f"[WARN] {message}")
            warnings.append(message)
        except subprocess.CalledProcessError as exc:
            message = f"Radar {radar} failed with exit code {exc.returncode}; continuing with remaining radars."
            print(f"[WARN] {message}")
            warnings.append(message)
    return warnings


def build_radar_summary(radar_dir: Path | None = None, execution_warnings: list[str] | None = None) -> str:
    target_dir = radar_dir or config.RADAR_PATH
    by_radar = {radar: _read_radar_csv(target_dir / f"오늘의후보_{radar}.csv") for radar in SUMMARY_RADARS}

    # Determine included vs missing/stale radars based on CSV file presence and mtime
    included_radars: list[str] = []
    missing_or_stale_radars: list[str] = []
    _STALE_SECONDS = 86400
    for radar in SUMMARY_RADARS:
        csv_path = target_dir / f"오늘의후보_{radar}.csv"
        if csv_path.exists():
            age = datetime.now().timestamp() - csv_path.stat().st_mtime
            if age > _STALE_SECONDS:
                missing_or_stale_radars.append(f"Radar {radar} (stale, {int(age / 3600)}h old)")
            else:
                included_radars.append(radar)
        else:
            missing_or_stale_radars.append(f"Radar {radar} (file missing)")

    generated_at = datetime.now().isoformat(timespec="seconds")

    lines: list[str] = [
        "# 오늘의 Radar 후보 요약",
        "",
        f"generated_at: {generated_at}",
        f"included_radars: {', '.join(included_radars) if included_radars else 'none'}",
        f"missing_or_stale_radars: {', '.join(missing_or_stale_radars) if missing_or_stale_radars else 'none'}",
        "",
        f"생성일: {date.today().isoformat()}",
        "",
        "## 전체 요약",
        "",
        "| Radar | 후보 수 | pipeline 후보 수 | 설명 |",
        "|---|---:|---:|---|",
    ]
    for radar in SUMMARY_RADARS:
        rows = by_radar[radar]
        lines.append(
            f"| Radar {radar} | {len(rows)} | {_pipeline_candidate_count(radar, rows)} | {_md_cell(RADAR_DESCRIPTIONS[radar])} |"
        )

    for radar in SUMMARY_RADARS:
        lines.extend([
            "",
            f"## Radar {radar} - {RADAR_TITLES[radar]}",
            "",
            "| 번호 | 종목 | 선별 기준 점수 | 검토 태그 | 핵심 근거 |",
            "|---:|---|---:|---|---|",
        ])
        rows = by_radar[radar]
        if not rows:
            lines.append("| - | 후보 없음 | - | - | - |")
            continue
        for idx, row in enumerate(rows, start=1):
            lines.append(
                "| {rank} | {name} | {score} | {next_step} | {reason} |".format(
                    rank=idx,
                    name=_md_cell(_stock_label(row)),
                    score=_md_cell(_score_value(row)),
                    next_step=_md_cell(_next_step(radar, row)),
                    reason=_md_cell(_reason_value(radar, row)),
                )
            )

    pipeline_rows = _pipeline_rows(by_radar)
    lines.extend([
        "",
        "## Pipeline 우선 후보",
        "",
        "| 종목 | Radar | 선별 기준 점수 | 검토 태그 | 이유 |",
        "|---|---|---:|---|---|",
    ])
    if not pipeline_rows:
        lines.append("| 후보 없음 | - | - | - | - |")
    else:
        for radar, row in pipeline_rows:
            lines.append(
                "| {name} | Radar {radar} | {score} | {next_step} | {reason} |".format(
                    name=_md_cell(_stock_label(row)),
                    radar=radar,
                    score=_md_cell(_score_value(row)),
                    next_step=_md_cell(_next_step(radar, row)),
                    reason=_md_cell(_reason_value(radar, row)),
                )
            )

    if execution_warnings:
        lines.extend(["", "## 실행 경고", ""])
        for warning in execution_warnings:
            lines.append(f"- {warning}")

    return "\n".join(lines) + "\n"


def write_radar_summary(
    radar_dir: Path | None = None,
    output_path: Path | None = None,
    execution_warnings: list[str] | None = None,
) -> Path:
    target_dir = radar_dir or config.RADAR_PATH
    path = output_path or config.RADAR_SUMMARY_MD
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_radar_summary(target_dir, execution_warnings=execution_warnings), encoding="utf-8")
    return path


def _read_radar_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    except Exception:
        return []


def _pipeline_candidate_count(radar: str, rows: list[dict]) -> int:
    if radar not in ("E", "F"):
        return len(rows)
    return sum(1 for row in rows if _is_pipeline_candidate(radar, row))


def _pipeline_rows(by_radar: dict[str, list[dict]]) -> list[tuple[str, dict]]:
    out: list[tuple[str, dict]] = []
    for radar in SUMMARY_RADARS:
        for row in by_radar.get(radar, []):
            if _is_pipeline_candidate(radar, row):
                out.append((radar, row))
    out.sort(key=lambda item: _score_float(item[1]), reverse=True)
    return out


def _is_pipeline_candidate(radar: str, row: dict) -> bool:
    if radar not in ("E", "F"):
        return True
    return _truthy(_first(row, ["needs_pipeline"])) or _first(row, ["recommended_next_step"]) == "pipeline_candidate"


def _stock_label(row: dict) -> str:
    code = _first(row, ["code", "종목코드"])
    name = _first(row, ["name", "종목명"])
    if code and name:
        return f"{name} ({code})"
    return name or code or "-"


def _score_value(row: dict) -> str:
    score = _first(row, [
        "radar_f_score",
        "score",
        "total_score",
        "final_score",
        "conviction_score",
        "z_score",
        "Z-Score",
        "Z_Score",
        "점수",
    ])
    return score or "-"


def _score_float(row: dict) -> float:
    try:
        return float(_score_value(row).replace(",", ""))
    except ValueError:
        return 0.0


def _next_step(radar: str, row: dict) -> str:
    value = _first(row, ["recommended_next_step", "next_step", "다음 단계", "추천 다음 단계"])
    if value:
        return value
    if radar == "F" and _truthy(_first(row, ["needs_pipeline"])):
        return "pipeline_candidate"
    return "pipeline_candidate"


def _reason_value(radar: str, row: dict) -> str:
    if radar in ("E", "F"):
        reason = _first(row, ["recent_positive_events", "key_recovery_signals", "score_signals", "label", "missing_data"])
        if radar == "F":
            guard_note = _radar_f_match_guard_note(row)
            if guard_note:
                reason = f"{reason} / {guard_note}" if reason else guard_note
        if reason:
            return reason
    return _first(row, [
        "key_signals",
        "reason",
        "reasons",
        "핵심 근거",
        "통과엔진_목록",
        "engines_passed",
        "label",
    ]) or "-"


def _radar_f_match_guard_note(row: dict) -> str:
    status = _first(row, ["event_match_status"])
    rejected = _first(row, ["rejected_event_count"])
    low = _first(row, ["low_confidence_event_count"])
    rejected_count = int(float(rejected or 0)) if str(rejected or "").replace(".", "", 1).isdigit() else 0
    low_count = int(float(low or 0)) if str(low or "").replace(".", "", 1).isdigit() else 0
    if status in {"weak", "rejected", "mixed"} or rejected_count or low_count:
        return f"[매칭 재검증 필요] event_match_status={status or 'unknown'}, rejected_event_count={rejected_count}, low_confidence_event_count={low_count}"
    return ""


def _first(row: dict, keys: list[str]) -> str:
    for key in keys:
        value = str(row.get(key, "") or "").strip()
        if value:
            return value
    return ""


def _truthy(value: str) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "y"}


def _md_cell(value: object) -> str:
    text = str(value if value is not None else "").replace("\n", " ").replace("\r", " ").strip()
    text = text.replace("|", "\\|")
    return text or "-"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Radar screeners")
    parser.add_argument("--radar", choices=["A", "B", "C", "D", "E", "F", "all"], default="all")
    parser.add_argument(
        "--include-high-risk",
        action="store_true",
        help="Include Radar_F when --radar all is used",
    )
    parser.add_argument(
        "--summary-only",
        action="store_true",
        help="Only rebuild 오늘의후보_요약.md from existing Radar CSV files",
    )
    args = parser.parse_args()

    if not args.summary_only:
        radars = resolve_radars(args.radar, args.include_high_risk)
        execution_warnings = run_selected_radars(radars)
    else:
        execution_warnings = []
    path = (
        write_radar_summary(execution_warnings=execution_warnings)
        if execution_warnings
        else write_radar_summary()
    )
    print(f"Radar summary -> {path}")


if __name__ == "__main__":
    main()
