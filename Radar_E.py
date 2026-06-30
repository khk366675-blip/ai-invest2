"""Radar E: Turnaround / Distressed Optionality scanner.

Radar_E is a rule-based broad-universe scanner for beaten-down-but-recovering
stocks. It uses only data fairly available across the full local universe plus
a cached recent event title scan for the Stage 1 shortlist. The local stock DB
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


RADAR_NAME = "E"
RADAR_LABEL = "Turnaround Optionality Candidate"
OUTPUT_FILE = "오늘의후보_E.csv"
DIAGNOSTICS_FILE = "오늘의후보_E_diagnostics.csv"
LOCAL_DB_USED_FOR_SCORING = False

OUTPUT_FIELDS = [
    "code",
    "name",
    "radar",
    "label",
    "category",
    "radar_e_score",
    "survival_score",
    "turnaround_score",
    "recovery_signal_score",
    "event_score",
    "deep_value_score",
    "danger_score",
    "overheat_penalty",
    "event_scan_status",
    "positive_event_count",
    "negative_event_count",
    "recent_positive_events",
    "recent_negative_events",
    "key_recovery_signals",
    "key_risk_signals",
    "manual_review_signals",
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
    "drawdown_from_52w_high",
    "rebound_from_52w_low",
    "trading_value_signal",
    "survival_score",
    "turnaround_score",
    "event_score",
    "danger_score",
    "overheat_penalty",
    "missing_data",
    "selected_top4",
    "exclusion_reason",
    "local_db_found",
    "overlap_radars",
    "overlap_count",
    "event_scan_status",
    "radar_e_score",
]

TURNAROUND_POSITIVE_KEYWORDS = (
    "흑자전환", "적자축소", "영업이익 흑자", "실적 개선", "잠정실적", "영업(잠정)",
    "구조조정", "사업재편", "구조개편", "비용절감", "원가절감",
    "유형자산처분결정", "자산매각", "매각",
    "회사합병결정", "영업양수도", "분할합병",
    "자기주식취득결정", "자사주취득", "배당결정", "현금배당",
    "단일판매ㆍ공급계약체결", "공급계약", "수주", "신규시설투자",
    "신규계약", "납품계약", "계약체결",
)

ORDER_RECOVERY_KEYWORDS = (
    "수주", "공급계약", "납품", "계약", "수출",
    "정책", "수혜", "지원사업", "정부과제",
    "MOU", "업무협약",
)

DANGER_HARD_KEYWORDS = (
    "관리종목", "거래정지", "매매정지", "상장폐지",
    "감사의견", "의견거절", "한정의견", "비적정",
    "계속기업", "자본잠식",
)

DANGER_SOFT_KEYWORDS = (
    "유상증자결정", "유상증자",
    "전환사채권발행결정", "전환사채", "CB",
    "신주인수권부사채권발행결정", "BW", "신주인수권",
    "감자결정", "감자",
    "불성실공시법인지정", "불성실공시",
    "최대주주변경",
    "횡령", "배임", "횡령ㆍ배임",
    "소송등의제기",
)

NEUTRAL_TITLE_KEYWORDS = (
    "사업보고서", "분기보고서", "반기보고서",
    "정정신고", "기타경영사항",
    "투자판단 관련",
)


@dataclass(frozen=True)
class RadarEConfig:
    market_cap_min: int = config.RADAR_E_MARKET_CAP_MIN
    market_cap_max: int = config.RADAR_E_MARKET_CAP_MAX
    top_n: int = config.RADAR_E_TOP_N
    pipeline_candidate_max: int = config.RADAR_E_PIPELINE_CANDIDATE_MAX
    danger_exclude_threshold: int = config.RADAR_E_DANGER_EXCLUDE_THRESHOLD
    stage1_limit: int = config.RADAR_E_STAGE1_LIMIT
    event_cache_db: Path = config.RADAR_E_EVENT_CACHE_DB
    event_cache_version: str = config.RADAR_E_EVENT_CACHE_VERSION
    event_lookback_days: int = config.RADAR_E_EVENT_LOOKBACK_DAYS
    event_max_disclosures: int = config.RADAR_E_EVENT_MAX_DISCLOSURES
    event_max_news: int = config.RADAR_E_EVENT_MAX_NEWS


LAST_RUN_STATS: dict[str, object] = {}


def scan_radar_e(
    records: Iterable[dict],
    radar_config: RadarEConfig | None = None,
) -> list[dict]:
    cfg = radar_config or RadarEConfig()
    scored: list[dict] = []
    for record in records:
        if not _passes_base_filters(record, cfg):
            continue
        row = score_candidate(record, cfg)
        if row["category"] == "exclude_due_to_danger":
            continue
        if _to_float(row["radar_e_score"]) < 10:
            continue
        scored.append(row)

    scored.sort(
        key=lambda row: (
            _to_float(row["radar_e_score"]),
            -_to_float(row["danger_score"]),
            -_to_float(row["overheat_penalty"]),
        ),
        reverse=True,
    )
    selected = scored[: min(cfg.top_n, cfg.pipeline_candidate_max)]
    for row in selected:
        row["recommended_next_step"] = "pipeline_candidate"
        row["needs_pipeline"] = "true"
        if row.get("category") == "needs_manual_review":
            row["recommended_next_step"] = "needs_manual_review"
    return selected


def score_candidate(record: dict, radar_config: RadarEConfig | None = None) -> dict:
    cfg = radar_config or RadarEConfig()
    missing: list[str] = []

    event_score, event_info = _score_events(record)
    survival_score, survival_signals = _score_survival(record, event_info)
    turnaround_score, turnaround_signals = _score_turnaround(record, missing)
    recovery_score, recovery_signals = _score_recovery_signal(record, missing)
    deep_value_score, deep_value_signals = _score_deep_value(record, turnaround_score, event_score, missing)
    danger_score, risk_signals = _score_danger(record, event_info)
    overheat_penalty, overheat_signals = _score_overheat(record, turnaround_score, event_score)

    final_score = (
        survival_score
        + turnaround_score
        + recovery_score
        + event_score
        + deep_value_score
        - danger_score
        - overheat_penalty
    )

    category = _classify_category(
        danger_score,
        turnaround_score,
        recovery_score,
        event_score,
        event_info,
        cfg,
    )

    return {
        "code": str(record.get("code", "")).zfill(6),
        "name": str(record.get("name", "")),
        "radar": RADAR_NAME,
        "label": RADAR_LABEL,
        "category": category,
        "radar_e_score": _fmt_number(final_score),
        "survival_score": _fmt_number(survival_score),
        "turnaround_score": _fmt_number(turnaround_score),
        "recovery_signal_score": _fmt_number(recovery_score),
        "event_score": _fmt_number(event_score),
        "deep_value_score": _fmt_number(deep_value_score),
        "danger_score": _fmt_number(danger_score),
        "overheat_penalty": _fmt_number(overheat_penalty),
        "event_scan_status": str(record.get("event_scan_status") or "skipped"),
        "positive_event_count": str(event_info["positive_event_count"]),
        "negative_event_count": str(event_info["negative_event_count"]),
        "recent_positive_events": _join(event_info["recent_positive_events"]),
        "recent_negative_events": _join(event_info["recent_negative_events"]),
        "key_recovery_signals": _join(survival_signals + turnaround_signals + recovery_signals + deep_value_signals),
        "key_risk_signals": _join(risk_signals + overheat_signals),
        "manual_review_signals": _join(event_info.get("manual_review_signals", [])),
        "missing_data": _join(sorted(set(missing))),
        "local_db_found": str(_local_db_found(record)).lower(),
        "local_db_used_for_scoring": str(LOCAL_DB_USED_FOR_SCORING).lower(),
        "needs_pipeline": "true",
        "recommended_next_step": "needs_manual_review",
    }


def load_local_record_index(db_path: Path | None = None) -> dict[str, dict]:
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
    target = universe_path or config.RADAR_E_UNIVERSE_CSV
    if not target.exists():
        return []

    price_stats = _load_price_stats(price_cache_db or config.RADAR_E_PRICE_CACHE_DB)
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
            drawdown = ((latest_close - high_52w) / high_52w) if latest_close and high_52w else 0.0
            rebound = ((latest_close - low_52w) / low_52w) if latest_close and low_52w else 0.0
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
                "drawdown_from_high": drawdown,
                "rebound_from_low": rebound,
                "amount_to_avg_ratio": amount_ratio,
                "price_history_found": bool(stats),
                "recent_revenue_yoy": row.get("recent_revenue_yoy") or row.get("RecentRevenueYoY") or "",
                "quarterly_revenue_yoy": row.get("quarterly_revenue_yoy") or row.get("QuarterlyRevenueYoY") or "",
                "annual_revenue_yoy": row.get("annual_revenue_yoy") or row.get("AnnualRevenueYoY") or "",
                "revenue_yoy": row.get("revenue_yoy") or row.get("RevenueYoY") or "",
                "pbr": row.get("PBR") or row.get("pbr") or "",
                "local_db_found": False,
            })
    return records


def build_radar_e_records(
    universe_path: Path | None = None,
    db_path: Path | None = None,
    price_cache_db: Path | None = None,
) -> list[dict]:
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
    cfg = RadarEConfig()
    target_dir = output_dir or config.RADAR_PATH
    records = build_radar_e_records(universe_path, db_path, price_cache_db)
    overlap_index = load_radar_overlap_index(target_dir)
    stage1, _, rejection_counts = build_stage1_diagnostics(records, cfg, overlap_index)
    event_scanned = recent_event_scan(stage1, cfg)
    candidates = scan_radar_e(event_scanned, cfg)
    _update_last_run_stats(records, stage1, event_scanned, candidates, overlap_index, rejection_counts)
    export_candidates(candidates, target_dir)
    return candidates


def select_stage1_candidates(records: Iterable[dict], radar_config: RadarEConfig | None = None) -> list[dict]:
    cfg = radar_config or RadarEConfig()
    stage1, _, _ = build_stage1_diagnostics(records, cfg, {})
    return stage1


def build_stage1_diagnostics(
    records: Iterable[dict],
    radar_config: RadarEConfig | None = None,
    overlap_index: dict[str, list[str]] | None = None,
) -> tuple[list[dict], list[dict], dict[str, int]]:
    cfg = radar_config or RadarEConfig()
    overlap = overlap_index or {}
    scored: list[tuple[float, dict]] = []
    rejection_counts: dict[str, int] = {}
    for record in records:
        if not _passes_base_filters(record, cfg):
            _count_rejection(record, cfg, rejection_counts)
            continue
        row = score_candidate({**record, "event_scan_status": "skipped"}, cfg)
        if row["category"] == "exclude_due_to_danger":
            rejection_counts["exclude_due_to_danger"] = rejection_counts.get("exclude_due_to_danger", 0) + 1
            continue
        scored.append((_to_float(row["radar_e_score"]), record))

    scored.sort(key=lambda item: item[0], reverse=True)
    selected_pairs = scored[: cfg.stage1_limit]
    selected_records = [record for _, record in selected_pairs]
    diagnostics = [_diagnostic_base_row(record, score, overlap) for score, record in selected_pairs]
    if len(scored) > cfg.stage1_limit:
        rejection_counts["score_too_low"] = rejection_counts.get("score_too_low", 0) + (len(scored) - cfg.stage1_limit)
    return selected_records, diagnostics, rejection_counts


def recent_event_scan(
    records: list[dict],
    radar_config: RadarEConfig | None = None,
    event_provider=None,
) -> list[dict]:
    cfg = radar_config or RadarEConfig()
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


def _passes_base_filters(record: dict, cfg: RadarEConfig) -> bool:
    market_cap = _to_float(record.get("market_cap"))
    if market_cap <= 0:
        return False
    if not (cfg.market_cap_min <= market_cap <= cfg.market_cap_max):
        return False
    if _truthy(record.get("trading_halt")) or _truthy(record.get("management_issue")):
        return False
    has_price_history = _truthy(record.get("price_history_found"))
    drawdown = _to_float(record.get("drawdown_from_high"))
    if has_price_history and drawdown > -0.35:
        return False
    amount = _to_float(record.get("amount"))
    if amount < 0:
        return False
    return True


def _score_survival(record: dict, event_info: dict) -> tuple[float, list[str]]:
    event_text = str(event_info.get("event_text", ""))
    signals: list[str] = []
    if _keyword_count(event_text, DANGER_HARD_KEYWORDS):
        return 0.0, ["survival_risk: hard danger keyword found"]
    score = 8.0 + 4.0
    signals.append("no_hard_danger_signals")
    amount = _to_float(record.get("amount"))
    if amount > 0:
        score += 3.0
        signals.append("recent_trading_volume_exists")
    return min(15.0, score), signals


def _score_turnaround(record: dict, missing: list[str]) -> tuple[float, list[str]]:
    yoy = None
    for key in ("recent_revenue_yoy", "quarterly_revenue_yoy", "annual_revenue_yoy", "revenue_yoy"):
        value = record.get(key)
        if value not in (None, ""):
            yoy = _normalize_rate(value)
            break
    if yoy is None:
        missing.append("universe_revenue_data")
        return 0.0, []

    signals: list[str] = []
    if yoy > 1.0:
        score = 25.0
        signals.append(f"revenue_yoy {yoy:.1%} (>100%)")
    elif yoy > 0.30:
        score = 20.0
        signals.append(f"revenue_yoy {yoy:.1%} (>30%)")
    elif yoy > 0.10:
        score = 15.0
        signals.append(f"revenue_yoy {yoy:.1%} (>10%)")
    elif yoy > 0.0:
        score = 10.0
        signals.append(f"revenue_yoy {yoy:.1%} (positive)")
    elif yoy >= -0.05:
        score = 5.0
        signals.append(f"revenue_yoy {yoy:.1%} (near breakeven)")
    else:
        score = 0.0
        if yoy < -0.20:
            score -= 3.0
            signals.append(f"revenue_yoy {yoy:.1%} (severe decline)")

    event_text = str(record.get("event_text", ""))
    if "흑자전환" in event_text:
        score += 10.0
        signals.append("흑자전환 event detected")

    return max(0.0, min(30.0, score)), signals


def _score_recovery_signal(record: dict, missing: list[str]) -> tuple[float, list[str]]:
    has_price_history = _truthy(record.get("price_history_found"))
    if not has_price_history:
        missing.append("price_history")
        return 0.0, []

    score = 0.0
    signals: list[str] = []

    rebound = _to_float(record.get("rebound_from_low"))
    if rebound > 0:
        if 0.20 <= rebound <= 1.0:
            score += 12.0
            signals.append(f"rebound_from_52w_low {rebound:.1%}")
        elif 0.05 <= rebound < 0.20:
            score += 7.0
            signals.append(f"early_rebound_from_52w_low {rebound:.1%}")
        elif 0.0 <= rebound < 0.05:
            score += 3.0
            signals.append(f"minimal_rebound_from_52w_low {rebound:.1%}")
        elif rebound > 1.0:
            score += 6.0
            signals.append(f"large_rebound_from_52w_low {rebound:.1%} (may be late)")

    drawdown = _to_float(record.get("drawdown_from_high"))
    if drawdown < 0:
        if -0.70 <= drawdown <= -0.40:
            score += 8.0
            signals.append(f"sweet_spot_drawdown {drawdown:.1%}")
        elif -0.40 < drawdown <= -0.35:
            score += 5.0
            signals.append(f"moderate_drawdown {drawdown:.1%}")
        elif -0.85 <= drawdown < -0.70:
            score += 4.0
            signals.append(f"deep_distress {drawdown:.1%}")
        elif drawdown < -0.85:
            score += 2.0
            signals.append(f"extreme_distress {drawdown:.1%}")

    amount_ratio = _to_float(record.get("amount_to_avg_ratio"))
    if amount_ratio >= 3:
        score += 5.0
        signals.append(f"amount_to_avg_ratio {amount_ratio:.1f}x")
    elif amount_ratio >= 2:
        score += 4.0
        signals.append(f"amount_to_avg_ratio {amount_ratio:.1f}x")
    elif amount_ratio >= 1.5:
        score += 2.0
        signals.append(f"amount_to_avg_ratio {amount_ratio:.1f}x")

    return max(0.0, min(25.0, score)), signals


def _score_events(record: dict) -> tuple[float, dict]:
    events = record.get("recent_events") or []
    positive: list[str] = []
    negative: list[str] = []
    manual_review: list[str] = []
    score = 0.0

    _STRONG_TURNAROUND = {"흑자전환", "적자축소", "영업이익 흑자", "실적 개선", "잠정실적", "영업(잠정)"}
    _RESTRUCTURING = {"구조조정", "사업재편", "구조개편", "비용절감", "원가절감",
                      "유형자산처분결정", "자산매각", "매각", "회사합병결정", "영업양수도", "분할합병"}
    _BUSINESS_RECOVERY = {"단일판매ㆍ공급계약체결", "공급계약", "수주", "신규시설투자",
                          "신규계약", "납품계약", "계약체결"}
    _SHAREHOLDER_RETURN = {"자기주식취득결정", "자사주취득", "배당결정", "현금배당"}

    for event in events:
        title = str(event.get("title", "") if isinstance(event, dict) else event)
        summary = str(event.get("summary", "") if isinstance(event, dict) else "")
        text = f"{title} {summary}"

        if _keyword_count(text, NEUTRAL_TITLE_KEYWORDS):
            manual_review.append(title)
            continue

        is_positive = False
        if _keyword_count(text, tuple(_STRONG_TURNAROUND)):
            positive.append(title)
            score += 6.0
            is_positive = True
        elif _keyword_count(text, tuple(_RESTRUCTURING)):
            positive.append(title)
            score += 5.0
            is_positive = True
        elif _keyword_count(text, tuple(_BUSINESS_RECOVERY)):
            positive.append(title)
            score += 4.0
            is_positive = True
        elif _keyword_count(text, tuple(_SHAREHOLDER_RETURN)):
            positive.append(title)
            score += 3.0
            is_positive = True

        if not is_positive and (_keyword_count(text, DANGER_HARD_KEYWORDS) or _keyword_count(text, DANGER_SOFT_KEYWORDS)):
            negative.append(title)

    all_text = _event_text(events)

    return min(20.0, score), {
        "positive_event_count": len(positive),
        "negative_event_count": len(negative),
        "recent_positive_events": positive[:5],
        "recent_negative_events": negative[:5],
        "manual_review_signals": manual_review[:5],
        "event_text": all_text,
    }


def _score_deep_value(record: dict, turnaround_score: float, event_score: float, missing: list[str]) -> tuple[float, list[str]]:
    if turnaround_score + event_score == 0:
        return 0.0, []

    score = 0.0
    signals: list[str] = []

    pbr = _normalize_pbr(record.get("pbr"))
    if pbr is not None and pbr > 0:
        if pbr < 0.3:
            score += 10.0
            signals.append(f"pbr {pbr:.2f} (extreme deep value)")
        elif pbr < 0.5:
            score += 8.0
            signals.append(f"pbr {pbr:.2f} (deep value)")
        elif pbr < 0.8:
            score += 5.0
            signals.append(f"pbr {pbr:.2f} (value)")
        elif pbr < 1.2:
            score += 2.0
            signals.append(f"pbr {pbr:.2f} (fair value)")
    else:
        drawdown = _to_float(record.get("drawdown_from_high"))
        if drawdown <= -0.60:
            score += 5.0
            signals.append(f"drawdown {drawdown:.1%} proxy for cheap valuation")
        elif drawdown <= -0.45:
            score += 3.0
            signals.append(f"drawdown {drawdown:.1%} proxy for cheap valuation")
        elif drawdown == 0.0:
            missing.append("valuation_data")

    return max(0.0, min(15.0, score)), signals


def _score_danger(record: dict, event_info: dict) -> tuple[float, list[str]]:
    event_text = str(event_info.get("event_text", ""))
    score = 0.0
    risks: list[str] = []

    _HARD_HIGH = {"관리종목", "거래정지", "매매정지", "상장폐지", "자본잠식", "계속기업"}
    _HARD_MED = {"감사의견", "의견거절", "한정의견", "비적정"}
    for kw in _HARD_HIGH:
        if kw in event_text:
            score += 20.0
            risks.append(f"hard_danger: {kw}")
    for kw in _HARD_MED:
        if kw in event_text:
            score += 15.0
            risks.append(f"hard_danger: {kw}")

    _SOFT_SCORES = {
        "감자결정": 12, "감자": 12,
        "횡령": 10, "배임": 10, "횡령ㆍ배임": 10,
        "불성실공시법인지정": 8, "불성실공시": 8,
        "유상증자결정": 8, "유상증자": 8,
        "전환사채권발행결정": 8, "전환사채": 8, "CB": 8,
        "신주인수권부사채권발행결정": 8, "BW": 8, "신주인수권": 8,
        "최대주주변경": 6,
        "소송등의제기": 5,
    }
    seen_soft: set[str] = set()
    for kw, pts in _SOFT_SCORES.items():
        if kw in event_text and kw not in seen_soft:
            score += pts
            risks.append(f"soft_danger: {kw}")
            seen_soft.add(kw)

    if _truthy(record.get("trading_halt")) or _truthy(record.get("management_issue")):
        score += 35.0
        risks.append("trading_halt_or_management_issue")

    if _to_float(record.get("capital_impairment_ratio")) >= 50:
        score += 25.0
        risks.append("capital_impairment >= 50%")

    yoy = None
    for key in ("recent_revenue_yoy", "quarterly_revenue_yoy", "annual_revenue_yoy", "revenue_yoy"):
        value = record.get(key)
        if value not in (None, ""):
            yoy = _normalize_rate(value)
            break
    if yoy is not None and yoy < -0.30:
        score += 5.0
        risks.append(f"continued_severe_decline revenue_yoy {yoy:.1%}")

    raw_score = score
    return min(50.0, raw_score), risks


def _score_overheat(record: dict, turnaround_score: float, event_score: float) -> tuple[float, list[str]]:
    drawdown = _to_float(record.get("drawdown_from_high"))
    amount_ratio = _to_float(record.get("amount_to_avg_ratio"))
    score = 0.0
    risks: list[str] = []

    if drawdown > -0.05 and event_score <= 0:
        score += 12.0
        risks.append("near_52w_high_no_event_support")
    elif drawdown > -0.10 and turnaround_score < 8 and event_score < 5:
        score += 10.0
        risks.append("near_52w_high_weak_fundamentals")
    elif amount_ratio >= 3 and drawdown > -0.15 and turnaround_score < 5 and event_score < 3:
        score += 8.0
        risks.append("volume_spike_near_high_no_support")

    return min(15.0, score), risks


def _classify_category(
    danger_score: float,
    turnaround_score: float,
    recovery_score: float,
    event_score: float,
    event_info: dict,
    cfg: RadarEConfig,
) -> str:
    if danger_score >= cfg.danger_exclude_threshold:
        return "exclude_due_to_danger"
    if turnaround_score >= 15:
        return "turnaround"
    positive_events = " ".join(event_info.get("recent_positive_events", []))
    _RESTRUCTURING_TERMS = ("구조조정", "사업재편", "자산매각", "합병", "분할")
    _ORDER_TERMS = ("수주", "공급계약", "정책")
    if any(term in positive_events for term in _RESTRUCTURING_TERMS):
        return "restructuring_optionality"
    if any(term in positive_events for term in _ORDER_TERMS):
        return "order_policy_recovery"
    if recovery_score >= 12:
        return "distressed_but_alive"
    if event_score >= 5:
        return "deep_value_recovery"
    return "needs_manual_review"


def _default_recent_event_provider(record: dict, cfg: RadarEConfig) -> list[dict]:
    events: list[dict] = []
    events.extend(_fetch_recent_disclosure_events(record, cfg))
    events.extend(_fetch_recent_news_events(record, cfg))
    return events


def _fetch_recent_disclosure_events(record: dict, cfg: RadarEConfig) -> list[dict]:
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


def _fetch_recent_news_events(record: dict, cfg: RadarEConfig) -> list[dict]:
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
    drawdown = _to_float(record.get("drawdown_from_high"))
    rebound = _to_float(record.get("rebound_from_low"))
    amount_ratio = _to_float(record.get("amount_to_avg_ratio"))
    return {
        "code": code,
        "name": str(record.get("name", "")),
        "market_cap": _fmt_number(record.get("market_cap")),
        "drawdown_from_52w_high": _fmt_number(drawdown),
        "rebound_from_52w_low": _fmt_number(rebound),
        "trading_value_signal": _fmt_number(amount_ratio),
        "survival_score": scored.get("survival_score", ""),
        "turnaround_score": scored.get("turnaround_score", ""),
        "event_score": scored.get("event_score", ""),
        "danger_score": scored.get("danger_score", ""),
        "overheat_penalty": scored.get("overheat_penalty", ""),
        "missing_data": scored.get("missing_data", ""),
        "selected_top4": "false",
        "exclusion_reason": "",
        "local_db_found": str(_local_db_found(record)).lower(),
        "overlap_radars": "|".join(overlap_radars),
        "overlap_count": str(len(overlap_radars)),
        "event_scan_status": "skipped",
        "radar_e_score": scored.get("radar_e_score", ""),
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
        updated["radar_e_score"] = final_by_code.get(code, {}).get("radar_e_score", final_row.get("radar_e_score", ""))
        updated["selected_top4"] = str(code in candidate_codes).lower()
        updated["event_scan_status"] = str(event_record.get("event_scan_status") or updated.get("event_scan_status") or "")
        if code not in candidate_codes:
            updated["exclusion_reason"] = _exclusion_reason(event_record, final_row)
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
    for radar in ("A", "B", "C", "D", "F"):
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


def _count_rejection(record: dict, cfg: RadarEConfig, counts: dict[str, int]) -> None:
    market_cap = _to_float(record.get("market_cap"))
    if market_cap <= 0:
        key = "market_cap_missing"
    elif not (cfg.market_cap_min <= market_cap <= cfg.market_cap_max):
        key = "market_cap_out_of_range"
    elif _truthy(record.get("trading_halt")) or _truthy(record.get("management_issue")):
        key = "danger_excluded"
    else:
        drawdown = _to_float(record.get("drawdown_from_high"))
        has_price = _truthy(record.get("price_history_found"))
        if has_price and drawdown > -0.35:
            key = "insufficient_drawdown"
        else:
            key = "score_too_low"
    counts[key] = counts.get(key, 0) + 1


def _exclusion_reason(record: dict, final_row: dict) -> str:
    if not record:
        return "event_scan_missing"
    if final_row.get("category") == "exclude_due_to_danger":
        return "danger_excluded"
    if _to_float(final_row.get("radar_e_score")) < 10:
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


def _read_event_cache(code: str, cfg: RadarEConfig) -> dict | None:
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


def _write_event_cache(code: str, cfg: RadarEConfig, payload: dict) -> None:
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


def _event_cache_key(code: str, cfg: RadarEConfig) -> str:
    return f"{code}:{date.today().isoformat()}:{cfg.event_cache_version}"


def _attach_events(record: dict, payload: dict, status: str) -> dict:
    events = payload.get("events", []) if isinstance(payload, dict) else []
    return {
        **record,
        "event_scan_status": status,
        "recent_events": events,
        "event_text": _event_text(events),
    }


def _trim_events(events: list[dict], cfg: RadarEConfig) -> list[dict]:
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
        "universe_total": len(records),
        "stage1_candidates": len(stage1),
        "stage1_a_to_f_overlap": stage1_overlap,
        "top4_count": len(candidates),
        "top4_a_to_f_overlap": top4_overlap,
        "stage1_local_db_found": stage1_local_true,
        "stage1_local_db_missing": len(stage1) - stage1_local_true,
        "local_db_missing_best_rank": _local_db_missing_best_rank(scanned or stage1),
        "event_scan_status": _count_values(row.get("event_scan_status") for row in scanned),
        "top4_event_score_count": sum(1 for row in candidates if _to_float(row.get("event_score")) > 0),
        "rejection_counts": rejection_counts,
        "main_bottleneck": _infer_main_bottleneck(stage1, candidates, overlap_index, rejection_counts),
        "local_db_used_for_scoring": LOCAL_DB_USED_FOR_SCORING,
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
    scored.sort(key=lambda item: _to_float(item[0]["radar_e_score"]), reverse=True)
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
        if top_rejection in {"market_cap_missing", "market_cap_out_of_range", "insufficient_drawdown"}:
            return top_rejection
    if stage1:
        overlap_count = sum(1 for row in stage1 if overlap_index.get(str(row.get("code", "")).zfill(6)))
        if overlap_count / len(stage1) >= 0.5:
            return "overlap_bias"
    if candidates and all(_to_float(row.get("event_score")) == 0 for row in candidates):
        return "event_signal_missing"
    return "score_distribution"


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    return bool(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())


def _event_text(events: list[dict]) -> str:
    return " ".join(
        f"{event.get('title', '')} {event.get('summary', '')}"
        for event in events if isinstance(event, dict)
    )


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


def _normalize_rate(value: object) -> float:
    rate = _to_float(value)
    if abs(rate) > 3:
        return rate / 100.0
    return rate


def _normalize_pbr(value: object) -> float | None:
    if value in (None, ""):
        return None
    try:
        v = float(str(value).replace(",", "").strip())
        return v if v > 0 else None
    except ValueError:
        return None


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
    parser = argparse.ArgumentParser(description="Run Radar_E Turnaround / Distressed Optionality scanner")
    parser.add_argument("--output-dir", type=Path, default=config.RADAR_PATH)
    parser.add_argument("--db-path", type=Path, default=config.DB_PATH)
    parser.add_argument("--universe-path", type=Path, default=config.RADAR_E_UNIVERSE_CSV)
    parser.add_argument("--price-cache-db", type=Path, default=config.RADAR_E_PRICE_CACHE_DB)
    args = parser.parse_args()

    candidates = run(args.output_dir, args.db_path, args.universe_path, args.price_cache_db)
    print(f"Radar_E Turnaround Optionality Candidate: {len(candidates)} candidates -> {args.output_dir / OUTPUT_FILE}")


if __name__ == "__main__":
    main()
