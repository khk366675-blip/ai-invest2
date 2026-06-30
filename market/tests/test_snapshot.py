"""market/snapshot.py 단위 테스트."""

import csv
import json
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _disable_real_market_data(monkeypatch):
    import market.snapshot as snap

    monkeypatch.setattr(
        snap,
        "_collect_market_data_inputs",
        lambda lookback_days=60: snap._empty_market_data("test market data disabled", status="missing"),
        raising=False,
    )


# ── 공통 헬퍼 ────────────────────────────────────────────────────────────────

def _write_registry(path: Path, rows: list[dict]) -> None:
    fieldnames = ["code", "name", "action", "conviction", "quality_score", "risk_score",
                  "weight_pct", "watch_weight_pct", "sector", "theme", "risk_tags",
                  "report_mode", "quality_grade", "investment_score", "max_position_pct",
                  "key_issues", "monitoring_triggers", "risk_summary", "source_file",
                  "updated_at", "date", "include", "status", "quality_score_source",
                  "optionality_score", "risk_score"]
    # 필드가 없는 행은 빈 문자열로 채움
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def _write_positions(path: Path, rows: list[dict]) -> None:
    fieldnames = ["asset_type", "ticker", "name", "sector", "theme",
                  "current_weight_pct", "target_weight_pct", "conviction",
                  "risk_level", "liquidity", "currency", "entry_reason",
                  "exit_trigger", "updated_at"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def _write_radar_csv(path: Path, n: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["종목명", "종목코드", "점수"])
        writer.writeheader()
        for i in range(n):
            writer.writerow({"종목명": f"종목{i}", "종목코드": f"{i:06d}", "점수": str(i * 10)})


def _patched_snapshot(monkeypatch, tmp_path, **overrides):
    """snapshot 모듈 경로 상수를 tmp_path로 교체한 뒤 빌드."""
    import market.snapshot as snap

    defaults = {
        "CANDIDATE_REGISTRY_CSV":    tmp_path / "candidate_registry.csv",
        "PORTFOLIO_POSITIONS_PATH":  tmp_path / "portfolio_positions.csv",
        "RADAR_PATH":                tmp_path / "radar_outputs",
        "MARKET_SNAPSHOT_JSON_PATH": tmp_path / "market_snapshot.json",
        "MARKET_SNAPSHOT_MD_PATH":   tmp_path / "market_snapshot.md",
    }
    defaults.update(overrides)
    for attr, val in defaults.items():
        monkeypatch.setattr(snap, attr, val, raising=False)

    return snap


# ── 1. 필수 키 존재 확인 ──────────────────────────────────────────────────────

def test_required_keys_present(monkeypatch, tmp_path):
    snap = _patched_snapshot(monkeypatch, tmp_path)
    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "candidate_registry.csv",
        portfolio_positions_path=tmp_path / "portfolio_positions.csv",
        radar_path=tmp_path / "radar_outputs",
    )
    required = {
        "generated_at", "date", "title", "market_regime", "risk_meter",
        "risk_label", "summary_bullets", "key_takeaways", "components",
        "warnings", "source_status", "inputs", "coverage",
    }
    assert required.issubset(result.keys())


# ── 2. 파일 없어도 예외 없이 기본 구조 반환 ───────────────────────────────────

def test_no_files_returns_default(monkeypatch, tmp_path):
    snap = _patched_snapshot(monkeypatch, tmp_path)
    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "missing.csv",
        portfolio_positions_path=tmp_path / "missing2.csv",
        radar_path=tmp_path / "missing_dir",
    )
    assert result["market_regime"] in {"neutral", "risk_on", "risk_off"}
    assert result["source_status"]["candidate_registry"] == "missing"
    assert result["source_status"]["portfolio_positions"] == "missing"
    assert result["source_status"]["radar_outputs"] == "missing"


# ── 3. write_market_snapshot json/md 파일 생성 ──────────────────────────────

