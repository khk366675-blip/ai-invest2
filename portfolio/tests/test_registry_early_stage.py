import textwrap
from pathlib import Path


def test_registry_parses_early_stage_debate_result():
    from portfolio.registry import parse_debate_markdown

    work_dir = Path(".test_artifacts") / "registry_early_stage"
    work_dir.mkdir(parents=True, exist_ok=True)
    result_path = work_dir / "999998_20260504_early_stage.md"
    result_path.write_text(
        textwrap.dedent(
            """\
            ---
            name: 나라스페이스테크놀로지
            ticker: "999998"
            date: 2026-05-04
            debate_mode: early_stage
            action: speculative_watch
            include: false
            weight_pct: 0.0
            watch_weight_pct: 0.8
            conviction: medium
            tags: [debate, early_stage, speculative_growth]
            ---

            # Early Stage Debate Result — 나라스페이스테크놀로지

            ## 최종 판단

            | 항목 | 값 |
            |---|---|
            | Action | SPECULATIVE_WATCH |
            | 실제 편입 | false |
            | 실제 비중 | 0.0% |
            | 관찰 비중 | 0.8% |
            | 확신도 | medium |
            | Optionality Score | 72 |
            | Survival Risk Score | 45 |
            | Milestone Quality | partial |

            ## 핵심 판단
            실제 편입 없이 고위험 성장 옵션으로 관찰.
            """
        ),
        encoding="utf-8",
    )

    row = parse_debate_markdown(result_path)

    assert row is not None
    values = row.values
    assert values["code"] == "999998"
    assert values["name"] == "나라스페이스테크놀로지"
    assert values["action"] == "speculative_watch"
    assert values["include"] == "false"
    assert values["weight_pct"] == "0.0"
    assert values["watch_weight_pct"] == "0.8"
    assert values["conviction"] == "medium"
    assert values["optionality_score"] == "72.0"
    assert values["risk_score"] == "45.0"
