"""Radar F: Early Growth / Emerging Compounder scanner.

Radar_F is a cheap, rule-based broad-universe scanner. It uses only data that
can be applied fairly across the full local universe plus a cached recent event
title scan for the Stage 1 shortlist. The local stock DB is metadata only and
is never used for scoring because it is a selectively built dataset.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable

import config
from insights.news_sources.matching import (
    evaluate_news_stock_match,
    get_default_related_keywords,
    get_default_unrelated_keywords,
)


RADAR_NAME = "F"
RADAR_LABEL = "Early Growth Candidate"
OUTPUT_FILE = "오늘의후보_F.csv"
DIAGNOSTICS_FILE = "오늘의후보_F_diagnostics.csv"
LOCAL_DB_USED_FOR_SCORING = False

OUTPUT_FIELDS = [
    "code",
    "name",
    "radar",
    "label",
    "radar_f_score",
    "revenue_growth_score",
    "trading_interest_score",
    "price_momentum_score",
    "recent_event_score",
    "market_expansion_event_score",
    "survival_risk_score",
    "hype_risk_score",
    "dilution_risk_score",
    "overheat_penalty",
    "recent_positive_events",
    "recent_negative_events",
    "event_match_status",
    "event_match_confidence",
    "rejected_event_count",
    "low_confidence_event_count",
    "trusted_event_count",
    "missing_data",
    "local_db_found",
    "local_db_used_for_scoring",
    "needs_pipeline",
    "recommended_next_step",
]

DIAGNOSTIC_FIELDS = [
    "code",
    "name",
    "market_cap",
    "local_db_found",
    "local_db_used_for_scoring",
    "source_coverage",
    "overlap_radars",
    "overlap_count",
    "has_price_data",
    "has_trading_value_data",
    "has_revenue_growth_data",
    "has_quarterly_financial_data",
    "has_event_data",
    "missing_data",
    "stage1_score",
    "radar_f_score",
    "radar_f_score_final",
    "selected_top4",
    "needs_pipeline",
    "event_scan_status",
    "recent_event_score",
    "market_expansion_event_score",
    "event_match_status",
    "event_match_confidence",
    "rejected_event_count",
    "low_confidence_event_count",
    "trusted_event_count",
    "exclusion_reason",
    "downrank_reason",
]

THEME_KEYWORDS = (
    "AI", "인공지능", "로봇", "바이오", "2차전지", "배터리", "반도체", "HBM",
    "OLED", "디스플레이", "의료기기", "헬스케어", "전력기기", "데이터센터",
)
PRODUCT_KEYWORDS = ("신제품", "제품 출시", "출시", "인증", "허가", "상용화", "양산", "채택", "도입")
EXPANSION_KEYWORDS = ("해외", "수출", "신규 고객", "고객사", "공급계약", "수주", "계약", "채널", "신규 시장", "진출")
DILUTION_KEYWORDS = ("전환사채", "CB", "BW", "신주인수권", "유상증자", "제3자배정", "전환청구", "사채")
SURVIVAL_KEYWORDS = ("거래정지", "관리종목", "감사의견", "의견거절", "상장폐지", "자본잠식", "계속기업")
HYPE_KEYWORDS = ("MOU", "업무협약", "테마", "급등", "홍보", "루머")
POSITIVE_EVENT_KEYWORDS = (
    "공급계약", "수주", "신규시설투자", "양산", "출시", "인증", "허가", "해외 진출",
    "고객사", "납품", "상용화", "흑자전환", "적자축소", "매출 발생", "증설", "투자유치",
    "supply contract", "order", "launch", "approval", "commercialization",
)
NEGATIVE_EVENT_KEYWORDS = (
    "유상증자", "전환사채", "CB", "BW", "감자", "관리종목", "거래정지", "감사의견",
    "불성실공시", "최대주주 변경", "횡령", "배임", "소송", "상장폐지",
    "capital increase", "convertible bond", "trading halt", "delisting",
)


@dataclass(frozen=True)
class RadarFConfig:
    market_cap_min: int = config.RADAR_F_MARKET_CAP_MIN
    market_cap_max: int = config.RADAR_F_MARKET_CAP_MAX
    top_n: int = config.RADAR_F_TOP_N
    pipeline_candidate_max: int = config.RADAR_F_PIPELINE_CANDIDATE_MAX
    survival_exclude_threshold: int = config.RADAR_F_SURVIVAL_RISK_EXCLUDE_THRESHOLD
    stage1_limit: int = config.RADAR_F_STAGE1_LIMIT
    event_cache_db: Path = config.RADAR_F_EVENT_CACHE_DB
    event_cache_version: str = config.RADAR_F_EVENT_CACHE_VERSION
    event_lookback_days: int = config.RADAR_F_EVENT_LOOKBACK_DAYS
    event_max_disclosures: int = config.RADAR_F_EVENT_MAX_DISCLOSURES
    event_max_news: int = config.RADAR_F_EVENT_MAX_NEWS


LAST_RUN_STATS: dict[str, object] = {}


def scan_radar_f(
    records: Iterable[dict],
    radar_config: RadarFConfig | None = None,
) -> list[dict]:
    """Score records and return top4 pipeline candidates."""
    cfg = radar_config or RadarFConfig()
    scored: list[dict] = []
    for record in records:
        if not _passes_base_filters(record, cfg):
            continue
        row = score_candidate(record, cfg)
        if row["category"] in {"exclude_due_to_survival_risk", "theme_hype_risk"}:
            continue
        if _to_float(row["radar_f_score"]) < 20:
            continue
        scored.append(row)

    scored.sort(
        key=lambda row: (
            _to_float(row["radar_f_score"]),
            -_to_float(row["survival_risk_score"]),
            -_to_float(row["overheat_penalty"]),
        ),
        reverse=True,
    )
    selected = scored[: min(cfg.top_n, cfg.pipeline_candidate_max)]
    for row in selected:
        row["recommended_next_step"] = "pipeline_candidate"
        row["needs_pipeline"] = "true"
    return selected


def score_candidate(record: dict, radar_config: RadarFConfig | None = None) -> dict:
    cfg = radar_config or RadarFConfig()
    missing: list[str] = []

    revenue_score, revenue_signals = _score_revenue_growth(record, missing)
    trading_score, trading_signals = _score_trading_interest(record, missing)
    momentum_score, momentum_signals = _score_price_momentum(record, missing)
    recent_event_score, expansion_event_score, event_info = _score_recent_events(record)
    survival_score, survival_risks = _score_survival(record, event_info)
    dilution_score, dilution_risks = _score_dilution(record, event_info)
    hype_score, hype_risks = _score_hype(record, revenue_score, recent_event_score, expansion_event_score)
    overheat_penalty, overheat_risks = _score_overheat(record, revenue_score, recent_event_score, expansion_event_score)

    final_score = (
        revenue_score
        + trading_score
        + momentum_score
        + recent_event_score
        + expansion_event_score
        - survival_score
        - hype_score
        - dilution_score
        - overheat_penalty
    )
    category = _classify_category(
        revenue_score,
        trading_score,
        momentum_score,
        recent_event_score,
        expansion_event_score,
        hype_score,
        survival_score,
        cfg,
    )
    if survival_score >= cfg.survival_exclude_threshold:
        category = "exclude_due_to_survival_risk"

    return {
        "code": str(record.get("code", "")).zfill(6),
        "name": str(record.get("name", "")),
        "radar": RADAR_NAME,
        "label": RADAR_LABEL,
        "category": category,
        "radar_f_score": _fmt_number(final_score),
        "revenue_growth_score": _fmt_number(revenue_score),
        "trading_interest_score": _fmt_number(trading_score),
        "price_momentum_score": _fmt_number(momentum_score),
        "recent_event_score": _fmt_number(recent_event_score),
        "market_expansion_event_score": _fmt_number(expansion_event_score),
        "survival_risk_score": _fmt_number(survival_score),
        "hype_risk_score": _fmt_number(hype_score),
        "dilution_risk_score": _fmt_number(dilution_score),
        "overheat_penalty": _fmt_number(overheat_penalty),
        "recent_positive_events": _join(event_info["recent_positive_events"]),
        "recent_negative_events": _join(event_info["recent_negative_events"]),
        "event_match_status": str(event_info["event_match_status"]),
        "event_match_confidence": _fmt_number(event_info["event_match_confidence"]),
        "rejected_event_count": str(event_info["rejected_event_count"]),
        "low_confidence_event_count": str(event_info["low_confidence_event_count"]),
        "trusted_event_count": str(event_info["trusted_event_count"]),
        "missing_data": _join(sorted(set(missing))),
        "local_db_found": str(_local_db_found(record)).lower(),
        "local_db_used_for_scoring": str(LOCAL_DB_USED_FOR_SCORING).lower(),
        "needs_pipeline": "true",
        "recommended_next_step": "needs_manual_review",
        "event_scan_status": str(record.get("event_scan_status") or "skipped"),
        "positive_event_count": str(event_info["positive_event_count"]),
        "negative_event_count": str(event_info["negative_event_count"]),
        "score_signals": _join(revenue_signals + trading_signals + momentum_signals),
        "risk_signals": _join(survival_risks + dilution_risks + hype_risks + overheat_risks),
    }


def load_local_records(db_path: Path | None = None) -> list[dict]:
    """Load local DB metadata only. These records are not used as a universe."""
    return list(load_local_record_index(db_path).values())


def load_local_record_index(db_path: Path | None = None) -> dict[str, dict]:
    """Return local DB presence metadata indexed by code."""
    target = db_path or config.DB_PATH
    if not target.exists():
        return {}
    try:
        with sqlite3.connect(target) as conn:
            conn.row_factory = sqlite3.Row
            if not _table_exists(conn, "stocks"):
                return {}
            rows = conn.execute("SELECT code, name FROM stocks").fetchall()
    except Exception:
        return {}
    return {
        str(row["code"]).zfill(6): {
            "code": str(row["code"]).zfill(6),
            "name": str(row["name"] or ""),
            "local_db_found": True,
        }
        for row in rows
    }


def load_universe_records(
    universe_path: Path | None = None,
    price_cache_db: Path | None = None,
) -> list[dict]:
    """Load the broad Radar_F universe from local cache files only."""
    target = universe_path or config.RADAR_F_UNIVERSE_CSV
    if not target.exists():
        return []

    price_stats = _load_price_stats(price_cache_db or config.RADAR_F_PRICE_CACHE_DB)
    records: list[dict] = []
    with target.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            code = str(row.get("Code") or row.get("code") or "").zfill(6)
            if not code:
                continue
            close = _first_number(row.get("Close"), row.get("close"))
            _amt_raw = _first_number(row.get("Amount"), row.get("amount"))
            _amt_억 = _first_number(row.get("amt_억"))
            amount = _amt_raw or (_amt_억 * 1e8 if _amt_억 else None)
            stats = price_stats.get(code, {})
            latest_close = _first_number(stats.get("latest_close"), close)
            high_52w = _first_number(stats.get("high_52w"), row.get("High"), latest_close)
            low_52w = _first_number(stats.get("low_52w"), row.get("Low"))
            avg_amount = _first_number(stats.get("avg_amount_52w"))
            amount_ratio = (amount / avg_amount) if amount and avg_amount else 0.0
            _mktcap_raw = _first_number(row.get("Marcap"), row.get("market_cap"))
            _mktcap_억 = _first_number(row.get("mktcap_억"))
            market_cap = _mktcap_raw or (_mktcap_억 * 1e8 if _mktcap_억 else None)
            records.append({
                "code": code,
                "name": str(row.get("Name") or row.get("name") or ""),
                "market": str(row.get("Market") or row.get("market") or ""),
                "sector": str(row.get("Dept") or row.get("sector") or ""),
                "market_cap": market_cap,
                "current_price": latest_close,
                "amount": amount,
                "volume": _first_number(row.get("Volume"), row.get("volume")),
                "price_52w_high": high_52w,
                "price_52w_low": low_52w,
                "drawdown_from_high": ((latest_close - high_52w) / high_52w) if latest_close and high_52w else 0.0,
                "amount_to_avg_ratio": amount_ratio,
                "price_history_found": bool(stats),
                "recent_revenue_yoy": row.get("recent_revenue_yoy") or row.get("RecentRevenueYoY") or "",
                "quarterly_revenue_yoy": row.get("quarterly_revenue_yoy") or row.get("QuarterlyRevenueYoY") or "",
                "annual_revenue_yoy": row.get("annual_revenue_yoy") or row.get("AnnualRevenueYoY") or "",
                "revenue_yoy": row.get("revenue_yoy") or row.get("RevenueYoY") or "",
                "local_db_found": False,
            })
    return records


def build_radar_f_records(
    universe_path: Path | None = None,
    db_path: Path | None = None,
    price_cache_db: Path | None = None,
) -> list[dict]:
    """Build Stage 1 records from the universe and annotate local DB presence."""
    universe = load_universe_records(universe_path, price_cache_db)
    if not universe:
        return []
    local_index = load_local_record_index(db_path)
    out: list[dict] = []
    for record in universe:
        code = str(record.get("code", "")).zfill(6)
        out.append({
            **record,
            "local_db_found": code in local_index,
            "local_db_used_for_scoring": False,
        })
    return out


def export_candidates(candidates: list[dict], output_dir: Path | None = None) -> Path:
    target_dir = output_dir or config.RADAR_PATH
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / OUTPUT_FILE
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_FIELDS)
        writer.writeheader()
        for row in candidates:
            writer.writerow({field: row.get(field, "") for field in OUTPUT_FIELDS})
    return path


def run(
    output_dir: Path | None = None,
    db_path: Path | None = None,
    universe_path: Path | None = None,
    price_cache_db: Path | None = None,
) -> list[dict]:
    cfg = RadarFConfig()
    target_dir = output_dir or config.RADAR_PATH
    records = build_radar_f_records(universe_path, db_path, price_cache_db)
    overlap_index = load_radar_overlap_index(target_dir)
    stage1, _, rejection_counts = build_stage1_diagnostics(records, cfg, overlap_index)
    event_scanned = recent_event_scan(stage1, cfg)
    candidates = scan_radar_f(event_scanned, cfg)
    _update_last_run_stats(records, stage1, event_scanned, candidates, overlap_index, rejection_counts)
    export_candidates(candidates, target_dir)
    return candidates


def select_stage1_candidates(records: Iterable[dict], radar_config: RadarFConfig | None = None) -> list[dict]:
    cfg = radar_config or RadarFConfig()
    stage1, _, _ = build_stage1_diagnostics(records, cfg, {})
    return stage1


def build_stage1_diagnostics(
    records: Iterable[dict],
    radar_config: RadarFConfig | None = None,
    overlap_index: dict[str, list[str]] | None = None,
) -> tuple[list[dict], list[dict], dict[str, int]]:
    cfg = radar_config or RadarFConfig()
    overlap = overlap_index or {}
    scored: list[tuple[float, dict]] = []
    rejection_counts: dict[str, int] = {}
    for record in records:
        if not _passes_base_filters(record, cfg):
            _count_rejection(record, cfg, rejection_counts)
            continue
        row = score_candidate({**record, "event_scan_status": "skipped"}, cfg)
        if row["category"] in {"exclude_due_to_survival_risk", "theme_hype_risk"}:
            rejection_counts[row["category"]] = rejection_counts.get(row["category"], 0) + 1
            continue
        scored.append((_to_float(row["radar_f_score"]), record))

    scored.sort(key=lambda item: item[0], reverse=True)
    selected_pairs = scored[: cfg.stage1_limit]
    selected_records = [record for _, record in selected_pairs]
    diagnostics = [_diagnostic_base_row(record, score, overlap) for score, record in selected_pairs]
    if len(scored) > cfg.stage1_limit:
        rejection_counts["score_too_low"] = rejection_counts.get("score_too_low", 0) + (len(scored) - cfg.stage1_limit)
    return selected_records, diagnostics, rejection_counts


def recent_event_scan(
    records: list[dict],
    radar_config: RadarFConfig | None = None,
    event_provider=None,
) -> list[dict]:
    """Fetch/cache recent event titles only for Stage 1 candidates."""
    cfg = radar_config or RadarFConfig()
    provider = event_provider or _default_recent_event_provider
    out: list[dict] = []
    for record in records[: cfg.stage1_limit]:
        code = str(record.get("code", "")).zfill(6)
        if not code:
            out.append({**record, "event_scan_status": "skipped", "recent_events": []})
            continue
        cached = _read_event_cache(code, cfg)
        if cached is not None:
            out.append(_attach_events(record, cached, "cached"))
            continue
        try:
            events = provider(record, cfg)
            payload = {"events": _trim_events(events, cfg)}
            _write_event_cache(code, cfg, payload)
            out.append(_attach_events(record, payload, "fetched"))
        except Exception as exc:
            out.append({
                **record,
                "event_scan_status": "failed",
                "recent_events": [],
                "event_error": str(exc),
            })
    return out


def _passes_base_filters(record: dict, cfg: RadarFConfig) -> bool:
    market_cap = _to_float(record.get("market_cap"))
    if market_cap <= 0:
        return False
    if not (cfg.market_cap_min <= market_cap <= cfg.market_cap_max):
        return False
    if _truthy(record.get("trading_halt")) or _truthy(record.get("management_issue")):
        return False
    return True


def _score_revenue_growth(record: dict, missing: list[str]) -> tuple[float, list[str]]:
    for key in ("recent_revenue_yoy", "quarterly_revenue_yoy", "annual_revenue_yoy", "revenue_yoy"):
        value = record.get(key)
        if value in (None, ""):
            continue
        yoy = _normalize_rate(value)
        score = _growth_points(yoy, [(1.0, 24), (0.5, 20), (0.3, 15), (0.15, 9), (0.0, 3)])
        return max(0.0, min(30.0, score)), [f"{key} {yoy:.1%}"]
    missing.append("universe_revenue_growth")
    return 0.0, []


def _score_trading_interest(record: dict, missing: list[str]) -> tuple[float, list[str]]:
    score = 0.0
    signals: list[str] = []
    amount = _to_float(record.get("amount"))
    market_cap = _to_float(record.get("market_cap"))
    if amount and market_cap:
        turnover = amount / market_cap
        if turnover >= 0.02:
            score += 10
        elif turnover >= 0.01:
            score += 8
        elif turnover >= 0.005:
            score += 5
        elif turnover >= 0.002:
            score += 2
        if turnover >= 0.002:
            signals.append(f"daily_turnover {turnover:.2%}")
    else:
        missing.append("universe_trading_amount")

    amount_ratio = _to_float(record.get("amount_to_avg_ratio"))
    if amount_ratio >= 3:
        score += 12
        signals.append(f"amount_to_avg_ratio {amount_ratio:.1f}x")
    elif amount_ratio >= 2:
        score += 8
        signals.append(f"amount_to_avg_ratio {amount_ratio:.1f}x")
    elif amount_ratio >= 1.5:
        score += 5
        signals.append(f"amount_to_avg_ratio {amount_ratio:.1f}x")
    elif not _truthy(record.get("price_history_found")):
        missing.append("trading_value_growth")
    return min(25.0, score), signals


def _score_price_momentum(record: dict, missing: list[str]) -> tuple[float, list[str]]:
    score = 0.0
    signals: list[str] = []
    drawdown = _to_float(record.get("drawdown_from_high"))
    has_price_history = _truthy(record.get("price_history_found"))
    if drawdown:
        if -0.45 <= drawdown <= -0.08:
            score += 8
            signals.append(f"early trend zone vs 52w high {drawdown:.1%}")
        elif -0.65 <= drawdown < -0.45:
            score += 4
            signals.append(f"deep but recoverable drawdown {drawdown:.1%}")
        elif -0.08 < drawdown <= -0.02:
            score += 4
            signals.append(f"near high but not fully extended {drawdown:.1%}")
        elif drawdown <= -0.8:
            score -= 4
            signals.append("severe drawdown from 52w high")
    elif not has_price_history:
        missing.append("price_history")

    current = _to_float(record.get("current_price"))
    low_52w = _to_float(record.get("price_52w_low"))
    if current and low_52w:
        rebound = (current - low_52w) / low_52w
        if 0.2 <= rebound <= 1.0:
            score += 6
            signals.append(f"rebound_from_52w_low {rebound:.1%}")
        elif 0.05 <= rebound < 0.2:
            score += 3
            signals.append(f"early_rebound_from_52w_low {rebound:.1%}")
        elif rebound > 2.0:
            score -= 3
            signals.append("large rebound, chase risk")
    return max(0.0, min(18.0, score)), signals


def _score_recent_events(record: dict) -> tuple[float, float, dict]:
    events = record.get("recent_events") or []
    positive: list[str] = []
    negative: list[str] = []
    expansion_hits = 0
    trusted_events: list[dict] = []
    match_results: list[dict] = []
    for event in events:
        title = str(event.get("title", "") if isinstance(event, dict) else event)
        summary = str(event.get("summary", "") if isinstance(event, dict) else "")
        match = _evaluate_event_match(event, record)
        match_results.append(match)
        if match["status"] not in {"strong", "medium"}:
            continue
        trusted_events.append(event if isinstance(event, dict) else {"title": title, "summary": summary})
        text = f"{title} {summary}"
        if _keyword_count(text, POSITIVE_EVENT_KEYWORDS):
            positive.append(title)
        if _keyword_count(text, NEGATIVE_EVENT_KEYWORDS):
            negative.append(title)
        expansion_hits += _keyword_count(text, PRODUCT_KEYWORDS) + _keyword_count(text, EXPANSION_KEYWORDS)
    return min(10.0, len(positive) * 2.5), min(10.0, expansion_hits * 2.0), {
        "positive_event_count": len(positive),
        "negative_event_count": len(negative),
        "recent_positive_events": positive[:5],
        "recent_negative_events": negative[:5],
        "event_text": _event_text(trusted_events),
        "event_match_status": _aggregate_event_match_status(match_results),
        "event_match_confidence": _aggregate_event_match_confidence(match_results),
        "rejected_event_count": sum(1 for match in match_results if match["status"] == "rejected"),
        "low_confidence_event_count": sum(1 for match in match_results if match["status"] == "weak"),
        "trusted_event_count": sum(1 for match in match_results if match["status"] in {"strong", "medium"}),
    }


def _score_survival(record: dict, event_info: dict) -> tuple[float, list[str]]:
    score = 0.0
    risks: list[str] = []
    event_text = str(event_info.get("event_text", ""))
    survival_hits = _keyword_count(event_text, SURVIVAL_KEYWORDS)
    if survival_hits:
        score += survival_hits * 12
        risks.append(f"survival event keywords {survival_hits}")
    if _truthy(record.get("trading_halt")) or _truthy(record.get("management_issue")) or _truthy(record.get("audit_opinion_issue")):
        score += 35
        risks.append("trading halt/management/audit issue")
    if _to_float(record.get("capital_impairment_ratio")) >= 50:
        score += 25
        risks.append("capital impairment >= 50%")
    return min(40.0, score), risks


def _score_dilution(record: dict, event_info: dict) -> tuple[float, list[str]]:
    event_text = str(event_info.get("event_text", ""))
    events = _to_float(record.get("dilution_event_count")) + _keyword_count(event_text, DILUTION_KEYWORDS)
    share_growth = _to_float(record.get("shares_growth_pct"))
    score = min(25.0, events * 6.0)
    risks: list[str] = []
    if events:
        risks.append(f"dilution event keywords {int(events)}")
    if share_growth >= 20:
        score += 8
        risks.append(f"shares growth {share_growth:.1f}%")
    elif share_growth >= 10:
        score += 4
        risks.append(f"shares growth {share_growth:.1f}%")
    return min(25.0, score), risks


def _score_hype(record: dict, revenue_score: float, recent_event_score: float, expansion_event_score: float) -> tuple[float, list[str]]:
    text = _fair_text(record)
    theme_hits = _keyword_count(text, THEME_KEYWORDS)
    hype_hits = _keyword_count(text, HYPE_KEYWORDS)
    score = hype_hits * 3.0
    risks: list[str] = []
    if hype_hits:
        risks.append(f"hype/promotional signals {hype_hits}")
    if theme_hits >= 2 and revenue_score < 5 and recent_event_score <= 0 and expansion_event_score <= 0:
        score += 15
        risks.append("theme keywords without growth/event link")
    return min(25.0, score), risks


def _score_overheat(record: dict, revenue_score: float, recent_event_score: float, expansion_event_score: float) -> tuple[float, list[str]]:
    drawdown = _to_float(record.get("drawdown_from_high"))
    amount_ratio = _to_float(record.get("amount_to_avg_ratio"))
    score = 0.0
    risks: list[str] = []
    if drawdown > -0.02 and amount_ratio >= 2 and revenue_score < 5 and recent_event_score <= 0 and expansion_event_score <= 0:
        score += 10
        risks.append("near 52w high on trading spike without growth/event support")
    elif drawdown > -0.02 and recent_event_score <= 0:
        score += 4
        risks.append("near 52w high")
    return min(15.0, score), risks


def _classify_category(
    revenue: float,
    trading: float,
    momentum: float,
    recent_event: float,
    expansion_event: float,
    hype: float,
    survival: float,
    cfg: RadarFConfig,
) -> str:
    if survival >= cfg.survival_exclude_threshold:
        return "exclude_due_to_survival_risk"
    if hype >= 15 and revenue < 8 and recent_event <= 0 and expansion_event <= 0:
        return "theme_hype_risk"
    if revenue >= 18 and momentum >= 8:
        return "emerging_compounder"
    if expansion_event >= 6:
        return "market_expansion"
    if recent_event >= 5:
        return "new_product_adoption"
    if trading >= 15 and momentum >= 8:
        return "early_growth"
    return "early_growth"


def _default_recent_event_provider(record: dict, cfg: RadarFConfig) -> list[dict]:
    events: list[dict] = []
    events.extend(_fetch_recent_disclosure_events(record, cfg))
    events.extend(_fetch_recent_news_events(record, cfg))
    return events


def _fetch_recent_disclosure_events(record: dict, cfg: RadarFConfig) -> list[dict]:
    if not config.DART_API_KEY:
        return []
    try:
        import OpenDartReader

        dart = OpenDartReader(config.DART_API_KEY)
        code = str(record.get("code", "")).zfill(6)
        corp_code = dart.find_corp_code(code)
        if not corp_code:
            return []
        end = datetime.now()
        start = end - timedelta(days=cfg.event_lookback_days)
        df = dart.list(corp_code, start=start.strftime("%Y%m%d"), end=end.strftime("%Y%m%d"))
        if df is None or df.empty:
            return []
        out: list[dict] = []
        for _, row in df.head(cfg.event_max_disclosures).iterrows():
            out.append({
                "source": "dart",
                "date": str(row.get("rcept_dt", "")),
                "title": str(row.get("report_nm", "")),
                "summary": "",
            })
        return out
    except Exception:
        return []


def _fetch_recent_news_events(record: dict, cfg: RadarFConfig) -> list[dict]:
    name = str(record.get("name", "")).strip()
    if not name:
        return []
    try:
        from stock_db.collectors.text_data import get_news

        news = get_news(name)[: cfg.event_max_news]
        return [
            {
                "source": "news",
                "date": str(item.get("date", "")),
                "title": str(item.get("title", "")),
                "summary": str(item.get("summary", "")),
            }
            for item in news
        ]
    except Exception:
        return []


def _diagnostic_base_row(record: dict, stage1_score: float, overlap_index: dict[str, list[str]]) -> dict:
    code = str(record.get("code", "")).zfill(6)
    scored = score_candidate({**record, "event_scan_status": "skipped"})
    overlap_radars = overlap_index.get(code, [])
    return {
        "code": code,
        "name": str(record.get("name", "")),
        "market_cap": _fmt_number(record.get("market_cap")),
        "local_db_found": str(_local_db_found(record)).lower(),
        "local_db_used_for_scoring": str(LOCAL_DB_USED_FOR_SCORING).lower(),
        "source_coverage": "universe_plus_local_db" if _local_db_found(record) else "universe_only",
        "overlap_radars": "|".join(overlap_radars),
        "overlap_count": str(len(overlap_radars)),
        "has_price_data": str(_truthy(record.get("price_history_found"))).lower(),
        "has_trading_value_data": str(_to_float(record.get("amount")) > 0).lower(),
        "has_revenue_growth_data": str(_has_revenue_growth_data(record)).lower(),
        "has_quarterly_financial_data": "false",
        "has_event_data": "false",
        "missing_data": scored.get("missing_data", ""),
        "stage1_score": _fmt_number(stage1_score),
        "radar_f_score": scored.get("radar_f_score", ""),
        "radar_f_score_final": "",
        "selected_top4": "false",
        "needs_pipeline": "true",
        "event_scan_status": "skipped",
        "recent_event_score": "0.0",
        "market_expansion_event_score": "0.0",
        "event_match_status": "unknown",
        "event_match_confidence": "0.0",
        "rejected_event_count": "0",
        "low_confidence_event_count": "0",
        "trusted_event_count": "0",
        "exclusion_reason": "",
        "downrank_reason": "",
    }


def write_diagnostics(
    stage1_diag: list[dict],
    event_scanned: list[dict],
    candidates: list[dict],
    overlap_index: dict[str, list[str]],
    output_dir: Path,
) -> Path:
    event_by_code = {str(row.get("code", "")).zfill(6): row for row in event_scanned}
    candidate_codes = {str(row.get("code", "")).zfill(6) for row in candidates}
    final_by_code = {str(row.get("code", "")).zfill(6): row for row in candidates}
    rows: list[dict] = []
    for row in stage1_diag:
        code = row["code"]
        event_record = event_by_code.get(code, {})
        final_row = score_candidate(event_record) if event_record else score_candidate(row)
        updated = dict(row)
        updated["has_event_data"] = str(bool(event_record.get("recent_events"))).lower()
        updated["radar_f_score_final"] = final_by_code.get(code, {}).get("radar_f_score", final_row.get("radar_f_score", ""))
        updated["selected_top4"] = str(code in candidate_codes).lower()
        updated["needs_pipeline"] = final_by_code.get(code, final_row).get("needs_pipeline", "true")
        updated["event_scan_status"] = str(event_record.get("event_scan_status") or updated.get("event_scan_status") or "")
        updated["recent_event_score"] = final_row.get("recent_event_score", "")
        updated["market_expansion_event_score"] = final_row.get("market_expansion_event_score", "")
        updated["event_match_status"] = final_row.get("event_match_status", "")
        updated["event_match_confidence"] = final_row.get("event_match_confidence", "")
        updated["rejected_event_count"] = final_row.get("rejected_event_count", "")
        updated["low_confidence_event_count"] = final_row.get("low_confidence_event_count", "")
        updated["trusted_event_count"] = final_row.get("trusted_event_count", "")
        if code not in candidate_codes:
            updated["downrank_reason"] = _downrank_reason(event_record, final_row)
        radars = overlap_index.get(code, [])
        updated["overlap_radars"] = "|".join(radars)
        updated["overlap_count"] = str(len(radars))
        rows.append(updated)

    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / DIAGNOSTICS_FILE
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=DIAGNOSTIC_FIELDS)
        writer.writeheader()
        writer.writerows({field: row.get(field, "") for field in DIAGNOSTIC_FIELDS} for row in rows)
    return path


def load_radar_overlap_index(radar_dir: Path) -> dict[str, list[str]]:
    overlap: dict[str, list[str]] = {}
    for radar in ("A", "B", "C", "D"):
        path = radar_dir / f"오늘의후보_{radar}.csv"
        if not path.exists():
            continue
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    code = _extract_code_from_row(row)
                    if code:
                        overlap.setdefault(code, []).append(radar)
        except Exception:
            continue
    return overlap


def _extract_code_from_row(row: dict) -> str:
    for key in ("code", "종목코드", "종목코드 "):
        value = str(row.get(key, "") or "").strip()
        if re.fullmatch(r"\d{6}", value):
            return value
    for value in row.values():
        text = str(value or "").strip()
        if re.fullmatch(r"\d{6}", text):
            return text
    return ""


def _count_rejection(record: dict, cfg: RadarFConfig, counts: dict[str, int]) -> None:
    market_cap = _to_float(record.get("market_cap"))
    if market_cap <= 0:
        key = "market_cap_missing"
    elif not (cfg.market_cap_min <= market_cap <= cfg.market_cap_max):
        key = "market_cap_out_of_range"
    elif _truthy(record.get("trading_halt")) or _truthy(record.get("management_issue")):
        key = "survival_risk_excluded"
    else:
        key = "score_too_low"
    counts[key] = counts.get(key, 0) + 1


def _has_revenue_growth_data(record: dict) -> bool:
    return any(record.get(key) not in (None, "") for key in (
        "recent_revenue_yoy",
        "quarterly_revenue_yoy",
        "annual_revenue_yoy",
        "revenue_yoy",
    ))


def _downrank_reason(record: dict, final_row: dict) -> str:
    if not record:
        return "event_scan_missing"
    if final_row.get("category") == "exclude_due_to_survival_risk":
        return "survival_risk_excluded"
    if final_row.get("category") == "theme_hype_risk":
        return "theme_hype_risk"
    if _to_float(final_row.get("radar_f_score")) < 20:
        return "score_too_low"
    return "outside_top4"


def _load_price_stats(price_cache_db: Path) -> dict[str, dict]:
    if not price_cache_db.exists():
        return {}
    try:
        with sqlite3.connect(price_cache_db) as conn:
            conn.row_factory = sqlite3.Row
            latest_rows = conn.execute(
                """
                SELECT p.code, p.close AS latest_close, p.volume AS latest_volume
                FROM prices p
                JOIN (
                    SELECT code, MAX(date) AS max_date
                    FROM prices
                    GROUP BY code
                ) latest ON latest.code = p.code AND latest.max_date = p.date
                """
            ).fetchall()
            grouped_rows = conn.execute(
                """
                SELECT code,
                       MAX(high) AS high_52w,
                       MIN(low) AS low_52w,
                       AVG(close * volume) AS avg_amount_52w,
                       COUNT(*) AS price_rows
                FROM prices
                GROUP BY code
                """
            ).fetchall()
    except Exception:
        return {}

    stats = {str(row["code"]).zfill(6): dict(row) for row in grouped_rows}
    for row in latest_rows:
        code = str(row["code"]).zfill(6)
        stats.setdefault(code, {}).update(dict(row))
    return stats


def _read_event_cache(code: str, cfg: RadarFConfig) -> dict | None:
    key = _event_cache_key(code, cfg)
    if not cfg.event_cache_db.exists():
        return None
    try:
        with sqlite3.connect(cfg.event_cache_db) as conn:
            _init_event_cache(conn)
            row = conn.execute(
                "SELECT payload_json, updated_at FROM event_cache WHERE cache_key = ?",
                (key,),
            ).fetchone()
            if not row:
                return None
            if time.time() - float(row[1]) > 86400:
                return None
            return json.loads(row[0])
    except Exception:
        return None


def _write_event_cache(code: str, cfg: RadarFConfig, payload: dict) -> None:
    try:
        cfg.event_cache_db.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(cfg.event_cache_db) as conn:
            _init_event_cache(conn)
            conn.execute(
                """
                INSERT OR REPLACE INTO event_cache
                    (cache_key, code, scan_date, version, payload_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    _event_cache_key(code, cfg),
                    code,
                    date.today().isoformat(),
                    cfg.event_cache_version,
                    json.dumps(payload, ensure_ascii=False),
                    time.time(),
                ),
            )
            conn.commit()
    except Exception:
        pass