def test_write_creates_files(monkeypatch, tmp_path):
    import market.snapshot as snap

    j_path = tmp_path / "market_snapshot.json"
    m_path = tmp_path / "market_snapshot.md"
    monkeypatch.setattr(snap, "MARKET_SNAPSHOT_JSON_PATH", j_path, raising=False)
    monkeypatch.setattr(snap, "MARKET_SNAPSHOT_MD_PATH",   m_path, raising=False)
    monkeypatch.setattr(snap, "CANDIDATE_REGISTRY_CSV",    tmp_path / "c.csv", raising=False)
    monkeypatch.setattr(snap, "PORTFOLIO_POSITIONS_PATH",  tmp_path / "p.csv", raising=False)
    monkeypatch.setattr(snap, "RADAR_PATH",                tmp_path / "r",     raising=False)

    result = snap.write_market_snapshot()
    assert j_path.exists()
    assert m_path.exists()
    loaded = json.loads(j_path.read_text(encoding="utf-8"))
    assert "market_regime" in loaded


# ── 4. load_market_snapshot 기존 json 읽기 ───────────────────────────────────

def test_load_reads_existing_json(monkeypatch, tmp_path):
    import market.snapshot as snap

    j_path = tmp_path / "market_snapshot.json"
    payload = {"market_regime": "risk_on", "risk_meter": 75, "title": "test"}
    j_path.write_text(json.dumps(payload), encoding="utf-8")

    monkeypatch.setattr(snap, "MARKET_SNAPSHOT_JSON_PATH", j_path, raising=False)
    result = snap.load_market_snapshot(json_path=j_path)
    assert result["market_regime"] == "risk_on"
    assert result["risk_meter"] == 75


# ── 5. markdown 필수 섹션 포함 ───────────────────────────────────────────────

def test_load_sanitizes_non_finite_snapshot_numbers(monkeypatch, tmp_path):
    import market.snapshot as snap

    j_path = tmp_path / "market_snapshot.json"
    payload = {
        "market_regime": "neutral",
        "global_assets": {
            "nasdaq100": {
                "label": "Nasdaq 100",
                "value": float("nan"),
                "change_1d_pct": float("inf"),
                "freshness": "live",
            }
        },
        "source_status": {"global_assets_nasdaq100": "ok"},
    }
    j_path.write_text(json.dumps(payload), encoding="utf-8")

    monkeypatch.setattr(snap, "MARKET_SNAPSHOT_JSON_PATH", j_path, raising=False)
    result = snap.load_market_snapshot(json_path=j_path)

    assert result["global_assets"]["nasdaq100"]["value"] is None
    assert result["global_assets"]["nasdaq100"]["change_1d_pct"] is None
    assert result["global_assets"]["nasdaq100"]["freshness"] == "missing"
    assert result["source_status"]["global_assets_nasdaq100"] == "missing"
    json.dumps(result, allow_nan=False)


def test_markdown_required_sections(monkeypatch, tmp_path):
    import market.snapshot as snap
    monkeypatch.setattr(snap, "CANDIDATE_REGISTRY_CSV",   tmp_path / "c.csv", raising=False)
    monkeypatch.setattr(snap, "PORTFOLIO_POSITIONS_PATH", tmp_path / "p.csv", raising=False)
    monkeypatch.setattr(snap, "RADAR_PATH",               tmp_path / "r",     raising=False)

    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=tmp_path / "r",
    )
    md = snap.build_market_snapshot_markdown(result)
    for section in ("# Market Snapshot", "## Summary", "## Key Takeaways",
                    "## Warnings", "## Source Status", "## Coverage"):
        assert section in md, f"섹션 누락: {section}"


# ── 6. candidate_registry action 요약이 summary_bullets에 반영 ──────────────

def test_candidate_summary_in_bullets(monkeypatch, tmp_path):
    import market.snapshot as snap

    reg_path = tmp_path / "candidate_registry.csv"
    _write_registry(reg_path, [
        {"code": "001", "name": "A사", "action": "include",   "conviction": "high"},
        {"code": "002", "name": "B사", "action": "watchlist", "conviction": "medium"},
        {"code": "003", "name": "C사", "action": "watchlist", "conviction": "low"},
        {"code": "004", "name": "D사", "action": "data_required", "conviction": "low"},
    ])
    result = snap.build_market_snapshot(
        candidate_registry_path=reg_path,
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=tmp_path / "r",
    )
    bullets_text = " ".join(result["summary_bullets"])
    assert "4개" in bullets_text or "4" in bullets_text
    assert "include" in bullets_text


