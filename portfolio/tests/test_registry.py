import csv
import textwrap
from pathlib import Path


def _write_result(path: Path, *, code: str, name: str, date: str, action: str,
                  include: str, weight: str, watch_weight: str) -> Path:
    path.write_text(textwrap.dedent(f"""\
        ---
        종목명: {name}
        종목코드: "{code}"
        날짜: {date}
        action: {action}
        편입: {include}
        비중: {weight}
        관찰비중: {watch_weight}
        확신도: medium
        상태: 관찰중
        tags: [debate]
        ---

        > 📋 **관찰 대상 (Watchlist)**
        > 핵심 불확실성 해소 후 재심의:
        > - [ ] YoY 매출 성장률 회복 확인

        ## 판단 요약

        | 항목 | 내용 |
        |---|---|
        | Action | 관찰 보류 |
        | 편입 여부 | ❌ 제외 |
        | 실제 편입 비중 | 9.9% |
        | 관찰 비중 | {watch_weight}% |
        | 확신도 | 보통 |
        | 데이터 품질 | 82/100 (source: DB) |
        | 투자 매력 | 67/100 |
        | 리스크 강도 | 58/100 |
        | 최대 허용 비중 | 2.0% |
        | 비중 근거 | 관찰 후 편입 검토 |

        ## 근거

        - 신규 근거 부족

        ## 리스크

        - 수익성 지속성 검증 필요

        ## 모니터링 지표

        - YoY 매출 성장률 회복 여부
        - 최근 분기 대비 영업이익 회복 여부
    """), encoding="utf-8")
    return path


def _write_db_note(path: Path, *, code: str, name: str, risk_tags: list[str],
                   industry: str, segments: list[tuple[str, str, str]],
                   quality_grade: str, report_mode: str, ai_summary: str = "") -> Path:
    segment_rows = "\n".join(
        f"| {segment} | {pct} | - | {note} |" for segment, pct, note in segments
    )
    risk_tag_yaml = "[" + ", ".join(f'"{tag}"' for tag in risk_tags) + "]"
    path.write_text(textwrap.dedent(f"""\
        ---
        종목명: {name}
        종목코드: "{code}"
        업종:
        리스크태그: {risk_tag_yaml}
        tags: [stockdb, 종목분석]
        ---

        ## AI 공시/뉴스 분석
        - **리스크 태그**: {", ".join(risk_tags)}

        **AI 요약**
        - {ai_summary}

        ## 사업부문 매출 구성 (FY2025)

        | 사업부문 | 매출 비중 | YoY | 비고 |
        |---|---|---|---|
        {segment_rows}

        ## 동종업계 분석 (참고용)

        **업종**: {industry}

        ## 데이터 품질 점검

        **품질 등급**: {quality_grade} [{quality_grade}]
        **점수**: 80/100
        **리포트 모드**: {report_mode}
    """), encoding="utf-8")
    return path


def test_parse_watchlist_keeps_watch_weight_and_zeroes_actual_weight(tmp_path):
    from portfolio.registry import parse_debate_markdown

    path = _write_result(
        tmp_path / "파마리서치_20260503.md",
        code="214450",
        name="파마리서치",
        date="2026-05-03",
        action="watchlist",
        include="false",
        weight="0.0",
        watch_weight="1.5",
    )

    record = parse_debate_markdown(path)

    assert record is not None
    row = record.values
    assert row["code"] == "214450"
    assert row["name"] == "파마리서치"
    assert row["action"] == "watchlist"
    assert row["include"] == "false"
    assert row["weight_pct"] == "0.0"
    assert row["watch_weight_pct"] == "1.5"
    assert row["quality_score"] == "82.0"
    assert row["quality_score_source"] == "DB"
    assert "YoY 매출 성장률 회복 여부" in row["monitoring_triggers"]


