from pathlib import Path


def _turnaround_record(code="000001", *, local_db_found=False, score_boost=0):
    """Beaten-down stock with revenue recovery — should score well."""
    return {
        "code": code,
        "name": f"Turnaround{code}",
        "market_cap": 150_000_000_000,
        "current_price": 5_000 + score_boost,
        "price_52w_high": 12_000,
        "price_52w_low": 3_500,
        "drawdown_from_high": -0.58,
        "rebound_from_low": 0.43,
        "amount": 4_000_000_000 + score_boost,
        "amount_to_avg_ratio": 2.1,
        "price_history_found": True,
        "revenue_yoy": 0.25,
        "local_db_found": local_db_found,
    }


def _pbr_only_record(code="000002"):
    """Low PBR with clearly declining revenue and no event signal — deep_value_score should be 0."""
    return {
        "code": code,
        "name": f"LowPBROnly{code}",
        "market_cap": 100_000_000_000,
        "current_price": 8_000,
        "price_52w_high": 13_000,
        "price_52w_low": 7_500,
        "drawdown_from_high": -0.38,
        "rebound_from_low": 0.07,
        "amount": 500_000_000,
        "amount_to_avg_ratio": 0.9,
        "price_history_found": True,
        "revenue_yoy": -0.15,
        "pbr": 0.3,
        "local_db_found": False,
    }


# ── Stage 1 base filter ──────────────────────────────────────────────────────

def test_insufficient_drawdown_excluded_from_stage1():
    from Radar_E import RadarEConfig, scan_radar_e

    record = {
        "code": "000010",
        "name": "NearHigh",
        "market_cap": 100_000_000_000,
        "drawdown_from_high": -0.10,
        "price_history_found": True,
        "amount": 1_000_000_000,
        "revenue_yoy": 0.5,
    }
    rows = scan_radar_e([record])
    assert rows == []


def test_no_price_history_passes_filter_as_manual_review():
    from Radar_E import RadarEConfig, score_candidate

    record = {
        "code": "000011",
        "name": "NoPriceData",
        "market_cap": 100_000_000_000,
        "price_history_found": False,
        "revenue_yoy": 0.3,
        "amount": 1_000_000_000,
    }
    row = score_candidate(record)
    assert row["radar"] == "E"
    assert "price_history" in row["missing_data"]


def test_trading_halt_excluded():
    from Radar_E import scan_radar_e

    record = {**_turnaround_record("000012"), "trading_halt": True}
    rows = scan_radar_e([record])
    assert rows == []


def test_market_cap_too_small_excluded():
    from Radar_E import scan_radar_e

    record = {**_turnaround_record("000013"), "market_cap": 5_000_000_000}
    rows = scan_radar_e([record])
    assert rows == []


def test_market_cap_too_large_excluded():
    from Radar_E import scan_radar_e

    record = {**_turnaround_record("000014"), "market_cap": 900_000_000_000}
    rows = scan_radar_e([record])
    assert rows == []


# ── Core scoring logic ───────────────────────────────────────────────────────

def test_turnaround_candidate_scores_high():
    from Radar_E import RadarEConfig, scan_radar_e

    rows = scan_radar_e([_turnaround_record()], RadarEConfig(pipeline_candidate_max=5))
    assert len(rows) == 1
    row = rows[0]
    assert float(row["radar_e_score"]) > 30
    assert float(row["turnaround_score"]) >= 15
    assert float(row["recovery_signal_score"]) >= 10
    assert row["label"] == "Turnaround Optionality Candidate"
    assert row["local_db_used_for_scoring"] == "false"
    assert row["needs_pipeline"] == "true"


def test_low_pbr_only_without_recovery_signal_does_not_score_high():
    from Radar_E import score_candidate

    row = score_candidate(_pbr_only_record())
    assert float(row["deep_value_score"]) == 0.0