def _init_event_cache(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS event_cache (
            cache_key TEXT PRIMARY KEY,
            code TEXT,
            scan_date TEXT,
            version TEXT,
            payload_json TEXT,
            updated_at REAL
        )
        """
    )


def _event_cache_key(code: str, cfg: RadarFConfig) -> str:
    return f"{code}:{date.today().isoformat()}:{cfg.event_cache_version}"


def _attach_events(record: dict, payload: dict, status: str) -> dict:
    events = payload.get("events", []) if isinstance(payload, dict) else []
    return {
        **record,
        "event_scan_status": status,
        "recent_events": events,
        "event_text": _event_text(events),
    }


def _trim_events(events: list[dict], cfg: RadarFConfig) -> list[dict]:
    disclosure_count = 0
    news_count = 0
    out: list[dict] = []
    for event in events:
        source = str(event.get("source", ""))
        if source == "dart":
            if disclosure_count >= cfg.event_max_disclosures:
                continue
            disclosure_count += 1
        elif source == "news":
            if news_count >= cfg.event_max_news:
                continue
            news_count += 1
        out.append({
            "source": source,
            "date": str(event.get("date", "")),
            "title": str(event.get("title", "")),
            "summary": str(event.get("summary", "")),
        })
    return out


def _update_last_run_stats(
    records: list[dict],
    stage1: list[dict],
    scanned: list[dict],
    candidates: list[dict],
    overlap_index: dict[str, list[str]],
    rejection_counts: dict[str, int],
) -> None:
    stage1_codes = {str(row.get("code", "")).zfill(6) for row in stage1}
    candidate_codes = {str(row.get("code", "")).zfill(6) for row in candidates}
    stage1_overlap = sum(1 for code in stage1_codes if overlap_index.get(code))
    top4_overlap = sum(1 for code in candidate_codes if overlap_index.get(code))
    stage1_local_true = sum(1 for row in stage1 if _local_db_found(row))
    top4_local_true = sum(1 for row in candidates if str(row.get("local_db_found", "")).lower() == "true")
    LAST_RUN_STATS.clear()
    LAST_RUN_STATS.update({
        "universe_count": len(records),
        "pre_stage1_count": len(records),
        "market_cap_pass_count": sum(1 for row in records if _passes_base_filters(row, RadarFConfig())),
        "price_data_count": sum(1 for row in records if _truthy(row.get("price_history_found"))),
        "trading_value_data_count": sum(1 for row in records if _to_float(row.get("amount")) > 0),
        "revenue_growth_data_count": sum(1 for row in records if _has_revenue_growth_data(row)),
        "local_db_used_for_scoring": LOCAL_DB_USED_FOR_SCORING,
        "local_db_found_count": sum(1 for row in records if _local_db_found(row)),
        "local_db_missing_count": sum(1 for row in records if not _local_db_found(row)),
        "a_to_d_overlap_count": sum(1 for row in records if overlap_index.get(str(row.get("code", "")).zfill(6))),
        "a_to_d_overlap_ratio": _safe_ratio(sum(1 for row in records if overlap_index.get(str(row.get("code", "")).zfill(6))), len(records)),
        "stage1_count": len(stage1),
        "stage1_a_to_d_overlap": stage1_overlap,
        "stage1_local_db_found": stage1_local_true,
        "stage1_local_db_missing": len(stage1) - stage1_local_true,
        "api_scan_target_count": len(stage1),
        "event_scan_status": _count_values(row.get("event_scan_status") for row in scanned),
        "top4_count": len(candidates),
        "top4_a_to_d_overlap": top4_overlap,
        "top4_local_db_found_count": top4_local_true,
        "top4_local_db_missing_count": len(candidates) - top4_local_true,
        "top4_local_db_found": _count_values(row.get("local_db_found") for row in candidates),
        "top4_needs_pipeline_count": sum(1 for row in candidates if str(row.get("needs_pipeline", "")).lower() == "true"),
        "top4_event_score_count": sum(1 for row in candidates if _to_float(row.get("recent_event_score")) > 0),
        "local_db_missing_best_rank": _local_db_missing_best_rank(scanned or stage1),
        "rejection_counts": rejection_counts,
        "main_bottleneck": _infer_main_bottleneck(stage1, candidates, overlap_index, rejection_counts),
    })


def _count_values(values: Iterable[object]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        key = str(value or "")
        counts[key] = counts.get(key, 0) + 1
    return counts


def _safe_ratio(numer: int, denom: int) -> float:
    return round(numer / denom, 4) if denom else 0.0


def _local_db_missing_best_rank(records: list[dict]) -> str:
    scored = [(score_candidate(record), str(record.get("local_db_found", "")).lower()) for record in records]
    scored.sort(key=lambda item: _to_float(item[0]["radar_f_score"]), reverse=True)
    for idx, (_, local_found) in enumerate(scored, start=1):
        if local_found == "false":
            return str(idx)
    return ""


def _infer_main_bottleneck(
    stage1: list[dict],
    candidates: list[dict],
    overlap_index: dict[str, list[str]],
    rejection_counts: dict[str, int],
) -> str:
    if rejection_counts:
        top_rejection = max(rejection_counts.items(), key=lambda item: item[1])[0]
        if top_rejection in {"market_cap_missing", "market_cap_out_of_range"}:
            return top_rejection
    if stage1:
        overlap_count = sum(1 for row in stage1 if overlap_index.get(str(row.get("code", "")).zfill(6)))
        if overlap_count / len(stage1) >= 0.5:
            return "overlap_bias"
    if candidates and all(_to_float(row.get("recent_event_score")) == 0 for row in candidates):
        return "event_signal_missing"
    return "score_distribution"


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    return bool(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())


def _evaluate_event_match(event: object, record: dict) -> dict:
    item = event if isinstance(event, dict) else {"title": str(event or "")}
    title = str(item.get("title") or "")
    code = str(record.get("code") or "").zfill(6)
    stock_name = str(record.get("name") or "")
    source = str(item.get("source") or "").strip().lower()
    source_type = "filing" if source in {"dart", "filing"} else "news"
    unrelated_keywords = get_default_unrelated_keywords(code, stock_name)
    related_keywords = [
        keyword for keyword in (
        get_default_related_keywords(code, stock_name)
        + list(POSITIVE_EVENT_KEYWORDS)
        + list(NEGATIVE_EVENT_KEYWORDS)
        + list(PRODUCT_KEYWORDS)
        + list(EXPANSION_KEYWORDS)
        )
        if keyword not in unrelated_keywords
    ]
    return evaluate_news_stock_match(
        title=title,
        stock_name=stock_name,
        code=code,
        related_keywords=related_keywords,
        unrelated_keywords=unrelated_keywords,
        metadata={
            "source": source,
            "source_type": source_type,
            "code": code if source_type == "filing" else "",
            "summary": str(item.get("summary") or ""),
        },
    )


def _aggregate_event_match_status(matches: list[dict]) -> str:
    statuses = [str(match.get("status") or "unknown") for match in matches]
    if not statuses:
        return "unknown"
    trusted = [status for status in statuses if status in {"strong", "medium"}]
    low = [status for status in statuses if status in {"weak", "rejected"}]
    if trusted and low:
        return "mixed"
    if "strong" in trusted:
        return "strong"
    if "medium" in trusted:
        return "medium"
    if "weak" in statuses:
        return "weak"
    if "rejected" in statuses:
        return "rejected"
    return "unknown"


def _aggregate_event_match_confidence(matches: list[dict]) -> float:
    if not matches:
        return 0.0
    values = [_to_float(match.get("confidence")) for match in matches]
    return sum(values) / len(values) if values else 0.0


def _event_text(events: list[dict]) -> str:
    return " ".join(
        f"{event.get('title', '')} {event.get('summary', '')}"
        for event in events if isinstance(event, dict)
    )


def _fair_text(record: dict) -> str:
    values = [
        record.get("name"),
        record.get("sector"),
        record.get("theme"),
        record.get("event_text"),
    ]
    return " ".join(str(value or "") for value in values)


def _keyword_count(text: str, keywords: Iterable[str]) -> int:
    upper = text.upper()
    count = 0
    for keyword in keywords:
        key = keyword.upper()
        if key == "AI":
            if re.search(r"(?<![A-Z])AI(?![A-Z])", upper):
                count += 1
        elif key in upper:
            count += 1
    return count


def _growth_points(rate: float, thresholds: list[tuple[float, float]]) -> float:
    for threshold, points in thresholds:
        if rate >= threshold:
            return points
    return -5.0 if rate < -0.1 else 0.0


def _normalize_rate(value: object) -> float:
    rate = _to_float(value)
    if abs(rate) > 3:
        return rate / 100.0
    return rate


def _to_float(value: object) -> float:
    if value is None:
        return 0.0
    try:
        return float(str(value).replace(",", "").replace("%", "").strip())
    except ValueError:
        return 0.0


def _first_number(*values: object) -> float:
    for value in values:
        number = _to_float(value)
        if number:
            return number
    return 0.0


def _truthy(value: object) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "y"}


def _local_db_found(record: dict) -> bool:
    if "local_db_found" in record:
        return _truthy(record.get("local_db_found"))
    return False


def _fmt_number(value: object) -> str:
    return f"{_to_float(value):.1f}"


def _join(values: Iterable[str]) -> str:
    return "; ".join(v for v in values if v)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Radar_F Early Growth scanner")
    parser.add_argument("--output-dir", type=Path, default=config.RADAR_PATH)
    parser.add_argument("--db-path", type=Path, default=config.DB_PATH)
    parser.add_argument("--universe-path", type=Path, default=config.RADAR_F_UNIVERSE_CSV)
    parser.add_argument("--price-cache-db", type=Path, default=config.RADAR_F_PRICE_CACHE_DB)
    args = parser.parse_args()

    candidates = run(args.output_dir, args.db_path, args.universe_path, args.price_cache_db)
    print(f"Radar_F Early Growth Candidate: {len(candidates)} candidates -> {args.output_dir / OUTPUT_FILE}")


if __name__ == "__main__":
    main()
