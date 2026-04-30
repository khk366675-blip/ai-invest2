from pathlib import Path
from typing import Optional
import anthropic

from .cost_tracker import CostTracker


class LLMClient:
    def __init__(self, api_key: str, tracker: CostTracker):
        self._client = anthropic.Anthropic(api_key=api_key)
        self._tracker = tracker

    def call(
        self,
        agent_name: str,
        model: str,
        system_prompt: str,
        messages: list[dict],
        max_tokens: int,
        round_num: Optional[int] = None,
        use_thinking: bool = False,
    ) -> str:
        system_block = [
            {
                "type": "text",
                "text": system_prompt,
                "cache_control": {"type": "ephemeral"},
            }
        ]

        kwargs: dict = dict(
            model=model,
            system=system_block,
            messages=messages,
            max_tokens=max_tokens,
        )

        # Opus 4.7 does not accept temperature/top_p/top_k
        # Adaptive thinking is the only thinking mode on Opus 4.7
        if use_thinking:
            kwargs["thinking"] = {"type": "adaptive"}

        response = self._client.messages.create(**kwargs)
        self._tracker.record(agent_name, model, response.usage, round_num=round_num)

        text_blocks = [b.text for b in response.content if b.type == "text"]
        return "\n".join(text_blocks).strip()

    def count_tokens(
        self,
        model: str,
        system_prompt: str,
        messages: list[dict],
    ) -> int:
        system_block = [
            {
                "type": "text",
                "text": system_prompt,
                "cache_control": {"type": "ephemeral"},
            }
        ]
        result = self._client.messages.count_tokens(
            model=model,
            system=system_block,
            messages=messages,
        )
        return result.input_tokens
