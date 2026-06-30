"""
market/snapshot.py
------------------
K-Market Risk Meter 기반 Market Snapshot 생성 모듈.

외부 API 호출 없음. LLM 호출 없음. 자동매매 없음.
stock_database.db를 필수 입력으로 사용하지 않는다.
모든 집계는 CSV 행 수 기반이며, DB 존재 여부로 종목을 필터링하지 않는다.
"""

from __future__ import annotations

import csv
import json
import math
from datetime import datetime
from pathlib import Path

try:
    from config import (
        CANDIDATE_REGISTRY_CSV,
        PORTFOLIO_POSITIONS_PATH,
        RADAR_PATH,
        MARKET_SNAPSHOT_JSON_PATH,
        MARKET_SNAPSHOT_MD_PATH,
    )
except Exception:
    _ROOT = Path(__file__).resolve().parent.parent
    _DATA = _ROOT / "data"
    CANDIDATE_REGISTRY_CSV    = _DATA / "candidate_registry.csv"
    PORTFOLIO_POSITIONS_PATH  = _DATA / "portfolio_positions.csv"
    RADAR_PATH                = _DATA / "radar_outputs"
    MARKET_SNAPSHOT_JSON_PATH = _DATA / "market_snapshot.json"
    MARKET_SNAPSHOT_MD_PATH   = _DATA / "market_snapshot.md"

from market.regime import calculate_k_market_risk_meter
from market.macro_assets import build_macro_summary, collect_macro_asset_snapshots
from market.investors_risk import load_investors_risk


_MARKET_INPUT_KEYS = (
    "kospi_trend",
    "kosdaq_trend",
    "breadth",
    "flows",
    "fx",
    "rates",
    "theme_concentration",
)