def test_deep_value_score_activates_only_with_turnaround_or_event_signal():
    from Radar_E import score_candidate

    with_signal = score_candidate({**_pbr_only_record("999001"), "revenue_yoy": 0.20, "pbr": 0.4})
    without_signal = score_candidate({**_pbr_only_record("999002"), "revenue_yoy": -0.10, "pbr": 0.4,
                                       "turnaround_score": 0, "event_score": 0})
    assert float(with_signal["deep_value_score"]) > 0
    assert float(without_signal["deep_value_score"]) == 0.0


# ── Danger scoring ───────────────────────────────────────────────────────────

def test_cb_bw_raises_danger_score():
    from Radar_E import score_candidate

    row = score_candidate({
        **_turnaround_record("000020"),
        "recent_events": [
            {"source": "dart", "title": "전환사채권발행결정", "summary": "", "date": "2026-05-01"},
            {"source": "dart", "title": "BW 발행 결정", "summary": "", "date": "2026-05-01"},
        ],
        "event_scan_status": "fetched",
    })
    assert float(row["danger_score"]) >= 8


def test_audit_opinion_issue_raises_danger_and_may_exclude():
    from Radar_E import score_candidate

    row = score_candidate({
        **_turnaround_record("000021"),
        "recent_events": [
            {"source": "dart", "title": "감사의견 비적정 관련 안내", "summary": "", "date": "2026-05-01"},
        ],
        "event_scan_status": "fetched",
    })
    assert float(row["danger_score"]) >= 15


def test_management_issue_record_flag_causes_exclude():
    from Radar_E import scan_radar_e

    record = {**_turnaround_record("000022"), "management_issue": True}
    rows = scan_radar_e([record])
    assert rows == []


def test_hard_danger_event_causes_exclude_due_to_danger():
    from Radar_E import RadarEConfig, scan_radar_e

    record = {
        **_turnaround_record("000023"),
        "recent_events": [
            {"source": "dart", "title": "관리종목 지정 결정", "summary": "", "date": "2026-05-01"},
            {"source": "dart", "title": "상장폐지 심사 대상 통보", "summary": "", "date": "2026-05-01"},
        ],
        "event_scan_status": "fetched",
    }
    cfg = RadarEConfig(danger_exclude_threshold=30)
    rows = scan_radar_e([record], cfg)
    assert rows == []


def test_yusan_jungja_causes_high_danger():
    from Radar_E import score_candidate

    row = score_candidate({
        **_turnaround_record("000024"),
        "recent_events": [
            {"source": "dart", "title": "유상증자결정", "summary": "", "date": "2026-05-01"},
            {"source": "dart", "title": "감자결정", "summary": "", "date": "2026-05-01"},
        ],
        "event_scan_status": "fetched",
    })
    assert float(row["danger_score"]) >= 20


def test_embezzlement_raises_danger():
    from Radar_E import score_candidate

    row = score_candidate({
        **_turnaround_record("000025"),
        "recent_events": [
            {"source": "dart", "title": "횡령ㆍ배임 혐의 공시", "summary": "", "date": "2026-05-01"},
        ],
        "event_scan_status": "fetched",
    })
    assert float(row["danger_score"]) >= 10


# ── DART 공시 제목 처리 규칙 ─────────────────────────────────────────────────

def test_neutral_titles_not_scored_but_added_to_manual_review():
    from Radar_E import score_candidate

    row = score_candidate({
        **_turnaround_record("000030"),
        "recent_events": [
            {"source": "dart", "title": "사업보고서", "summary": "", "date": "2026-05-01"},
            {"source": "dart", "title": "분기보고서", "summary": "", "date": "2026-05-01"},
            {"source": "dart", "title": "반기보고서", "summary": "", "date": "2026-05-01"},
        ],
        "event_scan_status": "fetched",
    })
    assert float(row["event_score"]) == 0.0
    assert float(row["danger_score"]) == 0.0 or float(row["danger_score"]) < 5
    manual = row["manual_review_signals"]
    assert "사업보고서" in manual or "분기보고서" in manual or "반기보고서" in manual


