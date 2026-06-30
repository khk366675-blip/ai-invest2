import json
import shutil
import sys
import textwrap
import types
from pathlib import Path

import pytest


sys.modules.setdefault(
    "anthropic",
    types.SimpleNamespace(Anthropic=lambda *args, **kwargs: None),
)


def _make_test_dir(name: str) -> Path:
    path = Path(".test_artifacts") / name
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _write_md(work_dir: Path, content: str) -> Path:
    path = work_dir / "early_stage_report.md"
    path.write_text(textwrap.dedent(content), encoding="utf-8")
    return path


def test_early_stage_auto_mode_selection():
    from debate_agent.src.loader import load_report
    from debate_agent.src.main import resolve_debate_mode

    work_dir = _make_test_dir("debate_early_stage")
    report_path = _write_md(
        work_dir,
        """\
        ---
        종목명: 나라스페이스테크놀로지
        종목코드: "999998"
        리포트모드: EARLY_STAGE
        투자의견: SPECULATIVE_WATCH
        tags: [early_stage, speculative_growth]
        ---

        ## 요약
        초기 성장 후보 리포트.
        """,
    )

    report = load_report(report_path)

    assert resolve_debate_mode(report, "auto") == "early_stage"
    assert resolve_debate_mode(report, "normal") == "normal"
    assert resolve_debate_mode(report, "early_stage") == "early_stage"


def test_early_stage_judge_schema_constraints():
    from debate_agent.src.judge import _parse_early_stage_judge_response

    valid = {
        "action": "speculative_watch",
        "include": False,
        "weight_pct": 0.0,
        "watch_weight_pct": 0.8,
        "conviction": "medium",
        "optionality_score": 72,
        "survival_risk_score": 45,
        "milestone_quality": "partial",
        "key_growth_thesis": ["제품 채택 신호 확인"],
        "key_survival_risks": ["현금 소진 속도 확인 필요"],
        "next_review_triggers": ["수주 공시 확인"],
        "kill_triggers": ["관리종목 지정"],
        "position_rationale": "실제 편입 없이 관찰 후보로만 유지한다.",
    }

    parsed = _parse_early_stage_judge_response(json.dumps(valid, ensure_ascii=False))

    assert parsed["action"] == "speculative_watch"
    assert parsed["include"] is False
    assert parsed["weight_pct"] == 0.0
    assert parsed["watch_weight_pct"] == 0.8

    invalid = dict(valid)
    invalid["include"] = True
    with pytest.raises(ValueError):
        _parse_early_stage_judge_response(json.dumps(invalid, ensure_ascii=False))


def test_early_stage_constraints_and_markdown_output():
    from debate_agent.src.main import _apply_early_stage_constraints, _build_early_stage_md

    constrained = _apply_early_stage_constraints(
        {
            "action": "include",
            "include": True,
            "weight_pct": 9.9,
            "watch_weight_pct": 1.5,
            "conviction": "high",
            "optionality_score": 70,
            "survival_risk_score": 50,
            "milestone_quality": "partial",
            "key_growth_thesis": ["성장 가설"],
            "key_survival_risks": ["희석 위험"],
            "next_review_triggers": ["매출화 확인"],
            "kill_triggers": ["거래정지"],
            "position_rationale": "관찰만 허용",
        }
    )

    assert constrained["action"] == "data_required"
    assert constrained["include"] is False
    assert constrained["weight_pct"] == 0.0
    assert constrained["watch_weight_pct"] == 1.0
    assert constrained["conviction"] == "medium"

    report = {"name": "테스트성장", "ticker": "999997"}
    md = _build_early_stage_md(
        report,
        {
            **constrained,
            "action": "speculative_watch",
            "watch_weight_pct": 0.5,
        },
        [
            {"agent": "AgentA", "round": 1, "text": "Growth optionality view"},
            {"agent": "AgentB", "round": 1, "text": "Survival risk view"},
        ],
        "20260504",
    )

    assert "# Early Stage Debate Result" in md
    assert "| Action | SPECULATIVE_WATCH |" in md
    assert "| 실제 편입 | false |" in md
    assert "| 실제 비중 | 0.0% |" in md
    assert "## 다음 리뷰 트리거" in md
    assert "## 제외 조건" in md