def _json_safe(value):
    """Return a JSON-compliant copy by replacing NaN/Infinity with None."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, tuple):
        return [_json_safe(item) for item in value]
    return value


def _json_safe_snapshot(snapshot: dict) -> dict:
    safe = _json_safe(snapshot)
    if not isinstance(safe, dict):
        return safe
    source_status = safe.setdefault("source_status", {})
    if not isinstance(source_status, dict):
        source_status = {}
        safe["source_status"] = source_status
    for group_key, prefix in (("global_assets", "global_assets"), ("korea_market", "korea_market")):
        assets = safe.get(group_key)
        if not isinstance(assets, dict):
            continue
        for key, metric in assets.items():
            if not isinstance(metric, dict) or "value" not in metric or "freshness" not in metric:
                continue
            if metric.get("value") is None and metric.get("freshness") in {"live", "stale"}:
                metric["freshness"] = "missing"
                warning = metric.get("warning")
                suffix = "Non-finite market value was normalized to null."
                metric["warning"] = f"{warning} {suffix}".strip() if warning else suffix
            freshness = str(metric.get("freshness") or "missing")
            source_status[f"{prefix}_{key}"] = "ok" if freshness == "live" else freshness
    return safe


def _empty_market_data(reason: str, *, status: str = "error") -> dict:
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "inputs": {k: None for k in _MARKET_INPUT_KEYS},
        "components": {},
        "warnings": [reason],
        "source_status": {
            "fdr": status,
            "pykrx": status,
            "fx": "missing",
            "rates": "missing",
            "market_data_cache": "error",
        },
        "cache": {
            "used": False,
            "status": "error",
            "generated_at": "",
            "trading_date": "",
            "age_hours": None,
        },
        "data_freshness": {
            "market_components_live": False,
            "uses_stale_market_data": False,
            "freshness_note": reason,
        },
    }


def _collect_market_data_inputs(lookback_days: int = 60) -> dict:
    try:
        from market.data import collect_market_risk_inputs

        return collect_market_risk_inputs(lookback_days=lookback_days)
    except Exception as exc:
        return _empty_market_data(f"market.data collector failed: {exc}", status="error")


def _market_data_status(market_data: dict) -> str:
    components = market_data.get("components", {}) if isinstance(market_data, dict) else {}
    statuses = [
        str(value.get("status", "missing"))
        for value in components.values()
        if isinstance(value, dict) and value.get("status") != "not_implemented"
    ]
    if not statuses:
        return "missing"
    ok_count = statuses.count("ok")
    if ok_count == len(statuses):
        return "ok"
    if ok_count > 0:
        return "partial"
    if "error" in statuses:
        return "error"
    return "missing"


def _build_market_data_quality(market_data: dict) -> dict:
    components = market_data.get("components", {}) if isinstance(market_data, dict) else {}
    cache = market_data.get("cache", {}) if isinstance(market_data, dict) else {}
    freshness = market_data.get("data_freshness", {}) if isinstance(market_data, dict) else {}

    core_keys = ("kospi_trend", "kosdaq_trend", "breadth", "flows")
    implemented_keys = (*core_keys, "theme_concentration", "fx", "rates")
    not_implemented_keys: tuple = ()
    cache_status = str(cache.get("status", "missing") or "missing")
    live_fetch = bool(freshness.get("market_components_live"))
    uses_stale = bool(freshness.get("uses_stale_market_data")) or cache_status == "stale"

    live_count = 0
    fresh_count = 0
    stale_count = 0
    local_count = 0
    manual_count = 0
    missing_count = 0

    for key in implemented_keys:
        comp = components.get(key, {}) if isinstance(components, dict) else {}
        score = comp.get("score") if isinstance(comp, dict) else None
        status = str(comp.get("status", "missing")) if isinstance(comp, dict) else "missing"
        comp_cache_status = str(comp.get("cache_status", "")) if isinstance(comp, dict) else ""
        source = str(comp.get("source", "")) if isinstance(comp, dict) else ""

        if score is None or status not in ("ok", "ok:pykrx_recent", "ok:bok", "ok:manual"):
            missing_count += 1
        elif status == "ok:manual":
            manual_count += 1
        elif key in core_keys and live_fetch:
            live_count += 1
        elif key in core_keys and comp_cache_status == "stale":
            stale_count += 1
        elif key in core_keys and cache_status == "fresh":
            fresh_count += 1
        elif source == "local_files":
            local_count += 1
        else:
            fresh_count += 1

    usable_core_count = live_count + fresh_count + manual_count
    if usable_core_count >= 4 and not uses_stale:
        confidence = "high"
        if manual_count > 0:
            confidence_reason = f"Four or more core market components available ({manual_count} from manual Excel upload)."
        else:
            confidence_reason = "Four core market components are live or fresh cached."
    elif usable_core_count >= 2 and not uses_stale:
        confidence = "medium"
        if manual_count > 0:
            confidence_reason = f"Two or three core market components available ({manual_count} from manual Excel upload)."
        else:
            confidence_reason = "Two or three core market components are live or fresh cached."
    else:
        confidence = "low"
        if uses_stale:
            confidence_reason = "Market Snapshot uses stale market data cache."
        elif usable_core_count <= 1:
            if manual_count > 0:
                confidence_reason = f"Only {manual_count} core market component available (from manual Excel upload)."
            else:
                confidence_reason = "Zero or one core market component is live or fresh cached."
        else:
            confidence_reason = "Market data coverage is limited."

    if usable_core_count == 0 and local_count > 0:
        confidence = "low"
        confidence_reason = "Only local theme data is available; no live/fresh core market components."

    return {
        "live_component_count": live_count,
        "fresh_component_count": fresh_count,
        "stale_component_count": stale_count,
        "local_component_count": local_count,
        "manual_component_count": manual_count,
        "missing_component_count": missing_count,
        "implemented_component_count": len(implemented_keys),
        "not_implemented_component_count": len(not_implemented_keys),
        "confidence": confidence,
        "confidence_reason": confidence_reason,
        "uses_stale_data": uses_stale,
        "has_live_market_data": live_fetch and live_count > 0,
    }


# ── CSV 읽기 헬퍼 ────────────────────────────────────────────────────────────

def _read_csv_safe(path: Path) -> tuple[list[dict], str]:
    """CSV 읽기. 성공 시 (rows, "ok"), 없으면 ([], "missing"), 오류 시 ([], "error")."""
    if not path.exists():
        return [], "missing"
    for encoding in ("utf-8-sig", "utf-8"):
        try:
            with path.open("r", encoding=encoding, newline="") as f:
                rows = list(csv.DictReader(f))
            return rows, "ok"
        except Exception:
            continue
    return [], "error"


def _read_radar_csvs(radar_dir: Path) -> tuple[list[dict], str]:
    """오늘의후보_*.csv를 모두 읽어 합산. 파일 없으면 ([], "missing")."""
    if not radar_dir.exists():
        return [], "missing"
    all_rows: list[dict] = []
    found = False
    for csv_path in sorted(radar_dir.glob("오늘의후보_*.csv")):
        found = True
        rows, _ = _read_csv_safe(csv_path)
        all_rows.extend(rows)
    return (all_rows, "ok") if found else ([], "missing")


# ── 후보 요약 ─────────────────────────────────────────────────────────────────

def _summarize_candidates(rows: list[dict]) -> dict:
    action_counts: dict[str, int] = {}
    conviction_counts: dict[str, int] = {"high": 0, "medium": 0, "low": 0}
    quality_low = 0
    risk_high = 0

    for row in rows:
        action = str(row.get("action", "")).strip()
        action_counts[action] = action_counts.get(action, 0) + 1

        conv = str(row.get("conviction", "")).strip().lower()
        if conv in conviction_counts:
            conviction_counts[conv] += 1

        qs_raw = str(row.get("quality_score", "")).strip()
        try:
            if qs_raw and float(qs_raw) < 60:
                quality_low += 1
        except ValueError:
            pass

        rs_raw = str(row.get("risk_score", "")).strip()
        try:
            if rs_raw and float(rs_raw) >= 70:
                risk_high += 1
        except ValueError:
            pass

    return {
        "total": len(rows),
        "action_counts": action_counts,
        "conviction_counts": conviction_counts,
        "quality_low_count": quality_low,
        "risk_high_count": risk_high,
    }


def _candidate_bullet(summary: dict) -> str:
    total = summary["total"]
    ac = summary["action_counts"]
    include  = ac.get("include", 0)
    watchlist = ac.get("watchlist", 0) + ac.get("watch", 0) + ac.get("speculative_watch", 0)
    data_req = ac.get("data_required", 0)
    exclude  = ac.get("exclude", 0)
    parts = [f"include {include}개", f"watchlist {watchlist}개"]
    if data_req:
        parts.append(f"data_required {data_req}개")
    if exclude:
        parts.append(f"exclude {exclude}개")
    return f"후보군 {total}개 중 {', '.join(parts)}입니다."


# ── 포지션 요약 ───────────────────────────────────────────────────────────────

def _parse_float(v: object) -> float:
    try:
        return float(str(v or "0").replace("%", "").replace(",", "").strip())
    except ValueError:
        return 0.0


def _summarize_positions(rows: list[dict]) -> dict:
    total_weight = 0.0
    cash_weight = 0.0
    high_risk = 0.0
    max_single = 0.0
    theme_weights: dict[str, float] = {}

    for row in rows:
        w = _parse_float(row.get("current_weight_pct"))
        asset_type = str(row.get("asset_type", "")).strip().lower()
        total_weight += w
        if asset_type == "cash":
            cash_weight += w
        else:
            max_single = max(max_single, w)
        if str(row.get("risk_level", "")).strip().lower() == "high":
            high_risk += w
        theme = str(row.get("theme", "")).strip()
        if theme and asset_type != "cash":
            theme_weights[theme] = theme_weights.get(theme, 0.0) + w

    top_theme = max(theme_weights, key=lambda t: theme_weights[t]) if theme_weights else None
    top_theme_pct = theme_weights[top_theme] if top_theme else 0.0
    non_cash = sum(1 for r in rows if str(r.get("asset_type", "")).strip().lower() != "cash")

    return {
        "total_weight_pct": round(total_weight, 1),
        "cash_weight_pct": round(cash_weight, 1),
        "position_count": non_cash,
        "max_single_position_pct": round(max_single, 1),
        "high_risk_weight_pct": round(high_risk, 1),
        "top_theme": top_theme,
        "top_theme_pct": round(top_theme_pct, 1),
    }


def _theme_concentration_score(top_theme_pct: float | None) -> float | None:
    if top_theme_pct is None:
        return None
    if top_theme_pct < 25:
        return 65.0
    if top_theme_pct <= 35:
        return 50.0
    return 35.0


def _position_bullet(pos: dict) -> str:
    cash = pos["cash_weight_pct"]
    top = pos["top_theme"]
    top_pct = pos["top_theme_pct"]
    if top:
        return f"현금 비중은 {cash:.1f}%이며, 최대 테마 비중은 {top} {top_pct:.1f}%입니다."
    return f"현금 비중은 {cash:.1f}%입니다."


# ── Radar 요약 ────────────────────────────────────────────────────────────────

def _radar_bullet(rows: list[dict], radar_dir: Path) -> str:
    total = len(rows)
    radar_f_count = 0
    if radar_dir.exists():
        for p in radar_dir.glob("오늘의후보_F*.csv"):
            r, _ = _read_csv_safe(p)
            radar_f_count += len(r)
    if radar_f_count:
        return f"오늘 Radar 후보는 총 {total}개이며, Radar_F 후보가 {radar_f_count}개 포함되어 있습니다."
    return f"오늘 Radar 후보는 총 {total}개입니다."


# ── title / key_takeaways ─────────────────────────────────────────────────────

_TITLES = {
    "risk_off":   "시장 방어 모드: 신규 편입보다 리스크 점검 우선",
    "neutral":    "중립 시장: 고확신 후보만 선별 검토",
    "risk_on":    "우호적 시장: 단, 테마 쏠림과 과열 여부 점검",
    "Overheated": "강한 시장 흐름: 과열 가능성 동시 점검",
    "Unknown":    "시장 데이터 부족: 중립 기준으로 후보와 포트폴리오 점검",
}

_KEY_TAKEAWAYS = {
    "risk_off": [
        "신규 편입보다 기존 포지션 리스크 점검을 우선합니다.",
        "risk_score가 높은 후보는 watchlist로 유지합니다.",
        "현금 비중과 단일 종목 집중도를 먼저 확인합니다.",
    ],
    "neutral": [
        "high conviction 후보만 starter 수준으로 검토합니다.",
        "data_required 후보는 pipeline 또는 debate 보강을 우선합니다.",
        "테마 쏠림이 있으면 신규 편입보다 교체매매를 우선 검토합니다.",
    ],
    "risk_on": [
        "quality_score가 양호한 high conviction 후보는 starter 검토가 가능합니다.",
        "risk_score 70 이상 후보는 우호적 시장에서도 제한합니다.",
        "risk_meter가 80 이상이면 과열 경고를 함께 확인합니다.",
    ],
    "Unknown": [
        "시장 데이터가 부족하므로 neutral 기준으로 판단합니다.",
        "후보군 데이터와 포트폴리오 비중을 먼저 점검합니다.",
        "Market Snapshot 데이터 소스를 보강해야 합니다.",
    ],
}


def _make_title(market_regime: str, risk_label: str) -> str:
    if risk_label == "Overheated":
        return _TITLES["Overheated"]
    if risk_label == "Unknown":
        return _TITLES["Unknown"]
    return _TITLES.get(market_regime, _TITLES["Unknown"])


def _make_key_takeaways(market_regime: str, risk_label: str) -> list[str]:
    if risk_label in ("Unknown", "Overheated"):
        key = "Unknown" if risk_label == "Unknown" else "risk_on"
        return _KEY_TAKEAWAYS.get(key, _KEY_TAKEAWAYS["Unknown"])
    return _KEY_TAKEAWAYS.get(market_regime, _KEY_TAKEAWAYS["Unknown"])


def _build_korea_market_section(
    *,
    korea_assets: dict,
    market_data: dict,
    risk_meter: float | int | None,
    market_regime: str,
    risk_label: str,
) -> dict:
    components = market_data.get("components", {}) if isinstance(market_data, dict) else {}
    breadth = components.get("breadth", {}) if isinstance(components, dict) else {}
    return {
        "kospi": korea_assets.get("kospi", {}),
        "kosdaq": korea_assets.get("kosdaq", {}),
        "breadth": breadth if isinstance(breadth, dict) else {},
        "korea_meter": {
            "label": "Korea Meter",
            "value": risk_meter,
            "market_regime": market_regime,
            "risk_label": risk_label,
            "source": "market.regime",
            "freshness": market_data.get("data_freshness", {}).get("freshness_note", ""),
        },
    }


def _parse_snapshot_date(value: object):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date()
    except Exception:
        return None


def _manual_market_metric(manual_snapshot: dict, market: str, label: str, symbol: str) -> dict | None:
    if not isinstance(manual_snapshot, dict) or manual_snapshot.get("status") not in {"ok", "partial"}:
        return None
    markets = manual_snapshot.get("markets", {})
    data = markets.get(market, {}) if isinstance(markets, dict) else {}
    if not isinstance(data, dict) or data.get("index_value") is None:
        return None
    warning = None
    if data.get("source_file") is None:
        warning = "manual Excel source file not recorded."
    return {
        "label": label,
        "value": data.get("index_value"),
        "change_1d_pct": data.get("change_pct"),
        "change_5d_pct": None,
        "change_20d_pct": None,
        "change_60d_pct": None,
        "position_120d_pct": None,
        "as_of": data.get("as_of") or manual_snapshot.get("as_of") or "",
        "source": "manual_market_snapshot_excel",
        "symbol": symbol,
        "freshness": manual_snapshot.get("freshness", "manual_file"),
        "warning": warning,
        "source_file": data.get("source_file"),
        "trading_value": data.get("trading_value"),
    }


def _merge_manual_korea_assets(korea_assets: dict, manual_snapshot: dict) -> tuple[dict, dict, list[str]]:
    merged = dict(korea_assets or {})
    source_updates: dict[str, str] = {}
    warnings: list[str] = []
    for key, market, label, symbol in (
        ("kospi", "KOSPI", "KOSPI", "KS11"),
        ("kosdaq", "KOSDAQ", "KOSDAQ", "KQ11"),
    ):
        metric = _manual_market_metric(manual_snapshot, market, label, symbol)
        if metric is None:
            continue
        existing = merged.get(key, {}) if isinstance(merged.get(key), dict) else {}
        existing_date = _parse_snapshot_date(existing.get("as_of"))
        manual_date = _parse_snapshot_date(metric.get("as_of"))
        if existing.get("value") is None or existing_date is None or (manual_date is not None and manual_date >= existing_date):
            merged[key] = metric
            source_updates[f"korea_market_{key}"] = "ok:manual_file"
        else:
            warnings.append(
                f"{label}: Excel 업로드 기준일 {metric.get('as_of')}이 자동 수집 기준일 {existing.get('as_of')}보다 오래되어 표시값은 자동 수집값을 유지했습니다."
            )
    return merged, source_updates, warnings


# ── 공개 API ──────────────────────────────────────────────────────────────────

def build_market_snapshot(
    *,
    candidate_registry_path: Path | None = None,
    portfolio_positions_path: Path | None = None,
    radar_path: Path | None = None,
) -> dict:
    """
    로컬 CSV 데이터를 읽어 Market Snapshot dict를 반환한다.

    stock_database.db를 참조하지 않는다.
    파일이 없어도 절대 예외를 던지지 않는다.
    """
    try:
        reg_path  = candidate_registry_path  or CANDIDATE_REGISTRY_CSV
        pos_path  = portfolio_positions_path or PORTFOLIO_POSITIONS_PATH
        r_dir     = radar_path               or RADAR_PATH

        warnings: list[str] = []
        source_status = {
            "candidate_registry": "missing",
            "portfolio_positions": "missing",
            "radar_outputs":       "missing",
            "market_data":         "missing",
            "market_data_fdr":     "missing",
            "market_data_pykrx":   "missing",
            "market_data_fx":      "missing",
            "market_data_rates":   "missing",
            "market_data_cache":   "missing",
            "market_data_freshness": "missing",
            "market_data_manual":  "missing",
            "market_macro_assets_cache": "missing",
        }

        # ── candidate_registry ────────────────────────────────────────────────
        cand_rows, cand_status = _read_csv_safe(reg_path)
        source_status["candidate_registry"] = cand_status
        if cand_status == "error":
            warnings.append(f"candidate_registry 읽기 실패: {reg_path}")

        cand_summary = _summarize_candidates(cand_rows)

        # ── portfolio_positions ───────────────────────────────────────────────
        pos_rows, pos_status = _read_csv_safe(pos_path)
        source_status["portfolio_positions"] = pos_status
        if pos_status == "error":
            warnings.append(f"portfolio_positions 읽기 실패: {pos_path}")

        pos_summary = _summarize_positions(pos_rows)

        # ── radar_outputs ─────────────────────────────────────────────────────
        radar_rows, radar_status = _read_radar_csvs(r_dir)
        source_status["radar_outputs"] = radar_status
        if radar_status == "error":
            warnings.append(f"radar_outputs 읽기 실패: {r_dir}")

        # ── inputs for risk meter ────────────────────────────────────────────
        theme_score = _theme_concentration_score(
            pos_summary["top_theme_pct"] if pos_summary["position_count"] > 0 else None
        )
        market_data = _collect_market_data_inputs()
        warnings.extend(market_data.get("warnings", []))
        market_source_status = market_data.get("source_status", {})

        inputs: dict[str, float | None] = {k: None for k in _MARKET_INPUT_KEYS}
        for key in _MARKET_INPUT_KEYS:
            inputs[key] = market_data.get("inputs", {}).get(key)
        if inputs.get("theme_concentration") is None and theme_score is not None:
            inputs["theme_concentration"] = theme_score

        source_status["market_data"] = _market_data_status(market_data)
        source_status["market_data_fdr"] = market_source_status.get("fdr", "missing")
        source_status["market_data_pykrx"] = market_source_status.get("pykrx", "missing")
        source_status["market_data_fx"] = market_source_status.get("fx", "missing")
        source_status["market_data_rates"] = market_source_status.get("rates", "missing")
        source_status["market_data_cache"] = market_source_status.get(
            "market_data_cache",
            market_data.get("cache", {}).get("status", "missing"),
        )
        manual_snapshot_status = market_source_status.get("manual_market_snapshot", "missing")
        source_status["market_data_manual"] = (
            "ok:excel" if manual_snapshot_status == "ok"
            else "partial:excel" if manual_snapshot_status == "partial"
            else "missing"
        )
        for key, value in market_source_status.items():
            if str(key).startswith("manual_"):
                source_status[key] = value
        if manual_snapshot_status in {"ok", "partial"}:
            source_status["manual_market_snapshot"] = manual_snapshot_status
            source_status["manual_market_snapshot_as_of"] = market_source_status.get("manual_market_snapshot_as_of", "")
        data_freshness = market_data.get("data_freshness", {})
        if data_freshness.get("uses_stale_market_data"):
            source_status["market_data_freshness"] = "stale"
        elif data_freshness.get("market_components_live"):
            source_status["market_data_freshness"] = "live"
        elif market_data.get("as_of"):
            source_status["market_data_freshness"] = "manual"
        else:
            source_status["market_data_freshness"] = "missing"
        market_data_quality = _build_market_data_quality(market_data)

        meter_inputs = dict(inputs)
        core_market_keys = ("kospi_trend", "kosdaq_trend", "breadth", "flows", "fx", "rates")
        if all(meter_inputs.get(key) is None for key in core_market_keys) and meter_inputs.get("theme_concentration") is not None:
            warnings.append(
                "Only theme_concentration is available; using neutral theme input for risk meter until core market data is available."
            )
            meter_inputs["theme_concentration"] = 50.0

        meter_result = calculate_k_market_risk_meter(
            {k: v for k, v in meter_inputs.items() if v is not None} or None
        )
        warnings.extend(meter_result.get("warnings", []))

        # ── summary_bullets ───────────────────────────────────────────────────
        summary_bullets: list[str] = []
        if cand_rows:
            summary_bullets.append(_candidate_bullet(cand_summary))
            if cand_summary["risk_high_count"] > 0:
                summary_bullets.append(
                    f"risk_score 70 이상 후보가 {cand_summary['risk_high_count']}개 있어 신규 편입 전 리스크 점검이 필요합니다."
                )
        if pos_rows:
            summary_bullets.append(_position_bullet(pos_summary))
        if radar_rows:
            summary_bullets.append(_radar_bullet(radar_rows, r_dir))
        # Manual Excel upload bullets
        _mkt_components = market_data.get("components", {})
        _breadth_comp = _mkt_components.get("breadth", {}) if isinstance(_mkt_components, dict) else {}
        _flows_comp = _mkt_components.get("flows", {}) if isinstance(_mkt_components, dict) else {}
        if isinstance(_breadth_comp, dict) and _breadth_comp.get("source") == "manual_market_snapshot_excel":
            _b_latest = _breadth_comp.get("latest", {}) or {}
            _as_of = _b_latest.get("as_of") or ""
            _ratio = _b_latest.get("advance_ratio")
            _as_of_str = f" (as_of {_as_of})" if _as_of else ""
            _ratio_str = f" 상승종목 비율 {_ratio}%" if _ratio is not None else ""
            _source_label = "Excel 업로드 기준"
            summary_bullets.append(f"{_source_label}: 시장 폭{_ratio_str}{_as_of_str}.")
        if isinstance(_flows_comp, dict) and _flows_comp.get("source") == "manual_market_snapshot_excel":
            _f_latest = _flows_comp.get("latest", {}) or {}
            _as_of = _f_latest.get("as_of") or ""
            _fi_net = _f_latest.get("foreign_institution_net_buy")
            _win = _f_latest.get("window_days", 5)
            _as_of_str = f" (as_of {_as_of})" if _as_of else ""
            _source_label = "Excel 업로드 기준"
            if _fi_net is not None:
                _direction = "순매수" if _fi_net >= 0 else "순매도"
                _eok = round(abs(_fi_net) / 1e8, 0)
                summary_bullets.append(
                    f"{_source_label}: 외국인+기관 {_win}거래일 누계 {_direction} {_eok:.0f}억원{_as_of_str}."
                )
            else:
                summary_bullets.append(f"{_source_label}: 투자자 수급 사용 중{_as_of_str}.")
        if not summary_bullets:
            summary_bullets.append("데이터 소스가 모두 비어 있습니다. CSV 파일을 먼저 생성하세요.")

        market_regime = meter_result.get("market_regime", "neutral")
        risk_label    = meter_result.get("risk_label", "Unknown")
        risk_meter    = meter_result.get("risk_meter", 50)

        macro_assets = collect_macro_asset_snapshots()
        global_assets = macro_assets.get("global_assets", {})
        manual_market_snapshot = market_data.get("manual_market_snapshot", {})
        korea_assets, manual_asset_status, manual_asset_warnings = _merge_manual_korea_assets(
            macro_assets.get("korea_assets", {}),
            manual_market_snapshot if isinstance(manual_market_snapshot, dict) else {},
        )
        warnings.extend(manual_asset_warnings)
        korea_market = _build_korea_market_section(
            korea_assets=korea_assets,
            market_data=market_data,
            risk_meter=risk_meter,
            market_regime=market_regime,
            risk_label=risk_label,
        )
        macro_summary = build_macro_summary(
            global_assets if isinstance(global_assets, dict) else {},
            korea_market,
            market_regime=market_regime,
        )
        if macro_summary.get("one_line"):
            summary_bullets.insert(0, macro_summary["one_line"])
        source_status.update(macro_assets.get("source_status", {}))
        source_status.update(manual_asset_status)
        warnings.extend(macro_assets.get("warnings", []))

        # ── Investors Risk Radar (시장/거시 리스크 점수) ──────────────────────
        investors_risk = load_investors_risk()
        source_status["investors_risk"] = investors_risk.get("status", "missing")
        if investors_risk.get("warnings"):
            # Risk 파일 없음/파싱 실패는 warning으로 표시하지 않음 (수동 생성 파일)
            pass

        now = datetime.now()
        snapshot = {
            "generated_at":  now.isoformat(timespec="seconds"),
            "as_of":         market_data.get("as_of") or now.strftime("%Y-%m-%d"),
            "date":          now.strftime("%Y-%m-%d"),
            "title":         _make_title(market_regime, risk_label),
            "market_regime": market_regime,
            "risk_meter":    risk_meter,
            "risk_label":    risk_label,
            "summary_bullets":  summary_bullets,
            "key_takeaways":    _make_key_takeaways(market_regime, risk_label),
            "components":       meter_result.get("components", {}),
            "warnings":         warnings,
            "source_status":    source_status,
            "inputs":           inputs,
            "global_assets":     global_assets,
            "korea_market":      korea_market,
            "macro_summary":     macro_summary,
            "manual_market_snapshot": manual_market_snapshot,
            "macro_assets_cache": macro_assets.get("cache", {}),
            "market_data": {
                "generated_at": market_data.get("generated_at"),
                "components":   market_data.get("components", {}),
                "warnings":     market_data.get("warnings", []),
                "cache":        market_data.get("cache", {}),
                "data_freshness": market_data.get("data_freshness", {}),
                "manual_market_snapshot": manual_market_snapshot,
            },
            "market_data_quality": market_data_quality,
            "coverage": {
                "candidate_count":          cand_summary["total"],
                "portfolio_position_count": pos_summary["position_count"],
                "radar_candidate_count":    len(radar_rows),
                "db_required":              False,
                "note": "Market Snapshot does not filter by stock_database.db.",
            },
            "investors_risk": investors_risk,
        }
        return _json_safe_snapshot(snapshot)
    except Exception as exc:
        return _fallback_snapshot(str(exc))


def _fallback_snapshot(reason: str) -> dict:
    now = datetime.now()
    snapshot = {
        "generated_at":  now.isoformat(timespec="seconds"),
        "date":          now.strftime("%Y-%m-%d"),
        "title":         _TITLES["Unknown"],
        "market_regime": "neutral",
        "risk_meter":    50,
        "risk_label":    "Unknown",
        "summary_bullets":  [f"Market Snapshot 생성 오류: {reason}"],
        "key_takeaways":    _KEY_TAKEAWAYS["Unknown"],
        "components":       {},
        "warnings":         [f"Fallback snapshot due to error: {reason}"],
        "source_status": {
            "candidate_registry": "error",
            "portfolio_positions": "error",
            "radar_outputs":       "error",
            "market_data":         "error",
            "market_data_fdr":     "error",
            "market_data_pykrx":   "error",
            "market_data_fx":      "missing",
            "market_data_rates":   "missing",
            "market_data_cache":   "error",
            "market_data_freshness": "missing",
            "market_data_manual":  "missing",
            "market_macro_assets_cache": "missing",
        },
        "inputs": {k: None for k in _MARKET_INPUT_KEYS},
        "global_assets": {},
        "korea_market": {},
        "macro_summary": {
            "global_risk": "unknown",
            "korea_health": "unknown",
            "fx_pressure": "unknown",
            "commodity_pressure": "unknown",
            "one_line": "주요 데이터 일부가 누락되어 시장 국면 판단 신뢰도가 낮습니다.",
        },
        "macro_assets_cache": {"used": False, "status": "missing", "generated_at": "", "age_hours": None},
        "market_data": _empty_market_data(f"fallback snapshot: {reason}"),
        "market_data_quality": _build_market_data_quality(_empty_market_data(f"fallback snapshot: {reason}")),
        "coverage": {
            "candidate_count":          0,
            "portfolio_position_count": 0,
            "radar_candidate_count":    0,
            "db_required":              False,
            "note": "Fallback snapshot due to error.",
        },
        "investors_risk": {
            "status": "error",
            "score": None,
            "max_score": 100,
            "label": None,
            "summary": None,
            "generated_at": None,
            "generated_at_kst": None,
            "source_file": None,
            "source_dir": None,
            "direction": "higher_is_riskier",
            "investor_scores": [],
            "key_indicators": [],
            "warnings": ["Fallback snapshot - Risk data not loaded."],
        },
    }
    return _json_safe_snapshot(snapshot)


def build_market_snapshot_markdown(snapshot: dict) -> str:
    """Market Snapshot dict → markdown 문자열."""
    lines: list[str] = [
        "# Market Snapshot",
        "",
        f"- **Generated at**: {snapshot.get('generated_at', '-')}",
        f"- **Market Regime**: {snapshot.get('market_regime', '-')}",
        f"- **K-Market Risk Meter**: {snapshot.get('risk_meter', '-')} ({snapshot.get('risk_label', '-')})",
        "",
        "## Summary",
        "",
    ]
    for bullet in snapshot.get("summary_bullets", []):
        lines.append(f"- {bullet}")

    lines += [
        "",
        "## Key Takeaways",
        "",
    ]
    for item in snapshot.get("key_takeaways", []):
        lines.append(f"- {item}")

    macro_summary = snapshot.get("macro_summary", {})
    if isinstance(macro_summary, dict):
        lines += ["", "## Macro Summary", ""]
        lines.append(f"- global_risk: {macro_summary.get('global_risk', '-')}")
        lines.append(f"- korea_health: {macro_summary.get('korea_health', '-')}")
        lines.append(f"- fx_pressure: {macro_summary.get('fx_pressure', '-')}")
        lines.append(f"- commodity_pressure: {macro_summary.get('commodity_pressure', '-')}")
        if macro_summary.get("one_line"):
            lines.append(f"- note: {macro_summary.get('one_line')}")

    def _append_asset_group(title: str, assets: dict) -> None:
        lines.extend(["", f"## {title}", ""])
        if not isinstance(assets, dict) or not assets:
            lines.append("- no data")
            return
        for key, metric in assets.items():
            if not isinstance(metric, dict):
                continue
            lines.append(
                f"- **{metric.get('label', key)}**: {metric.get('value', '-')} "
                f"(1D {metric.get('change_1d_pct', '-')}, 20D {metric.get('change_20d_pct', '-')}, "
                f"120D pos {metric.get('position_120d_pct', '-')}, "
                f"{metric.get('freshness', '-')}/{metric.get('source', '-')}, as_of {metric.get('as_of', '-')})"
            )

    _append_asset_group("Global Assets", snapshot.get("global_assets", {}))
    korea_market = snapshot.get("korea_market", {})
    if isinstance(korea_market, dict):
        _append_asset_group(
            "Korea Market",
            {k: v for k, v in korea_market.items() if k in {"kospi", "kosdaq"}},
        )
        lines += ["", "## Korea Meter / Breadth", ""]
        breadth = korea_market.get("breadth", {})
        korea_meter = korea_market.get("korea_meter", {})
        lines.append(f"- Korea Meter: {korea_meter.get('value', '-')} ({korea_meter.get('market_regime', '-')})")
        if isinstance(breadth, dict):
            lines.append(f"- Breadth: {breadth.get('score', '-')} ({breadth.get('status', '-')}, {breadth.get('source', '-')})")

    warnings = snapshot.get("warnings", [])
    lines += ["", "## Warnings", ""]
    if warnings:
        for w in warnings:
            lines.append(f"- {w}")
    else:
        lines.append("No major warnings.")

    ss = snapshot.get("source_status", {})
    lines += ["", "## Source Status", ""]
    for key in (
        "candidate_registry",
        "portfolio_positions",
        "radar_outputs",
        "market_data",
        "market_data_fdr",
        "market_data_pykrx",
        "market_data_fx",
        "market_data_rates",
        "market_data_cache",
        "market_data_freshness",
        "market_data_manual",
        "market_macro_assets_cache",
        "global_assets_sp500",
        "global_assets_nasdaq100",
        "global_assets_vix",
        "global_assets_usdkrw",
        "global_assets_dxy",
        "global_assets_us10y",
        "global_assets_gold",
        "global_assets_silver",
        "global_assets_wti",
        "korea_market_kospi",
        "korea_market_kosdaq",
    ):
        lines.append(f"- **{key}**: {ss.get(key, '-')}")

    market_data = snapshot.get("market_data", {})
    market_components = market_data.get("components", {}) if isinstance(market_data, dict) else {}
    if market_components:
        lines += ["", "## Market Data Components", ""]
        for key, comp in market_components.items():
            if not isinstance(comp, dict):
                continue
            lines.append(
                f"- **{key}**: {comp.get('score', '-')} "
                f"({comp.get('status', '-')}, {comp.get('source', '-')}) - {comp.get('reason', '')}"
            )

    quality = snapshot.get("market_data_quality", {})
    if quality:
        cache = snapshot.get("market_data", {}).get("cache", {})
        freshness = snapshot.get("market_data", {}).get("data_freshness", {})
        lines += ["", "## Market Data Quality", ""]
        lines.append(f"- confidence: {quality.get('confidence', '-')}")
        lines.append(f"- confidence_reason: {quality.get('confidence_reason', '-')}")
        lines.append(f"- live_component_count: {quality.get('live_component_count', 0)}")
        lines.append(f"- fresh_component_count: {quality.get('fresh_component_count', 0)}")
        lines.append(f"- stale_component_count: {quality.get('stale_component_count', 0)}")
        lines.append(f"- missing_component_count: {quality.get('missing_component_count', 0)}")
        lines.append(f"- not_implemented_component_count: {quality.get('not_implemented_component_count', 0)}")
        lines.append(f"- cache_status: {cache.get('status', '-')}")
        lines.append(f"- cache_generated_at: {cache.get('generated_at', '-')}")
        lines.append(f"- freshness_note: {freshness.get('freshness_note', '-')}")

    cov = snapshot.get("coverage", {})
    lines += ["", "## Coverage", ""]
    lines.append(f"- candidate_count: {cov.get('candidate_count', 0)}")
    lines.append(f"- portfolio_position_count: {cov.get('portfolio_position_count', 0)}")
    lines.append(f"- radar_candidate_count: {cov.get('radar_candidate_count', 0)}")
    lines.append(f"- db_required: {str(cov.get('db_required', False)).lower()}")
    if cov.get("note"):
        lines.append(f"- note: {cov['note']}")

    lines.append("")
    return "\n".join(lines)


def write_market_snapshot(
    snapshot: dict | None = None,
    *,
    json_path: Path | None = None,
    md_path: Path | None = None,
) -> dict:
    """
    snapshot을 JSON + MD로 저장한다.
    snapshot이 None이면 build_market_snapshot()을 호출한다.
    파일 I/O 예외는 warnings에 기록하고 snapshot을 반환한다.
    """
    if snapshot is None:
        snapshot = build_market_snapshot()
    snapshot = _json_safe_snapshot(snapshot)

    j_path = json_path or MARKET_SNAPSHOT_JSON_PATH
    m_path = md_path   or MARKET_SNAPSHOT_MD_PATH

    try:
        j_path.parent.mkdir(parents=True, exist_ok=True)
        j_path.write_text(
            json.dumps(snapshot, ensure_ascii=False, indent=2, allow_nan=False),
            encoding="utf-8",
        )
    except Exception as exc:
        snapshot.setdefault("warnings", []).append(f"JSON 저장 실패: {exc}")

    try:
        m_path.parent.mkdir(parents=True, exist_ok=True)
        m_path.write_text(
            build_market_snapshot_markdown(snapshot),
            encoding="utf-8",
        )
    except Exception as exc:
        snapshot.setdefault("warnings", []).append(f"Markdown 저장 실패: {exc}")

    return snapshot


def load_market_snapshot(json_path: Path | None = None) -> dict:
    """
    저장된 Market Snapshot JSON을 읽는다.
    파일이 없거나 읽기 실패하면 build_market_snapshot()을 반환한다.
    파일 저장은 하지 않는다.
    """
    path = json_path or MARKET_SNAPSHOT_JSON_PATH
    if path.exists():
        try:
            return _json_safe_snapshot(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            pass
    return _json_safe_snapshot(build_market_snapshot())
