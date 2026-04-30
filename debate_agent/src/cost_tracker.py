from dataclasses import dataclass, field
from typing import Optional
import yaml
from pathlib import Path


@dataclass
class CallRecord:
    agent_name: str
    model: str
    input_tokens: int
    output_tokens: int
    cache_creation_tokens: int
    cache_read_tokens: int
    cost_usd: float
    round_num: Optional[int] = None


class CostTracker:
    def __init__(self, pricing: dict):
        self._pricing = pricing
        self._records: list[CallRecord] = []

    @classmethod
    def from_config_path(cls, config_path: Path) -> "CostTracker":
        with open(config_path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        return cls(cfg.get("model_pricing", {}))

    def _calc_cost(self, model: str, input_tok: int, output_tok: int,
                   cache_write_tok: int, cache_read_tok: int) -> float:
        p = self._pricing.get(model, {})
        cost = (
            input_tok       * p.get("input_per_1m",       0) / 1_000_000
            + output_tok    * p.get("output_per_1m",      0) / 1_000_000
            + cache_write_tok * p.get("cache_write_per_1m", 0) / 1_000_000
            + cache_read_tok  * p.get("cache_read_per_1m",  0) / 1_000_000
        )
        return cost

    def record(self, agent_name: str, model: str, usage,
               round_num: Optional[int] = None) -> CallRecord:
        input_tok        = getattr(usage, "input_tokens", 0) or 0
        output_tok       = getattr(usage, "output_tokens", 0) or 0
        cache_write_tok  = getattr(usage, "cache_creation_input_tokens", 0) or 0
        cache_read_tok   = getattr(usage, "cache_read_input_tokens", 0) or 0

        cost = self._calc_cost(model, input_tok, output_tok, cache_write_tok, cache_read_tok)
        rec = CallRecord(
            agent_name=agent_name,
            model=model,
            input_tokens=input_tok,
            output_tokens=output_tok,
            cache_creation_tokens=cache_write_tok,
            cache_read_tokens=cache_read_tok,
            cost_usd=cost,
            round_num=round_num,
        )
        self._records.append(rec)
        return rec

    def summary(self) -> dict:
        total_cost = sum(r.cost_usd for r in self._records)
        total_input = sum(r.input_tokens for r in self._records)
        total_output = sum(r.output_tokens for r in self._records)
        total_cache_write = sum(r.cache_creation_tokens for r in self._records)
        total_cache_read = sum(r.cache_read_tokens for r in self._records)
        return {
            "total_cost_usd": round(total_cost, 6),
            "total_input_tokens": total_input,
            "total_output_tokens": total_output,
            "total_cache_creation_tokens": total_cache_write,
            "total_cache_read_tokens": total_cache_read,
            "calls": len(self._records),
        }

    def print_summary(self) -> None:
        s = self.summary()
        print("\n── 비용 요약 ──────────────────────────────────")
        print(f"  총 API 호출 수   : {s['calls']}")
        print(f"  입력 토큰        : {s['total_input_tokens']:,}")
        print(f"  출력 토큰        : {s['total_output_tokens']:,}")
        print(f"  캐시 쓰기 토큰   : {s['total_cache_creation_tokens']:,}")
        print(f"  캐시 읽기 토큰   : {s['total_cache_read_tokens']:,}")
        print(f"  총 비용 (USD)    : ${s['total_cost_usd']:.6f}")
        print("─────────────────────────────────────────────\n")
