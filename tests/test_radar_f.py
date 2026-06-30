from pathlib import Path


def _growth_record(code="000001", *, local_db_found=False, score_boost=0):
    return {
        "code": code,
        "name": f"Growth{code}",
        "market_cap": 200_000_000_000,
        "current_price": 10_000 + score_boost,
        "price_52w_high": 14_000,
        "price_52w_low": 7_000,
        "drawdown_from_high": -0.28,
        "amount": 7_000_000_000 + score_boost,
        "amount_to_avg_ratio": 3.2,
        "price_history_found": True,
        "revenue_yoy": 0.55,
        "local_db_found": local_db_found,
    }


def test_high_growth_universe_features_score_high():
    from Radar_F import RadarFConfig, scan_radar_f

    rows = scan_radar_f([_growth_record()], RadarFConfig(pipeline_candidate_max=5))

    assert len(rows) == 1
    row = rows[0]
    assert float(row["radar_f_score"]) > 35
    assert float(row["revenue_growth_score"]) >= 20
    assert float(row["trading_interest_score"]) >= 15
    assert float(row["price_momentum_score"]) >= 8
    assert row["label"] == "Early Growth Candidate"
    assert row["local_db_used_for_scoring"] == "false"
    assert row["needs_pipeline"] == "true"
    assert row["recommended_next_step"] == "pipeline_candidate"


def test_theme_words_without_growth_or_event_link_raise_hype_risk():
    from Radar_F import score_candidate

    row = score_candidate(
        {
            "code": "000002",
            "name": "ThemeOnly",
            "market_cap": 150_000_000_000,
            "sector": "AI 로봇 테마",
            "amount": 100_000_000,
            "amount_to_avg_ratio": 1.0,
            "drawdown_from_high": -0.01,
            "price_history_found": True,
        }
    )

    assert row["category"] == "theme_hype_risk"
    assert float(row["hype_risk_score"]) >= 15
    assert row["recommended_next_step"] == "needs_manual_review"


def test_survival_risk_excludes_regardless_of_growth_score():
    from Radar_F import scan_radar_f

    record = _growth_record("000003")
    record["audit_opinion_issue"] = True

    rows = scan_radar_f([record])

    assert rows == []


def test_missing_data_is_recorded_without_crash():
    from Radar_F import score_candidate

    row = score_candidate({"code": "000004", "name": "Sparse", "market_cap": 120_000_000_000})

    assert "universe_revenue_growth" in row["missing_data"]
    assert "universe_trading_amount" in row["missing_data"]
    assert row["radar"] == "F"


def test_candidate_count_and_pipeline_candidate_limit():
    from Radar_F import RadarFConfig, scan_radar_f

    records = [_growth_record(f"{idx:06d}", score_boost=idx) for idx in range(15)]
    rows = scan_radar_f(records, RadarFConfig(top_n=4, pipeline_candidate_max=4))

    assert len(rows) == 4
    assert {row["recommended_next_step"] for row in rows} == {"pipeline_candidate"}
    assert {row["needs_pipeline"] for row in rows} == {"true"}


def test_export_writes_requested_fields(tmp_path):
    import csv
    from Radar_F import OUTPUT_FIELDS, export_candidates, scan_radar_f

    rows = scan_radar_f([_growth_record()])
    path = export_candidates(rows, tmp_path)

    assert path == tmp_path / "오늘의후보_F.csv"
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == OUTPUT_FIELDS
        saved = next(reader)
    assert saved["radar"] == "F"
    assert saved["label"] == "Early Growth Candidate"
    assert saved["local_db_used_for_scoring"] == "false"


def test_run_radar_all_excludes_high_risk_by_default():
    from run_radar import resolve_radars

    assert resolve_radars("all") == ["A", "B", "C", "D"]
    high_risk = resolve_radars("all", include_high_risk=True)
    assert set(high_risk) >= {"A", "B", "C", "D", "E", "F"}
    assert resolve_radars("F") == ["F"]


def test_run_radar_does_not_call_pipeline(monkeypatch):
    import run_radar

    calls = []

    def fake_run(cmd, cwd, check):
        calls.append((cmd, Path(cwd), check))

    monkeypatch.setattr(run_radar.subprocess, "run", fake_run)
    run_radar.run_selected_radars(["F"])

    assert len(calls) == 1
    assert calls[0][0][-1].endswith("Radar_F.py")
    assert "run_pipeline.py" not in calls[0][0][-1]


