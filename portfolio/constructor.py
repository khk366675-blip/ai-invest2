"""Rule-based input report for future Portfolio Constructor AI.

This module prepares source material for a later portfolio construction step.
It does not call an LLM, optimize weights, trade, or connect to brokerage
accounts.
"""

from __future__ import annotations

import argparse
import csv
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

import yaml

from config import (
    ASSET_UNIVERSE_CSV,
    CANDIDATE_REGISTRY_CSV,
    MACRO_SNAPSHOT_PATH,
    PORTFOLIO_CONSTRUCTOR_INPUT_PATH,
)


MACRO_REGIMES = {"risk_on", "neutral", "risk_off"}
TREND_VALUES = {"up", "sideways", "down"}
VIEW_VALUES = {"rising", "stable", "falling"}
GLOBAL_RISK_VALUES = {"low", "medium", "high"}

UNIVERSE_FIELDS = [
    "asset_type",
    "ticker",
    "name",
    "sector",
    "theme",
    "risk_level",
    "liquidity",
    "currency",
    "role",
    "enabled",
]


def load_macro_snapshot(path: Path | None = None) -> dict:
    target = path or MACRO_SNAPSHOT_PATH
    if not target.exists():
        return {}
    data = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    return _normalize_macro(data)


def load_asset_universe(path: Path | None = None) -> list[dict]:
    target = path or ASSET_UNIVERSE_CSV
    if not target.exists():
        return []
    with target.open("r", encoding="utf-8-sig", newline="") as f:
        return [_normalize_universe_row(row) for row in csv.DictReader(f) if _is_enabled(row.get("enabled"))]


def load_candidate_registry(path: Path | None = None) -> list[dict]:
    target = path or CANDIDATE_REGISTRY_CSV
    if not target.exists():
        return []
    with target.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def build_constructor_input(
    macro: dict,
    universe: list[dict],
    candidates: list[dict],
    starting_cash_pct: float = 100.0,
) -> str:
    market_regime = str(macro.get("market_regime") or "neutral")
    today = datetime.now().strftime("%Y-%m-%d")
    return "\n".join(
        [
            "# Portfolio Constructor Input",
            "",
            f"생성일: {today}",
            f"starting_cash_pct: {_fmt_number(starting_cash_pct)}%",
            f"시장국면: {market_regime}",
            "",
            "## 1. Macro Snapshot",
            "",
            _render_macro_snapshot(macro),
            "",
            "## 2. Allowed Asset Universe",
            "",
            _render_asset_universe(universe),
            "",
            "## 3. Candidate Summary",
            "",
            _render_candidate_summary(candidates),
            "",
            "## 4. Sector / Theme Opportunities",
            "",
            _render_opportunities(candidates, universe),
            "",
            "## 5. Construction Constraints",
            "",
            _render_constraints(),
            "",
        ]
    )


def write_constructor_input(report: str, path: Path | None = None) -> None:
    target = path or PORTFOLIO_CONSTRUCTOR_INPUT_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report, encoding="utf-8")


def _normalize_macro(data: dict) -> dict:
    macro = dict(data)
    macro["market_regime"] = _choice(macro.get("market_regime"), MACRO_REGIMES, "neutral")
    macro["kospi_trend"] = _choice(macro.get("kospi_trend"), TREND_VALUES, "")
    macro["kosdaq_trend"] = _choice(macro.get("kosdaq_trend"), TREND_VALUES, "")
    macro["usdkrw_view"] = _choice(macro.get("usdkrw_view"), VIEW_VALUES, "")
    macro["interest_rate_view"] = _choice(macro.get("interest_rate_view"), VIEW_VALUES, "")
    macro["inflation_view"] = _choice(macro.get("inflation_view"), VIEW_VALUES, "")
    macro["global_risk"] = _choice(macro.get("global_risk"), GLOBAL_RISK_VALUES, "")
    notes = macro.get("notes")
    if isinstance(notes, list):
        macro["notes"] = [str(note).strip() for note in notes if str(note).strip()]
    elif notes:
        macro["notes"] = [str(notes).strip()]
    else:
        macro["notes"] = []
    return macro


