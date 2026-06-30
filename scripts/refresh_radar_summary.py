#!/usr/bin/env python3
"""Refresh 오늘의후보_요약.md from existing Radar CSV files.

This script does NOT re-run Radar screeners. It only rebuilds the summary
Markdown file from the latest CSV outputs already present in RADAR_PATH.
"""

import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config
from run_radar import write_radar_summary, SUMMARY_RADARS

_STALE_SECONDS = 86400


def _check_missing_or_stale() -> list[str]:
    issues: list[str] = []
    for radar in SUMMARY_RADARS:
        csv_path = config.RADAR_PATH / f"오늘의후보_{radar}.csv"
        if not csv_path.exists():
            issues.append(f"Radar {radar} (missing)")
            continue
        age = datetime.now().timestamp() - csv_path.stat().st_mtime
        if age > _STALE_SECONDS:
            issues.append(f"Radar {radar} (stale, {int(age / 3600)}h old)")
    return issues


def main() -> int:
    try:
        issues = _check_missing_or_stale()
        path = write_radar_summary()
        if issues:
            print(f"[PARTIAL] Radar summary refreshed -> {path}")
            print(f"Missing or stale: {', '.join(issues)}")
        else:
            print(f"[OK] Radar summary refreshed -> {path}")
        return 0
    except Exception as exc:
        print(f"[FAIL] Failed to refresh Radar summary: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
