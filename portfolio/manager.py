"""Rule-based Portfolio Manager report.

The report combines candidate_registry.csv and portfolio_positions.csv into a
markdown briefing. It does not call an LLM, place trades, connect brokerage
accounts, or calculate optimal target weights.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Iterable

from config import (
    CANDIDATE_REGISTRY_CSV,
    PORTFOLIO_POSITIONS_PATH,
    PORTFOLIO_REPORT_PATH,
    PORTFOLIO_REPORT_JSON_PATH,
)
from portfolio.state import load_positions, summarize_portfolio


MARKET_REGIMES = {"risk_on", "neutral", "risk_off"}
ACTION_DESCRIPTIONS = {
    "include": "실제 편입 후보",
    "watchlist": "관찰 후보",
    "speculative_watch": "고위험 성장 옵션 관찰",
    "watch": "관찰 후보",
    "data_required": "데이터 보강 필요",
    "exclude": "제외",
}

RECOMMENDATIONS = {
    "include": "편입 검토",
    "starter": "소액 편입 검토",
    "watch": "관찰 유지",
    "data": "데이터 보강 필요",
    "exclude": "제외 유지",
    "cluster": "섹터/테마 과다로 보류",
    "cash": "현금 부족으로 보류",
}

_RISK_STOPWORDS = {
    "가능", "필요", "경우", "상황", "후보", "리스크", "검증", "확인", "여부", "현재",
    "추가", "관련", "변동", "미확인", "미검증", "불확실", "불확실성",
}


def load_candidate_registry(path: Path | None = None) -> list[dict]:
    target = path or CANDIDATE_REGISTRY_CSV
    if not target.exists():
        return []
    with target.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load_portfolio_positions(path: Path | None = None) -> list[dict]:
    return load_positions(path or PORTFOLIO_POSITIONS_PATH)


def write_portfolio_manager_report(report: str, path: Path | None = None) -> None:
    target = path or PORTFOLIO_REPORT_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report, encoding="utf-8")


def build_portfolio_manager_report(
    candidates: list[dict],
    positions: list[dict],
    market_regime: str = "neutral",
) -> str:
    if market_regime not in MARKET_REGIMES:
        raise ValueError(f"market_regime must be one of {sorted(MARKET_REGIMES)}")

    portfolio_summary = summarize_portfolio(positions)
    candidate_counts = _count_candidates(candidates)
    recommendations = [
        {**candidate, **_portfolio_gate(candidate, portfolio_summary, positions, market_regime)}
        for candidate in candidates
    ]

    today = datetime.now().strftime("%Y-%m-%d")
    return "\n".join([
        "# Portfolio Manager Report",
        "",
        f"생성일: {today}",
        f"시장 국면: {market_regime}",
        "",
        "## 1. 현재 포트폴리오 요약",
        "",
        _render_portfolio_summary(portfolio_summary),
        "",
        "## 2. 후보군 요약",
        "",
        _render_candidate_summary(candidate_counts),
        "",
        "## 3. 후보 상세",
        "",
        _render_candidate_detail(candidates),
        "",
        "## 4. 포트폴리오 관점 추천",
        "",
        _render_recommendations(recommendations),
        "",
        "## 5. 리스크 클러스터",
        "",
        _render_risk_clusters(candidates, positions),
        "",
        "## 6. 다음 리뷰 필요 종목",
        "",
        _render_next_reviews(candidates),
        "",
    ])


def _parse_float(value: object) -> float:
    try:
        return float(str(value or "0").replace("%", "").replace(",", "").strip())
    except ValueError:
        return 0.0


def _fmt_pct(value: object) -> str:
    return f"{_parse_float(value):.1f}%"


def _count_candidates(candidates: list[dict]) -> dict[str, int]:
    counts = {action: 0 for action in ACTION_DESCRIPTIONS}
    for candidate in candidates:
        action = str(candidate.get("action", "")).strip()
        if action in counts:
            counts[action] += 1
    return counts


def _render_portfolio_summary(summary: dict) -> str:
    lines = [
        f"- 총 비중: {summary['total_weight_pct']:.1f}%",
        f"- 현금 비중: {summary['cash_weight_pct']:.1f}%",
        f"- 자산군별 비중: {_format_map(summary['by_asset_type'])}",
        f"- 섹터별 비중: {_format_map(summary['by_sector'])}",
        f"- 테마별 비중: {_format_map(summary['by_theme'])}",
        f"- 고위험 자산 비중: {summary['high_risk_weight_pct']:.1f}%",
        "- 주요 경고:",
    ]
    warnings = summary.get("warnings") or []
    if warnings:
        lines.extend(f"  - {warning}" for warning in warnings)
    else:
        lines.append("  - 없음")
    return "\n".join(lines)


def _format_map(values: dict[str, float]) -> str:
    if not values:
        return "없음"
    return ", ".join(f"{key} {value:.1f}%" for key, value in values.items())


def _render_candidate_summary(counts: dict[str, int]) -> str:
    lines = [
        "| action | 개수 | 설명 |",
        "|---|---:|---|",
    ]
    for action, desc in ACTION_DESCRIPTIONS.items():
        lines.append(f"| {action} | {counts.get(action, 0)} | {desc} |")
    return "\n".join(lines)


def _render_candidate_detail(candidates: list[dict]) -> str:
    lines = [
        "| 종목 | action | 실제비중 | 관찰비중 | 확신도 | 품질 | 매력 | 리스크 | 핵심 쟁점 |",
        "|---|---|---:|---:|---|---:|---:|---:|---|",
    ]
    for row in candidates:
        lines.append(
            f"| {_cell(row.get('name'))} | {_cell(row.get('action'))} | {_fmt_pct(row.get('weight_pct'))} | "
            f"{_fmt_pct(row.get('watch_weight_pct'))} | {_cell(row.get('conviction'))} | "
            f"{_score(row.get('quality_score'))} | {_score(row.get('investment_score'))} | "
            f"{_score(row.get('risk_score'))} | {_cell(row.get('key_issues'))} |"
        )
    return "\n".join(lines)


def _portfolio_gate(candidate: dict, summary: dict, positions: list[dict], market_regime: str) -> dict[str, str]:
    action = str(candidate.get("action", "")).strip()
    conviction = str(candidate.get("conviction", "")).strip().lower()
    risk_score = _parse_float(candidate.get("risk_score"))
    quality_score = _parse_float(candidate.get("quality_score"))

    if action in {"watchlist", "watch", "speculative_watch"}:
        reason = "speculative_watch 후보는 고위험 성장 옵션 관찰로 분류, 실제 편입 금지" if action == "speculative_watch" else "watch 후보는 실제 편입 금지, 관찰비중만 가상 표시"
        return {"portfolio_recommendation": RECOMMENDATIONS["watch"], "recommendation_reason": reason}
    if action == "data_required":
        return {"portfolio_recommendation": RECOMMENDATIONS["data"], "recommendation_reason": "데이터 보강 전 편입 금지"}
    if action == "exclude":
        return {"portfolio_recommendation": RECOMMENDATIONS["exclude"], "recommendation_reason": "exclude 후보"}

    if action != "include":
        return {"portfolio_recommendation": RECOMMENDATIONS["watch"], "recommendation_reason": "알 수 없는 action으로 보수적 관찰"}

    base, reason = _base_include_recommendation(conviction, market_regime)
    if quality_score and quality_score < 60:
        return {"portfolio_recommendation": RECOMMENDATIONS["data"], "recommendation_reason": f"quality_score {quality_score:.0f} < 60, 데이터 보강 전 검토 제한"}
    if risk_score >= 70:
        base = RECOMMENDATIONS["starter"] if base == RECOMMENDATIONS["include"] else RECOMMENDATIONS["watch"]
        reason = f"{reason}; risk_score {risk_score:.0f} >= 70으로 starter 검토 또는 관찰만 허용"
    if summary.get("cash_weight_pct", 0.0) < 5.0 and base in {RECOMMENDATIONS["include"], RECOMMENDATIONS["starter"]}:
        return {"portfolio_recommendation": RECOMMENDATIONS["cash"], "recommendation_reason": "cash_weight_pct < 5%, 신규 후보 검토보다 기존 포지션 조정 검토 우선"}
    if _cluster_limited(candidate, summary):
        return {"portfolio_recommendation": RECOMMENDATIONS["cluster"], "recommendation_reason": "동일 sector 또는 theme 현재 비중 25% 이상"}
    if summary.get("high_risk_weight_pct", 0.0) >= 20.0 and risk_score >= 70:
        return {"portfolio_recommendation": RECOMMENDATIONS["watch"], "recommendation_reason": "high risk 자산 현재 비중 20% 이상, 고위험 후보 신규 검토 제한"}
    return {"portfolio_recommendation": base, "recommendation_reason": reason}


def _base_include_recommendation(conviction: str, market_regime: str) -> tuple[str, str]:
    if market_regime == "risk_on":
        if conviction in {"high", "medium"}:
            return RECOMMENDATIONS["include"], "risk_on에서 high/medium conviction include 후보"
        return RECOMMENDATIONS["watch"], "risk_on이지만 conviction low"
    if market_regime == "risk_off":
        if conviction == "high":
            return RECOMMENDATIONS["starter"], "risk_off에서는 high conviction도 소액 편입 또는 관찰"
        return RECOMMENDATIONS["watch"], "risk_off에서 medium/low conviction은 관찰"
    if conviction == "high":
        return RECOMMENDATIONS["include"], "neutral에서 high conviction include 후보"
    if conviction == "medium":
        return RECOMMENDATIONS["starter"], "neutral에서 medium conviction은 소액 편입 또는 관찰"
    return RECOMMENDATIONS["watch"], "neutral에서 low conviction은 관찰"


def _cluster_limited(candidate: dict, summary: dict) -> bool:
    sector = str(candidate.get("sector", "")).strip()
    themes = _split_multi(candidate.get("theme"))
    by_sector = summary.get("by_sector", {})
    by_theme = summary.get("by_theme", {})
    return bool(
        (sector and by_sector.get(sector, 0.0) >= 25.0)
        or any(by_theme.get(theme, 0.0) >= 25.0 for theme in themes)
    )


def _render_recommendations(rows: list[dict]) -> str:
    lines = [
        "| 종목 | 후보 action | 포트폴리오 추천 | 사유 |",
        "|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            f"| {_cell(row.get('name'))} | {_cell(row.get('action'))} | "
            f"{_cell(row.get('portfolio_recommendation'))} | {_cell(row.get('recommendation_reason'))} |"
        )
    return "\n".join(lines)


def _render_risk_clusters(candidates: list[dict], positions: list[dict]) -> str:
    sector_counts = Counter(str(row.get("sector", "")).strip() for row in candidates if str(row.get("sector", "")).strip())
    theme_counts: Counter[str] = Counter()
    risk_tag_counts: Counter[str] = Counter()
    for row in candidates:
        theme_counts.update(_split_multi(row.get("theme")))
        risk_tag_counts.update(_split_multi(row.get("risk_tags")))

    position_sector_weights: defaultdict[str, float] = defaultdict(float)
    position_theme_weights: defaultdict[str, float] = defaultdict(float)
    for row in positions:
        weight = _parse_float(row.get("current_weight_pct"))
        sector = str(row.get("sector", "")).strip()
        theme = str(row.get("theme", "")).strip()
        if sector:
            position_sector_weights[sector] += weight
        if theme:
            position_theme_weights[theme] += weight

    lines = ["- sector별 후보 수: " + _format_count_map(sector_counts)]
    lines.append("- theme별 후보 수: " + _format_count_map(theme_counts))
    lines.append("- risk_tags 빈도: " + _format_count_map(risk_tag_counts))
    lines.append("- 보유 sector 비중: " + _format_map({k: round(v, 1) for k, v in sorted(position_sector_weights.items())}))
    lines.append("- 보유 theme 비중: " + _format_map({k: round(v, 1) for k, v in sorted(position_theme_weights.items())}))
    lines.append("- 후보/보유 sector 중복: " + _format_overlap(sector_counts.keys(), position_sector_weights.keys()))
    lines.append("- 후보/보유 theme 중복: " + _format_overlap(theme_counts.keys(), position_theme_weights.keys()))
    lines.append("- risk_summary 키워드 상위 10개: " + _format_count_map(_risk_keyword_counts(candidates)))
    return "\n".join(lines)


def _split_multi(value: object) -> list[str]:
    text = "" if value is None else str(value).strip()
    if not text:
        return []
    return [part.strip() for part in re.split(r"[;,]", text) if part.strip()]


def _format_overlap(left: Iterable[str], right: Iterable[str]) -> str:
    overlap = sorted(set(left) & set(right))
    return ", ".join(overlap) if overlap else "없음"


def _format_count_map(values: Counter | dict[str, int]) -> str:
    if not values:
        return "없음"
    items = values.most_common(10) if isinstance(values, Counter) else sorted(values.items())
    return ", ".join(f"{key} {value}" for key, value in items)


def _risk_keyword_counts(candidates: list[dict]) -> Counter:
    counts: Counter[str] = Counter()
    for row in candidates:
        text = str(row.get("risk_summary", ""))
        for token in re.findall(r"[가-힣A-Za-z0-9]{2,}", text):
            if token.lower() in _RISK_STOPWORDS:
                continue
            counts[token] += 1
    return Counter(dict(counts.most_common(10)))


def _render_next_reviews(candidates: list[dict]) -> str:
    rows = [row for row in candidates if row.get("action") in {"watchlist", "watch", "speculative_watch", "data_required"}]
    lines = [
        "| 종목 | action | 관찰비중 | 모니터링 트리거 |",
        "|---|---|---:|---|",
    ]
    for row in rows:
        lines.append(
            f"| {_cell(row.get('name'))} | {_cell(row.get('action'))} | "
            f"{_fmt_pct(row.get('watch_weight_pct'))} | {_cell(row.get('monitoring_triggers'))} |"
        )
    return "\n".join(lines)


def _cell(value: object) -> str:
    text = "" if value is None else str(value).strip()
    text = text.replace("|", "/").replace("\n", " ")
    return text if text else "-"


def _score(value: object) -> str:
    text = str(value or "").strip()
    if not text:
        return "-"
    return f"{_parse_float(text):.0f}"


# ── JSON report helpers ──────────────────────────────────────────────────────

def _to_int_or_none(value: object) -> int | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def _to_float_or_none(value: object) -> float | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return round(float(text), 2)
    except ValueError:
        return None


def _structure_warnings(raw_warnings: list[str]) -> list[dict]:
    """Convert string warning list from summarize_portfolio to structured dicts."""
    result = []
    for w in raw_warnings:
        if "single stock weight" in w:
            result.append({"type": "single_position", "severity": "high", "message": w})
        elif "high risk weight" in w:
            result.append({"type": "high_risk", "severity": "high", "message": w})
        elif "cash weight below" in w:
            result.append({"type": "cash", "severity": "medium", "message": w})
        elif "total current_weight_pct" in w:
            result.append({"type": "other", "severity": "medium", "message": w})
        elif "missing sector" in w or "missing theme" in w or "unknown" in w:
            result.append({"type": "data_quality", "severity": "low", "message": w})
        else:
            result.append({"type": "other", "severity": "low", "message": w})
    return result


def _calc_risk_level(structured_warnings: list[dict]) -> str:
    if not structured_warnings:
        return "low"
    severities = [w.get("severity", "low") for w in structured_warnings]
    if "high" in severities:
        return "high"
    if "medium" in severities:
        return "medium"
    return "low"


_REC_TO_ACTION = {
    "편입 검토": "include",
    "소액 편입 검토": "starter",
    "관찰 유지": "watchlist",
    "데이터 보강 필요": "data_required",
    "제외 유지": "exclude",
    "섹터/테마 과다로 보류": "watchlist",
    "현금 부족으로 보류": "hold",
}


def _build_recommended_actions(gated: list[dict]) -> list[dict]:
    actions = []
    for row in gated:
        rec = str(row.get("portfolio_recommendation", "")).strip()
        actions.append({
            "code": str(row.get("code", "")).strip(),
            "name": str(row.get("name", "")).strip(),
            "action": _REC_TO_ACTION.get(rec, "review"),
            "suggested_weight_pct": _parse_float(row.get("weight_pct")),
            "reason": str(row.get("recommendation_reason", "")).strip(),
        })
    return actions


def _build_risk_clusters_json(
    candidates: list[dict], positions: list[dict], summary: dict
) -> list[dict]:
    clusters = []
    by_sector = summary.get("by_sector", {})
    for sector, weight in by_sector.items():
        if not sector or sector == "cash":
            continue
        severity = "high" if weight >= 30 else "medium" if weight >= 20 else "low"
        members = [
            str(p.get("name") or p.get("ticker") or "").strip()
            for p in positions
            if str(p.get("sector", "")).strip() == sector
        ]
        clusters.append({
            "cluster_type": "sector",
            "name": sector,
            "weight_pct": round(weight, 1),
            "severity": severity,
            "members": [m for m in members if m],
        })
    by_theme = summary.get("by_theme", {})
    for theme, weight in by_theme.items():
        if not theme or theme == "cash":
            continue
        severity = "high" if weight >= 30 else "medium" if weight >= 20 else "low"
        members = [
            str(p.get("name") or p.get("ticker") or "").strip()
            for p in positions
            if str(p.get("theme", "")).strip() == theme
        ]
        clusters.append({
            "cluster_type": "theme",
            "name": theme,
            "weight_pct": round(weight, 1),
            "severity": severity,
            "members": [m for m in members if m],
        })
    risk_tag_counts: Counter[str] = Counter()
    risk_tag_members: defaultdict[str, list[str]] = defaultdict(list)
    for row in candidates:
        for tag in _split_multi(row.get("risk_tags")):
            risk_tag_counts[tag] += 1
            risk_tag_members[tag].append(str(row.get("name", "")).strip())
    for tag, count in risk_tag_counts.most_common(5):
        severity = "high" if count >= 5 else "medium" if count >= 3 else "low"
        clusters.append({
            "cluster_type": "risk_tag",
            "name": tag,
            "weight_pct": 0.0,
            "severity": severity,
            "members": risk_tag_members[tag][:5],
        })
    return clusters


def _build_candidates_json(gated: list[dict]) -> list[dict]:
    result = []
    for row in gated:
        rec = str(row.get("portfolio_recommendation", "")).strip()
        result.append({
            "code": str(row.get("code", "")).strip(),
            "name": str(row.get("name", "")).strip(),
            "action": str(row.get("action", "")).strip(),
            "conviction": str(row.get("conviction", "")).strip(),
            "quality_score": _to_int_or_none(row.get("quality_score")),
            "investment_score": _to_int_or_none(row.get("investment_score")),
            "risk_score": _to_int_or_none(row.get("risk_score")),
            "max_position_pct": _to_float_or_none(row.get("max_position_pct")),
            "current_weight_pct": 0.0,
            "recommended_weight_pct": (
                _parse_float(row.get("weight_pct"))
                if _REC_TO_ACTION.get(rec) == "include"
                else 0.0
            ),
            "reason": str(row.get("recommendation_reason", "")).strip(),
        })
    return result


def _build_scenarios(summary: dict, risk_level: str, market_regime: str) -> list[dict]:
    scenarios = []
    cash = summary.get("cash_weight_pct", 0.0)
    high_risk = summary.get("high_risk_weight_pct", 0.0)
    if cash < 10.0:
        scenarios.append({
            "name": "현금 부족 대응",
            "trigger": f"현금 비중 {cash:.1f}% — 신규 후보 검토 여지 부족",
            "actions": [
                "기존 포지션 일부 차익 실현 검토",
                "신규 후보는 기존 포지션 조정 필요 여부까지 함께 검토",
            ],
        })
    if high_risk > 15.0:
        scenarios.append({
            "name": "고위험 자산 집중 대응",
            "trigger": f"고위험 자산 비중 {high_risk:.1f}% — 시장 급락 시 변동성 확대 가능",
            "actions": ["고위험 자산 목표 비중 하향 검토", "단계적 비중 축소 고려"],
        })
    if market_regime == "risk_off":
        scenarios.append({
            "name": "risk_off 전환 대응",
            "trigger": "시장 국면 risk_off — 방어적 운용",
            "actions": [
                "신규 후보 검토 최소화",
                "현금 비중 확대 검토",
                "고확신 종목만 소액 starter 검토",
            ],
        })
    elif market_regime == "risk_on":
        scenarios.append({
            "name": "risk_on 전환 대응",
            "trigger": "시장 국면 risk_on — 공격적 운용",
            "actions": [
                "high/medium conviction include 후보 검토",
                "현금 비중 점진 축소",
            ],
        })
    return scenarios


def build_portfolio_manager_json(
    candidates: list[dict],
    positions: list[dict],
    market_regime: str = "neutral",
) -> dict:
    """Build structured JSON report. Does not write to disk."""
    if market_regime not in MARKET_REGIMES:
        raise ValueError(f"market_regime must be one of {sorted(MARKET_REGIMES)}")

    portfolio_summary = summarize_portfolio(positions)
    structured_warnings = _structure_warnings(portfolio_summary.get("warnings", []))
    risk_level = _calc_risk_level(structured_warnings)
    cash_weight = portfolio_summary.get("cash_weight_pct", 0.0)
    new_buy_allowed = cash_weight >= 5.0 and risk_level != "high"

    gated = [
        {**c, **_portfolio_gate(c, portfolio_summary, positions, market_regime)}
        for c in candidates
    ]

    non_cash_count = sum(
        1 for p in positions
        if str(p.get("asset_type", "")).strip().lower() != "cash"
    )

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "market_regime": market_regime,
        "summary": {
            "total_weight_pct": portfolio_summary.get("total_weight_pct", 0.0),
            "cash_weight_pct": portfolio_summary.get("cash_weight_pct", 0.0),
            "position_count": non_cash_count,
            "candidate_count": len(candidates),
            "risk_level": risk_level,
            "new_buy_allowed": new_buy_allowed,
        },
        "warnings": structured_warnings,
        "recommended_actions": _build_recommended_actions(gated),
        "risk_clusters": _build_risk_clusters_json(candidates, positions, portfolio_summary),
        "candidates": _build_candidates_json(gated),
        "scenarios": _build_scenarios(portfolio_summary, risk_level, market_regime),
    }


def write_portfolio_manager_json(data: dict, path: Path | None = None) -> None:
    target = path or PORTFOLIO_REPORT_JSON_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build/show rule-based Portfolio Manager report")
    sub = parser.add_subparsers(dest="command", required=True)

    build_p = sub.add_parser("build", help="Build data/portfolio_manager_report.md")
    build_p.add_argument("--market-regime", choices=sorted(MARKET_REGIMES), default="neutral")
    build_p.add_argument("--candidate-path", type=Path, default=CANDIDATE_REGISTRY_CSV)
    build_p.add_argument("--positions-path", type=Path, default=PORTFOLIO_POSITIONS_PATH)
    build_p.add_argument("--output", type=Path, default=PORTFOLIO_REPORT_PATH)

    show_p = sub.add_parser("show", help="Show generated Portfolio Manager report")
    show_p.add_argument("--path", type=Path, default=PORTFOLIO_REPORT_PATH)

    args = parser.parse_args()
    if args.command == "build":
        report = build_portfolio_manager_report(
            load_candidate_registry(args.candidate_path),
            load_portfolio_positions(args.positions_path),
            market_regime=args.market_regime,
        )
        write_portfolio_manager_report(report, args.output)
        print(f"wrote {args.output}")
    elif args.command == "show":
        if not args.path.exists():
            raise SystemExit(f"report not found: {args.path}")
        print(args.path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
