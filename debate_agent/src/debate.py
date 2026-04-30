import re

from .agents import DebateAgent


def should_skip_round2(transcript: list[dict], threshold_pct: float = 1.5) -> bool:
    """Round 1 결과로 Round 2 스킵 여부 결정.
    두 에이전트의 편입 방향이 같고 비중 차이가 threshold_pct 이내면 True."""
    r1 = [e for e in transcript if e["round"] == 1]
    if len(r1) < 2:
        return False
    votes = [e.get("vote") for e in r1]
    if None in votes or len(set(votes)) != 1:
        return False
    weights = []
    for e in r1:
        m = re.search(r"제안\s*비중\s*:\s*([\d.]+)", e["text"])
        if m:
            weights.append(float(m.group(1)))
    if len(weights) < 2:
        return False
    return abs(weights[0] - weights[1]) <= threshold_pct


class DebateOrchestrator:
    def __init__(
        self,
        agents: list[DebateAgent],
        rounds: int,
        max_tokens_per_turn: int,
        max_tokens_round2: int,
        early_exit_on_consensus: bool = True,
    ):
        self._agents = agents
        self._rounds = rounds
        self._max_tokens = max_tokens_per_turn
        self._max_tokens_round2 = max_tokens_round2
        self._early_exit = early_exit_on_consensus

    def run(self, report_text: str) -> list[dict]:
        """
        Returns transcript: list of {round, agent, role, text, vote}

        history는 구조화된 엔트리 리스트로 관리한다.
        각 에이전트 호출 시 _build_messages()가 이를 단일 user 메시지로 변환하므로
        연속 user 메시지 문제가 발생하지 않는다.
        """
        transcript: list[dict] = []
        history: list[dict] = []

        for round_num in range(1, self._rounds + 1):
            if round_num == 2 and should_skip_round2(transcript):
                print("  -> Round 2 스킵 (편입 방향 일치 + 비중 차 ≤ 1.5%p)")
                break

            max_tokens = self._max_tokens_round2 if round_num > 1 else self._max_tokens
            round_votes: list[str] = []

            for agent in self._agents:
                text, vote = agent.speak(
                    report_text=report_text,
                    history=history,
                    max_tokens=max_tokens,
                    round_num=round_num,
                )
                entry = {
                    "round": round_num,
                    "agent": agent.name,
                    "role": agent.role,
                    "text": text,
                    "vote": vote,
                }
                transcript.append(entry)
                history.append(entry)
                print(f"  [{round_num}R · {agent.name}] vote={vote}")

                if vote:
                    round_votes.append(vote)

            if self._early_exit and len(round_votes) == len(self._agents) and len(set(round_votes)) == 1:
                print(f"  -> 만장일치 감지 ({round_votes[0]}) - 조기 종료")
                break

        return transcript