def test_local_db_found_true_and_false_score_same_with_same_universe_features():
    from Radar_F import score_candidate

    false_row = score_candidate(_growth_record("900001", local_db_found=False))
    true_row = score_candidate(_growth_record("900001", local_db_found=True))

    assert false_row["radar_f_score"] == true_row["radar_f_score"]
    assert false_row["local_db_found"] == "false"
    assert true_row["local_db_found"] == "true"
    assert false_row["local_db_used_for_scoring"] == "false"
    assert true_row["local_db_used_for_scoring"] == "false"


def test_local_db_only_news_or_ai_summary_is_not_scored():
    from Radar_F import score_candidate

    base = {
        "code": "900002",
        "name": "DbOnlySignal",
        "market_cap": 200_000_000_000,
        "local_db_found": True,
        "text_blob": "공급계약 수주 흑자전환 AI 요약",
        "ai_summary": "매출 급증과 해외 고객사 확보",
        "news_text": "신제품 출시",
    }
    with_local_text = score_candidate(base)
    without_local_text = score_candidate({k: v for k, v in base.items() if k not in {"text_blob", "ai_summary", "news_text"}})

    assert with_local_text["radar_f_score"] == without_local_text["radar_f_score"]
    assert with_local_text["recent_event_score"] == "0.0"
    assert with_local_text["market_expansion_event_score"] == "0.0"


def test_local_db_found_false_candidate_can_enter_top4():
    from Radar_F import scan_radar_f

    records = [
        _growth_record("900010", local_db_found=True, score_boost=1),
        _growth_record("900011", local_db_found=False, score_boost=2),
        _growth_record("900012", local_db_found=True, score_boost=3),
        _growth_record("900013", local_db_found=False, score_boost=4),
        _growth_record("900014", local_db_found=True, score_boost=5),
    ]

    rows = scan_radar_f(records)

    assert len(rows) == 4
    assert any(row["local_db_found"] == "false" for row in rows)


def test_watch_only_candidates_are_not_returned():
    from Radar_F import scan_radar_f

    rows = scan_radar_f([
        {
            "code": "900005",
            "name": "LowSignal",
            "market_cap": 200_000_000_000,
            "local_db_found": False,
        }
    ])

    assert rows == []


def test_build_records_marks_local_db_presence_without_merging_features(tmp_path):
    import csv
    import sqlite3
    from Radar_F import build_radar_f_records

    universe_path = tmp_path / "market_listing_cache.csv"
    with universe_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["Code", "Name", "Market", "Dept", "Close", "Amount", "Volume", "Marcap"])
        writer.writeheader()
        writer.writerow({
            "Code": "900003",
            "Name": "UniverseName",
            "Market": "KOSDAQ",
            "Dept": "",
            "Close": "10000",
            "Amount": "5000000000",
            "Volume": "500000",
            "Marcap": "200000000000",
        })

    db_path = tmp_path / "stock_database.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE stocks (code TEXT PRIMARY KEY, name TEXT, market TEXT, sector TEXT, industry TEXT, market_cap INTEGER)")
        conn.execute(
            "INSERT INTO stocks VALUES (?, ?, ?, ?, ?, ?)",
            ("900003", "LocalDbName", "KOSDAQ", "Software", "AI software", 190_000_000_000),
        )

    records = build_radar_f_records(universe_path=universe_path, db_path=db_path, price_cache_db=tmp_path / "missing.db")

    assert len(records) == 1
    assert records[0]["code"] == "900003"
    assert records[0]["name"] == "UniverseName"
    assert records[0]["local_db_found"] is True
    assert records[0]["local_db_used_for_scoring"] is False
    assert records[0]["sector"] == ""


def test_universe_loader_reads_market_listing_cache_without_db(tmp_path):
    import csv
    from Radar_F import load_universe_records

    universe_path = tmp_path / "market_listing_cache.csv"
    with universe_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["Code", "Name", "Market", "Dept", "Close", "Amount", "Volume", "Marcap"])
        writer.writeheader()
        writer.writerow({
            "Code": "900004",
            "Name": "NewUniverseCo",
            "Market": "KOSDAQ",
            "Dept": "",
            "Close": "12000",
            "Amount": "6000000000",
            "Volume": "500000",
            "Marcap": "250000000000",
        })

    records = load_universe_records(universe_path, tmp_path / "missing_prices.db")

    assert records[0]["code"] == "900004"
    assert records[0]["name"] == "NewUniverseCo"
    assert records[0]["local_db_found"] is False


