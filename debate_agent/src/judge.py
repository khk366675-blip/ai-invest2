import json
import re
import time
from pathlib import Path

from .llm_client import LLMClient

_JSON_RE = re.compile(r"\{[\s\S]*\}", re.DOTALL)

EXPECTED_KEYS = {"include", "weight_pct", "conviction", "rationale", "risks", "watchlist"}

_MAX_RETRIES = 2


class JudgeAgent:
    def __init__(self, name: str, model: str,
                 system_prompt_path: Path, client: LLMClient,
                 max_tokens: int):
        self.name = name
        self.model = model
        self._system_prompt = system_prompt_path.read_text(encoding="utf-8")
        self._client = client
        self._max_tokens = max_tokens

    def decide(self, report_text: str, transcript: list[dict]) -> dict:
        debate_summary = _format_transcript(transcript)
        base_messages = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": report_text,
                        "cache_control": {"type": "ephemeral"},
                    },
                    {
                        "type": "text",
                        "text": (
                            "─── 토론 전문 ───\n"
                            f"{debate_summary}\n\n"
                            "위 종목 보고서와 토론을 바탕으로 심의 내용과 편입 결정을 출력하세요."
                        ),
                    },
                ],
            }
        ]
        return self._call_with_retry(base_messages)

    def _call_with_retry(self, base_messages: list[dict]) -> dict:
        messages = base_messages
        last_error: Exception | None = None

        for attempt in range(1, _MAX_RETRIES + 1):
            text = self._client.call(
                agent_name=self.name,
                model=self.model,
                system_prompt=self._system_prompt,
                messages=messages,
                max_tokens=self._max_tokens,
                use_thinking=True,
            )
            try:
                return _parse_judge_response(text)
            except ValueError as e:
                last_error = e
                print(f"  ⚠️  Judge 형식 오류 (시도 {attempt}/{_MAX_RETRIES}) — 재시도")
                if attempt < _MAX_RETRIES:
                    # 이전 응답을 첨부해 형식 수정 요청
                    messages = base_messages + [
                        {"role": "assistant", "content": text},
                        {
                            "role": "user",
                            "content": (
                                "형식 오류입니다. "
                                "심의 내용(마크다운 5섹션) + 줄바꿈 + '---' + 줄바꿈 + JSON 블록 순서로 다시 출력하세요."
                            ),
                        },
                    ]
                    time.sleep(1)

        raise ValueError(f"Judge parse failed after {_MAX_RETRIES} attempts. Last error: {last_error}")


def _parse_judge_response(text: str) -> dict:
    """심의 내용(마크다운)과 JSON 결정 블록을 분리해 파싱."""
    sep = "\n---\n"
    if sep in text:
        narrative, json_part = text.split(sep, 1)
    else:
        narrative, json_part = "", text

    data = _parse_json(json_part)
    if narrative.strip():
        data["judge_analysis"] = narrative.strip()
    return data


def _parse_json(text: str) -> dict:
    m = _JSON_RE.search(text)
    if not m:
        raise ValueError("No JSON object found in response")
    data = json.loads(m.group())
    missing = EXPECTED_KEYS - data.keys()
    if missing:
        raise ValueError(f"JSON missing keys: {missing}")
    return data


def _format_transcript(transcript: list[dict]) -> str:
    lines = []
    for entry in transcript:
        vote_str = f" [편입: {entry['vote']}]" if entry.get("vote") else ""
        lines.append(f"[Round {entry['round']} · {entry['agent']}]{vote_str}\n{entry['text']}")
    return "\n\n".join(lines)
