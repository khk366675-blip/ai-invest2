import re
from pathlib import Path
from typing import Optional

from .llm_client import LLMClient


_VOTE_RE = re.compile(r"편입\s*:\s*([YyNn])", re.IGNORECASE)
_VERDICT_RE = re.compile(r"편입\s*여부\s*:\s*(편입|패스)")


def _extract_vote(text: str) -> Optional[str]:
    m = _VERDICT_RE.search(text)
    if m:
        return "Y" if m.group(1) == "편입" else "N"
    m = _VOTE_RE.search(text)
    return m.group(1).upper() if m else None


def _warn_if_truncated(text: str, agent_name: str, round_num: int) -> None:
    expected = "## 비중 조정" if round_num > 1 else "## 데이터 격차"
    if expected not in text:
        print(f"  ⚠️  [{agent_name}] R{round_num} 응답 잘림 의심 — '{expected}' 섹션 없음")


def _build_messages(report_text: str, history: list[dict], round_num: int) -> list[dict]:
    """
    단일 user 메시지로 구성: report(캐시) + 토론 이력 + 라운드 지시
    연속 user 메시지를 피해야 모델이 이어쓰기 모드로 빠지지 않는다.
    """
    content: list[dict] = [
        {
            "type": "text",
            "text": report_text,
            "cache_control": {"type": "ephemeral"},
        }
    ]

    if history:
        lines = []
        for h in history:
            vote_str = f" [편입: {h['vote']}]" if h.get("vote") else ""
            lines.append(f"[Round {h['round']} · {h['agent']}]{vote_str}\n{h['text']}")
        history_text = "\n\n---\n\n".join(lines)
        content.append({
            "type": "text",
            "text": (
                f"─── 지금까지의 토론 내용 ───\n\n"
                f"{history_text}\n\n"
                f"────────────────────────────\n\n"
                f"위 토론을 반드시 참고하여 Round {round_num} 발언을 작성하세요."
            ),
        })
    else:
        content.append({
            "type": "text",
            "text": f"Round {round_num} 발언을 시작하세요.",
        })

    return [{"role": "user", "content": content}]


class DebateAgent:
    def __init__(self, name: str, role: str, model: str,
                 system_prompt_path: Path, client: LLMClient):
        self.name = name
        self.role = role
        self.model = model
        self._system_prompt = system_prompt_path.read_text(encoding="utf-8")
        self._client = client

    def speak(
        self,
        report_text: str,
        history: list[dict],
        max_tokens: int,
        round_num: int,
    ) -> tuple[str, Optional[str]]:
        """
        history: 이전 발언 구조체 리스트 [{round, agent, role, text, vote}, ...]
        Returns (response_text, vote)
        """
        messages = _build_messages(report_text, history, round_num)
        text = self._client.call(
            agent_name=self.name,
            model=self.model,
            system_prompt=self._system_prompt,
            messages=messages,
            max_tokens=max_tokens,
            round_num=round_num,
        )
        vote = _extract_vote(text)
        _warn_if_truncated(text, self.name, round_num)
        return text, vote
