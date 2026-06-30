import json
import sys
import textwrap
import types
from pathlib import Path


sys.modules.setdefault(
    "anthropic",
    types.SimpleNamespace(Anthropic=lambda *args, **kwargs: None),
)


class FakeClient:
    def __init__(self):
        self.calls = []

    def call(self, agent_name, model, system_prompt, messages, max_tokens, round_num=None, use_thinking=False):
        self.calls.append(
            {
                "agent_name": agent_name,
                "model": model,
                "round_num": round_num,
                "max_tokens": max_tokens,
            }
        )
        if agent_name == "Synthesis":
            return (
                json.dumps(
                    {
                        "key_debates": ["valuation vs earnings durability"],
                        "must_check_data": ["latest filing details"],
                        "bull_case_conditions": ["margin improvement is confirmed"],
                        "bear_case_signals": ["source_status stays weak"],
                        "user_decision_checklist": ["verify factsheet numbers"],
                    }
                ),
                "end_turn",
            )
        return (
            textwrap.dedent(
                f"""
                핵심 주장 3개
                - {agent_name} claim based on supplied evidence

                사용한 수치
                - PER: 10

                불확실한 부분
                - 확인 필요
                """
            ).strip(),
            "end_turn",
        )


def _prompt(path: Path, name: str) -> Path:
    p = path / name
    p.write_text("Use evidence only. Do not make final decisions.", encoding="utf-8")
    return p


def _agents(tmp_path: Path, client: FakeClient):
    from debate_agent.src.debate_v2 import DebateV2Agent

    return [
        DebateV2Agent(
            name="Bull",
            role="Bull Analyst",
            perspective="bull",
            model="test-model",
            system_prompt_path=_prompt(tmp_path, "bull.md"),
            client=client,
        ),
        DebateV2Agent(
            name="Bear",
            role="Bear Analyst",
            perspective="bear",
            model="test-model",
            system_prompt_path=_prompt(tmp_path, "bear.md"),
            client=client,
        ),
        DebateV2Agent(
            name="Skeptical",
            role="Skeptical Variant Analyst",
            perspective="skeptical",
            model="test-model",
            system_prompt_path=_prompt(tmp_path, "skeptical.md"),
            client=client,
        ),
    ]


def test_debate_v2_runs_three_agents_without_judge_or_decision_fields(tmp_path):
    from debate_agent.src.debate_v2 import DebateV2Orchestrator, FORBIDDEN_OUTPUT_KEYS

    client = FakeClient()
    orchestrator = DebateV2Orchestrator(
        agents=_agents(tmp_path, client),
        synthesis_model="test-model",
        synthesis_prompt_path=_prompt(tmp_path, "synthesis.md"),
        client=client,
    )
    report = {
        "ticker": "005930",
        "name": "Samsung",
        "path": tmp_path / "factsheet.md",
        "full_text": "PER: 10\nPBR: 1\nsource_status: ok",
        "metadata": {},
    }

    result = orchestrator.run(report)

    assert result["version"] == "debate_v2"
    assert [r["type"] for r in result["rounds"]] == ["opening_arguments", "rebuttal"]
    assert [m["agent"] for m in result["rounds"][0]["messages"]] == ["Bull", "Bear", "Skeptical"]
    assert [m["agent"] for m in result["rounds"][1]["messages"]] == ["Bull", "Bear", "Skeptical"]
    assert client.calls[-1]["agent_name"] == "Synthesis"
    assert "decision" not in result
    assert "judge_decision" not in result
    for key in FORBIDDEN_OUTPUT_KEYS:
        assert key not in result
    assert result["synthesis"]["key_debates"] == ["valuation vs earnings durability"]


def test_debate_v2_save_output_omits_legacy_portfolio_fields(tmp_path):
    from debate_agent.src.cost_tracker import CostTracker
    from debate_agent.src.debate_v2 import save_debate_v2_result, FORBIDDEN_OUTPUT_KEYS

    report = {"ticker": "000001", "name": "TestCo", "path": tmp_path / "factsheet.md"}
    result = {
        "version": "debate_v2",
        "ticker": "000001",
        "code": "000001",
        "name": "TestCo",
        "generated_at": "2026-05-12T09:00:00",
        "models": {"bull": "test", "bear": "test", "skeptical": "test"},
        "rounds": [],
        "synthesis": {},
        "source_quality_warnings": [],
        "disclaimer": "Debate v2 is an insight-generation tool, not an investment decision.",
    }
    cfg = {
        "output": {
            "decisions_dir": str(tmp_path / "decisions"),
            "md_dir": str(tmp_path / "notes"),
            "transcripts_dir": str(tmp_path / "transcripts"),
        }
    }

    saved = save_debate_v2_result(report, result, CostTracker({}), cfg, save_transcript=True)
    saved_json = json.loads(Path(saved["paths"]["decision_json"]).read_text(encoding="utf-8"))

    assert saved_json["version"] == "debate_v2"
    assert "decision" not in saved_json
    for key in FORBIDDEN_OUTPUT_KEYS:
        assert key not in saved_json
    assert Path(saved["paths"]["note_md"]).exists()
    assert Path(saved["paths"]["transcript_json"]).exists()
