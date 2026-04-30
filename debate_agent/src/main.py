"""
CLI 진입점:
  python -m debate_agent.src.main <report.md>
  python -m debate_agent.src.main <reports_dir/>
  python -m debate_agent.src.main <report.md> --dry-run
  python -m debate_agent.src.main <report.md> --save-transcript
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import yaml
from dotenv import load_dotenv

from .loader import load_report, load_reports_from_dir
from .cost_tracker import CostTracker
from .llm_client import LLMClient
from .agents import DebateAgent
from .debate import DebateOrchestrator
from .judge import JudgeAgent

_HERE = Path(__file__).parent.parent  # debate_agent/
_CONFIG_PATH = _HERE / "config.yaml"


def _load_config() -> dict:
    with open(_CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _resolve_model(cfg: dict, alias: str) -> str:
    return cfg["models"].get(alias, alias)


def _build_components(cfg: dict, api_key: str):
    tracker = CostTracker(cfg["model_pricing"])
    client = LLMClient(api_key=api_key, tracker=tracker)

    debate_agents = []
    judge_cfg = None
    for agent_cfg in cfg["agents"]:
        model = _resolve_model(cfg, agent_cfg["model"])
        prompt_path = _HERE / agent_cfg["system_prompt_path"]
        if agent_cfg["name"] == "Judge":
            judge_cfg = (agent_cfg, model, prompt_path)
        else:
            debate_agents.append(
                DebateAgent(
                    name=agent_cfg["name"],
                    role=agent_cfg["role"],
                    model=model,
                    system_prompt_path=prompt_path,
                    client=client,
                )
            )

    orchestrator = DebateOrchestrator(
        agents=debate_agents,
        rounds=cfg["debate"]["rounds"],
        max_tokens_per_turn=cfg["debate"]["max_tokens_per_turn"],
        max_tokens_round2=cfg["debate"]["max_tokens_round2"],
        early_exit_on_consensus=cfg["debate"]["early_exit_on_consensus"],
    )

    a_cfg, judge_model, judge_prompt = judge_cfg
    judge = JudgeAgent(
        name=a_cfg["name"],
        model=judge_model,
        system_prompt_path=judge_prompt,
        client=client,
        max_tokens=cfg["debate"]["max_tokens_judge"],
    )

    return orchestrator, judge, tracker, client, cfg


_UNRESOLVED_RE = re.compile(r"미해결\s*쟁점\s*:.*?\n((?:[ \t]*[-*][^\n]+\n?)*)", re.DOTALL)


def _apply_low_conviction_hold(decision: dict) -> dict:
    """확신도 low면 편입 강제 비활성화, hold_todos 추출."""
    if decision.get("conviction") != "low":
        return decision
    decision = {**decision, "include": False}
    todos: list[str] = []
    m = _UNRESOLVED_RE.search(decision.get("judge_analysis", ""))
    if m:
        for line in m.group(1).splitlines():
            item = line.strip().lstrip("-* ").strip()
            if item:
                todos.append(item)
    decision["hold_todos"] = todos
    return decision


def _build_md(report: dict, decision: dict, transcript: list[dict], now: str) -> str:
    d = decision
    include_str = "✅ 편입" if d.get("include") else "❌ 제외"
    conviction_map = {"high": "높음", "medium": "보통", "low": "낮음"}
    conviction_ko = conviction_map.get(d.get("conviction", ""), d.get("conviction", "-"))

    hold_todos = d.get("hold_todos")  # None = 정상, list = 보류 상태
    risks = d.get("risks", [])
    watchlist = d.get("watchlist", [])

    status_line = "\n상태: 데이터_보강_필요" if hold_todos is not None else ""

    if hold_todos is not None:
        todo_lines = (
            "\n".join(f"> - [ ] {t}" for t in hold_todos)
            if hold_todos
            else "> - [ ] (Judge가 미해결 쟁점을 명시하지 않음)"
        )
        hold_banner = (
            f"> ⚠️ **확신도 low로 자동 보류됨**\n"
            f"> 다음 정보 보강 후 재토론 권장:\n"
            f"{todo_lines}\n\n"
        )
    else:
        hold_banner = ""

    content = f"""---
종목명: {report['name']}
종목코드: "{report['ticker']}"
날짜: {now[:4]}-{now[4:6]}-{now[6:]}
편입: {str(d.get("include", False)).lower()}
비중: {d.get("weight_pct", 0)}
확신도: {d.get("conviction", "-")}{status_line}
tags: [debate, 종목분석, 포트폴리오]
---

{hold_banner}## 판단 요약

| 항목 | 내용 |
|---|---|
| 편입 여부 | {include_str} |
| 제안 비중 | {d.get("weight_pct", 0)}% |
| 확신도 | {conviction_ko} |

## 근거

{d.get("judge_analysis", d.get("rationale", "-"))}

## 리스크