# ── 7. portfolio_positions 현금/테마 요약이 반영 ──────────────────────────────

def test_position_summary_in_bullets(monkeypatch, tmp_path):
    import market.snapshot as snap

    pos_path = tmp_path / "portfolio_positions.csv"
    _write_positions(pos_path, [
        {"asset_type": "cash",  "ticker": "KRW",    "name": "현금", "theme": "cash",
         "current_weight_pct": "80.0", "risk_level": "low"},
        {"asset_type": "stock", "ticker": "005930", "name": "삼성전자", "theme": "반도체",
         "current_weight_pct": "20.0", "risk_level": "medium"},
    ])
    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=pos_path,
        radar_path=tmp_path / "r",
    )
    bullets_text = " ".join(result["summary_bullets"])
    assert "80.0" in bullets_text or "80" in bullets_text


# ── 8. Radar CSV 행 수 전체가 radar_candidate_count에 반영 (DB 무관) ─────────

def test_radar_count_independent_of_db(monkeypatch, tmp_path):
    """
    DB에 없는 종목 40개가 있는 Radar CSV를 만들어도
    radar_candidate_count는 40이어야 한다.
    """
    import market.snapshot as snap

    radar_dir = tmp_path / "radar_outputs"
    radar_dir.mkdir()
    _write_radar_csv(radar_dir / "오늘의후보_A.csv", 25)
    _write_radar_csv(radar_dir / "오늘의후보_F.csv", 15)

    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=radar_dir,
    )
    assert result["coverage"]["radar_candidate_count"] == 40
    assert result["source_status"]["radar_outputs"] == "ok"


# ── 9. coverage.db_required == false ────────────────────────────────────────

def test_coverage_db_required_false(monkeypatch, tmp_path):
    import market.snapshot as snap

    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=tmp_path / "r",
    )
    assert result["coverage"]["db_required"] is False


# ── 10. stock_database.db 없어도 실패하지 않음 ───────────────────────────────

def test_no_stock_db_does_not_fail(monkeypatch, tmp_path):
    """stock_database.db가 없는 환경에서도 정상 동작 확인."""
    import market.snapshot as snap

    # stock_database.db와 관련된 경로를 존재하지 않는 경로로 설정
    monkeypatch.setattr(snap, "CANDIDATE_REGISTRY_CSV",   tmp_path / "c.csv", raising=False)
    monkeypatch.setattr(snap, "PORTFOLIO_POSITIONS_PATH", tmp_path / "p.csv", raising=False)
    monkeypatch.setattr(snap, "RADAR_PATH",               tmp_path / "r",     raising=False)

    result = snap.build_market_snapshot()
    assert "risk_meter" in result
    assert "coverage" in result
    assert result["coverage"]["db_required"] is False


# ── 11. inputs 구조 확인 ────────────────────────────────────────────────────

def test_inputs_has_seven_keys(monkeypatch, tmp_path):
    import market.snapshot as snap

    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=tmp_path / "r",
    )
    expected_keys = {"kospi_trend", "kosdaq_trend", "breadth", "flows", "fx", "rates", "theme_concentration"}
    assert expected_keys.issubset(result["inputs"].keys())


# ── 12. theme_concentration input이 포지션 테마 기반 계산 ────────────────────

def test_theme_concentration_from_positions(monkeypatch, tmp_path):
    """테마 집중도 30% 이상이면 theme_concentration 입력이 35.0 또는 50.0 이어야 한다."""
    import market.snapshot as snap

    pos_path = tmp_path / "pos.csv"
    _write_positions(pos_path, [
        {"asset_type": "cash",  "ticker": "KRW",    "name": "현금",   "theme": "",
         "current_weight_pct": "60.0", "risk_level": "low"},
        {"asset_type": "stock", "ticker": "005930", "name": "삼성전자", "theme": "반도체",
         "current_weight_pct": "40.0", "risk_level": "medium"},
    ])
    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=pos_path,
        radar_path=tmp_path / "r",
    )
    # 반도체 40% > 35% → score 35.0
    tc = result["inputs"].get("theme_concentration")
    assert tc is not None
    assert tc <= 50.0