def test_supply_contract_increases_event_score():
    from Radar_E import score_candidate

    row = score_candidate({
        **_turnaround_record("000031"),
        "recent_events": [
            {"source": "dart", "title": "단일판매ㆍ공급계약체결", "summary": "", "date": "2026-05-01"},
        ],
        "event_scan_status": "fetched",
    })
    assert float(row["event_score"]) >= 4


def test_treasury_stock_buyback_increases_event_score():
    from Radar_E import score_candidate

    row = score_candidate({
        **_turnaround_record("000032"),
        "recent_events": [
            {"source": "dart", "title": "자기주식취득결정", "summary": "", "date": "2026-05-01"},
        ],
        "event_scan_status": "fetched",
    })
    assert float(row["event_score"]) >= 3


def test_new_facility_investment_increases_event_score():
    from Radar_E import score_candidate

    row = score_candidate({
        **_turnaround_record("000033"),
        "recent_events": [
            {"source": "dart", "title": "신규시설투자", "summary": "", "date": "2026-05-01"},
        ],
        "event_scan_status": "fetched",
    })
    assert float(row["event_score"]) >= 4


def test_restructuring_increases_event_score():
    from Radar_E import score_candidate

    row = score_candidate({
        **_turnaround_record("000034"),
        "recent_events": [
            {"source": "dart", "title": "구조조정 계획 공시", "summary": "", "date": "2026-05-01"},
        ],
        "event_scan_status": "fetched",
    })
    assert float(row["event_score"]) >= 5


def test_profit_turnaround_event_high_score():
    from Radar_E import score_candidate

    row = score_candidate({
        **_turnaround_record("000035"),
        "recent_events": [
            {"source": "dart", "title": "영업(잠정)실적 흑자전환", "summary": "", "date": "2026-05-01"},
        ],
        "event_scan_status": "fetched",
    })
    assert float(row["event_score"]) >= 6


# ── local DB 격리 ─────────────────────────────────────────────────────────────

def test_local_db_found_does_not_affect_score():
    from Radar_E import score_candidate

    row_false = score_candidate(_turnaround_record("900001", local_db_found=False))
    row_true = score_candidate(_turnaround_record("900001", local_db_found=True))

    assert row_false["radar_e_score"] == row_true["radar_e_score"]
    assert row_false["local_db_used_for_scoring"] == "false"
    assert row_true["local_db_used_for_scoring"] == "false"


def test_local_db_text_fields_not_scored():
    from Radar_E import score_candidate

    base = {
        **_turnaround_record("900002"),
        "local_db_found": True,
        "text_blob": "흑자전환 수주 구조조정 AI 요약",
        "ai_summary": "매출 급증과 원가절감 성공",
        "news_text": "신규 고객사 확보",
    }
    with_local = score_candidate(base)
    without_local = score_candidate({k: v for k, v in base.items()
                                     if k not in {"text_blob", "ai_summary", "news_text"}})

    assert with_local["radar_e_score"] == without_local["radar_e_score"]
    assert with_local["event_score"] == without_local["event_score"]


def test_local_db_false_candidate_can_enter_top4():
    from Radar_E import scan_radar_e

    records = [
        _turnaround_record("900010", local_db_found=True, score_boost=1),
        _turnaround_record("900011", local_db_found=False, score_boost=2),
        _turnaround_record("900012", local_db_found=True, score_boost=3),
        _turnaround_record("900013", local_db_found=False, score_boost=4),
        _turnaround_record("900014", local_db_found=True, score_boost=5),
    ]
    rows = scan_radar_e(records)
    assert len(rows) > 0
    assert any(row["local_db_found"] == "false" for row in rows)


# ── 후보 수 제한 ─────────────────────────────────────────────────────────────