def test_stage1_candidate_count_is_limited():
    from Radar_F import RadarFConfig, select_stage1_candidates

    records = [_growth_record(f"{idx:06d}", score_boost=idx) for idx in range(20)]
    rows = select_stage1_candidates(records, RadarFConfig(stage1_limit=7))

    assert len(rows) == 7


def test_positive_event_increases_event_score(tmp_path):
    from Radar_F import RadarFConfig, recent_event_scan, scan_radar_f

    cfg = RadarFConfig(event_cache_db=tmp_path / "event_cache.sqlite")

    def provider(record, cfg):
        return [{"source": "dart", "title": "대규모 공급계약 체결", "summary": "", "date": "2026-05-04"}]

    scanned = recent_event_scan([_growth_record("910001")], cfg, event_provider=provider)
    rows = scan_radar_f(scanned, cfg)

    assert rows[0]["event_scan_status"] == "fetched"
    assert rows[0]["positive_event_count"] == "1"
    assert float(rows[0]["recent_event_score"]) > 0


def test_rejected_event_is_not_scored_for_zeus_homonym():
    from Radar_F import score_candidate

    record = _growth_record("079370")
    record["name"] = "제우스"
    record["recent_events"] = [
        {
            "source": "news",
            "title": "컴투스, 신작 '제우스: 오만의 신' 출시",
            "summary": "",
            "date": "2026-05-04",
        }
    ]

    row = score_candidate(record)

    assert row["event_match_status"] == "rejected"
    assert row["rejected_event_count"] == "1"
    assert row["trusted_event_count"] == "0"
    assert row["positive_event_count"] == "0"
    assert row["recent_event_score"] == "0.0"
    assert row["market_expansion_event_score"] == "0.0"


def test_weak_event_is_not_trusted_or_scored():
    from Radar_F import score_candidate

    record = _growth_record("079370")
    record["name"] = "제우스"
    record["recent_events"] = [{"source": "news", "title": "제우스 주가 상승", "summary": "", "date": "2026-05-04"}]

    row = score_candidate(record)

    assert row["event_match_status"] == "weak"
    assert row["low_confidence_event_count"] == "1"
    assert row["trusted_event_count"] == "0"
    assert row["recent_event_score"] == "0.0"


def test_medium_or_strong_event_is_trusted():
    from Radar_F import score_candidate

    record = _growth_record("079370")
    record["name"] = "제우스"
    record["recent_events"] = [
        {
            "source": "news",
            "title": "제우스, 반도체 세정장비 공급계약 체결",
            "summary": "",
            "date": "2026-05-04",
        }
    ]

    row = score_candidate(record)

    assert row["event_match_status"] in {"medium", "strong"}
    assert row["trusted_event_count"] == "1"
    assert float(row["event_match_confidence"]) >= 0.5
    assert float(row["recent_event_score"]) > 0


def test_radar_f_output_row_contains_event_match_fields():
    from Radar_F import score_candidate

    row = score_candidate(_growth_record("910009"))

    for field in [
        "event_match_status",
        "event_match_confidence",
        "rejected_event_count",
        "low_confidence_event_count",
        "trusted_event_count",
    ]:
        assert field in row


def test_radar_f_summary_reason_marks_low_confidence_event():
    from run_radar import _reason_value

    reason = _reason_value(
        "F",
        {
            "recent_positive_events": "",
            "score_signals": "revenue_yoy 55.0%",
            "event_match_status": "rejected",
            "rejected_event_count": "1",
            "low_confidence_event_count": "0",
        },
    )

    assert "[매칭 재검증 필요]" in reason
    assert "rejected_event_count=1" in reason


def test_negative_event_adds_penalty_and_can_exclude(tmp_path):
    from Radar_F import RadarFConfig, recent_event_scan, scan_radar_f, score_candidate

    cfg = RadarFConfig(event_cache_db=tmp_path / "event_cache.sqlite")

    def provider(record, cfg):
        return [
            {"source": "dart", "title": "전환사채 발행 결정", "summary": "", "date": "2026-05-04"},
            {"source": "dart", "title": "거래정지 및 감사의견 관련 안내", "summary": "", "date": "2026-05-04"},
            {"source": "news", "title": "Growth910002 상장폐지 우려 제기", "summary": "", "date": "2026-05-04"},
            {"source": "news", "title": "Growth910002 유상증자 결정", "summary": "", "date": "2026-05-04"},
        ]

    scanned = recent_event_scan([_growth_record("910002")], cfg, event_provider=provider)
    scored = scan_radar_f(scanned, cfg)

    assert scored == []
    row = score_candidate(scanned[0], cfg)
    assert row["negative_event_count"] == "4"
    assert float(row["survival_risk_score"]) >= 30
    assert row["category"] == "exclude_due_to_survival_risk"


