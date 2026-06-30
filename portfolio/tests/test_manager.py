import csv


def _candidate(name: str, action: str, conviction: str = "medium", quality: str = "80",
               risk: str = "40", sector: str = "", theme: str = "") -> dict:
    return {
        "code": name[:6],
        "name": name,
        "date": "2026-05-03",
        "action": action,
        "include": "true" if action == "include" else "false",
        "weight_pct": "2.0" if action == "include" else "0.0",
        "watch_weight_pct": "1.5" if action in {"watchlist", "data_required"} else "0.0",
        "conviction": conviction,
        "status": action,
        "quality_score": quality,
        "quality_score_source": "DB",
        "investment_score": "65",
        "risk_score": risk,
        "max_position_pct": "2.0",
        "key_issues": "핵심 쟁점",
        "monitoring_triggers": "YoY 성장률 회복 여부",
        "risk_summary": "고객집중도 미공시 수익성 변동성",
        "sector": sector,
        "theme": theme,
        "risk_tags": "환율리스크;실적부진" if name == "동아엘텍" else "지배구조",
        "source_file": "",
        "updated_at": "2026-05-03T00:00:00",
    }


def _cash_position(weight: str = "100") -> dict:
    return {
        "asset_type": "cash",
        "ticker": "KRW",
        "name": "현금",
        "sector": "cash",
        "theme": "cash",
        "current_weight_pct": weight,
        "target_weight_pct": weight,
        "conviction": "none",
        "risk_level": "low",
        "liquidity": "high",
        "currency": "KRW",
    }


def test_watchlist_candidates_stay_watch_only():
    from portfolio.manager import build_portfolio_manager_report

    candidates = [
        _candidate("파마리서치", "watchlist", "low"),
        _candidate("동아엘텍", "watchlist", "low"),
    ]

    report = build_portfolio_manager_report(candidates, [_cash_position()], "neutral")

    assert "| 파마리서치 | watchlist | 관찰 유지 |" in report
    assert "| 동아엘텍 | watchlist | 관찰 유지 |" in report
    assert "| 파마리서치 | watchlist | 편입 검토 |" not in report
    assert "| 동아엘텍 | watchlist | 편입 검토 |" not in report
    assert "| 파마리서치 | watchlist | 1.5% |" in report


def test_cash_100_portfolio_has_no_cash_warning():
    from portfolio.manager import build_portfolio_manager_report

    report = build_portfolio_manager_report([], [_cash_position()], "neutral")

    assert "- 현금 비중: 100.0%" in report
    assert "- 주요 경고:\n  - 없음" in report
    assert "cash weight below 5%" not in report


def test_quality_below_60_blocks_actual_include():
    from portfolio.manager import build_portfolio_manager_report

    report = build_portfolio_manager_report(
        [_candidate("저품질후보", "include", "high", quality="55")],
        [_cash_position("20"), {"asset_type": "etf", "current_weight_pct": "80", "risk_level": "low", "conviction": "medium", "sector": "Core", "theme": "Core"}],
        "risk_on",
    )

    assert "| 저품질후보 | include | 데이터 보강 필요 | quality_score 55 < 60, 데이터 보강 전 검토 제한 |" in report
    assert "| 저품질후보 | include | 편입 검토 |" not in report


def test_risk_off_limits_new_include():
    from portfolio.manager import build_portfolio_manager_report

    report = build_portfolio_manager_report(
        [_candidate("강한후보", "include", "high", quality="85", risk="35")],
        [_cash_position()],
        "risk_off",
    )

    assert "| 강한후보 | include | 소액 편입 검토 | risk_off에서는 high conviction도 소액 편입 또는 관찰 |" in report
    assert "| 강한후보 | include | 편입 검토 |" not in report


def test_report_contains_sections_1_to_6():
    from portfolio.manager import build_portfolio_manager_report

    report = build_portfolio_manager_report([_candidate("후보", "watchlist")], [_cash_position()], "neutral")

    for heading in [
        "## 1. 현재 포트폴리오 요약",
        "## 2. 후보군 요약",
        "## 3. 후보 상세",
        "## 4. 포트폴리오 관점 추천",
        "## 5. 리스크 클러스터",
        "## 6. 다음 리뷰 필요 종목",
    ]:
        assert heading in report


def test_manager_report_reflects_candidate_sector_theme_risk_tags():
    from portfolio.manager import build_portfolio_manager_report

    positions = [
        _cash_position("70"),
        {
            "asset_type": "stock",
            "ticker": "OLED1",
            "name": "보유OLED",
            "sector": "디스플레이 제조장비",
            "theme": "OLED/디스플레이 장비",
            "current_weight_pct": "30",
            "target_weight_pct": "30",
            "conviction": "medium",
            "risk_level": "medium",
            "liquidity": "medium",
            "currency": "KRW",
        },
    ]
    report = build_portfolio_manager_report(
        [_candidate("동아엘텍", "watchlist", sector="디스플레이 제조장비", theme="OLED/디스플레이 장비;수주/장비")],
        positions,
        "neutral",
    )

    assert "sector별 후보 수: 디스플레이 제조장비 1" in report
    assert "theme별 후보 수: OLED/디스플레이 장비 1, 수주/장비 1" in report
    assert "risk_tags 빈도: 환율리스크 1, 실적부진 1" in report
    assert "후보/보유 sector 중복: 디스플레이 제조장비" in report
    assert "후보/보유 theme 중복: OLED/디스플레이 장비" in report


def test_manager_loaders_and_writer(tmp_path):
    from portfolio.manager import load_candidate_registry, load_portfolio_positions, write_portfolio_manager_report
    from portfolio.state import FIELDS as POSITION_FIELDS

    candidate_path = tmp_path / "candidate_registry.csv"
    with candidate_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(_candidate("후보", "watchlist").keys()))
        writer.writeheader()
        writer.writerow(_candidate("후보", "watchlist"))

    positions_path = tmp_path / "portfolio_positions.csv"
    with positions_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=POSITION_FIELDS)
        writer.writeheader()
        writer.writerow(_cash_position())

    out = tmp_path / "report.md"
    write_portfolio_manager_report("REPORT", out)

    assert load_candidate_registry(candidate_path)[0]["name"] == "후보"
    assert load_portfolio_positions(positions_path)[0]["ticker"] == "KRW"
    assert out.read_text(encoding="utf-8") == "REPORT"