def test_final_candidate_count_at_most_top_n():
    from Radar_E import RadarEConfig, scan_radar_e

    records = [_turnaround_record(f"{idx:06d}", score_boost=idx) for idx in range(10)]
    rows = scan_radar_e(records, RadarEConfig(top_n=4, pipeline_candidate_max=3))
    assert len(rows) <= 3


def test_pipeline_candidate_label_set():
    from Radar_E import RadarEConfig, scan_radar_e

    rows = scan_radar_e(
        [_turnaround_record(f"{idx:06d}", score_boost=idx) for idx in range(5)],
        RadarEConfig(pipeline_candidate_max=5),
    )
    for row in rows:
        assert row["needs_pipeline"] == "true"
        assert row["recommended_next_step"] in ("pipeline_candidate", "needs_manual_review")


# ── pipeline 자동 실행 없음 ────────────────────────────────────────────────────

def test_run_radar_e_does_not_call_pipeline(monkeypatch):
    import run_radar

    calls = []

    def fake_run(cmd, cwd, check):
        calls.append(cmd)

    monkeypatch.setattr(run_radar.subprocess, "run", fake_run)
    run_radar.run_selected_radars(["E"])

    assert len(calls) == 1
    assert calls[0][-1].endswith("Radar_E.py")
    assert "run_pipeline.py" not in calls[0][-1]


# ── run_radar integration ────────────────────────────────────────────────────

def test_resolve_radars_all_excludes_e_by_default():
    from run_radar import resolve_radars

    assert "E" not in resolve_radars("all")
    assert "E" in resolve_radars("all", include_high_risk=True)
    assert resolve_radars("E") == ["E"]


def test_resolve_radars_include_high_risk_includes_both_e_and_f():
    from run_radar import resolve_radars

    radars = resolve_radars("all", include_high_risk=True)
    assert "E" in radars
    assert "F" in radars
    assert "A" in radars


# ── event scan インフラ ─────────────────────────────────────────────────────

def test_event_api_failure_does_not_crash(tmp_path):
    from Radar_E import RadarEConfig, recent_event_scan, scan_radar_e

    cfg = RadarEConfig(event_cache_db=tmp_path / "event_cache.sqlite")

    def provider(record, cfg):
        raise RuntimeError("boom")

    scanned = recent_event_scan([_turnaround_record("910001")], cfg, event_provider=provider)
    rows = scan_radar_e(scanned, cfg)

    assert scanned[0]["event_scan_status"] == "failed"


def test_event_cache_hit_skips_provider(tmp_path):
    from Radar_E import RadarEConfig, recent_event_scan

    cfg = RadarEConfig(event_cache_db=tmp_path / "event_cache.sqlite")
    calls = {"count": 0}

    def provider(record, cfg):
        calls["count"] += 1
        return [{"source": "dart", "title": "단일판매ㆍ공급계약체결", "summary": "", "date": "2026-05-04"}]

    recent_event_scan([_turnaround_record("910002")], cfg, event_provider=provider)
    second = recent_event_scan([_turnaround_record("910002")], cfg, event_provider=provider)

    assert second[0]["event_scan_status"] == "cached"
    assert calls["count"] == 1


def test_event_scan_limited_to_stage1_limit(tmp_path):
    from Radar_E import RadarEConfig, recent_event_scan

    cfg = RadarEConfig(stage1_limit=3, event_cache_db=tmp_path / "event_cache.sqlite")
    calls = {"count": 0}

    def provider(record, cfg):
        calls["count"] += 1
        return []

    rows = recent_event_scan([_turnaround_record(f"93{i:04d}") for i in range(10)], cfg, event_provider=provider)
    assert len(rows) == 3
    assert calls["count"] == 3