def test_event_api_failure_does_not_crash(tmp_path):
    from Radar_F import RadarFConfig, recent_event_scan, scan_radar_f

    cfg = RadarFConfig(event_cache_db=tmp_path / "event_cache.sqlite")

    def provider(record, cfg):
        raise RuntimeError("boom")

    scanned = recent_event_scan([_growth_record("910003")], cfg, event_provider=provider)
    rows = scan_radar_f(scanned, cfg)

    assert scanned[0]["event_scan_status"] == "failed"
    assert rows[0]["event_scan_status"] == "failed"


def test_event_cache_hit_skips_provider(tmp_path):
    from Radar_F import RadarFConfig, recent_event_scan

    cfg = RadarFConfig(event_cache_db=tmp_path / "event_cache.sqlite")
    calls = {"count": 0}

    def provider(record, cfg):
        calls["count"] += 1
        return [{"source": "news", "title": "신제품 출시", "summary": "", "date": "2026-05-04"}]

    first = recent_event_scan([_growth_record("910004")], cfg, event_provider=provider)
    second = recent_event_scan([_growth_record("910004")], cfg, event_provider=provider)

    assert first[0]["event_scan_status"] == "fetched"
    assert second[0]["event_scan_status"] == "cached"
    assert calls["count"] == 1


def test_recent_event_scan_limits_to_stage1_limit(tmp_path):
    from Radar_F import RadarFConfig, recent_event_scan

    cfg = RadarFConfig(stage1_limit=3, event_cache_db=tmp_path / "event_cache.sqlite")
    calls = {"count": 0}

    def provider(record, cfg):
        calls["count"] += 1
        return []

    rows = recent_event_scan([_growth_record(f"92{idx:04d}") for idx in range(10)], cfg, event_provider=provider)

    assert len(rows) == 3
    assert calls["count"] == 3


def test_stage1_diagnostics_rows_contain_bias_fields(tmp_path):
    from Radar_F import (
        RadarFConfig,
        build_stage1_diagnostics,
        recent_event_scan,
        scan_radar_f,
        score_candidate,
    )

    records = [
        _growth_record("910101", local_db_found=True),
        _growth_record("910102", local_db_found=False),
    ]
    overlap = {"910101": ["A", "D"]}
    cfg = RadarFConfig(stage1_limit=2, event_cache_db=tmp_path / "event_cache.sqlite")

    stage1, diag, _ = build_stage1_diagnostics(records, cfg, overlap)
    scanned = recent_event_scan(stage1, cfg, event_provider=lambda record, cfg: [])
    candidates = scan_radar_f(scanned, cfg)
    final_rows = {row["code"]: score_candidate(row) for row in scanned}

    assert candidates
    assert diag
    assert {"code", "local_db_found", "local_db_used_for_scoring", "overlap_count", "missing_data", "selected_top4"} <= set(diag[0])
    by_code = {row["code"]: row for row in diag}
    assert by_code["910101"]["overlap_count"] == "2"
    assert by_code["910101"]["local_db_used_for_scoring"] == "false"
    assert by_code["910102"]["local_db_found"] == "false"
    assert final_rows["910101"]["local_db_used_for_scoring"] == "false"


def test_overlap_files_missing_are_safe(tmp_path):
    from Radar_F import load_radar_overlap_index

    assert load_radar_overlap_index(tmp_path) == {}


def test_run_creates_top4_without_diagnostics_file(tmp_path):
    import csv
    from Radar_F import run

    universe_path = tmp_path / "market_listing_cache.csv"
    with universe_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["Code", "Name", "Market", "Dept", "Close", "Amount", "Volume", "Marcap", "revenue_yoy"])
        writer.writeheader()
        for idx in range(6):
            writer.writerow({
                "Code": f"91{idx:04d}",
                "Name": f"Diag{idx}",
                "Market": "KOSDAQ",
                "Dept": "",
                "Close": "10000",
                "Amount": str(8_000_000_000 + idx),
                "Volume": "800000",
                "Marcap": "200000000000",
                "revenue_yoy": "0.5",
            })

    rows = run(
        output_dir=tmp_path,
        db_path=tmp_path / "missing.db",
        universe_path=universe_path,
        price_cache_db=tmp_path / "missing_price.db",
    )

    assert len(rows) <= 4
    assert (tmp_path / "오늘의후보_F.csv").exists()
    assert not (tmp_path / "오늘의후보_F_diagnostics.csv").exists()