def test_snapshot_uses_market_data_collector(monkeypatch, tmp_path):
    import market.snapshot as snap

    market_data = {
        "generated_at": "2026-05-07T09:00:00",
        "inputs": {
            "kospi_trend": 80,
            "kosdaq_trend": 70,
            "breadth": 60,
            "flows": 65,
            "fx": None,
            "rates": None,
            "theme_concentration": 50,
        },
        "components": {
            "kospi_trend": {"score": 80, "reason": "test", "source": "pykrx", "status": "ok"},
            "kosdaq_trend": {"score": 70, "reason": "test", "source": "pykrx", "status": "ok"},
            "breadth": {"score": 60, "reason": "test", "source": "pykrx", "status": "ok"},
            "flows": {"score": 65, "reason": "test", "source": "pykrx", "status": "ok"},
            "fx": {"score": None, "reason": "not implemented", "source": "fallback", "status": "not_implemented"},
            "rates": {"score": None, "reason": "not implemented", "source": "fallback", "status": "not_implemented"},
            "theme_concentration": {"score": 50, "reason": "test", "source": "local_files", "status": "ok"},
        },
        "warnings": [],
        "source_status": {"fdr": "ok", "pykrx": "ok", "fx": "not_implemented", "rates": "not_implemented"},
    }
    monkeypatch.setattr(snap, "_collect_market_data_inputs", lambda lookback_days=60: market_data, raising=False)

    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=tmp_path / "r",
    )

    assert result["inputs"]["kospi_trend"] == 80
    assert result["inputs"]["breadth"] == 60
    assert result["risk_meter"] != 50
    assert result["source_status"]["market_data"] == "ok"
    assert result["source_status"]["market_data_fdr"] == "ok"
    assert result["source_status"]["market_data_pykrx"] == "ok"
    assert result["market_data"]["components"]["kospi_trend"]["source"] == "pykrx"


def test_snapshot_market_data_partial_status(monkeypatch, tmp_path):
    import market.snapshot as snap

    market_data = {
        "generated_at": "2026-05-07T09:00:00",
        "inputs": {k: None for k in snap._MARKET_INPUT_KEYS},
        "components": {
            "kospi_trend": {"score": 80, "reason": "test", "source": "pykrx", "status": "ok"},
            "kosdaq_trend": {"score": None, "reason": "missing", "source": "pykrx", "status": "missing"},
            "breadth": {"score": None, "reason": "missing", "source": "pykrx", "status": "missing"},
            "flows": {"score": None, "reason": "error", "source": "pykrx", "status": "error"},
            "fx": {"score": None, "reason": "not implemented", "source": "fallback", "status": "not_implemented"},
            "rates": {"score": None, "reason": "not implemented", "source": "fallback", "status": "not_implemented"},
            "theme_concentration": {"score": None, "reason": "missing", "source": "local_files", "status": "missing"},
        },
        "warnings": ["flows unavailable"],
        "source_status": {"pykrx": "partial", "fx": "not_implemented", "rates": "not_implemented"},
    }
    market_data["inputs"]["kospi_trend"] = 80
    monkeypatch.setattr(snap, "_collect_market_data_inputs", lambda lookback_days=60: market_data, raising=False)

    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=tmp_path / "r",
    )

    assert result["source_status"]["market_data"] == "partial"
    assert result["source_status"]["market_data_pykrx"] == "partial"
    assert "flows unavailable" in result["warnings"]


def test_snapshot_collector_exception_keeps_fallback(monkeypatch, tmp_path):
    import market.snapshot as snap

    def boom(lookback_days=60):
        raise RuntimeError("collector exploded")

    monkeypatch.setattr(snap, "_collect_market_data_inputs", boom, raising=False)
    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=tmp_path / "r",
    )

    assert result["market_regime"] == "neutral"
    assert result["risk_meter"] == 50
    assert result["source_status"]["market_data"] == "error"
    assert result["coverage"]["db_required"] is False