def test_build_registry_keeps_latest_per_code_and_action_filter(tmp_path):
    from portfolio.registry import build_registry, show_registry

    _write_result(
        tmp_path / "동아엘텍_20260502.md",
        code="088130",
        name="동아엘텍",
        date="2026-05-02",
        action="include",
        include="true",
        weight="2.0",
        watch_weight="0.0",
    )
    _write_result(
        tmp_path / "동아엘텍_20260503.md",
        code="088130",
        name="동아엘텍",
        date="2026-05-03",
        action="watchlist",
        include="false",
        weight="0.0",
        watch_weight="1.5",
    )
    _write_result(
        tmp_path / "다른종목_20260503.md",
        code="000001",
        name="다른종목",
        date="2026-05-03",
        action="exclude",
        include="false",
        weight="0.0",
        watch_weight="0.0",
    )
    output = tmp_path / "candidate_registry.csv"

    rows = build_registry([tmp_path], output, radar_path=tmp_path / "empty_radar")
    by_code = {row["code"]: row for row in rows}

    assert by_code["088130"]["date"] == "2026-05-03"
    assert by_code["088130"]["action"] == "watchlist"
    assert by_code["088130"]["weight_pct"] == "0.0"
    assert by_code["088130"]["watch_weight_pct"] == "1.5"

    watch_rows = show_registry("watchlist", output)
    assert [row["code"] for row in watch_rows] == ["088130"]

    with output.open("r", encoding="utf-8-sig", newline="") as f:
        persisted = list(csv.DictReader(f))
    assert len(persisted) == 2


def test_registry_enriches_sector_theme_risk_tags_from_db_notes(tmp_path):
    from portfolio.registry import build_registry

    debate_dir = tmp_path / "debate"
    db_dir = tmp_path / "db"
    debate_dir.mkdir()
    db_dir.mkdir()

    _write_result(
        debate_dir / "088130_20260503.md",
        code="088130",
        name="동아엘텍",
        date="2026-05-03",
        action="watchlist",
        include="false",
        weight="0.0",
        watch_weight="1.5",
    )
    _write_db_note(
        db_dir / "088130.md",
        code="088130",
        name="동아엘텍",
        risk_tags=["환율리스크", "실적부진", "주가하락", "원재료비 변동성"],
        industry="디스플레이 제조장비",
        segments=[
            ("OLED제조장비", "89.1%", "OLED 증착장비"),
            ("디스플레이검사장비", "10.9%", "OLED 검사기"),
        ],
        quality_grade="medium",
        report_mode="WATCH",
        ai_summary="소형부터 OLEDoS까지 다양한 증착기 제품으로 시장 영향력을 확대한다.",
    )

    rows = build_registry([debate_dir], tmp_path / "candidate_registry.csv", [db_dir], radar_path=tmp_path / "empty_radar")
    row = rows[0]

    assert row["sector"] in {"디스플레이 제조장비", "OLED제조장비"}
    assert "OLED/디스플레이 장비" in row["theme"] or "수주/장비" in row["theme"]
    for tag in ["환율리스크", "실적부진", "주가하락", "원재료비 변동성"]:
        assert tag in row["risk_tags"]
    assert row["report_mode"] == "WATCH"
    assert row["quality_grade"] == "medium"


def test_registry_enriches_beauty_medical_theme_from_db_notes(tmp_path):
    from portfolio.registry import build_registry

    debate_dir = tmp_path / "debate"
    db_dir = tmp_path / "db"
    debate_dir.mkdir()
    db_dir.mkdir()

    _write_result(
        debate_dir / "214450_20260503.md",
        code="214450",
        name="파마리서치",
        date="2026-05-03",
        action="watchlist",
        include="false",
        weight="0.0",
        watch_weight="1.5",
    )
    _write_db_note(
        db_dir / "214450.md",
        code="214450",
        name="파마리서치",
        risk_tags=["지배구조"],
        industry="의료기기",
        segments=[
            ("의료기기", "58.6%", "리쥬란, 콘쥬란"),
            ("화장품", "24.6%", "리쥬란 브랜드"),
            ("의약품", "15.4%", "보툴리눔 톡신"),
        ],
        quality_grade="strong",
        report_mode="NORMAL",
        ai_summary="리쥬란과 보툴리눔 톡신 제품 라인업을 강화하고 있다.",
    )

    rows = build_registry([debate_dir], tmp_path / "candidate_registry.csv", [db_dir], radar_path=tmp_path / "empty_radar")
    row = rows[0]

    assert row["sector"] in {"의료기기", "의료기기/화장품"}
    assert "미용의료" in row["theme"]
    assert "지배구조" in row["risk_tags"]
    assert row["report_mode"] == "NORMAL"
    assert row["quality_grade"] == "strong"