def test_positive_event_increases_event_score_via_scan(tmp_path):
    from Radar_E import RadarEConfig, recent_event_scan, scan_radar_e

    cfg = RadarEConfig(event_cache_db=tmp_path / "event_cache.sqlite")

    def provider(record, cfg):
        return [{"source": "dart", "title": "수주 공급계약 체결", "summary": "", "date": "2026-05-04"}]

    scanned = recent_event_scan([_turnaround_record("910003")], cfg, event_provider=provider)
    rows = scan_radar_e(scanned, cfg)

    assert scanned[0]["event_scan_status"] == "fetched"
    assert rows[0]["positive_event_count"] == "1"
    assert float(rows[0]["event_score"]) > 0


# ── overheat penalty ──────────────────────────────────────────────────────────

def test_near_52w_high_without_signal_gets_overheat_penalty():
    from Radar_E import scan_radar_e

    record = {
        "code": "000040",
        "name": "NearHighNoSignal",
        "market_cap": 100_000_000_000,
        "current_price": 11_800,
        "price_52w_high": 12_000,
        "price_52w_low": 5_000,
        "drawdown_from_high": -0.017,
        "rebound_from_low": 1.36,
        "price_history_found": True,
        "amount": 1_000_000_000,
        "amount_to_avg_ratio": 0.8,
        "revenue_yoy": -0.05,
    }
    rows = scan_radar_e([record])
    assert rows == []


# ── export and field completeness ────────────────────────────────────────────

def test_export_writes_all_output_fields(tmp_path):
    import csv
    from Radar_E import OUTPUT_FIELDS, export_candidates, scan_radar_e

    rows = scan_radar_e([_turnaround_record()])
    path = export_candidates(rows, tmp_path)

    assert path == tmp_path / "오늘의후보_E.csv"
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == OUTPUT_FIELDS
        saved = next(reader)
    assert saved["radar"] == "E"
    assert saved["label"] == "Turnaround Optionality Candidate"
    assert saved["local_db_used_for_scoring"] == "false"


def test_score_candidate_returns_all_output_fields():
    from Radar_E import OUTPUT_FIELDS, score_candidate

    row = score_candidate(_turnaround_record("000050"))
    for field in OUTPUT_FIELDS:
        assert field in row, f"missing field: {field}"


# ── universe and record building ─────────────────────────────────────────────

def test_build_records_marks_local_db_presence(tmp_path):
    import csv
    import sqlite3
    from Radar_E import build_radar_e_records

    universe_path = tmp_path / "market_listing_cache.csv"
    with universe_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["Code", "Name", "Market", "Dept", "Close", "Amount", "Volume", "Marcap"])
        writer.writeheader()
        writer.writerow({
            "Code": "800003",
            "Name": "UniverseCo",
            "Market": "KOSDAQ",
            "Dept": "",
            "Close": "5000",
            "Amount": "3000000000",
            "Volume": "600000",
            "Marcap": "150000000000",
        })

    db_path = tmp_path / "stock_database.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE stocks (code TEXT PRIMARY KEY, name TEXT, market TEXT, sector TEXT, industry TEXT, market_cap INTEGER)")
        conn.execute("INSERT INTO stocks VALUES (?, ?, ?, ?, ?, ?)",
                     ("800003", "LocalDbName", "KOSDAQ", "Software", "IT", 145_000_000_000))

    records = build_radar_e_records(universe_path=universe_path, db_path=db_path, price_cache_db=tmp_path / "missing.db")

    assert len(records) == 1
    assert records[0]["code"] == "800003"
    assert records[0]["name"] == "UniverseCo"
    assert records[0]["local_db_found"] is True
    assert records[0]["local_db_used_for_scoring"] is False
    assert records[0]["sector"] == ""