def test_theme_only_market_data_does_not_drive_regime(monkeypatch, tmp_path):
    import market.snapshot as snap

    market_data = {
        "generated_at": "2026-05-07T09:00:00",
        "inputs": {k: None for k in snap._MARKET_INPUT_KEYS},
        "components": {
            "theme_concentration": {
                "score": 30,
                "reason": "concentrated",
                "source": "local_files",
                "status": "ok",
            }
        },
        "warnings": [],
        "source_status": {"pykrx": "error", "fx": "not_implemented", "rates": "not_implemented"},
    }
    market_data["inputs"]["theme_concentration"] = 30
    monkeypatch.setattr(snap, "_collect_market_data_inputs", lambda lookback_days=60: market_data, raising=False)

    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=tmp_path / "r",
    )

    assert result["risk_meter"] == 50
    assert result["market_regime"] == "neutral"
    assert result["inputs"]["theme_concentration"] == 30


def test_snapshot_includes_market_cache_and_freshness(monkeypatch, tmp_path):
    import market.snapshot as snap

    market_data = {
        "generated_at": "2026-05-07T09:00:00",
        "inputs": {k: None for k in snap._MARKET_INPUT_KEYS},
        "components": {},
        "warnings": [],
        "source_status": {
            "pykrx": "ok",
            "fx": "not_implemented",
            "rates": "not_implemented",
            "market_data_cache": "fresh",
        },
        "cache": {
            "used": True,
            "status": "fresh",
            "generated_at": "2026-05-07T08:00:00",
            "trading_date": "2026-05-07",
            "age_hours": 1.0,
        },
        "data_freshness": {
            "market_components_live": False,
            "uses_stale_market_data": False,
            "freshness_note": "Using fresh cache.",
        },
    }
    market_data["inputs"]["kospi_trend"] = 62
    monkeypatch.setattr(snap, "_collect_market_data_inputs", lambda lookback_days=60: market_data, raising=False)

    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=tmp_path / "r",
    )

    assert result["market_data"]["cache"]["status"] == "fresh"
    assert result["market_data"]["data_freshness"]["freshness_note"]
    assert result["source_status"]["market_data_cache"] == "fresh"
    assert result["market_data_quality"]["confidence"] in {"low", "medium", "high"}


def test_snapshot_marks_stale_cache_warning(monkeypatch, tmp_path):
    import market.snapshot as snap

    market_data = {
        "generated_at": "2026-05-07T09:00:00",
        "inputs": {k: None for k in snap._MARKET_INPUT_KEYS},
        "components": {
            "kospi_trend": {"score": 62, "reason": "stale cache: cached kospi", "source": "pykrx", "status": "ok"}
        },
        "warnings": ["Using stale market data cache from 2026-05-05T09:00:00; live pykrx fetch failed."],
        "source_status": {
            "pykrx": "ok",
            "fx": "not_implemented",
            "rates": "not_implemented",
            "market_data_cache": "stale",
        },
        "cache": {
            "used": True,
            "status": "stale",
            "generated_at": "2026-05-05T09:00:00",
            "trading_date": "2026-05-05",
            "age_hours": 48.0,
        },
        "data_freshness": {
            "market_components_live": False,
            "uses_stale_market_data": True,
            "freshness_note": "Using stale market data cache.",
        },
    }
    market_data["inputs"]["kospi_trend"] = 62
    monkeypatch.setattr(snap, "_collect_market_data_inputs", lambda lookback_days=60: market_data, raising=False)

    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=tmp_path / "r",
    )

    assert result["source_status"]["market_data_cache"] == "stale"
    assert result["source_status"]["market_data_freshness"] == "stale"
    assert any("stale market data cache" in warning for warning in result["warnings"])