def _normalize_universe_row(row: dict) -> dict[str, str]:
    normalized = {field: str(row.get(field, "") or "").strip() for field in UNIVERSE_FIELDS}
    normalized["asset_type"] = normalized["asset_type"].lower()
    normalized["risk_level"] = normalized["risk_level"].lower()
    normalized["liquidity"] = normalized["liquidity"].lower()
    normalized["currency"] = normalized["currency"].upper()
    normalized["enabled"] = str(_is_enabled(normalized["enabled"])).lower()
    return normalized


def _is_enabled(value: object) -> bool:
    return str(value or "").strip().lower() in {"true", "1", "yes", "y", "enabled"}


def _choice(value: object, allowed: set[str], default: str) -> str:
    text = str(value or "").strip()
    return text if text in allowed else default


def _render_macro_snapshot(macro: dict) -> str:
    lines = [
        f"- date: {_cell(macro.get('date'))}",
        f"- market_regime: {_cell(macro.get('market_regime'))}",
        f"- kospi_trend: {_cell(macro.get('kospi_trend'))}",
        f"- kosdaq_trend: {_cell(macro.get('kosdaq_trend'))}",
        f"- usdkrw_view: {_cell(macro.get('usdkrw_view'))}",
        f"- interest_rate_view: {_cell(macro.get('interest_rate_view'))}",
        f"- inflation_view: {_cell(macro.get('inflation_view'))}",
        f"- global_risk: {_cell(macro.get('global_risk'))}",
        "- notes:",
    ]
    notes = macro.get("notes") or []
    if notes:
        lines.extend(f"  - {_cell(note)}" for note in notes)
    else:
        lines.append("  - 없음")
    return "\n".join(lines)


def _render_asset_universe(universe: list[dict]) -> str:
    lines = [
        "| 자산 | 유형 | 섹터 | 테마 | 위험도 | 역할 |",
        "|---|---|---|---|---|---|",
    ]
    for row in universe:
        lines.append(
            f"| {_cell(row.get('name') or row.get('ticker'))} | {_cell(row.get('asset_type'))} | "
            f"{_cell(row.get('sector'))} | {_cell(row.get('theme'))} | {_cell(row.get('risk_level'))} | "
            f"{_cell(row.get('role'))} |"
        )
    return "\n".join(lines)


def _render_candidate_summary(candidates: list[dict]) -> str:
    lines = [
        "| 종목 | action | 관찰비중 | 품질 | 매력 | 리스크 | sector | theme |",
        "|---|---|---:|---:|---:|---:|---|---|",
    ]
    for row in candidates:
        label = _candidate_label(row)
        lines.append(
            f"| {_cell(label)} | {_cell(row.get('action'))} | {_fmt_pct(row.get('watch_weight_pct'))} | "
            f"{_score(row.get('quality_score'))} | {_score(row.get('investment_score'))} | "
            f"{_score(row.get('risk_score'))} | {_cell(row.get('sector'))} | {_cell(row.get('theme'))} |"
        )
    return "\n".join(lines)