{"".join(f"- {r}{chr(10)}" for r in risks) if risks else "- 없음"}
## 모니터링 지표

{"".join(f"- {w}{chr(10)}" for w in watchlist) if watchlist else "- 없음"}
## 토론 전문

"""
    cur_round = 0
    for entry in transcript:
        if entry["round"] != cur_round:
            cur_round = entry["round"]
            content += f"\n### Round {cur_round}\n\n"
        vote_str = f" · 편입: **{entry['vote']}**" if entry.get("vote") else ""
        content += f"**{entry['agent']}** ({entry['role']}){vote_str}\n\n{entry['text']}\n\n---\n\n"

    content += f"\n## 관련\n[[_포트폴리오_인덱스]]\n"
    return content


def _dry_run(report: dict, orchestrator: DebateOrchestrator,
             client: LLMClient, cfg: dict) -> None:
    print(f"\n[DRY-RUN] {report['name']} ({report['ticker']})")
    for agent in orchestrator._agents:
        messages = [{"role": "user", "content": report["full_text"]}]
        prompt_path = _HERE / next(
            a["system_prompt_path"] for a in cfg["agents"] if a["name"] == agent.name
        )
        tok = client.count_tokens(agent.model, prompt_path.read_text(encoding="utf-8"), messages)
        print(f"  {agent.name} 예상 입력 토큰: {tok:,}")


def _run_single(report: dict, orchestrator: DebateOrchestrator,
                judge: JudgeAgent, tracker: CostTracker,
                save_transcript: bool, cfg: dict) -> dict:
    name = report["name"]
    ticker = report["ticker"]
    print(f"\n=== {name} ({ticker}) 토론 시작 ===")

    transcript = orchestrator.run(report["full_text"])
    print(f"  토론 완료 - {len(transcript)}턴")

    print("  Judge 심의 중...")
    decision = judge.decide(report["full_text"], transcript)
    decision = _apply_low_conviction_hold(decision)
    if decision.get("hold_todos") is not None:
        print(f"  ⚠️  확신도 low — 자동 보류 (to-do {len(decision['hold_todos'])}개)")

    out_cfg = cfg.get("output", {})
    decisions_dir = Path(out_cfg.get("decisions_dir", _HERE / "decisions"))
    transcripts_dir = Path(out_cfg.get("transcripts_dir", _HERE / "transcripts"))

    now = datetime.now().strftime("%Y%m%d")
    decisions_dir.mkdir(parents=True, exist_ok=True)
    out_path = decisions_dir / f"{ticker}_{now}.json"
    out_data = {
        "ticker": ticker,
        "name": name,
        "date": now,
        "decision": decision,
        "cost_summary": tracker.summary(),
    }
    out_path.write_text(json.dumps(out_data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  결정 저장: {out_path}")

    md_dir = Path(out_cfg.get("md_dir", _HERE / "notes"))
    md_dir.mkdir(parents=True, exist_ok=True)
    md_path = md_dir / f"{name}_{now}.md"
    md_path.write_text(_build_md(report, decision, transcript, now), encoding="utf-8")
    print(f"  노트 저장: {md_path}")

    if save_transcript:
        transcripts_dir.mkdir(parents=True, exist_ok=True)
        tr_path = transcripts_dir / f"{ticker}_{now}_transcript.json"
        tr_path.write_text(
            json.dumps({"ticker": ticker, "transcript": transcript}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"  토론 저장: {tr_path}")

    return out_data


def main() -> None:
    load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env")

    parser = argparse.ArgumentParser(description="AI Agent 토론 기반 종목 편입 결정")
    parser.add_argument("target", help="Obsidian .md 파일 또는 디렉토리")
    parser.add_argument("--dry-run", action="store_true", help="토큰 예상만 출력, API 호출 없음")
    parser.add_argument("--save-transcript", action="store_true", help="토론 전문을 JSON으로 저장")
    args = parser.parse_args()

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: ANTHROPIC_API_KEY 환경변수가 없습니다.", file=sys.stderr)
        sys.exit(1)

    cfg = _load_config()
    orchestrator, judge, tracker, client, cfg = _build_components(cfg, api_key)

    target = Path(args.target)
    if target.is_dir():
        reports = load_reports_from_dir(target)
    else:
        reports = [load_report(target)]

    if not reports:
        print("처리할 보고서가 없습니다.", file=sys.stderr)
        sys.exit(1)

    for report in reports:
        if args.dry_run:
            _dry_run(report, orchestrator, client, cfg)
        else:
            result = _run_single(report, orchestrator, judge, tracker, args.save_transcript, cfg)
            print(f"\n  편입: {result['decision'].get('include')}  "
                  f"비중: {result['decision'].get('weight_pct')}%  "
                  f"확신도: {result['decision'].get('conviction')}")

    if not args.dry_run:
        tracker.print_summary()


if __name__ == "__main__":
    main()