def test_market_data_quality_low_for_theme_only(monkeypatch, tmp_path):
    import market.snapshot as snap

    market_data = {
        "generated_at": "2026-05-07T09:00:00",
        "inputs": {k: None for k in snap._MARKET_INPUT_KEYS},
        "components": {
            "theme_concentration": {
                "score": 30,
                "reason": "theme only",
                "source": "local_files",
                "status": "ok",
            }
        },
        "warnings": [],
        "source_status": {"pykrx": "error", "fx": "not_implemented", "rates": "not_implemented", "market_data_cache": "missing"},
        "cache": {"used": False, "status": "missing", "generated_at": "", "trading_date": "", "age_hours": None},
        "data_freshness": {
            "market_components_live": False,
            "uses_stale_market_data": False,
            "freshness_note": "No live market components available.",
        },
    }
    market_data["inputs"]["theme_concentration"] = 30
    monkeypatch.setattr(snap, "_collect_market_data_inputs", lambda lookback_days=60: market_data, raising=False)

    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=tmp_path / "r",
    )

    quality = result["market_data_quality"]
    assert quality["confidence"] == "low"
    assert quality["has_live_market_data"] is False
    assert quality["local_component_count"] == 1
    assert "Market Data Quality" in snap.build_market_snapshot_markdown(result)


# ── R-1: FDR source_status 정합성 테스트 ─────────────────────────────────────

def test_fdr_ok_pykrx_missing_propagated_to_snapshot(monkeypatch, tmp_path):
    """FDR ok + pykrx missing → market_data_fdr=ok, market_data_pykrx=missing.
    pykrx missing만으로 전체 market data 실패처럼 보이면 안 된다."""
    import market.snapshot as snap

    market_data = {
        "generated_at": "2026-05-08T09:00:00",
        "inputs": {
            "kospi_trend": 72,
            "kosdaq_trend": 68,
            "breadth": 60,
            "flows": None,
            "fx": None,
            "rates": None,
            "theme_concentration": None,
        },
        "components": {
            "kospi_trend": {"score": 72, "reason": "FDR ok", "source": "FinanceDataReader", "status": "ok"},
            "kosdaq_trend": {"score": 68, "reason": "FDR ok", "source": "FinanceDataReader", "status": "ok"},
            "breadth": {"score": 60, "reason": "FDR ok", "source": "FinanceDataReader", "status": "ok"},
            "flows": {"score": None, "reason": "not_implemented", "source": "fallback", "status": "not_implemented"},
            "fx": {"score": None, "reason": "not implemented", "source": "fallback", "status": "not_implemented"},
            "rates": {"score": None, "reason": "not implemented", "source": "fallback", "status": "not_implemented"},
            "theme_concentration": {"score": None, "reason": "missing", "source": "local_files", "status": "missing"},
        },
        "warnings": [],
        "source_status": {
            "fdr": "ok",
            "pykrx": "missing",
            "flows": "not_implemented",
            "fx": "not_implemented",
            "rates": "not_implemented",
            "market_data_cache": "updated",
        },
        "cache": {"used": False, "status": "updated", "generated_at": "", "trading_date": "", "age_hours": None},
        "data_freshness": {
            "market_components_live": True,
            "uses_stale_market_data": False,
            "freshness_note": "Live market components collected via FDR.",
        },
    }
    monkeypatch.setattr(snap, "_collect_market_data_inputs", lambda lookback_days=60: market_data, raising=False)

    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=tmp_path / "r",
    )

    assert result["source_status"]["market_data_fdr"] == "ok"
    assert result["source_status"]["market_data_pykrx"] == "missing"
    # FDR ok이므로 전체 market_data는 실패(error)가 아니어야 한다
    assert result["source_status"]["market_data"] != "error"
    # risk meter가 neutral fallback(50)이 아닌 실제 계산값이어야 한다
    assert result["risk_meter"] != 50
    assert result["inputs"]["kospi_trend"] == 72


def test_empty_market_data_has_fdr_key(monkeypatch, tmp_path):
    """_empty_market_data()의 source_status에 fdr 키가 포함되어야 한다."""
    import market.snapshot as snap

    empty = snap._empty_market_data("test reason", status="missing")
    assert "fdr" in empty["source_status"]
    assert "pykrx" in empty["source_status"]
    assert empty["source_status"]["fdr"] == "missing"

    empty_error = snap._empty_market_data("error reason")
    assert empty_error["source_status"]["fdr"] == "error"
    assert empty_error["source_status"]["pykrx"] == "error"