def _render_opportunities(candidates: list[dict], universe: list[dict]) -> str:
    candidate_sectors = Counter(
        str(row.get("sector", "")).strip() for row in candidates if str(row.get("sector", "")).strip()
    )
    candidate_themes: Counter[str] = Counter()
    for row in candidates:
        candidate_themes.update(_split_multi(row.get("theme")))

    universe_sectors = Counter(
        str(row.get("sector", "")).strip() for row in universe if str(row.get("sector", "")).strip()
    )
    universe_themes: Counter[str] = Counter()
    for row in universe:
        universe_themes.update(_split_multi(row.get("theme")))

    lines = []
    all_sectors = sorted(set(candidate_sectors) | set(universe_sectors))
    for sector in all_sectors:
        if sector in {"cash"}:
            continue
        c_count = candidate_sectors.get(sector, 0)
        u_count = universe_sectors.get(sector, 0)
        lines.append(f"- sector {sector}: 후보 {c_count}개, universe 자산 {u_count}개")

    all_themes = sorted(set(candidate_themes) | set(universe_themes))
    for theme in all_themes:
        if theme in {"cash"}:
            continue
        c_count = candidate_themes.get(theme, 0)
        u_count = universe_themes.get(theme, 0)
        lines.append(f"- theme {theme}: 후보 {c_count}개, universe 자산 {u_count}개")

    if not lines:
        return "- 표시할 sector/theme 기회 없음"
    return "\n".join(lines)


def _render_constraints() -> str:
    return "\n".join(
        [
            "- watchlist는 실제 편입 금지",
            "- data_required는 실제 편입 금지",
            "- quality_score < 60 개별주는 실제 편입 금지",
            "- risk_score >= 70 개별주는 실제 편입 금지 또는 0.5% 이하",
            "- risk_off에서는 현금/헤지 비중 상향",
            "- 단일 개별주 기본 상한 5%",
            "- high-risk bucket 기본 상한 10%",
            "- 현금 최소 10%",
        ]
    )


def _split_multi(value: object) -> list[str]:
    text = str(value or "").strip()
    if not text:
        return []
    return [part.strip() for part in re.split(r"[;,]", text) if part.strip()]


def _candidate_label(row: dict) -> str:
    name = str(row.get("name", "") or "").strip()
    code = str(row.get("code", "") or "").strip()
    if name and code:
        return f"{name} ({code})"
    return name or code


def _parse_float(value: object) -> float:
    try:
        return float(str(value or "0").replace("%", "").replace(",", "").strip())
    except ValueError:
        return 0.0


def _fmt_number(value: object) -> str:
    return f"{_parse_float(value):.1f}"


def _fmt_pct(value: object) -> str:
    return f"{_parse_float(value):.1f}%"


def _score(value: object) -> str:
    text = str(value or "").strip()
    return f"{_parse_float(text):.0f}" if text else "-"


def _cell(value: object) -> str:
    text = "" if value is None else str(value).strip()
    text = text.replace("|", "/").replace("\n", " ")
    return text if text else "-"


def main() -> None:
    parser = argparse.ArgumentParser(description="Build/show Portfolio Constructor input report")
    sub = parser.add_subparsers(dest="command", required=True)

    build_p = sub.add_parser("build", help="Build data/portfolio_constructor_input.md")
    build_p.add_argument("--starting-cash", type=float, default=100.0)
    build_p.add_argument("--macro-path", type=Path, default=MACRO_SNAPSHOT_PATH)
    build_p.add_argument("--universe-path", type=Path, default=ASSET_UNIVERSE_CSV)
    build_p.add_argument("--candidate-path", type=Path, default=CANDIDATE_REGISTRY_CSV)
    build_p.add_argument("--output", type=Path, default=PORTFOLIO_CONSTRUCTOR_INPUT_PATH)

    show_p = sub.add_parser("show", help="Show generated Portfolio Constructor input")
    show_p.add_argument("--path", type=Path, default=PORTFOLIO_CONSTRUCTOR_INPUT_PATH)

    args = parser.parse_args()
    if args.command == "build":
        report = build_constructor_input(
            load_macro_snapshot(args.macro_path),
            load_asset_universe(args.universe_path),
            load_candidate_registry(args.candidate_path),
            starting_cash_pct=args.starting_cash,
        )
        write_constructor_input(report, args.output)
        print(f"wrote {args.output}")
    elif args.command == "show":
        if not args.path.exists():
            raise SystemExit(f"constructor input not found: {args.path}")
        print(args.path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
