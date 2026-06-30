"""Debate v2 orchestration.

Debate v2 is an optional deep-review workflow. It produces evidence-centered
Bull/Bear/Skeptical notes and never produces portfolio actions or weights.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from .cost_tracker import CostTracker
from .llm_client import LLMClient

DISCLAIMER = "Debate v2 is an insight-generation tool, not an investment decision."

FORBIDDEN_OUTPUT_KEYS = {
    "final_action",
    "include",
    "watchlist",
    "exclude",
    "weight_pct",
    "target_weight",
    "portfolio_decision",
    "judge_decision",
}


def _resolve_model(cfg: dict[str, Any], alias: str) -> str:
    return str(cfg.get("models", {}).get(alias, alias))


def _read_prompt(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _as_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _extract_json_object(text: str) -> dict[str, Any]:
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL | re.IGNORECASE)
    if fenced:
        try:
            data = json.loads(fenced.group(1))
            return data if isinstance(data, dict) else {}
        except Exception:
            pass

    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            data = json.loads(text[start : end + 1])
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}
    return {}


def _normalize_synthesis(raw_text: str) -> dict[str, Any]:
    parsed = _extract_json_object(raw_text)
    if not parsed:
        return {
            "key_debates": [],
            "must_check_data": [],
            "bull_case_conditions": [],
            "bear_case_signals": [],
            "user_decision_checklist": [],
            "raw_summary": raw_text.strip(),
        }

    return {
        "key_debates": _as_list(parsed.get("key_debates")),
        "must_check_data": _as_list(parsed.get("must_check_data")),
        "bull_case_conditions": _as_list(parsed.get("bull_case_conditions")),
        "bear_case_signals": _as_list(parsed.get("bear_case_signals")),
        "user_decision_checklist": _as_list(parsed.get("user_decision_checklist")),
        "raw_summary": str(parsed.get("raw_summary") or "").strip(),
    }


def _history_text(rounds: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for round_block in rounds:
        lines.append(f"## Round {round_block.get('round')} - {round_block.get('type')}")
        for message in round_block.get("messages") or []:
            lines.append(
                f"### {message.get('agent')} ({message.get('perspective')})\n"
                f"{message.get('content', '')}"
            )
    return "\n\n".join(lines)


def _source_quality_warnings(report: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    pack_meta = report.get("input_pack") if isinstance(report.get("input_pack"), dict) else {}
    warnings.extend(_as_list(pack_meta.get("warnings")))
    metadata = report.get("metadata") if isinstance(report.get("metadata"), dict) else {}
    raw_warnings = metadata.get("warnings") or metadata.get("source_warnings")
    warnings.extend(_as_list(raw_warnings))

    if not report.get("report_paths") and not report.get("factsheet_path") and not report.get("path"):
        warnings.append("input source path is missing")
    if not str(report.get("ticker") or "").strip():
        warnings.append("stock code is missing from input metadata")
    if report.get("input_mode") == "factsheet_fallback" and report.get("db_quality_score") is None:
        warnings.append("factsheet quality score is missing")

    missing_count = report.get("enrichment_missing_count")
    if isinstance(missing_count, int) and missing_count > 0:
        warnings.append(f"factsheet enrichment sections missing: {missing_count}")
    result: list[str] = []
    for warning in warnings:
        if warning and warning not in result:
            result.append(warning)
    return result


def _compact_pack_text(text: str, max_chars: int = 9000) -> str:
    if len(text) <= max_chars:
        return text
    marker = "\n\n[COMPACTED] Round 2 uses a shortened Debate Input Pack. Original paths are stored in input metadata."
    return text[: max_chars - len(marker)].rstrip() + marker


class DebateV2Agent:
    def __init__(
        self,
        *,
        name: str,
        role: str,
        perspective: str,
        model: str,
        system_prompt_path: Path,
        client: LLMClient,
    ):
        self.name = name
        self.role = role
        self.perspective = perspective
        self.model = model
        self._system_prompt = _read_prompt(system_prompt_path)
        self._client = client

    def respond(
        self,
        *,
        round_num: int,
        round_type: str,
        instruction: str,
        report_text: str,
        max_tokens: int,
        history: str = "",
    ) -> dict[str, Any]:
        content = [
            instruction.strip(),
            "",
            "Use only the provided Debate Input Pack. Treat Report thesis as discussion input and Factsheet numbers as numeric source of truth. Mark weak claims as '근거 부족', '추정', or '확인 필요'.",
            "",
        ]
        if history:
            content.extend(["[Prior debate transcript]", history.strip(), ""])
        content.extend(["[Debate Input Pack]", report_text])

        text, stop_reason = self._client.call(
            agent_name=self.name,
            model=self.model,
            system_prompt=self._system_prompt,
            messages=[{"role": "user", "content": "\n".join(content)}],
            max_tokens=max_tokens,
            round_num=round_num,
        )
        return {
            "agent": self.name,
            "role": self.role,
            "perspective": self.perspective,
            "model": self.model,
            "content": text,
            "stop_reason": stop_reason,
        }


class DebateV2Orchestrator:
    def __init__(
        self,
        *,
        agents: list[DebateV2Agent],
        synthesis_model: str,
        synthesis_prompt_path: Path,
        client: LLMClient,
        rounds: int = 2,
        max_tokens_opening: int = 2200,
        max_tokens_rebuttal: int = 1800,
        max_tokens_synthesis: int = 1600,
        synthesis_enabled: bool = True,
    ):
        self.agents = agents
        self.synthesis_model = synthesis_model
        self.synthesis_prompt = _read_prompt(synthesis_prompt_path)
        self.client = client
        self.rounds = max(2, min(3, int(rounds or 2)))
        self.max_tokens_opening = max_tokens_opening
        self.max_tokens_rebuttal = max_tokens_rebuttal
        self.max_tokens_synthesis = max_tokens_synthesis
        self.synthesis_enabled = bool(synthesis_enabled)

    def run(self, report: dict[str, Any]) -> dict[str, Any]:
        report_text = str(report.get("full_text") or "")
        compact_report_text = _compact_pack_text(report_text)
        rounds: list[dict[str, Any]] = []

        opening_instruction = (
            "Round 1: Opening Arguments. Provide exactly: core claims, evidence metrics, "
            "Report thesis used, Factsheet numbers checked, major risks/counterpoints, confidence label."
        )
        opening_messages = [
            agent.respond(
                round_num=1,
                round_type="opening_arguments",
                instruction=opening_instruction,
                report_text=report_text,
                max_tokens=self.max_tokens_opening,
            )
            for agent in self.agents
        ]
        rounds.append({"round": 1, "type": "opening_arguments", "messages": opening_messages})

        rebuttal_instruction = (
            "Round 2: Rebuttal & Cross-Examination. Review the other agents. Provide: "
            "agreements, rebuttals, weak or unsupported claims, data/source checks needed, "
            "Report/Factsheet conflicts, and whether your stance changed."
        )
        rebuttal_messages = [
            agent.respond(
                round_num=2,
                round_type="rebuttal",
                instruction=rebuttal_instruction,
                report_text=compact_report_text,
                history=_history_text(rounds),
                max_tokens=self.max_tokens_rebuttal,
            )
            for agent in self.agents
        ]
        rounds.append({"round": 2, "type": "rebuttal", "messages": rebuttal_messages})

        if self.rounds >= 3:
            skeptical_agent = next(
                (agent for agent in self.agents if agent.perspective == "skeptical"),
                self.agents[-1],
            )
            synthesis_question = skeptical_agent.respond(
                round_num=3,
                round_type="synthesis_questions",
                instruction=(
                    "Round 3: Synthesis Questions. Do not judge the stock. Summarize the "
                    "decision-critical questions, data checks, Bull-case conditions, and "
                    "Bear-case signals the user should review."
                ),
                report_text=compact_report_text,
                history=_history_text(rounds),
                max_tokens=self.max_tokens_synthesis,
            )
            rounds.append({"round": 3, "type": "synthesis_questions", "messages": [synthesis_question]})

        synthesis = {
            "key_debates": [],
            "must_check_data": [],
            "bull_case_conditions": [],
            "bear_case_signals": [],
            "user_decision_checklist": [],
        }
        if self.synthesis_enabled:
            raw_synthesis, _ = self.client.call(
                agent_name="Synthesis",
                model=self.synthesis_model,
                system_prompt=self.synthesis_prompt,
                messages=[
                    {
                        "role": "user",
                        "content": (
                            "Create a synthesis summary from the debate transcript. "
                            "Do not make any portfolio, buy/sell, include/exclude, or weight decision.\n\n"
                            f"{_history_text(rounds)}"
                        ),
                    }
                ],
                max_tokens=self.max_tokens_synthesis,
                round_num=4 if self.rounds >= 3 else 3,
            )
            synthesis = _normalize_synthesis(raw_synthesis)

        return {
            "version": "debate_v2",
            "code": str(report.get("ticker") or ""),
            "ticker": str(report.get("ticker") or ""),
            "name": str(report.get("name") or ""),
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "models": {
                "bull": self.agents[0].model if len(self.agents) > 0 else "",
                "bear": self.agents[1].model if len(self.agents) > 1 else "",
                "skeptical": self.agents[2].model if len(self.agents) > 2 else "",
                "synthesis": self.synthesis_model if self.synthesis_enabled else "",
            },
            "input": {
                "input_mode": str(report.get("input_mode") or "factsheet_fallback"),
                "report_paths": [str(path) for path in report.get("report_paths", [])],
                "report_path": str(report.get("report_paths", [""])[0]) if report.get("report_paths") else "",
                "factsheet_path": str(report.get("factsheet_path") or report.get("path") or ""),
            },
            "input_mode": str(report.get("input_mode") or "factsheet_fallback"),
            "report_path": str(report.get("report_paths", [""])[0]) if report.get("report_paths") else "",
            "report_paths": [str(path) for path in report.get("report_paths", [])],
            "factsheet_path": str(report.get("factsheet_path") or report.get("path") or ""),
            "input_pack": report.get("input_pack", {}),
            "rounds": rounds,
            "synthesis": synthesis,
            "source_quality_warnings": _source_quality_warnings(report),
            "disclaimer": DISCLAIMER,
        }


def build_debate_v2_components(
    cfg: dict[str, Any],
    api_key: str,
) -> tuple[DebateV2Orchestrator, CostTracker]:
    here = Path(__file__).parent.parent
    tracker = CostTracker(cfg.get("model_pricing", {}))
    client = LLMClient(api_key=api_key, tracker=tracker)
    v2_cfg = cfg.get("debate_v2", {}) or {}

    agents: list[DebateV2Agent] = []
    for agent_cfg in v2_cfg.get("agents", []):
        model = _resolve_model(cfg, str(agent_cfg.get("model") or "debate_v2"))
        agents.append(
            DebateV2Agent(
                name=str(agent_cfg.get("name") or ""),
                role=str(agent_cfg.get("role") or ""),
                perspective=str(agent_cfg.get("perspective") or ""),
                model=model,
                system_prompt_path=here / str(agent_cfg.get("system_prompt_path") or ""),
                client=client,
            )
        )

    if len(agents) != 3:
        raise ValueError("debate_v2 requires exactly 3 agents")

    synthesis_model = _resolve_model(cfg, str(v2_cfg.get("synthesis_model") or "debate_v2"))
    orchestrator = DebateV2Orchestrator(
        agents=agents,
        synthesis_model=synthesis_model,
        synthesis_prompt_path=here / str(v2_cfg.get("synthesis_prompt_path") or "prompts/v2_synthesis.md"),
        client=client,
        rounds=int(v2_cfg.get("rounds", 2) or 2),
        max_tokens_opening=int(v2_cfg.get("max_tokens_opening", 2200) or 2200),
        max_tokens_rebuttal=int(v2_cfg.get("max_tokens_rebuttal", 1800) or 1800),
        max_tokens_synthesis=int(v2_cfg.get("max_tokens_synthesis", 1600) or 1600),
        synthesis_enabled=bool(v2_cfg.get("synthesis_enabled", True)),
    )
    return orchestrator, tracker


def estimate_debate_v2_cost(report: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    v2_cfg = cfg.get("debate_v2", {}) or {}
    model_alias = str(v2_cfg.get("model") or "debate_v2")
    model = _resolve_model(cfg, model_alias)
    pricing = cfg.get("model_pricing", {}).get(model, {})
    pack_meta = report.get("input_pack") if isinstance(report.get("input_pack"), dict) else {}
    base_tokens = int(pack_meta.get("token_estimate") or max(1, len(str(report.get("full_text") or "")) // 4))
    rounds = int(v2_cfg.get("rounds", 2) or 2)
    calls = 6 + (1 if rounds >= 3 else 0) + (1 if v2_cfg.get("synthesis_enabled", True) else 0)
    estimated_input = base_tokens * calls
    estimated_output = (
        3 * int(v2_cfg.get("max_tokens_opening", 2200) or 2200)
        + 3 * int(v2_cfg.get("max_tokens_rebuttal", 1800) or 1800)
        + (int(v2_cfg.get("max_tokens_synthesis", 1600) or 1600) if v2_cfg.get("synthesis_enabled", True) else 0)
    )
    cost = (
        estimated_input * pricing.get("input_per_1m", 0) / 1_000_000
        + estimated_output * pricing.get("output_per_1m", 0) / 1_000_000
    )
    return {
        "model": model,
        "calls": calls,
        "estimated_input_tokens": estimated_input,
        "estimated_output_tokens": estimated_output,
        "estimated_cost_usd": round(cost, 6),
        "input_mode": str(report.get("input_mode") or ""),
        "input_pack_token_estimate": base_tokens,
    }


def build_debate_v2_markdown(report: dict[str, Any], result: dict[str, Any]) -> str:
    date = str(result.get("generated_at", ""))[:10]
    json_block = json.dumps(result, ensure_ascii=False, indent=2)
    lines = [
        "---",
        "version: debate_v2",
        f"name: {result.get('name', '')}",
        f"ticker: \"{result.get('ticker', '')}\"",
        f"date: {date}",
        "tags: [debate, debate_v2, deep_review]",
        "---",
        "",
        f"# Debate v2 Deep Review - {result.get('name', '')}",
        "",
        f"> {DISCLAIMER}",
        "",
        "```json",
        json_block,
        "```",
        "",
    ]

    for round_block in result.get("rounds") or []:
        lines.append(f"## Round {round_block.get('round')} - {round_block.get('type')}")
        lines.append("")
        for message in round_block.get("messages") or []:
            lines.append(f"### {message.get('agent')} - {message.get('perspective')}")
            lines.append("")
            lines.append(str(message.get("content") or "").strip())
            lines.append("")

    synthesis = result.get("synthesis") if isinstance(result.get("synthesis"), dict) else {}
    lines.append("## Synthesis Summary")
    lines.append("")
    for key in (
        "key_debates",
        "must_check_data",
        "bull_case_conditions",
        "bear_case_signals",
        "user_decision_checklist",
    ):
        lines.append(f"### {key}")
        values = _as_list(synthesis.get(key))
        lines.extend([f"- {value}" for value in values] or ["- -"])
        lines.append("")
    if synthesis.get("raw_summary"):
        lines.append("### raw_summary")
        lines.append(str(synthesis.get("raw_summary")))
        lines.append("")
    return "\n".join(lines)


def save_debate_v2_result(
    report: dict[str, Any],
    result: dict[str, Any],
    tracker: CostTracker,
    cfg: dict[str, Any],
    *,
    save_transcript: bool = False,
) -> dict[str, Any]:
    out_cfg = cfg.get("output", {})
    decisions_dir = Path(out_cfg.get("decisions_dir", Path(__file__).parent.parent / "decisions"))
    notes_dir = Path(out_cfg.get("md_dir", Path(__file__).parent.parent / "notes"))
    transcripts_dir = Path(out_cfg.get("transcripts_dir", Path(__file__).parent.parent / "transcripts"))

    now = datetime.now().strftime("%Y%m%d")
    ticker = str(result.get("ticker") or report.get("ticker") or "unknown")
    name = str(result.get("name") or report.get("name") or ticker)

    out_data = {**result, "date": now, "cost_summary": tracker.summary()}
    for key in FORBIDDEN_OUTPUT_KEYS:
        out_data.pop(key, None)

    decisions_dir.mkdir(parents=True, exist_ok=True)
    out_path = decisions_dir / f"{ticker}_{now}_debate_v2.json"
    out_path.write_text(json.dumps(out_data, ensure_ascii=False, indent=2), encoding="utf-8")

    notes_dir.mkdir(parents=True, exist_ok=True)
    md_path = notes_dir / f"{name}_{now}_debate_v2.md"
    md_path.write_text(build_debate_v2_markdown(report, out_data), encoding="utf-8")

    transcript_path = None
    if save_transcript:
        transcripts_dir.mkdir(parents=True, exist_ok=True)
        transcript_path = transcripts_dir / f"{ticker}_{now}_debate_v2_transcript.json"
        transcript_path.write_text(
            json.dumps(
                {"ticker": ticker, "version": "debate_v2", "rounds": out_data.get("rounds", [])},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    out_data["paths"] = {
        "decision_json": str(out_path),
        "note_md": str(md_path),
        "transcript_json": str(transcript_path) if transcript_path else None,
    }
    return out_data