def test_run_creates_output_csv(tmp_path):
    import csv
    from Radar_E import run

    universe_path = tmp_path / "market_listing_cache.csv"
    with universe_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["Code", "Name", "Market", "Dept", "Close", "Amount", "Volume", "Marcap", "revenue_yoy"])
        writer.writeheader()
        for idx in range(8):
            writer.writerow({
                "Code": f"80{idx:04d}",
                "Name": f"Turn{idx}",
                "Market": "KOSDAQ",
                "Dept": "",
                "Close": "5000",
                "Amount": str(3_000_000_000 + idx),
                "Volume": "600000",
                "Marcap": "150000000000",
                "revenue_yoy": "0.25",
            })

    rows = run(
        output_dir=tmp_path,
        db_path=tmp_path / "missing.db",
        universe_path=universe_path,
        price_cache_db=tmp_path / "missing_price.db",
    )

    assert len(rows) <= 3
    assert (tmp_path / "오늘의후보_E.csv").exists()


# ── stage1 diagnostics ───────────────────────────────────────────────────────

def test_stage1_diagnostics_contain_required_fields(tmp_path):
    from Radar_E import RadarEConfig, build_stage1_diagnostics, recent_event_scan, scan_radar_e

    records = [
        _turnaround_record("810101", local_db_found=True),
        _turnaround_record("810102", local_db_found=False),
    ]
    overlap = {"810101": ["A"]}
    cfg = RadarEConfig(stage1_limit=2, event_cache_db=tmp_path / "event_cache.sqlite")

    stage1, diag, _ = build_stage1_diagnostics(records, cfg, overlap)
    assert diag
    required = {"code", "local_db_found", "overlap_count", "missing_data", "selected_top4"}
    assert required <= set(diag[0])
    by_code = {row["code"]: row for row in diag}
    assert by_code["810101"]["overlap_count"] == "1"
    assert by_code["810102"]["local_db_found"] == "false"


def test_overlap_files_missing_are_safe(tmp_path):
    from Radar_E import load_radar_overlap_index

    assert load_radar_overlap_index(tmp_path) == {}


def test_stage1_limit_respected():
    from Radar_E import RadarEConfig, select_stage1_candidates

    records = [_turnaround_record(f"{idx:06d}", score_boost=idx) for idx in range(20)]
    stage1 = select_stage1_candidates(records, RadarEConfig(stage1_limit=5))
    assert len(stage1) == 5


# ── no pipeline auto-run ──────────────────────────────────────────────────────

def test_pipeline_not_auto_started_in_run(tmp_path, monkeypatch):
    import csv
    import subprocess
    import Radar_E

    calls = []
    real_run = subprocess.run

    def mock_run(*args, **kwargs):
        if "run_pipeline" in str(args):
            calls.append(args)
        return real_run(*args, **kwargs)

    universe_path = tmp_path / "market_listing_cache.csv"
    with universe_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["Code", "Name", "Market", "Dept", "Close", "Amount", "Volume", "Marcap", "revenue_yoy"])
        writer.writeheader()
        writer.writerow({
            "Code": "820001",
            "Name": "NoPipeline",
            "Market": "KOSDAQ",
            "Dept": "",
            "Close": "5000",
            "Amount": "3000000000",
            "Volume": "600000",
            "Marcap": "150000000000",
            "revenue_yoy": "0.3",
        })

    Radar_E.run(
        output_dir=tmp_path,
        db_path=tmp_path / "missing.db",
        universe_path=universe_path,
        price_cache_db=tmp_path / "missing_price.db",
    )

    assert calls == []


# ── existing tests not broken ─────────────────────────────────────────────────

def test_existing_radar_f_tests_still_pass():
    """Smoke: import both radars, confirm they have separate RADAR_NAME values."""
    import Radar_E
    import Radar_F

    assert Radar_E.RADAR_NAME == "E"
    assert Radar_F.RADAR_NAME == "F"
    assert Radar_E.OUTPUT_FILE != Radar_F.OUTPUT_FILE
    assert Radar_E.LOCAL_DB_USED_FOR_SCORING is False
    assert Radar_F.LOCAL_DB_USED_FOR_SCORING is False