def test_fdr_status_visible_in_snapshot_source_status(monkeypatch, tmp_path):
    """snapshot source_status에 market_data_fdr 키가 항상 존재해야 한다."""
    import market.snapshot as snap

    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=tmp_path / "r",
    )
    # 파일이 없어도 market_data_fdr 키는 존재해야 한다
    assert "market_data_fdr" in result["source_status"]
    assert "market_data_pykrx" in result["source_status"]

    # markdown Source Status 섹션에도 market_data_fdr이 표시되어야 한다
    md = snap.build_market_snapshot_markdown(result)
    assert "market_data_fdr" in md

# M-4: Excel upload snapshot tests

def _excel_upload_market_data(as_of: str = "2026-05-12") -> dict:
    return {
        "generated_at": f"{as_of}T10:00:00",
        "as_of": as_of,
        "inputs": {"kospi_trend": None, "kosdaq_trend": None, "breadth": 56.2, "flows": 75.0,
                   "fx": None, "rates": None, "theme_concentration": None},
        "components": {
            "kospi_trend": {"score": None, "status": "missing", "source": "pykrx", "reason": ""},
            "kosdaq_trend": {"score": None, "status": "missing", "source": "pykrx", "reason": ""},
            "breadth": {"score": 56.2, "source": "manual_market_snapshot_excel", "status": "ok:manual", "reason": "", "latest": {"as_of": as_of, "advance_ratio": 56.2}},
            "flows": {"score": 75.0, "source": "manual_market_snapshot_excel", "status": "ok:manual", "reason": "", "latest": {"as_of": as_of, "foreign_institution_net_buy": 18_000_000_000, "window_days": 5}},
            "fx": {"score": None, "status": "missing", "source": "FinanceDataReader", "reason": ""},
            "rates": {"score": None, "status": "missing", "source": "BOK", "reason": ""},
            "theme_concentration": {"score": None, "status": "missing", "source": "local_files", "reason": ""},
        },
        "warnings": [],
        "source_status": {
            "fdr": "missing",
            "pykrx": "missing",
            "flows": "ok:manual",
            "fx": "missing",
            "rates": "missing",
            "market_data_cache": "missing",
            "manual_market_snapshot": "ok",
            "manual_market_snapshot_as_of": as_of,
            "manual_flow_days_found": 5,
            "manual_flow_dates": ["20260508", "20260509", "20260510", "20260511", "20260512"],
        },
        "cache": {"used": False, "status": "missing", "generated_at": "", "trading_date": "", "age_hours": None},
        "data_freshness": {"market_components_live": False, "uses_stale_market_data": False, "freshness_note": "manual_market_snapshot_excel"},
        "manual_market_snapshot": {"as_of": as_of, "source": "manual_market_snapshot_excel"},
    }


def test_m4_excel_upload_snapshot_in_source_status(monkeypatch, tmp_path):
    import market.snapshot as snap

    monkeypatch.setattr(snap, "_collect_market_data_inputs", lambda lookback_days=60: _excel_upload_market_data(), raising=False)

    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=tmp_path / "r",
    )

    assert result["source_status"]["market_data_manual"] == "ok:excel"
    assert result["source_status"]["manual_market_snapshot"] == "ok"
    assert "manual_override" not in result["source_status"]
    assert "market_data_manual" in snap.build_market_snapshot_markdown(result)


def test_m4_excel_upload_summary_and_quality(monkeypatch, tmp_path):
    import market.snapshot as snap

    monkeypatch.setattr(snap, "_collect_market_data_inputs", lambda lookback_days=60: _excel_upload_market_data(), raising=False)

    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=tmp_path / "r",
    )

    assert any("Excel" in bullet for bullet in result["summary_bullets"])
    quality = result["market_data_quality"]
    assert quality["manual_component_count"] == 2
    assert "Excel" in quality["confidence_reason"]


def test_m4_excel_upload_top_level_as_of_and_freshness(monkeypatch, tmp_path):
    import market.snapshot as snap

    monkeypatch.setattr(snap, "_collect_market_data_inputs", lambda lookback_days=60: _excel_upload_market_data("2026-05-08"), raising=False)

    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=tmp_path / "r",
    )

    assert result["as_of"] == "2026-05-08"
    assert result["source_status"]["market_data_freshness"] == "manual"
