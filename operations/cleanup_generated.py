"""Cleanup utilities for generated operation-board artifacts.

This module never deletes user-private files, DB/cache files, or Obsidian
source files. Deletion happens only when dry_run=False or --apply is used.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from config import (
    ACTION_QUEUE_JSON_PATH,
    ACTION_QUEUE_MD_PATH,
    CANDIDATE_REGISTRY_CSV,
    MARKET_SNAPSHOT_JSON_PATH,
    MARKET_SNAPSHOT_MD_PATH,
    NEWS_IMPACTS_JSON_PATH,
    NEWS_IMPACTS_MD_PATH,
    NEWS_SOURCE_ITEMS_JSON_PATH,
    NEWS_SOURCE_STATUS_JSON_PATH,
    PORTFOLIO_REPORT_JSON_PATH,
    PORTFOLIO_REPORT_PATH,
    UPCOMING_EVENTS_JSON_PATH,
    UPCOMING_EVENTS_MD_PATH,
)


def list_generated_artifacts() -> list[Path]:
    return [
        Path(CANDIDATE_REGISTRY_CSV),
        Path(MARKET_SNAPSHOT_JSON_PATH),
        Path(MARKET_SNAPSHOT_MD_PATH),
        Path(UPCOMING_EVENTS_JSON_PATH),
        Path(UPCOMING_EVENTS_MD_PATH),
        Path(ACTION_QUEUE_JSON_PATH),
        Path(ACTION_QUEUE_MD_PATH),
        Path(NEWS_IMPACTS_JSON_PATH),
        Path(NEWS_IMPACTS_MD_PATH),
        Path(NEWS_SOURCE_ITEMS_JSON_PATH),
        Path(NEWS_SOURCE_STATUS_JSON_PATH),
        Path(PORTFOLIO_REPORT_JSON_PATH),
        Path(PORTFOLIO_REPORT_PATH),
    ]


def cleanup_generated_artifacts(dry_run: bool = True) -> dict:
    targets = list_generated_artifacts()
    existing = [path for path in targets if path.exists() and path.is_file()]
    deleted: list[str] = []
    warnings: list[str] = []

    if not dry_run:
        for path in existing:
            try:
                path.unlink()
                deleted.append(str(path))
            except Exception as exc:
                warnings.append(f"failed to delete {path}: {exc}")

    return {
        "dry_run": dry_run,
        "target_count": len(targets),
        "existing_count": len(existing),
        "targets": [str(path) for path in targets],
        "would_delete": [str(path) for path in existing] if dry_run else [],
        "deleted": deleted,
        "warnings": warnings,
    }


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Cleanup generated operation-board artifacts")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="List generated files without deleting them")
    group.add_argument("--apply", action="store_true", help="Delete generated files")
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    dry_run = not args.apply
    result = cleanup_generated_artifacts(dry_run=dry_run)
    print(f"dry_run: {result['dry_run']}")
    print(f"existing_count: {result['existing_count']}")
    key = "would_delete" if dry_run else "deleted"
    for path in result[key]:
        print(path)
    for warning in result["warnings"]:
        print(f"[WARN] {warning}")


if __name__ == "__main__":
    main()

