"""Daily history snapshots for operation-board artifacts.

The snapshot process is copy-only. It never deletes source files and excludes
user-private state, DB files, and cache directories by default.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from datetime import date, datetime
from pathlib import Path
from typing import Any

from config import DATA_DIR, HISTORY_DIR, RADAR_PATH

RADAR_FILENAMES = [
    "오늘의후보_요약.md",
    "오늘의후보_A.csv",
    "오늘의후보_B.csv",
    "오늘의후보_C.csv",
    "오늘의후보_D.csv",
    "오늘의후보_E.csv",
    "오늘의후보_F.csv",
]

OPERATION_BOARD_JSON_FILES = [
    "candidate_registry.csv",
    "market_snapshot.json",
    "upcoming_events.json",
    "news_impacts.json",
    "action_queue.json",
    "news_source_items.json",
    "news_source_status.json",
    "portfolio_manager_report.json",
]

OPERATION_BOARD_MARKDOWN_FILES = [
    "market_snapshot.md",
    "upcoming_events.md",
    "news_impacts.md",
    "action_queue.md",
    "portfolio_manager_report.md",
]

PRIVATE_FILES = [
    "portfolio_positions.csv",
]

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _today_iso() -> str:
    return date.today().isoformat()


def _valid_date(value: str) -> bool:
    if not DATE_RE.match(value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _target(source_path: Path, relative_snapshot_path: str, group: str, private: bool = False) -> dict[str, Any]:
    return {
        "source_path": Path(source_path),
        "relative_snapshot_path": relative_snapshot_path.replace("\\", "/"),
        "group": group,
        "private": private,
    }


def list_snapshot_targets(include_positions: bool = False, include_markdown: bool = True) -> list[dict]:
    targets: list[dict] = []

    for filename in RADAR_FILENAMES:
        targets.append(_target(Path(RADAR_PATH) / filename, f"radar/{filename}", "radar"))

    for filename in OPERATION_BOARD_JSON_FILES:
        targets.append(_target(Path(DATA_DIR) / filename, f"operation_board/{filename}", "operation_board"))

    if include_markdown:
        for filename in OPERATION_BOARD_MARKDOWN_FILES:
            targets.append(_target(Path(DATA_DIR) / filename, f"operation_board/{filename}", "operation_board"))

    if include_positions:
        for filename in PRIVATE_FILES:
            targets.append(_target(Path(DATA_DIR) / filename, f"private/{filename}", "private", private=True))

    return targets


def _snapshot_dir(snapshot_date: str) -> Path:
    return Path(HISTORY_DIR) / snapshot_date


def _is_safe_snapshot_dir(snapshot_dir: Path, snapshot_date: str) -> bool:
    if snapshot_dir.name != snapshot_date:
        return False
    try:
        return snapshot_dir.parent.resolve() == Path(HISTORY_DIR).resolve()
    except Exception:
        return False


def _sha256(path: Path, warnings: list[str]) -> str:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except Exception as exc:
        warnings.append(f"sha256 failed for {path}: {exc}")
        return ""


def _copy_target(target: dict, snapshot_dir: Path, warnings: list[str]) -> dict[str, Any]:
    source_path = Path(target["source_path"])
    rel_path = str(target["relative_snapshot_path"])
    dest_path = snapshot_dir / rel_path
    record = {
        "source_path": str(source_path),
        "relative_snapshot_path": rel_path.replace("\\", "/"),
        "exists": source_path.exists() and source_path.is_file(),
        "copied": False,
        "size_bytes": 0,
        "sha256": "",
    }

    if not record["exists"]:
        warnings.append(f"missing snapshot source: {source_path}")
        return record

    try:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, dest_path)
        record["copied"] = True
        record["size_bytes"] = dest_path.stat().st_size
        record["sha256"] = _sha256(dest_path, warnings)
    except Exception as exc:
        record["error"] = str(exc)
        warnings.append(f"copy failed for {source_path}: {exc}")
    return record


def build_snapshot_manifest(snapshot_dir: Path, copied_files: list[dict], warnings: list[str]) -> dict:
    snapshot_date = snapshot_dir.name
    return {
        "generated_at": _now_iso(),
        "snapshot_date": snapshot_date,
        "source": "history.snapshot",
        "include_positions": any(str(file.get("relative_snapshot_path", "")).startswith("private/") for file in copied_files),
        "include_markdown": any(str(file.get("relative_snapshot_path", "")).endswith(".md") for file in copied_files),
        "files": copied_files,
        "summary": {
            "target_count": len(copied_files),
            "copied_count": sum(1 for file in copied_files if file.get("copied") is True),
            "missing_count": sum(1 for file in copied_files if file.get("exists") is False),
            "error_count": sum(1 for file in copied_files if file.get("error")),
        },
        "warnings": list(warnings),
    }


def save_daily_snapshot(
    snapshot_date: str | None = None,
    include_positions: bool = False,
    overwrite: bool = False,
    include_markdown: bool = True,
) -> dict:
    safe_date = snapshot_date or _today_iso()
    warnings: list[str] = []

    if not _valid_date(safe_date):
        return {
            "status": "error",
            "snapshot_date": safe_date,
            "snapshot_dir": "",
            "warnings": [f"snapshot_date must be YYYY-MM-DD: {safe_date}"],
        }

    snapshot_dir = _snapshot_dir(safe_date)
    if not _is_safe_snapshot_dir(snapshot_dir, safe_date):
        return {
            "status": "error",
            "snapshot_date": safe_date,
            "snapshot_dir": str(snapshot_dir),
            "warnings": ["unsafe snapshot directory"],
        }

    if snapshot_dir.exists() and not overwrite:
        return {
            "status": "exists",
            "snapshot_date": safe_date,
            "snapshot_dir": str(snapshot_dir),
            "warnings": [f"snapshot already exists: {snapshot_dir}; use --overwrite to replace files"],
        }

    targets = list_snapshot_targets(include_positions=include_positions, include_markdown=include_markdown)
    snapshot_dir.mkdir(parents=True, exist_ok=True)

    file_records = [_copy_target(target, snapshot_dir, warnings) for target in targets]
    manifest = build_snapshot_manifest(snapshot_dir, file_records, warnings)
    manifest["include_positions"] = include_positions
    manifest["include_markdown"] = include_markdown
    manifest_path = snapshot_dir / "manifest.json"

    try:
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as exc:
        warnings.append(f"manifest write failed: {exc}")
        manifest["warnings"] = warnings
        manifest["summary"]["error_count"] += 1

    return {
        "status": "ok",
        "snapshot_date": safe_date,
        "snapshot_dir": str(snapshot_dir),
        "manifest_path": str(manifest_path),
        "manifest": manifest,
        "warnings": warnings,
    }


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Save daily ai-invest history snapshots")
    subparsers = parser.add_subparsers(dest="command")

    save_parser = subparsers.add_parser("save", help="Save a daily snapshot")
    save_parser.add_argument("--date", dest="snapshot_date", default=None, help="Snapshot date in YYYY-MM-DD")
    save_parser.add_argument("--include-positions", action="store_true", help="Include user-private portfolio_positions.csv")
    save_parser.add_argument("--overwrite", action="store_true", help="Overwrite files in an existing date snapshot")
    save_parser.add_argument("--no-markdown", action="store_true", help="Skip markdown artifacts")

    list_parser = subparsers.add_parser("list-targets", help="List snapshot targets")
    list_parser.add_argument("--include-positions", action="store_true")
    list_parser.add_argument("--no-markdown", action="store_true")
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    command = args.command or "save"
    if command == "list-targets":
        targets = list_snapshot_targets(
            include_positions=args.include_positions,
            include_markdown=not args.no_markdown,
        )
        for target in targets:
            print(f"{target['relative_snapshot_path']} <- {target['source_path']}")
        return

    result = save_daily_snapshot(
        snapshot_date=getattr(args, "snapshot_date", None),
        include_positions=getattr(args, "include_positions", False),
        overwrite=getattr(args, "overwrite", False),
        include_markdown=not getattr(args, "no_markdown", False),
    )
    print(f"status: {result['status']}")
    print(f"snapshot_date: {result.get('snapshot_date', '')}")
    print(f"snapshot_dir: {result.get('snapshot_dir', '')}")
    manifest = result.get("manifest") or {}
    if manifest:
        print(f"summary: {manifest.get('summary', {})}")
    for warning in result.get("warnings") or []:
        print(f"[WARN] {warning}")


if __name__ == "__main__":
    main()
