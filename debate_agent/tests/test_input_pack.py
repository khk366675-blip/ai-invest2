import pytest


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_report_primary_uses_latest_reports_and_factsheet_numbers(tmp_path):
    from debate_agent.src.input_pack import build_debate_input_pack

    reports = tmp_path / "02_Reports"
    factsheets = tmp_path / "01_Factsheets"
    _write(
        reports / "20260511_TestCo.md",
        "---\n종목명: TestCo\n종목코드: '000001'\n---\n# 요약\n이전 리포트 thesis\n## 밸류에이션\nPER: 12\n",
    )
    _write(
        reports / "20260512_TestCo.md",
        "---\n종목명: TestCo\n종목코드: '000001'\n---\n# 투자 포인트\n최신 리포트 thesis\n## Catalyst\n신제품 확인 필요\n",
    )
    _write(
        factsheets / "000001_TestCo.md",
        "---\n종목명: TestCo\n종목코드: '000001'\n---\n# Factsheet\nPER: 10\nPBR: 1.2\nsource_status: ok\n",
    )

    pack = build_debate_input_pack(
        target="TestCo",
        reports_path=reports,
        factsheets_path=factsheets,
    )

    assert pack["input_mode"] == "report_primary"
    assert len(pack["report_paths"]) == 2
    assert pack["factsheet_path"].name == "000001_TestCo.md"
    assert "최신 리포트 thesis" in pack["full_text"] or "이전 리포트 thesis" in pack["full_text"]
    assert "PER" in pack["full_text"]
    assert pack["input_pack"]["token_estimate"] > 0
    assert any("metric conflict" in warning for warning in pack["source_quality_warnings"])


def test_factsheet_fallback_when_report_missing(tmp_path):
    from debate_agent.src.input_pack import build_debate_input_pack

    reports = tmp_path / "02_Reports"
    factsheets = tmp_path / "01_Factsheets"
    reports.mkdir()
    _write(
        factsheets / "000002_OnlyFact.md",
        "---\n종목명: OnlyFact\n종목코드: '000002'\n---\n# Factsheet\nPER: 8\n",
    )

    pack = build_debate_input_pack(
        target="OnlyFact",
        reports_path=reports,
        factsheets_path=factsheets,
    )

    assert pack["input_mode"] == "factsheet_fallback"
    assert pack["report_paths"] == []
    assert pack["factsheet_path"].name == "000002_OnlyFact.md"
    assert any("Report 없음" in warning for warning in pack["source_quality_warnings"])


def test_no_report_or_factsheet_raises(tmp_path):
    from debate_agent.src.input_pack import DebateInputError, build_debate_input_pack

    with pytest.raises(DebateInputError):
        build_debate_input_pack(
            target="MissingCo",
            reports_path=tmp_path / "reports",
            factsheets_path=tmp_path / "factsheets",
        )


def test_input_pack_trims_long_report(tmp_path):
    from debate_agent.src.input_pack import build_debate_input_pack

    reports = tmp_path / "02_Reports"
    factsheets = tmp_path / "01_Factsheets"
    _write(
        reports / "20260512_LongCo.md",
        "---\n종목명: LongCo\n종목코드: '000003'\n---\n# 요약\n" + ("long thesis\n" * 5000),
    )
    factsheets.mkdir()

    pack = build_debate_input_pack(
        target="LongCo",
        reports_path=reports,
        factsheets_path=factsheets,
        max_chars=4000,
    )

    assert pack["input_mode"] == "report_primary"
    assert len(pack["full_text"]) <= 4000
    assert pack["input_pack"]["trimmed"] is True
